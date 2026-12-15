from __future__ import annotations
import asyncio
import json
import logging
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
from sqlalchemy import select, text
from sqlalchemy.orm import selectinload

from agents import research_topic, create_outline, write_chapter, direct_scene, create_publish_kit
from assets import find_commons_image
from audio import synthesize, release, make_ambient_loop, caption_entries
from config import IMAGES_BUCKET, VIDEOS_BUCKET, AUDIOS_BUCKET, OUTPUT_DIR, SIGNED_URL_SECONDS
from db import Session, engine
from models import Chapter, Job, Project, Scene, Source
from renderer import make_scene_canvas, render_scene, concat_scenes, mix_ambience, make_thumbnail
from storage import upload_file, download_file, asset_url

log = logging.getLogger("studio.pipeline")

def _set_project(project_id, **values):
    with Session.begin() as session:
        project = session.get(Project, project_id)
        if project:
            for key, value in values.items():
                setattr(project, key, value)

def _project_snapshot(project_id):
    with Session() as session:
        p = session.get(Project, project_id)
        if not p:
            raise RuntimeError("Project no longer exists")
        return SimpleNamespace(**{
            key: getattr(p, key) for key in (
                "id","topic","video_type","style","target_minutes","words_per_minute","voice","outline"
            )
        })

def _sources(project_id):
    with Session() as session:
        rows = session.scalars(select(Source).where(Source.project_id == project_id).order_by(Source.id)).all()
        return [{"title":r.title,"url":r.url,"domain":r.domain,"excerpt":r.excerpt} for r in rows]

def _split_beats(text: str, max_words=95):
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    output = []
    for paragraph in paragraphs:
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        current, count = [], 0
        for sentence in sentences:
            words = len(sentence.split())
            if current and count + words > max_words:
                output.append(" ".join(current))
                current, count = [], 0
            current.append(sentence)
            count += words
        if current:
            output.append(" ".join(current))
    return output

def _stage(project_id, stage, status, progress, message, error=None):
    _set_project(project_id, stage=stage, status=status, progress=max(0,min(100,progress)), message=message, error=error)

def _run_outline(project_id):
    p = _project_snapshot(project_id)
    _stage(project_id,"research","processing",4,"Researching the topic and collecting sources")
    sources = research_topic(p.topic)
    _stage(project_id,"outline","processing",16,f"Collected {len(sources)} source(s). Building a non-repetitive story arc.")
    outline = create_outline(p.topic,p.video_type,p.style,p.target_minutes,p.words_per_minute,sources)
    with Session.begin() as session:
        project = session.get(Project,project_id)
        session.query(Source).filter(Source.project_id == project_id).delete(synchronize_session=False)
        for item in sources:
            session.add(Source(
                project_id=project_id,
                title=item["title"],
                url=item["url"],
                domain=item.get("domain",""),
                excerpt=item.get("excerpt",""),
            ))
        project.outline = outline.get("chapters",[])
        project.working_title = str(outline.get("working_title") or project.topic)[:180]
        project.creative_direction = str(outline.get("creative_direction") or "")[:4000]
        project.status = "awaiting_outline"
        project.stage = "outline"
        project.progress = 22
        project.message = f"Your outline is ready: {len(project.outline)} chapters. Review it before the writer starts."
        project.error = None
    return "awaiting_outline"

def _run_script(project_id):
    p = _project_snapshot(project_id)
    if not p.outline:
        raise RuntimeError("There is no approved outline to write")
    sources = _sources(project_id)
    with Session.begin() as session:
        session.query(Scene).filter(Scene.project_id == project_id).delete(synchronize_session=False)
        session.query(Chapter).filter(Chapter.project_id == project_id).delete(synchronize_session=False)
    previous = []
    total = len(p.outline)
    for position, item in enumerate(p.outline,1):
        _stage(project_id,"writing","processing",24 + int(26 * (position-1)/total),f"Writing chapter {position} of {total}: {item.get('title','Chapter')}")
        narration, summary = write_chapter(p,item,position,previous,sources)
        chapter_sources = sources[:6]
        with Session.begin() as session:
            session.add(Chapter(
                project_id=project_id,
                position=position,
                title=str(item.get("title") or f"Chapter {position}")[:180],
                brief=str(item.get("brief") or ""),
                narration=narration,
                summary=summary,
                sources=chapter_sources,
                word_count=len(narration.split()),
                status="draft",
            ))
        previous.append(f"{position}. {item.get('title')}: {summary}")
    _set_project(project_id,status="awaiting_script",stage="script",progress=52,message="Full narration is ready. Read it and approve before storyboard production.",error=None)
    return "awaiting_script"

