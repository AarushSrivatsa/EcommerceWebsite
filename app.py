from __future__ import annotations
import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from config import validate_config, IMAGES_BUCKET, VIDEOS_BUCKET, AUDIOS_BUCKET, OUTPUT_DIR
from db import Session, initialize_database, enqueue, recover_jobs
from models import Project, Chapter, Scene, Source
from pipeline import worker_loop
from storage import asset_url

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("studio.api")
FRONTEND = Path(__file__).resolve().parent / "frontend"
_worker_task = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _worker_task
    validate_config()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    initialize_database()
    recover_jobs()
    _worker_task = asyncio.create_task(worker_loop())
    log.info("Sleepy Studio ready; one persisted, sequential worker is active")
    try:
        yield
    finally:
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass

app = FastAPI(title="Sleepy Studio", version="1.0.0", lifespan=lifespan)

class ProjectCreate(BaseModel):
    topic: str = Field(min_length=3, max_length=700)
    video_type: str = Field(default="facts", pattern="^(facts|story)$")
    style: str = Field(default="sleep", pattern="^(sleep|documentary|explainer|cinematic|editorial)$")
    target_minutes: int = Field(default=5, ge=1, le=120)
    words_per_minute: int = Field(default=110, ge=60, le=190)
    voice: str = Field(default="Zoey", max_length=80)

