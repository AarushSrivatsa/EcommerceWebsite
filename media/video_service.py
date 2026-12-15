"""Render section videos and stitch them into a final video."""
import asyncio
import logging
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from sqlalchemy import select, update

import memory
import database.storage as storage
from config import OUTPUT_DIR, IMAGES_BUCKET, AUDIOS_BUCKET, VIDEOS_BUCKET
from database.initialization import SessionLocal
from database.models import Section, State
from media.voice import DEFAULT_VOICE, build_image_video, generate_voiceover
from media.cinematic_renderer import render_cinematic_video
from media.production_styles import normalize_render_mode
from media.narration import clean_spoken_narration

log = logging.getLogger("video_service")
_render_lock = asyncio.Lock()


def _scratch_dir() -> Path:
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="job-", dir=OUTPUT_DIR))


def _run_ffmpeg(*args: str) -> None:
    result = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", *args],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.strip()[-300:]}")


def _make_section_audio(
    text: str,
    words_per_minute: int,
    voice_model: str | None,
    folder: Path,
    render_mode: str = "documentary",
) -> tuple[Path, dict]:
    audio = folder / "section.mp3"
    mode = normalize_render_mode(render_mode)
    sentence_silence = 0.55 if mode == "sleep" else 0.35
    paragraph_silence = 1.5 if mode == "sleep" else (1.05 if mode == "cinematic" else 0.9)
    result = generate_voiceover(
        text,
        audio,
        target_wpm=words_per_minute,
        voice_model=voice_model or DEFAULT_VOICE,
        sentence_silence=sentence_silence,
        paragraph_silence=paragraph_silence,
    )
    return audio, result


def _concat_manifest(files: list[Path], output: Path) -> Path:
    manifest = output.with_suffix(".concat.txt")
    lines = []
    for file in files:
        safe_path = file.resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{safe_path}'")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def _stitch(files: list[Path], output: Path) -> None:
    manifest = _concat_manifest(files, output)
    _run_ffmpeg(
        "-f", "concat", "-safe", "0", "-i", str(manifest),
        "-c", "copy", "-movflags", "+faststart", str(output),
    )


def _stitch_video_only(files: list[Path], output: Path) -> None:
    """Join the visual streams without carrying section-local sleep ambience."""
    manifest = _concat_manifest(files, output)
    _run_ffmpeg(
        "-f", "concat", "-safe", "0", "-i", str(manifest),
        "-map", "0:v:0", "-an", "-c:v", "copy",
        "-movflags", "+faststart", str(output),
    )


def _stitch_narration(files: list[Path], output: Path) -> None:
    """Join the original clean narration files before building one final ambience bed."""
    manifest = _concat_manifest(files, output)
    _run_ffmpeg(
        "-f", "concat", "-safe", "0", "-i", str(manifest),
        "-vn", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(output),
    )


def _probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(f"ffprobe could not read {path.name}: {result.stderr.strip()[-500:]}")
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"ffprobe returned an invalid duration for {path.name}") from exc
    if duration <= 0:
        raise RuntimeError(f"{path.name} has no usable audio duration")
    return duration


def _render_sleep_soundtrack(narration: Path, output: Path, folder: Path) -> None:
    """Mix one uninterrupted, very quiet ambient bed under the complete narration."""
    from media.audio_beds import generate_sleep_ambient_bed

    duration = _probe_duration(narration)
    ambience = folder / "sleep-ambient.wav"
    generate_sleep_ambient_bed(ambience, duration)
    fade_in = min(4.0, max(0.5, duration * 0.08))
    fade_out = min(8.0, max(0.5, duration * 0.12))
    fade_out_start = max(0.0, duration - fade_out)
    filters = (
        f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"afade=t=in:st=0:d={fade_in:.3f},"
        f"afade=t=out:st={fade_out_start:.3f}:d={fade_out}[voice];"
        "[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.45[bed];"
        "[bed][voice]sidechaincompress=threshold=0.012:ratio=2:attack=300:release=2200[ducked];"
        "[voice][ducked]amix=inputs=2:duration=first:normalize=0,"
        "alimiter=limit=0.9,loudnorm=I=-19:TP=-2:LRA=10[aout]"
    )
    _run_ffmpeg(
        "-i", str(narration), "-i", str(ambience),
        "-filter_complex", filters,
        "-map", "[aout]", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(output),
    )