def _run_storyboard(project_id, scratch: Path):
    p = _project_snapshot(project_id)
    with Session() as session:
        chapters = session.scalars(select(Chapter).where(Chapter.project_id==project_id).order_by(Chapter.position)).all()
        # Copy ORM rows to simple data before closing the session.
        chapter_data = [(c.id,c.position,c.title,c.narration) for c in chapters]
    with Session.begin() as session:
        session.query(Scene).filter(Scene.project_id==project_id).delete(synchronize_session=False)
    rows = []
    all_beats = [(chapter_id, chapter_position, title, beat)
        for chapter_id, chapter_position, title, narration in chapter_data
        for beat in _split_beats(narration)]
    total = len(all_beats)
    for position, (chapter_id, chapter_position, title, paragraph) in enumerate(all_beats,1):
        _stage(project_id,"storyboard","processing",52 + int(25*(position-1)/max(1,total)),f"Directing visual beat {position} of {total}")
        direction = direct_scene(paragraph,p.style,title)
        scene_id = str(uuid.uuid4())
        image_path, credit = find_commons_image(direction["image_query"],project_id,scene_id,scratch)
        with Session.begin() as session:
            session.add(Scene(
                id=scene_id,
                project_id=project_id,
                chapter_id=chapter_id,
                chapter_position=chapter_position,
                position=position,
                narration=paragraph,
                visual_direction=direction["visual_direction"],
                image_query=direction["image_query"],
                image_path=image_path,
                image_credit=credit,
                status="planned",
            ))
    _set_project(project_id,status="awaiting_storyboard",stage="storyboard",progress=78,message=f"{total} narration-matched visual beats are ready. Review the sourced imagery and directorial notes.")
    return "awaiting_storyboard"

def _remote_concat(paths: list[str], output: Path):
    manifest = output.with_suffix(".remote.txt")
    lines = []
    for url in paths:
        lines.append("file '" + url.replace("'","'\\''") + "'\n")
    manifest.write_text("".join(lines),encoding="utf-8")
    try:
        subprocess = __import__("subprocess")
        subprocess.run([
            "ffmpeg","-y","-hide_banner","-loglevel","error",
            "-protocol_whitelist","file,http,https,tcp,tls,crypto,data",
            "-f","concat","-safe","0","-i",str(manifest),
            "-c","copy","-movflags","+faststart",str(output),
        ],check=True,timeout=7200)
    finally:
        manifest.unlink(missing_ok=True)

def _run_render(project_id, scratch: Path):
    p = _project_snapshot(project_id)
    with Session() as session:
        scenes = session.scalars(
            select(Scene).where(Scene.project_id==project_id).order_by(Scene.position)
        ).all()
        scene_data = [{
            "id":s.id,"position":s.position,"chapter_position":s.chapter_position,
            "narration":s.narration,"visual_direction":s.visual_direction,
            "image_path":s.image_path,"audio_path":s.audio_path,"video_path":s.video_path,
            "duration":s.duration,
        } for s in scenes]
        chapters = session.scalars(
            select(Chapter).where(Chapter.project_id==project_id).order_by(Chapter.position)
        ).all()
        chapter_titles = {c.position:c.title for c in chapters}
    if not scene_data:
        raise RuntimeError("The storyboard has no scenes")

    # One scene at a time: one image, one short narration window, one FFmpeg encoder.
    for index, scene in enumerate(scene_data,1):
        if scene["video_path"]:
            continue
        _stage(project_id,"rendering","processing",78 + int(18*(index-1)/len(scene_data)),f"Rendering scene {index} of {len(scene_data)}")
        local_image = None
        if scene["image_path"]:
            suffix = Path(scene["image_path"]).suffix or ".jpg"
            local_image = download_file(IMAGES_BUCKET,scene["image_path"],scratch/f"{scene['id']}{suffix}")
        voice = scratch/f"{scene['id']}-voice.wav"
        canvas = scratch/f"{scene['id']}-frame.jpg"
        clip = scratch/f"{scene['id']}.mp4"
        duration = synthesize(scene["narration"],voice,p.voice)
        make_scene_canvas(local_image,canvas,chapter_titles.get(scene["chapter_position"],""),scene["narration"],p.style,index)
        render_scene(canvas,voice,clip)
        audio_key = f"{project_id}/audio/{scene['position']:05d}.wav"
        video_key = f"{project_id}/scenes/{scene['position']:05d}.mp4"
        upload_file(AUDIOS_BUCKET,audio_key,voice,"audio/wav")
        upload_file(VIDEOS_BUCKET,video_key,clip,"video/mp4")
        with Session.begin() as session:
            current = session.get(Scene,scene["id"])
            current.audio_path = audio_key
            current.video_path = video_key
            current.duration = duration
            current.status = "ready"
        for path in (voice,canvas,clip):
            path.unlink(missing_ok=True)
        del local_image

    release()
    _stage(project_id,"assembling","processing",97,"All scenes are rendered. Assembling the film and its publishing assets.")
    with Session() as session:
        ready = session.scalars(select(Scene).where(Scene.project_id==project_id).order_by(Scene.position)).all()
        scene_rows = [{
            "id":s.id,"position":s.position,"narration":s.narration,"duration":s.duration,
            "video_path":s.video_path,
        } for s in ready]
    # Let FFmpeg stream the scene objects from the existing video bucket instead of
    # downloading every segment into the small container's memory or scratch disk.
    remote_urls = [asset_url(VIDEOS_BUCKET,s["video_path"]) for s in scene_rows]
    raw = scratch/"film-silent-or-voiced.mp4"
    _remote_concat(remote_urls,raw)
    ambient = scratch/"ambience.wav"
    make_ambient_loop(ambient,seconds=60,sleep=(p.style=="sleep"))
    final = scratch/"final.mp4"
    mix_ambience(raw,ambient,final)
    title = p.topic[:95]
    thumbnail = scratch/"thumbnail.jpg"
    make_thumbnail(title,thumbnail,p.style)
    caption_text = caption_entries([SimpleNamespace(**row) for row in scene_rows])
    caption_file = scratch/"captions.srt"
    caption_file.write_text(caption_text,encoding="utf-8")
    chapters = []
    cursor = 0.0
    for scene in scene_rows:
        cursor += scene["duration"]
        if scene["position"] == 1 or scene["position"] > 1:
            if not chapters or chapters[-1]["title"] != chapter_titles.get(next((d["chapter_position"] for d in scene_data if d["id"]==scene["id"]),0),""):
                chapters.append({
                    "title": chapter_titles.get(next((d["chapter_position"] for d in scene_data if d["id"]==scene["id"]),0),""),
                    "time_seconds": max(0,cursor-scene["duration"]),
                })
    kit = create_publish_kit(p.topic,p.style,list(chapter_titles.values()))
    kit["chapters"] = chapters
    source_list = _sources(project_id)
    kit["description"] = str(kit.get("description","")) + "\n\nSources and further reading:\n" + "\n".join(f"- {s['title']}: {s['url']}" for s in source_list[:12])
    final_key = f"{project_id}/final/final-{uuid.uuid4().hex[:10]}.mp4"
    caption_key = f"{project_id}/final/captions.srt"
    thumb_key = f"{project_id}/final/thumbnail.jpg"
    upload_file(VIDEOS_BUCKET,final_key,final,"video/mp4")
    upload_file(VIDEOS_BUCKET,caption_key,caption_file,"application/x-subrip")
    upload_file(IMAGES_BUCKET,thumb_key,thumbnail,"image/jpeg")
    _set_project(
        project_id,
        status="awaiting_final_review",
        stage="final_review",
        progress=100,
        message="Final film, captions, thumbnail and publishing notes are ready for your review.",
        final_video_path=final_key,
        captions_path=caption_key,
        thumbnail_path=thumb_key,
        publish_kit=kit,
        final_cut_approved_at=None,
        error=None,
    )
    return "awaiting_final_review"

