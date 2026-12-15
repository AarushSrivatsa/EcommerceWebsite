"""Transparent PNG overlays for repeatable characters and parallax foreground layers."""
import asyncio
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

import deps
import database.storage as storage
from config import IMAGES_BUCKET
from media.production_styles import normalize_render_mode
from routers.sections import SectionOut, section_out
from media.beat_assets import MAX_PNG_BYTES, validate_transparent_png, mutate_beat_asset

router = APIRouter(
    prefix="/scripts/{script_id}/sections/{position}/beats/{beat_index}/assets/{asset_kind}",
    tags=["beat overlays"],
)

ASSET_FIELDS = {
    "character": ("character_path", "character_origin", "character_filename"),
    "foreground": ("foreground_path", "foreground_origin", "foreground_filename"),
}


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
    try:
        await asyncio.to_thread(validate_transparent_png, data)
    except ValueError as exc:
        raise HTTPException(415, str(exc)) from exc

    revision = section.content_rev
    path = f"{script_id}/{section.id}-beat-{beat_index + 1}-{asset_kind}-{uuid.uuid4().hex[:10]}.png"
    await storage.upload_bytes(IMAGES_BUCKET, path, data, "image/png")

    path_field, origin_field, filename_field = ASSET_FIELDS[asset_kind]
    updated, old_path, conflict = await mutate_beat_asset(
        script_id=script_id,
        section_id=section.id,
        revision=revision,
        beat_index=beat_index,
        fields=ASSET_FIELDS[asset_kind],
        values={
            path_field: path,
            origin_field: "user_upload",
            filename_field: Path(file.filename or "overlay.png").name[:160],
        },
    )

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
    updated, old_path, conflict = await mutate_beat_asset(
        script_id=script_id,
        section_id=section.id,
        revision=revision,
        beat_index=beat_index,
        fields=ASSET_FIELDS[asset_kind],
        values=None,
    )

    if conflict:
        raise HTTPException(*conflict)
    if old_path:
        await storage.delete_quiet(IMAGES_BUCKET, [old_path])
    return await section_out(updated)
