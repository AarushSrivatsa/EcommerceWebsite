"""Validation for user-supplied video clips and transparent overlay images."""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image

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
            alpha_min, _ = image.convert("RGBA").getchannel("A").getextrema()
            if alpha_min == 255:
                raise ValueError("the PNG background is fully opaque; export it with transparency")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("the uploaded file is not a valid PNG image") from exc
