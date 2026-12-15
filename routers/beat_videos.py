"""Per-beat video clip uploads for human-reviewed, provider-neutral animation."""
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from sqlalchemy import select, update

import deps
import database.storage as storage
from config import VIDEOS_BUCKET
from database.initialization import SessionLocal
from database.models import Section, State
from routers.sections import SectionOut, section_out
from media.production_styles import normalize_render_mode

router = APIRouter(
    prefix="/scripts/{script_id}/sections/{position}/beats/{beat_index}/video",
    tags=["beat videos"],
)

MAX_VIDEO_BYTES = 100 * 1024 * 1024
ALLOWED_EXTENSIONS = {".mp4"}


def _validate_mp4(data: bytes) -> None:
    """Reject empty/non-MP4 payloads before they reach object storage."""
    if not data:
        raise HTTPException(422, "empty video file")
    # ISO BMFF files contain an ftyp box near the beginning of the file.
    if len(data) < 12 or b"ftyp" not in data[:32]:
        raise HTTPException(415, "the uploaded file does not look like an MP4 video")


@router.put("", response_model=SectionOut)
async def set_beat_video(
    script_id: uuid.UUID,
    position: int,
    beat_index: int,
    file: UploadFile = File(...),
):
    """Attach a creator-generated MP4 to one storyboard beat."""
    if beat_index < 0:
        raise HTTPException(422, "beat index must be zero or greater")
    state = await deps.script_or_404(script_id)
    deps.require_idle(state)
    section = await deps.section_or_404(script_id, position)
    if normalize_render_mode(section.render_mode or state.render_mode) == "image":
        raise HTTPException(409, "switch this project to an animated production style before attaching video clips")
    if section.video_status == "processing":
        raise HTTPException(409, "wait for the current scene render to finish before changing clips")

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(415, "upload an MP4 file")
    data = await file.read(MAX_VIDEO_BYTES + 1)
    if len(data) > MAX_VIDEO_BYTES:
        raise HTTPException(413, "video clip exceeds the 100 MB upload limit")
    _validate_mp4(data)

    revision = section.content_rev
    path = f"{script_id}/{section.id}-beat-{beat_index + 1}-{uuid.uuid4().hex[:10]}.mp4"
    await storage.upload_bytes(VIDEOS_BUCKET, path, data, "video/mp4")

    old_path = None
    updated = None
    conflict = None
    async with SessionLocal() as session:
        async with session.begin():
            current = (
                await session.execute(
                    select(Section).where(Section.id == section.id).with_for_update()
                )
            ).scalar_one_or_none()
            if current is None:
                conflict = (404, f"section {position} not found")
            elif current.content_rev != revision:
                conflict = (409, "the section changed during upload; refresh and try again")
            elif current.video_status == "processing":
                conflict = (409, "the scene started rendering; try the upload again when it finishes")
            else:
                plan = [dict(beat) for beat in (current.visual_plan or [])]
                if beat_index >= len(plan):
                    conflict = (404, f"storyboard beat {beat_index + 1} not found")
                else:
                    old_path = plan[beat_index].get("video_clip_path")
                    plan[beat_index]["video_clip_path"] = path
                    plan[beat_index]["video_clip_origin"] = "user_upload"
                    plan[beat_index]["video_clip_filename"] = Path(file.filename or "clip.mp4").name[:160]
                    current.visual_plan = plan
                    current.content_rev += 1
                    current.video_status = "pending"
                    current.video_error = None
                    await session.execute(
                        update(State)
                        .where(State.id == script_id, State.final_video_status == "ready")
                        .values(final_video_status="outdated")
                    )
                    updated = current
        if updated is not None:
            await session.refresh(updated)

    if conflict:
        await storage.delete_quiet(VIDEOS_BUCKET, [path])
        raise HTTPException(*conflict)
    if old_path and old_path != path:
        await storage.delete_quiet(VIDEOS_BUCKET, [old_path])
    return await section_out(updated)


@router.delete("", response_model=SectionOut)
async def remove_beat_video(script_id: uuid.UUID, position: int, beat_index: int):
    """Remove an uploaded clip and return the beat to its generated visual."""
    if beat_index < 0:
        raise HTTPException(422, "beat index must be zero or greater")
    state = await deps.script_or_404(script_id)
    deps.require_idle(state)
    section = await deps.section_or_404(script_id, position)
    if section.video_status == "processing":
        raise HTTPException(409, "wait for the current scene render to finish before changing clips")

    revision = section.content_rev
    old_path = None
    updated = None
    conflict = None
    async with SessionLocal() as session:
        async with session.begin():
            current = (
                await session.execute(
                    select(Section).where(Section.id == section.id).with_for_update()
                )
            ).scalar_one_or_none()
            if current is None:
                conflict = (404, f"section {position} not found")
            elif current.content_rev != revision:
                conflict = (409, "the section changed; refresh and try again")
            elif current.video_status == "processing":
                conflict = (409, "the scene started rendering; try again when it finishes")
            else:
                plan = [dict(beat) for beat in (current.visual_plan or [])]
                if beat_index >= len(plan):
                    conflict = (404, f"storyboard beat {beat_index + 1} not found")
                else:
                    old_path = plan[beat_index].pop("video_clip_path", None)
                    plan[beat_index].pop("video_clip_origin", None)
                    plan[beat_index].pop("video_clip_filename", None)
                    current.visual_plan = plan
                    current.content_rev += 1
                    current.video_status = "pending"
                    current.video_error = None
                    await session.execute(
                        update(State)
                        .where(State.id == script_id, State.final_video_status == "ready")
                        .values(final_video_status="outdated")
                    )
                    updated = current
        if updated is not None:
            await session.refresh(updated)

    if conflict:
        raise HTTPException(*conflict)
    if old_path:
        await storage.delete_quiet(VIDEOS_BUCKET, [old_path])
    return await section_out(updated)
