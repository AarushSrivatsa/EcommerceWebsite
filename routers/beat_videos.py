"""Per-beat video clip uploads for human-reviewed, provider-neutral animation."""
import asyncio
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

import deps
import database.storage as storage
from config import VIDEOS_BUCKET
from routers.sections import SectionOut, section_out
from media.production_styles import normalize_render_mode
from media.beat_assets import MAX_VIDEO_BYTES, validate_mp4, mutate_beat_asset

router = APIRouter(
    prefix="/scripts/{script_id}/sections/{position}/beats/{beat_index}/video",
    tags=["beat videos"],
)

ALLOWED_EXTENSIONS = {".mp4"}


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
    try:
        await asyncio.to_thread(validate_mp4, data)
    except ValueError as exc:
        raise HTTPException(415, str(exc)) from exc

    revision = section.content_rev
    path = f"{script_id}/{section.id}-beat-{beat_index + 1}-{uuid.uuid4().hex[:10]}.mp4"
    await storage.upload_bytes(VIDEOS_BUCKET, path, data, "video/mp4")

    updated, old_path, conflict = await mutate_beat_asset(
        script_id=script_id,
        section_id=section.id,
        revision=revision,
        beat_index=beat_index,
        fields=("video_clip_path", "video_clip_origin", "video_clip_filename"),
        values={
            "video_clip_path": path,
            "video_clip_origin": "user_upload",
            "video_clip_filename": Path(file.filename or "clip.mp4").name[:160],
        },
    )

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
    updated, old_path, conflict = await mutate_beat_asset(
        script_id=script_id,
        section_id=section.id,
        revision=revision,
        beat_index=beat_index,
        fields=("video_clip_path", "video_clip_origin", "video_clip_filename"),
        values=None,
    )

    if conflict:
        raise HTTPException(*conflict)
    if old_path:
        await storage.delete_quiet(VIDEOS_BUCKET, [old_path])
    return await section_out(updated)