async def render_section_video(section_id: uuid.UUID) -> None:
    async with SessionLocal() as session:
        section = await session.get(Section, section_id)
    if section is None or section.video_status == "ready":
        return

    revision = section.content_rev
    async with SessionLocal() as session:
        claimed = (
            await session.execute(
                update(Section)
                .where(
                    Section.id == section_id,
                    Section.content_rev == revision,
                    Section.video_status != "processing",
                )
                .values(video_status="processing", video_error=None)
                .returning(Section.id)
            )
        ).scalar_one_or_none()
        await session.commit()
    if claimed is None:
        return

    async with _render_lock:
        async with SessionLocal() as session:
            section = await session.get(Section, section_id)
            state = await session.get(State, section.state_id) if section else None

        if (
            section is None
            or state is None
            or section.content_rev != revision
            or section.video_status == "ready"
        ):
            return

        folder = _scratch_dir()
        uploaded_audio_path = None
        uploaded_video_path = None
        uploaded_credits_path = None
        uploaded_subtitle_path = None
        uncommitted_asset_paths: list[str] = []
        try:
            mode = normalize_render_mode(section.render_mode or state.render_mode)
            single_image = None
            if mode == "image":
                if not section.image_path:
                    raise RuntimeError(
                        "This legacy still-image section has no image. Reroll the image or upload your own."
                    )
                single_image = await storage.download_to(
                    IMAGES_BUCKET,
                    section.image_path,
                    folder / f"section-image{Path(section.image_path).suffix or '.jpg'}",
                )

            paragraphs = [
                " ".join(part.split())
                for part in re.split(r"\n\s*\n", section.text.strip())
                if part.strip()
            ]
            plan = list(section.visual_plan or [])
            image_paths: list[Path | None] = []
            video_clip_paths: list[Path | None] = []
            character_paths: list[Path | None] = []
            foreground_paths: list[Path | None] = []
            for index in range(len(paragraphs)):
                beat = plan[index] if index < len(plan) else {}
                # The user-facing section image is an override for the first beat.
                # This ensures upload/reroll actions affect the actual rendered video.
                object_path = section.image_path if index == 0 and section.image_path else beat.get("image_path")
                if object_path:
                    local_path = folder / f"beat-{index + 1}{Path(object_path).suffix or '.jpg'}"
                    try:
                        image_paths.append(await storage.download_to(IMAGES_BUCKET, object_path, local_path))
                    except Exception as exc:
                        log.warning("could not download beat image for section %s beat %s: %s",
                                    section.position, index + 1, exc)
                        image_paths.append(None)
                else:
                    image_paths.append(None)

                clip_object_path = beat.get("video_clip_path")
                if clip_object_path:
                    clip_local_path = folder / f"beat-{index + 1}-clip.mp4"
                    try:
                        video_clip_paths.append(
                            await storage.download_to(VIDEOS_BUCKET, clip_object_path, clip_local_path)
                        )
                    except Exception as exc:
                        log.warning("could not download beat video for section %s beat %s: %s",
                                    section.position, index + 1, exc)
                        video_clip_paths.append(None)
                else:
                    video_clip_paths.append(None)

                for asset_field, target_paths in (
                    ("character_path", character_paths),
                    ("foreground_path", foreground_paths),
                ):
                    asset_path = beat.get(asset_field)
                    if not asset_path:
                        target_paths.append(None)
                        continue
                    local_asset_path = folder / f"beat-{index + 1}-{asset_field}.png"
                    try:
                        target_paths.append(
                            await storage.download_to(IMAGES_BUCKET, asset_path, local_asset_path)
                        )
                    except Exception as exc:
                        log.warning(
                            "could not download %s for section %s beat %s: %s",
                            asset_field, section.position, index + 1, exc,
                        )
                        target_paths.append(None)

            # The cinematic director receives one image slot per narrated paragraph.
            # Missing imagery is allowed: the engine falls back to an authored graphic scene.
            if len(plan) != len(paragraphs):
                plan = [
                    plan[index] if index < len(plan) else {
                        "narration": paragraph,
                        "visual": paragraph,
                        "image_search_query": paragraph[:180],
                        "on_screen_text": "",
                        "hero_type": "quiet" if mode == "sleep" else "archive",
                        "image_kind": "photo",
                        "map_places": [],
                    }
                    for index, paragraph in enumerate(paragraphs)
                ]

            heading_label = "Fact" if state.video_type == "facts" else "Chapter"
            # Titles and section numbers are visual metadata. Narration starts with
            # the actual subject, including for legacy still-image projects.
            spoken_text = clean_spoken_narration(section.text)

            async with memory.heavy:
                memory.report(f"narration start (section {section.position})")
                audio, voice_timing = await asyncio.to_thread(
                    _make_section_audio,
                    spoken_text,
                    state.words_per_minute,
                    state.voice_model,
                    folder,
                    mode,
                )
                video = folder / "section.mp4"
                if mode == "image":
                    memory.report(f"still-image render start (section {section.position})")
                    await asyncio.to_thread(
                        build_image_video,
                        single_image,
                        audio,
                        video,
                        voice_timing["duration_sec"],
                        title_label=f"{heading_label.upper()} {section.position}:",
                        title=section.title or "Untitled",
                    )
                else:
                    memory.report(f"cinematic render start ({mode}, section {section.position})")
                    await asyncio.to_thread(
                        render_cinematic_video,
                        story_text=spoken_text,
                        audio_path=audio,
                        output_path=video,
                        duration_sec=voice_timing["duration_sec"],
                        paragraph_durations=voice_timing.get("paragraph_durations_sec"),
                        visual_plan=plan,
                        image_paths=image_paths,
                        video_clip_paths=video_clip_paths,
                        character_paths=character_paths,
                        foreground_paths=foreground_paths,
                        project_title=state.user_prompt or section.title or "Untitled film",
                        section_position=section.position,
                        video_type=state.video_type,
                        render_mode=mode,
                        research_sources=section.sources or [],
                    )
                memory.report(f"section render done (section {section.position})")

            audio_path = f"{state.id}/{section.id}-{revision}.mp3"
            video_path = f"{state.id}/{section.id}-{revision}.mp4"
            credits_file = video.with_suffix(".credits.md")
            subtitle_file = video.with_suffix(".srt")
            credits_path = f"{state.id}/{section.id}-{revision}-credits.md" if credits_file.is_file() else None
            subtitle_path = f"{state.id}/{section.id}-{revision}.srt" if subtitle_file.is_file() else None

            await storage.upload_file(AUDIOS_BUCKET, audio_path, audio, "audio/mpeg")
            uploaded_audio_path = audio_path
            await storage.upload_file(VIDEOS_BUCKET, video_path, video, "video/mp4")
            uploaded_video_path = video_path
            if credits_path:
                await storage.upload_file(VIDEOS_BUCKET, credits_path, credits_file, "text/markdown")
                uploaded_credits_path = credits_path
            if subtitle_path:
                await storage.upload_file(VIDEOS_BUCKET, subtitle_path, subtitle_file, "application/x-subrip")
                uploaded_subtitle_path = subtitle_path

            async with SessionLocal() as session:
                async with session.begin():
                    current = await session.get(Section, section_id, with_for_update=True)
                    if current is None or current.content_rev != revision:
                        old = None
                    else:
                        old = (current.audio_path, current.video_path, current.credits_path, current.subtitle_path)
                        current.audio_path = audio_path
                        current.video_path = video_path
                        current.credits_path = credits_path
                        current.subtitle_path = subtitle_path
                        current.video_status = "ready"
                        current.video_error = None

            if old is None:
                await storage.delete_quiet(AUDIOS_BUCKET, [audio_path])
                await storage.delete_quiet(VIDEOS_BUCKET, [video_path, credits_path, subtitle_path])
            else:
                if old[0] and old[0] != audio_path:
                    await storage.delete_quiet(AUDIOS_BUCKET, [old[0]])
                stale_video_assets = [old_path for old_path in old[1:] if old_path and old_path not in {video_path, credits_path, subtitle_path}]
                await storage.delete_quiet(VIDEOS_BUCKET, stale_video_assets)
        except Exception as exc:
            log.exception("render failed for section %s", section_id)
            if uncommitted_asset_paths:
                await storage.delete_quiet(IMAGES_BUCKET, uncommitted_asset_paths)
            if uploaded_audio_path:
                await storage.delete_quiet(AUDIOS_BUCKET, [uploaded_audio_path])
            if any((uploaded_video_path, uploaded_credits_path, uploaded_subtitle_path)):
                await storage.delete_quiet(VIDEOS_BUCKET, [uploaded_video_path, uploaded_credits_path, uploaded_subtitle_path])
            async with SessionLocal() as session:
                await session.execute(
                    update(Section)
                    .where(Section.id == section_id, Section.content_rev == revision)
                    .values(
                        video_status="failed",
                        # Preserve the traceback tail; it contains the underlying worker exception.
                        video_error=f"{type(exc).__name__}: {exc}"[-2000:],
                    )
                )
                await session.commit()
        finally:
            shutil.rmtree(folder, ignore_errors=True)


