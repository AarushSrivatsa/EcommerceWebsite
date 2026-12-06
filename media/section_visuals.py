"""Shared Commons sourcing and persistence for narration-aligned visual beats."""
from __future__ import annotations

import asyncio
import mimetypes
import tempfile
import uuid
from pathlib import Path
from typing import Any

import database.storage as storage
from config import IMAGES_BUCKET
from media.cinematic_assets import search_and_download


def _metadata(asset: dict[str, Any], query: str) -> dict[str, Any]:
    return {
        "origin": "commons",
        "title": asset.get("title"),
        "credit": asset.get("credit"),
        "license": asset.get("license"),
        "license_url": asset.get("license_url"),
        "source_url": asset.get("source_url"),
        "query": asset.get("query") or query,
    }


async def source_visual_assets(
    script_id: uuid.UUID | str,
    position: int,
    visual_plan: list[dict],
    *,
    previous_section=None,
) -> tuple[list[dict], str | None, dict | None, list[str], list[str]]:
    """Attach a reusable Commons asset to each beat, preserving a custom lead image.

    Returns (enriched_plan, cover_path, cover_metadata, obsolete_paths, new_paths).
    Old objects are not deleted until the caller has committed the database update.
    """
    plan = [dict(beat) for beat in visual_plan]
    old_paths: set[str] = set()
    if previous_section is not None:
        if previous_section.image_path:
            old_paths.add(previous_section.image_path)
        old_paths.update(
            str(beat.get("image_path"))
            for beat in (previous_section.visual_plan or [])
            if beat.get("image_path")
        )

    keep_custom = bool(
        previous_section
        and previous_section.image_path
        and (previous_section.image_metadata or {}).get("origin") == "user"
    )
    new_paths: list[str] = []
    excluded_titles: set[str] = set()
    cover_path = None
    cover_metadata = None

    try:
        with tempfile.TemporaryDirectory(prefix="visual-beats-") as temp_dir:
            for index, beat in enumerate(plan):
                query = " ".join(str(
                    beat.get("image_search_query") or beat.get("visual") or beat.get("narration") or ""
                ).split())[:500]
                if index == 0 and keep_custom:
                    beat.update({
                        "image_path": previous_section.image_path,
                        "image_origin": "user",
                        "image_title": (previous_section.image_metadata or {}).get("title"),
                    })
                elif query:
                    asset = await asyncio.to_thread(
                        search_and_download,
                        query,
                        Path(temp_dir),
                        f"section-{position}-beat-{index + 1}-{uuid.uuid4().hex[:6]}",
                        excluded_titles,
                    )
                    if asset:
                        local = Path(asset["path"])
                        object_path = (
                            f"{script_id}/beat-{position}-{index + 1}-"
                            f"{uuid.uuid4().hex[:10]}{local.suffix.lower() or '.jpg'}"
                        )
                        await storage.upload_file(
                            IMAGES_BUCKET,
                            object_path,
                            local,
                            mimetypes.guess_type(local.name)[0] or "image/jpeg",
                        )
                        new_paths.append(object_path)
                        title = str(asset.get("title") or "").strip()
                        if title:
                            excluded_titles.add(title)
                        beat.update({
                            "image_path": object_path,
                            "image_origin": "commons",
                            "image_title": asset.get("title"),
                            "image_credit": asset.get("credit"),
                            "image_license": asset.get("license"),
                            "image_license_url": asset.get("license_url"),
                            "image_source_url": asset.get("source_url"),
                            "image_search_query": asset.get("query") or query,
                        })
                    else:
                        beat.update({"image_path": None, "image_origin": None})
                else:
                    beat.update({"image_path": None, "image_origin": None})

                if index == 0:
                    cover_path = beat.get("image_path")
                    if beat.get("image_origin") == "user" and previous_section is not None:
                        cover_metadata = previous_section.image_metadata
                    elif beat.get("image_origin") == "commons":
                        cover_metadata = {
                            "origin": "commons",
                            "title": beat.get("image_title"),
                            "credit": beat.get("image_credit"),
                            "license": beat.get("image_license"),
                            "license_url": beat.get("image_license_url"),
                            "source_url": beat.get("image_source_url"),
                            "query": beat.get("image_search_query") or query,
                        }
                    else:
                        cover_metadata = {
                            "origin": "none",
                            "query": beat.get("image_search_query") or beat.get("visual"),
                        }

        retained = {cover_path} if cover_path else set()
        obsolete = sorted(old_paths - set(new_paths) - retained)
        return plan, cover_path, cover_metadata, obsolete, new_paths
    except Exception:
        if new_paths:
            await storage.delete_quiet(IMAGES_BUCKET, new_paths)
        raise
