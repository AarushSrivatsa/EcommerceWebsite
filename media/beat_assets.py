"""Validation for user-supplied video clips and transparent overlay images."""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path
import uuid

from PIL import Image
from sqlalchemy import select, update

from database.initialization import SessionLocal
from database.models import Section, State

MAX_VIDEO_BYTES = 50 * 1024 * 1024
MAX_VIDEO_SECONDS = 60.0
MAX_VIDEO_WIDTH = 3840
MAX_VIDEO_HEIGHT = 2160
MAX_PNG_BYTES = 15 * 1024 * 1024
MAX_PNG_PIXELS = 16_777_216


def validate_mp4(data: bytes) -> None:
    """Require a readable MP4 video stream with sensible dimensions/duration."""
    if not data:
        raise ValueError("empty video file")
    if len(data) < 12 or b"ftyp" not in data[:32]:
        raise ValueError("the uploaded file does not look like an MP4 video")

    with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
        tmp.write(data)
        tmp.flush()
        try:
            result = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-show_entries", "stream=codec_type,width,height",
                    "-show_entries", "format=duration",
                    "-of", "json", tmp.name,
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("video validation timed out; export a shorter clip and retry") from exc
    if result.returncode:
        raise ValueError("the MP4 could not be decoded; export it again and retry")

    try:
        probe = json.loads(result.stdout)
        video = next(
            stream for stream in probe.get("streams", [])
            if stream.get("codec_type") == "video"
        )
        width, height = int(video["width"]), int(video["height"])
        duration = float(probe["format"]["duration"])
    except (KeyError, StopIteration, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("the MP4 must contain a valid video stream") from exc

    if not (1 <= width <= MAX_VIDEO_WIDTH and 1 <= height <= MAX_VIDEO_HEIGHT):
        raise ValueError("video dimensions must not exceed 3840 × 2160")
    if not math.isfinite(duration) or not (0.1 <= duration <= MAX_VIDEO_SECONDS):
        raise ValueError("video clips must be between 0.1 and 60 seconds")


def validate_transparent_png(data: bytes) -> None:
    """Accept RGBA and palette-transparent PNGs while rejecting opaque/oversized images."""
    if not data:
        raise ValueError("empty PNG file")
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != "PNG":
                raise ValueError("upload a PNG with a transparent background")
            width, height = image.size
            if width < 1 or height < 1 or width * height > MAX_PNG_PIXELS:
                raise ValueError("PNG dimensions must not exceed 16 megapixels")
            image.load()
            alpha_min, alpha_max = image.convert("RGBA").getchannel("A").getextrema()
            if alpha_min == 255:
                raise ValueError("the PNG background is fully opaque; export it with transparency")
            if alpha_max == 0:
                raise ValueError("the PNG is fully transparent and contains no visible artwork")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("the uploaded file is not a valid PNG image") from exc

async def mutate_beat_asset(
    *,
    script_id: uuid.UUID,
    section_id: uuid.UUID,
    revision: int,
    beat_index: int,
    fields: tuple[str, str, str],
    values: dict[str, str] | None,
) -> tuple[Section | None, str | None, tuple[int, str] | None]:
    """Atomically set/remove one beat asset and invalidate the rendered section."""
    path_field, origin_field, filename_field = fields
    updated = None
    old_path = None
    conflict = None

    async with SessionLocal() as session:
        async with session.begin():
            current = (
                await session.execute(
                    select(Section).where(Section.id == section_id).with_for_update()
                )
            ).scalar_one_or_none()

            if current is None:
                conflict = (404, "section not found")
            elif current.content_rev != revision:
                conflict = (409, "the section changed; refresh and try again")
            elif current.video_status == "processing":
                conflict = (409, "the scene started rendering; try again when it finishes")
            else:
                plan = [dict(beat) for beat in (current.visual_plan or [])]
                if beat_index >= len(plan):
                    conflict = (404, f"storyboard beat {beat_index + 1} not found")
                else:
                    old_path = plan[beat_index].get(path_field)
                    if values is None:
                        for field in fields:
                            plan[beat_index].pop(field, None)
                    else:
                        plan[beat_index].update(values)

                    current.visual_plan = plan
                    current.content_rev += 1
                    current.video_status = "pending"
                    current.video_error = None
                    await session.execute(
                        update(State)
                        .where(
                            State.id == script_id,
                            State.final_video_status == "ready",
                        )
                        .values(final_video_status="outdated")
                    )
                    updated = current

        if updated is not None:
            await session.refresh(updated)

    return updated, old_path, conflict