_batch_tasks: dict[uuid.UUID, asyncio.Task[None]] = {}


async def _render_all_pending(script_id: uuid.UUID) -> None:
    """Wait for in-flight scenes, then sequentially render every remaining section."""
    async with SessionLocal() as session:
        section_ids = list((
            await session.execute(
                select(Section.id)
                .where(Section.state_id == script_id)
                .order_by(Section.position)
            )
        ).scalars())

    for section_id in section_ids:
        wait_started = time.monotonic()
        while True:
            async with SessionLocal() as session:
                status = await session.scalar(
                    select(Section.video_status).where(Section.id == section_id)
                )
            if status is None or status != "processing":
                break
            if time.monotonic() - wait_started > 3600:
                raise TimeoutError(f"section render {section_id} remained processing for over one hour")
            await asyncio.sleep(1)

        if status != "ready":
            await render_section_video(section_id)


def _forget_batch_task(script_id: uuid.UUID, task: asyncio.Task[None]) -> None:
    if _batch_tasks.get(script_id) is task:
        _batch_tasks.pop(script_id, None)


async def render_all_pending(script_id: uuid.UUID) -> None:
    task = _batch_tasks.get(script_id)
    if task is None:
        task = asyncio.create_task(_render_all_pending(script_id))
        _batch_tasks[script_id] = task
        task.add_done_callback(
            lambda finished: _forget_batch_task(script_id, finished)
        )
    await asyncio.shield(task)