def run_job(job_id: str, project_id: str, kind: str):
    scratch = Path(tempfile.mkdtemp(prefix="studio-",dir=str(OUTPUT_DIR)))
    try:
        if kind == "outline":
            result = _run_outline(project_id)
        elif kind == "script":
            result = _run_script(project_id)
        elif kind == "storyboard":
            result = _run_storyboard(project_id,scratch)
        elif kind == "render":
            result = _run_render(project_id,scratch)
        else:
            raise RuntimeError("Unknown production job: " + kind)
        with Session.begin() as session:
            job = session.get(Job,job_id)
            if job:
                job.status = "done"
        return result
    except Exception as exc:
        log.exception("Production job %s failed for project %s",kind,project_id)
        _set_project(project_id,status="failed",stage=kind,error=f"{type(exc).__name__}: {exc}"[:1200],message="This stage needs a retry. Completed work is kept.")
        with Session.begin() as session:
            job = session.get(Job,job_id)
            if job:
                job.status="failed"
                job.error=str(exc)[:1200]
        raise
    else:
        with Session.begin() as session:
            job = session.get(Job,job_id)
            if job:
                job.status="done"
        return "done"
    finally:
        shutil.rmtree(scratch,ignore_errors=True)

async def worker_loop():
    while True:
        claimed = None
        try:
            with engine.begin() as conn:
                row = conn.execute(text(
                    "SELECT id, project_id, kind FROM studio_jobs "
                    "WHERE status='queued' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED"
                )).first()
                if row:
                    conn.execute(text("UPDATE studio_jobs SET status='processing', started_at=now(), attempts=attempts+1 WHERE id=:id"),{"id":row.id})
                    conn.execute(text("UPDATE studio_projects SET status='processing' WHERE id=:project_id"),{"project_id":row.project_id})
                    claimed = (row.id,row.project_id,row.kind)
            if claimed:
                try:
                    await asyncio.to_thread(run_job,*claimed)
                    with Session.begin() as session:
                        job = session.get(Job,claimed[0])
                        if job:
                            job.status="done"
                except Exception:
                    pass
            else:
                await asyncio.sleep(2)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Worker loop error")
            await asyncio.sleep(5)
