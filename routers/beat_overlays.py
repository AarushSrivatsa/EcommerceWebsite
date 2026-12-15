"""Transparent PNG overlays for repeatable characters and parallax foreground layers."""
import uuid
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from PIL import Image
from sqlalchemy import select, update

import deps
import database.storage as storage
from config import IMAGES_BUCKET
from database.initialization import SessionLocal
from database.models import Section, State
from media.production_styles import normalize_render_mode
from routers.sections import SectionOut, section_out

router = APIRouter(
    prefix="/scripts/{script_id}/sections/{position}/beats/{beat_index}/assets/{asset_kind}",
    tags=["beat overlays"],
)

MAX_PNG_BYTES = 15 * 1024 * 1024
ASSET_FIELDS = {
    "character": ("character_path", "character_origin", "character_filename"),
    "foreground": ("foreground_path", "foreground_origin", "foreground_filename"),
}


def _validate_transparent_png(data: bytes) -> None:
    if not data:
        raise HTTPException(422, "empty PNG file")
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != "PNG":
                raise HTTPException(415, "upload a PNG with a transparent background")
            if "A" not in image.getbands():
                raise HTTPException(415, "the PNG must contain an alpha transparency channel")
            if image.getchannel("A").getextrema()[0] == 255:
                raise HTTPException(415, "the PNG background is fully opaque; export it with transparency")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(415, "the uploaded file is not a valid PNG image") from exc


@router.put("", response_model=SectionOut)
async def set_beat_overlay(
    script_id: uuid.UUID,
    position: int,
    beat_index: int,
    asset_kind: str,
    file: UploadFile = File(...),
):
    """Attach a transparent character sprite or foreground cutout to a narration beat."""
    if asset_kind not in ASSET_FIELDS:
        raise HTTPException(422, "asset type must be 'character' or 'foreground'")
    if beat_index < 0:
        raise HTTPException(422, "beat index must be zero or greater")
    state = await deps.script_or_404(script_id)
    deps.require_idle(state)
    section = await deps.section_or_404(script_id, position)
    if normalize_render_mode(section.render_mode or state.render_mode) == "image":
        raise HTTPException(409, "switch this project to an animated production style before attaching overlays")
    if section.video_status == "processing":
        raise HTTPException(409, "wait for the current scene render to finish before changing overlays")

    if Path(file.filename or "").suffix.lower() != ".png":
        raise HTTPException(415, "upload a PNG file with a transparent background")
    data = await file.read(MAX_PNG_BYTES + 1)
    if len(data) > MAX_PNG_BYTES:
        raise HTTPException(413, "PNG overlay exceeds the 15 MB upload limit")
    _validate_transparent_png(data)

    revision = section.content_rev
    path = f"{script_id}/{section.id}-beat-{beat_index + 1}-{asset_kind}-{uuid.uuid4().hex[:10]}.png"
    await storage.upload_bytes(IMAGES_BUCKET, path, data, "image/png")

    path_field, origin_field, filename_field = ASSET_FIELDS[asset_kind]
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
                    old_path = plan[beat_index].get(path_field)
                    plan[beat_index][path_field] = path
                    plan[beat_index][origin_field] = "user_upload"
                    plan[beat_index][filename_field] = Path(file.filename or "overlay.png").name[:160]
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
        await storage.delete_quiet(IMAGES_BUCKET, [path])
        raise HTTPException(*conflict)
    if old_path and old_path != path:
        await storage.delete_quiet(IMAGES_BUCKET, [old_path])
    return await section_out(updated)


@router.delete("", response_model=SectionOut)
async def remove_beat_overlay(
    script_id: uuid.UUID,
    position: int,
    beat_index: int,
    asset_kind: str,
):
    """Remove a character/foreground PNG from its narration beat."""
    if asset_kind not in ASSET_FIELDS:
        raise HTTPException(422, "asset type must be 'character' or 'foreground'")
    if beat_index < 0:
        raise HTTPException(422, "beat index must be zero or greater")
    state = await deps.script_or_404(script_id)
    deps.require_idle(state)
    section = await deps.section_or_404(script_id, position)
    if section.video_status == "processing":
        raise HTTPException(409, "wait for the current scene render to finish before changing overlays")

    path_field, origin_field, filename_field = ASSET_FIELDS[asset_kind]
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
                    old_path = plan[beat_index].pop(path_field, None)
                    plan[beat_index].pop(origin_field, None)
                    plan[beat_index].pop(filename_field, None)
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
        await storage.delete_quiet(IMAGES_BUCKET, [old_path])
    return await section_out(updated)