async def convert_into_video(script_id: uuid.UUID) -> None:
    folder = _scratch_dir()
    try:
        await render_all_pending(script_id)

        async with SessionLocal() as session:
            sections = list((
                await session.execute(
                    select(Section)
                    .where(Section.state_id == script_id)
                    .order_by(Section.position)
                )
            ).scalars())

        if not sections:
            raise RuntimeError("the script has no sections")

        for section in sections:
            if section.video_status != "ready" or not section.video_path:
                raise RuntimeError(
                    f"section {section.position} has no finished video "
                    f"({section.video_status}: {section.video_error})"
                )

        snapshot = [(section.id, section.content_rev) for section in sections]
        files = [
            await storage.download_to(
                VIDEOS_BUCKET,
                section.video_path,
                folder / f"{section.position:04d}.mp4",
            )
            for section in sections
        ]
        final = folder / "final.mp4"
        is_sleep_film = all(
            normalize_render_mode(section.render_mode) == "sleep"
            for section in sections
        )
        if is_sleep_film:
            # Section previews may carry a short local ambience bed. Rebuild the final
            # soundtrack from the clean narration assets so the finished film has one
            # continuous bed instead of a chord restart at every fact/chapter boundary.
            silent_video = folder / "final-video-only.mp4"
            await asyncio.to_thread(_stitch_video_only, files, silent_video)
            narration_files = []
            for section in sections:
                if not section.audio_path:
                    raise RuntimeError(f"section {section.position} has no narration audio")
                narration_files.append(await storage.download_to(
                    AUDIOS_BUCKET,
                    section.audio_path,
                    folder / f"{section.position:04d}-narration.mp3",
                ))
            narration = folder / "full-narration.m4a"
            await asyncio.to_thread(_stitch_narration, narration_files, narration)
            soundtrack = folder / "sleep-soundtrack.m4a"
            await asyncio.to_thread(_render_sleep_soundtrack, narration, soundtrack, folder)
            await asyncio.to_thread(
                _run_ffmpeg,
                "-i", str(silent_video),
                "-i", str(soundtrack),
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "copy",
                "-shortest",
                "-movflags", "+faststart",
                str(final),
            )
        else:
            await asyncio.to_thread(_stitch, files, final)

        path = f"{script_id}/final-{uuid.uuid4().hex[:8]}.mp4"
        await storage.upload_file(VIDEOS_BUCKET, path, final, "video/mp4")

        async with SessionLocal() as session:
            async with session.begin():
                state = await session.get(State, script_id, with_for_update=True)
                if state is None:
                    applied, old_path = False, None
                else:
                    current_sections = (
                        await session.execute(
                            select(Section.id, Section.content_rev)
                            .where(Section.state_id == script_id)
                            .order_by(Section.position)
                        )
                    ).all()
                    unchanged = (
                        [tuple(row) for row in current_sections]
                        == [tuple(item) for item in snapshot]
                    )
                    old_path = state.final_video_path
                    state.final_video_path = path
                    state.final_video_status = "ready" if unchanged else "outdated"
                    state.final_video_error = None
                    applied = True

        await storage.delete_quiet(
            VIDEOS_BUCKET, [old_path] if applied else [path]
        )
    except Exception as exc:
        log.exception("final video failed for %s", script_id)
        async with SessionLocal() as session:
            await session.execute(
                update(State)
                .where(State.id == script_id)
                .values(
                    final_video_status="failed",
                    # Preserve the traceback tail so the actual failure is visible in the UI.
                    final_video_error=f"{type(exc).__name__}: {exc}"[-2000:],
                )
            )
            await session.commit()
    finally:
        shutil.rmtree(folder, ignore_errors=True)