class ChapterEdit(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    narration: str = Field(min_length=30, max_length=30000)

def _stamp(value):
    return value.isoformat() if value else None

def _source_data(source):
    return {"title":source.title,"url":source.url,"domain":source.domain,"excerpt":source.excerpt}

def _project_data(project_id: str):
    with Session() as session:
        p = session.get(Project,project_id)
        if not p:
            raise HTTPException(404,"Project not found")
        chapters = session.scalars(select(Chapter).where(Chapter.project_id==project_id).order_by(Chapter.position)).all()
        scenes = session.scalars(select(Scene).where(Scene.project_id==project_id).order_by(Scene.position)).all()
        sources = session.scalars(select(Source).where(Source.project_id==project_id).order_by(Source.id)).all()
        data = {
            "id":p.id,
            "topic":p.topic,
            "video_type":p.video_type,
            "style":p.style,
            "target_minutes":p.target_minutes,
            "words_per_minute":p.words_per_minute,
            "voice":p.voice,
            "status":p.status,
            "stage":p.stage,
            "progress":p.progress,
            "message":p.message,
            "error":p.error,
            "outline":p.outline or [],
            "working_title":p.working_title or p.topic,
            "creative_direction":p.creative_direction or "",
            "outline_approved_at":_stamp(p.outline_approved_at),
            "script_approved_at":_stamp(p.script_approved_at),
            "storyboard_approved_at":_stamp(p.storyboard_approved_at),
            "final_cut_approved_at":_stamp(p.final_cut_approved_at),
            "final_video_url":asset_url(VIDEOS_BUCKET,p.final_video_path),
            "captions_url":asset_url(VIDEOS_BUCKET,p.captions_path),
            "thumbnail_url":asset_url(IMAGES_BUCKET,p.thumbnail_path),
            "publish_kit":p.publish_kit,
            "created_at":_stamp(p.created_at),
            "updated_at":_stamp(p.updated_at),
            "chapters":[{
                "id":c.id,"position":c.position,"title":c.title,"brief":c.brief,
                "narration":c.narration,"summary":c.summary,"word_count":c.word_count,
                "status":c.status,"sources":c.sources or [],
            } for c in chapters],
            "scenes":[{
                "id":s.id,"position":s.position,"chapter_position":s.chapter_position,
                "narration":s.narration,"visual_direction":s.visual_direction,
                "image_query":s.image_query,"image_url":asset_url(IMAGES_BUCKET,s.image_path),
                "image_credit":s.image_credit,"audio_url":asset_url(AUDIOS_BUCKET,s.audio_path),
                "video_url":asset_url(VIDEOS_BUCKET,s.video_path),
                "duration":s.duration,"status":s.status,
            } for s in scenes],
            "sources":[_source_data(source) for source in sources],
        }
        return data

@app.get("/health")
def health():
    return {"status":"ok","service":"sleepy-studio","worker":"single sequential"}

@app.get("/api/projects")
def list_projects():
    with Session() as session:
        projects = session.scalars(select(Project).order_by(Project.updated_at.desc()).limit(100)).all()
        return [{
            "id":p.id,"topic":p.topic,"style":p.style,"video_type":p.video_type,
            "status":p.status,"stage":p.stage,"progress":p.progress,"message":p.message,
            "updated_at":_stamp(p.updated_at),
        } for p in projects]

@app.post("/api/projects",status_code=202)
def create_project(body: ProjectCreate):
    project_id = str(uuid.uuid4())
    with Session.begin() as session:
        project = Project(
            id=project_id,
            topic=body.topic.strip(),
            video_type=body.video_type,
            style=body.style,
            target_minutes=body.target_minutes,
            words_per_minute=body.words_per_minute,
            voice=body.voice,
            status="queued",
            stage="outline",
            progress=1,
            message="Queued for research and outline",
        )
        session.add(project)
        enqueue(session,project_id,"outline")
    return _project_data(project_id)

@app.get("/api/projects/{project_id}")
def get_project(project_id: str):
    return _project_data(project_id)

@app.post("/api/projects/{project_id}/approve/{stage}",status_code=202)
def approve_stage(project_id: str,stage: str):
    allowed = {"outline","script","storyboard","final-cut"}
    if stage not in allowed:
        raise HTTPException(422,"Unknown approval stage")
    with Session.begin() as session:
        p = session.get(Project,project_id)
        if not p:
            raise HTTPException(404,"Project not found")
        now = datetime.now(timezone.utc)
        if stage == "outline":
            if p.status != "awaiting_outline" or not p.outline:
                raise HTTPException(409,"The outline is not ready for approval")
            p.outline_approved_at = now
            p.status = "queued"
            enqueue(session,project_id,"script")
        elif stage == "script":
            if p.status != "awaiting_script" or not p.chapters:
                raise HTTPException(409,"The script is not ready for approval")
            p.script_approved_at = now
            p.status = "queued"
            enqueue(session,project_id,"storyboard")
        elif stage == "storyboard":
            if p.status != "awaiting_storyboard" or not p.scenes:
                raise HTTPException(409,"The storyboard is not ready for approval")
            p.storyboard_approved_at = now
            p.status = "queued"
            enqueue(session,project_id,"render")
        else:
            if p.status != "awaiting_final_review" or not p.final_video_path:
                raise HTTPException(409,"Render and review the final film before approving it")
            p.final_cut_approved_at = now
            p.status = "complete"
            p.stage = "complete"
            p.message = "Final cut approved. Your publishing pack is ready."
    return _project_data(project_id)

@app.patch("/api/projects/{project_id}/chapters/{chapter_id}")
def edit_chapter(project_id: str,chapter_id: str,body: ChapterEdit):
    with Session.begin() as session:
        p = session.get(Project,project_id)
        c = session.get(Chapter,chapter_id)
        if not p or not c or c.project_id != project_id:
            raise HTTPException(404,"Chapter not found")
        if p.status in {"processing","queued"}:
            raise HTTPException(409,"Wait for the current production task to finish")
        c.title = body.title.strip()
        c.narration = body.narration.strip()
        c.word_count = len(c.narration.split())
        c.status = "edited"
        session.query(Scene).filter(Scene.chapter_id==chapter_id).delete(synchronize_session=False)
        p.script_approved_at = None
        p.storyboard_approved_at = None
        p.final_cut_approved_at = None
        p.final_video_path = None
        p.captions_path = None
        p.thumbnail_path = None
        p.status = "awaiting_script"
        p.stage = "script"
        p.message = "Script changed. Review it again, then approve to rebuild the storyboard."
    return _project_data(project_id)

@app.post("/api/projects/{project_id}/retry",status_code=202)
def retry_project(project_id: str):
    with Session.begin() as session:
        p = session.get(Project,project_id)
        if not p:
            raise HTTPException(404,"Project not found")
        if p.status != "failed":
            raise HTTPException(409,"This project is not in a failed state")
        kind = p.stage
        if kind not in {"outline","script","storyboard","render"}:
            raise HTTPException(409,"This stage cannot be automatically resumed")
        enqueue(session,project_id,kind)
    return _project_data(project_id)

@app.get("/")
def index():
    return FileResponse(FRONTEND/"index.html")

@app.get("/{asset_path:path}")
def static_files(asset_path: str):
    candidate = (FRONTEND/asset_path).resolve()
    if FRONTEND.resolve() in candidate.parents and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(FRONTEND/"index.html")
