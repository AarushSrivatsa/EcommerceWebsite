"""Run the upstream Cinematic Skill project workflow for one narration section.

This module prepares a real Cinematic Skill project folder and invokes its vendored scripts:
asset grading, optional maps, camera/scene composition, sound-effect generation, soundtrack mix,
full film render, subtitles and image credits. It deliberately does not substitute the old
hand-built-card renderer.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from media.audio_beds import generate_sleep_ambient_bed
from media.production_styles import normalize_render_mode, cinematic_look

log = logging.getLogger("cinematic_skill")

SKILL_ROOT = (
    Path(__file__).resolve().parents[1]
    / "vendor"
    / "cinematic_skill"
    / "skills"
    / "cinematic-film"
)
SKILL_SCRIPTS = SKILL_ROOT / "scripts"

SCENE_SOURCE = r'''"""Application-generated scene, composed with the upstream Cinematic Skill engine."""
import json
import math
import re
import textwrap
from pathlib import Path

from engine import (
    BigText, Card, Counter, Film, FilmFrame, GeoMap, MapPin,
    PaperDoc, PenMark, Print, Route, Stamp, StringLine,
)

DATA = json.loads((Path(__file__).parent / "scene_data.json").read_text(encoding="utf-8"))
ACCENT = (184, 56, 43)
INK = (34, 31, 28)
CREAM = (242, 235, 220)


def _short(value, limit=30):
    value = " ".join(str(value or "").split())
    if len(value) > limit:
        value = value[:limit - 1].rsplit(" ", 1)[0] + "…"
    return value


def _lines(value, width=35):
    parts = textwrap.wrap(" ".join(str(value or "").split()), width=width, max_lines=2, placeholder="…")
    return parts or ["The narration leads this scene."]


def build_film(doc):
    beats = DATA["beats"]
    mode = DATA.get("render_mode", "documentary")
    look = DATA.get("look", "wall")

    # Sleep is an intentionally separate, low-arousal visual language.
    # All output modes stay at 30 fps so section files remain concat-compatible.
    if mode == "sleep":
        film = Film(doc.duration, fps=30, look="night")
        film.auto_cues = False
        film.auto_whoosh = False
        film.fade_in = 0.8
        film.fade_out = 1.1
        count = max(1, len(beats))
        gap = 5600.0
        for index, beat in enumerate(beats):
            line_id = int(beat["id"])
            start = float(doc.L(line_id))
            end = float(doc.E(line_id))
            x = (index - (count - 1) / 2) * gap
            photo_key = beat.get("photo_key")
            if photo_key:
                film.add(Print(
                    photo_key, x, 0, 4400,
                    rot=0.0,
                    t_in=max(0.0, start + 0.1),
                    t_out=end + 1.0 if end < doc.duration - 1.0 else None,
                    label=None,
                    pin=False,
                    paper=False,
                    sfx=False,
                ))
            # Slow, small camera drift. No flashes, labels, counters, stamps or cuts.
            film.shot(max(0.0, start), x - 100, 40, 0.36, rot=0.0,
                      radius=5600, strength=0.06)
            mid = min(max(start + 0.6, start + (end - start) * 0.68), max(start + 0.6, end - 0.25))
            film.shot(min(doc.duration, mid), x + 80, 0, 0.40, rot=0.0,
                      radius=5400, strength=0.07)
        return film

    film = Film(doc.duration, fps=30, look=look)
    film.auto_cues = mode not in {"cinematic", "living_illustration"}
    film.auto_whoosh = mode not in {"cinematic", "editorial", "living_illustration"}
    film.fade_in = 1.15 if mode == "cinematic" else 0.75
    film.fade_out = min(3.0, max(1.0, doc.duration * 0.07))

    accent = {
        "documentary": (184, 56, 43),
        "explainer": (77, 178, 211),
        "motion_graphics": (111, 203, 224),
        "map_timeline": (224, 176, 88),
        "living_illustration": (194, 157, 118),
        "editorial": (174, 75, 57),
        "cinematic": (211, 190, 153),
    }.get(mode, (184, 56, 43))
    ink = (34, 31, 28) if mode == "editorial" else (242, 235, 220)

    count = max(1, len(beats))
    gap = 4200.0 if mode != "cinematic" else 5200.0
    xs = [(index - (count - 1) / 2) * gap for index in range(count)]
    map_obj = None
    map_names = DATA.get("map_places", []) if mode in {"documentary", "explainer", "motion_graphics", "map_timeline"} else []
    if map_names:
        try:
            map_obj = film.add(GeoMap(doc.map("world"), 6200, origin=(0, 0), look="explainer"))
        except Exception:
            map_obj = None

    title = _short(DATA.get("title", "CINEMATIC FILM"), 42).upper()
    if mode != "cinematic":
        film.add(BigText(title, 0, -2050, 390, 0.0, rgb=ink, shadow=False,
                         grunge=False, type_on=0.9))
        film.add(PenMark("underline", 0, -1870, min(7000, max(2200, len(title) * 205)), 30,
                         t_in=min(1.0, doc.duration * 0.15), dur=0.65, width=18, rgb=accent))

    if map_obj:
        film.shot(min(1.25, doc.duration * 0.12), 0, 0, 0.14, radius=18000, strength=0.18)
        previous = None
        for place_index, name in enumerate(map_names):
            try:
                point = map_obj.place(name)
            except Exception:
                continue
            at = min(doc.duration - 0.1, 0.9 + place_index * max(0.65, doc.duration / max(2, len(map_names) + 2)))
            pin_label = name
            if mode == "map_timeline":
                matching_beat = next(
                    (beat for beat in beats if name in (beat.get("map_places") or [])),
                    {},
                )
                date_label = matching_beat.get("timeline_date") or f"STEP {place_index + 1:02d}"
                event_label = matching_beat.get("timeline_label") or name
                pin_label = _short(f"{date_label} · {event_label}", 26)
            film.add(MapPin(point[0], point[1], label=pin_label, t_in=at, label_size=92))
            if previous is not None:
                film.add(Route(previous, point, t_in=max(0.0, at - 0.45), dur=0.85, bend=0.13, width=13))
            previous = point

    previous_anchor = None
    for index, beat in enumerate(beats):
        line_id = int(beat["id"])
        start = float(doc.L(line_id))
        end = float(doc.E(line_id))
        x = xs[index]
        photo_key = beat.get("photo_key")
        hero = _short(beat.get("typed") or beat.get("title") or beat.get("visual"), 25).upper()
        visual = beat.get("visual") or beat.get("narration") or ""
        kind = beat.get("hero_type", "archive")
        image_kind = beat.get("image_kind", "photo")

        if photo_key:
            print_width = 3500 if mode in {"cinematic", "living_illustration"} else (2700 if mode in {"explainer", "motion_graphics", "map_timeline"} else 2380)
            print_item = film.add(Print(
                photo_key, x, -350, print_width,
                rot=0.0 if mode in {"cinematic", "living_illustration"} else (-0.45 if index % 2 else 0.35),
                t_in=max(0.0, start + 0.08),
                t_out=end + 0.65 if end < doc.duration - 0.8 else None,
                label=None if mode in {"cinematic", "living_illustration"} else _short(beat.get("photo_label") or hero, 24),
                pin=mode not in {"cinematic", "living_illustration"},
                paper=(image_kind == "paper" or (mode == "editorial" and image_kind == "doc")),
                sfx=mode not in {"cinematic", "living_illustration"},
            ))
            if mode == "documentary" and kind == "archive":
                film.add(Stamp("SOURCE", x + 780, -1120, size=160, rot=-7,
                               t_in=min(doc.duration - 0.1, start + 0.55), rgb=accent))
                if index % 2 == 0:
                    film.add(FilmFrame(print_item, t_in=min(doc.duration - 0.1, start + 0.35)))
            if mode == "editorial" and kind == "document":
                film.add(Stamp("SOURCE IMAGE", x + 780, -1120, size=140, rot=-5,
                               t_in=min(doc.duration - 0.1, start + 0.55), rgb=accent))
        elif kind == "document" and mode in {"documentary", "editorial"}:
            film.add(PaperDoc(
                x, -180, 2300, 3000, rot=(-0.25 if index % 2 else 0.2),
                t_in=max(0.0, start + 0.1),
                header=(("DOCUMENT RECREATION", 150, "cond"),),
                rows=14,
            ))
            if mode == "documentary":
                film.add(Stamp("RECREATION", x + 750, -1040, size=142, rot=-6,
                               t_in=min(doc.duration - 0.1, start + 0.55), rgb=accent))
        elif mode in {"cinematic", "living_illustration"}:
            # If Commons has no suitable image, use a quiet scene card instead of
            # leaving a blank interval in the finished film.
            film.add(Card(
                x, -120, 3000, 1600,
                t_in=max(0.0, start + 0.1),
                title=hero or f"SCENE {index + 1:02d}",
                lines=_lines(visual, 42),
                accent=accent,
                title_size=175,
                body_size=105,
                rgb=(28, 34, 46),
                text_rgb=(236, 232, 220),
            ))
        else:
            # A designed explainer/editorial card is an intentional fallback,
            # not a fake photograph or an invented archival source.
            film.add(Card(
                x, -150, 2700, 1500,
                t_in=max(0.0, start + 0.1),
                title=hero or f"BEAT {index + 1:02d}",
                lines=_lines(visual, 34),
                accent=accent,
                title_size=210 if mode != "editorial" else 190,
                body_size=116,
                rgb=(247, 244, 235) if mode == "editorial" else (29, 42, 58),
                text_rgb=(34, 31, 28) if mode == "editorial" else (239, 243, 248),
            ))

        # Documentary and explainer videos use compact evidence/teaching captions.
        # Editorial uses a paper-like caption. Cinematic deliberately stays image-led.
        if mode in {"documentary", "explainer", "motion_graphics", "map_timeline", "editorial"}:
            card_y = 1440
            film.add(Card(
                x + 160, card_y, 2800, 850,
                t_in=min(doc.duration - 0.04, start + 0.22),
                title=hero or f"BEAT {index + 1:02d}",
                lines=_lines(visual, 43),
                accent=accent,
                title_size=146 if mode != "editorial" else 132,
                body_size=82,
                rgb=(247, 244, 235) if mode == "editorial" else (245, 240, 230),
                text_rgb=(34, 31, 28),
            ))
        if photo_key and mode in {"documentary", "explainer", "motion_graphics", "map_timeline"}:
            film.add(StringLine((x + 160, 650), (x + 160, 1010),
                                t_in=min(doc.duration - 0.04, start + 0.38), dur=0.6, sag=0.0, width=11))

        typed = _short(beat.get("on_screen_text"), 32).upper()
        if typed and mode in {"documentary", "explainer", "motion_graphics", "editorial"}:
            film.add(BigText(typed, x, -1570, 230, min(doc.duration - 0.05, start + 0.25),
                             rgb=ink, shadow=False, grunge=False, type_on=0.42))
        focus_word = beat.get("focus_word") or ""
        if not focus_word:
            words = re.findall(r"[A-Za-z]+", str(beat.get("spoken") or beat.get("narration") or ""))
            focus_word = words[-1] if words else ""
        try:
            hit_time = doc.W(line_id, focus_word) if focus_word else start + (end - start) * 0.68
        except Exception:
            hit_time = start + (end - start) * 0.68

        if mode in {"documentary", "explainer", "motion_graphics", "map_timeline", "editorial"}:
            film.add(PenMark("underline", x, 1700, 1600, 35,
                             t_in=min(doc.duration - 0.03, hit_time),
                             dur=0.55, width=19, rgb=accent))

        counter = beat.get("counter")
        if mode in {"explainer", "motion_graphics"} and isinstance(counter, dict) and isinstance(counter.get("value"), (int, float)):
            film.add(Counter(
                x + 1120, 2280, 330, int(counter["value"]),
                min(doc.duration - 0.05, hit_time), dur=0.95,
                prefix=str(counter.get("prefix") or ""),
                suffix=str(counter.get("suffix") or ""),
                caption=_short(counter.get("caption") or "", 24) or None,
                rgb=accent,
            ))

        if previous_anchor is not None and mode in {"documentary", "explainer", "motion_graphics", "map_timeline"}:
            film.add(StringLine(previous_anchor, (x - 1120, -350),
                                t_in=max(0.0, start - 0.18), dur=0.9, sag=0.08, width=10))
        previous_anchor = (x - 1120, -350)

        if mode == "map_timeline":
            # A chronological rail appears even when a chapter has no mappable location.
            # Dates are shown only when the narration explicitly supports them.
            date_label = _short(beat.get("timeline_date") or f"STEP {index + 1:02d}", 18).upper()
            event_label = _short(beat.get("timeline_label") or hero or f"EVENT {index + 1:02d}", 26).upper()
            if index == 0:
                film.add(StringLine(
                    (xs[0] - 420, 1880), (xs[-1] + 420, 1880),
                    t_in=max(0.0, start + 0.04), dur=0.85, sag=0.0, width=18,
                ))
            film.add(MapPin(
                x, 1880, label=f"{date_label} · {event_label}",
                t_in=min(doc.duration - 0.05, start + 0.12),
                label_side="right", size=0.82, label_size=76,
            ))

        if mode in {"cinematic", "living_illustration"}:
            # Fewer, slower camera moves. The illustration remains the visual hero.
            film.shot(max(0.0, start), x - 120, 80, 0.30 if mode == "cinematic" else 0.34, rot=0.0,
                      radius=4600, strength=0.10)
            focus_t = min(max(start + 0.8, start + (end - start) * 0.72), max(start + 0.8, end - 0.2))
            film.shot(min(doc.duration, focus_t), x + 100, 0, 0.43 if mode == "cinematic" else 0.40, rot=0.0,
                      radius=4200, strength=0.12)
        else:
            focus_t = min(max(start + 0.25, hit_time + 0.18), max(start + 0.25, end - 0.15))
            film.shot(max(0.0, start), x - 120, 120, 0.48, rot=(-0.35 if index % 2 else 0.35),
                      radius=1750, strength=0.38)
            film.shot(min(doc.duration, focus_t), x, 180, 0.66, rot=(0.25 if index % 2 else -0.25),
                      radius=1380, strength=0.52)
            if end - focus_t > 0.55:
                film.shot(max(focus_t + 0.2, end - 0.22), x + 120, 380, 0.56,
                          radius=1950, strength=0.28)

    final_zoom = max(0.18, min(0.30, 11500 / (gap * count + 5500))) if mode == "cinematic" else max(0.12, min(0.24, 11500 / (gap * count + 5500)))
    film.shot(doc.duration, 0, 0, final_zoom, radius=25000, strength=0.12)
    return film
'''


def _paragraphs(text: str) -> list[str]:
    return [
        " ".join(part.split())
        for part in re.split(r"\n\s*\n", text.strip())
        if part.strip()
    ]


def _run(script: Path, project: Path, *args: str, timeout: int = 3600) -> str:
    command = [sys.executable, str(script), "--project", str(project), *args]
    env = os.environ.copy()
    env.update({
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "TOKENIZERS_PARALLELISM": "false",
        "MALLOC_ARENA_MAX": "2",
    })
    result = subprocess.run(
        command, cwd=str(SKILL_SCRIPTS), env=env,
        capture_output=True, text=True, timeout=timeout,
    )
    if result.returncode:
        details = (result.stderr or result.stdout or "script exited without diagnostics").strip()
        raise RuntimeError(f"{script.name} failed: {details[-2200:]}")
    return (result.stdout or "").strip()


def _normalise_durations(durations: list[float] | None, count: int, total: float) -> list[float]:
    if count <= 0:
        return []
    if not durations or len(durations) != count or sum(durations) <= 0:
        return [total / count] * count
    scale = total / sum(durations)
    scaled = [max(0.05, float(value) * scale) for value in durations]
    correction = total / sum(scaled)
    return [value * correction for value in scaled]


def _choose_look(title: str, video_type: str | None, render_mode: str) -> str:
    """The selected production style owns the visual palette, not topic guessing."""
    return cinematic_look(render_mode)


def _write_project(
    *,
    project: Path,
    story_text: str,
    audio_path: Path,
    duration_sec: float,
    paragraph_durations: list[float] | None,
    visual_plan: list[dict] | None,
    image_paths: list[Path | None],
    project_title: str,
    video_type: str | None,
    render_mode: str,
) -> None:
    import shutil
    render_mode = normalize_render_mode(render_mode)

    paragraphs = _paragraphs(story_text)
    if not paragraphs:
        raise ValueError("Cinematic Skill needs narration paragraphs")
    plan = list(visual_plan or [])
    if len(plan) != len(paragraphs):
        plan = [
            plan[index] if index < len(plan) else {
                "narration": paragraph, "visual": paragraph,
                "image_search_query": paragraph, "hero_type": "archive",
                "image_kind": "photo", "on_screen_text": "",
            }
            for index, paragraph in enumerate(paragraphs)
        ]
    timings = _normalise_durations(paragraph_durations, len(paragraphs), max(0.8, duration_sec))

    audio_dir = project / "audio"
    photo_dir = project / "assets" / "photos"
    out_dir = project / "out"
    for directory in (audio_dir, photo_dir, out_dir):
        directory.mkdir(parents=True, exist_ok=True)
    narration_path = audio_dir / "narration.mp3"
    shutil.copy2(audio_path, narration_path)

    lines, segments, prepared_beats, photos = [], [], [], []
    cursor = 0.0
    for index, (paragraph, beat, duration, image_path) in enumerate(zip(paragraphs, plan, timings, image_paths)):
        line_id = index + 1
        spoken = " ".join(paragraph.split())
        end = min(duration_sec, cursor + duration)
        segment = {
            "id": line_id,
            "take": "T01_section",
            "caption": paragraph,
            "vo": spoken,
            "start": round(cursor, 4),
            "end": round(max(cursor + 0.05, end), 4),
            "gap_after": 0.0,
        }
        segments.append(segment)
        if render_mode == "sleep":
            beat = {**beat, "hero_type": "quiet", "on_screen_text": "", "counter": None, "map_places": []}
        title = " ".join(str(beat.get("on_screen_text") or beat.get("visual") or paragraph).split())[:80]
        photo_key = None
        if image_path is not None and Path(image_path).is_file():
            photo_key = f"P{line_id:02d}"
            suffix = Path(image_path).suffix.lower() or ".jpg"
            filename = f"{photo_key}{suffix}"
            shutil.copy2(image_path, photo_dir / filename)
            photos.append({
                "id": photo_key,
                "what": str(beat.get("visual") or paragraph)[:180],
                "kind": beat.get("image_kind") if beat.get("image_kind") in {"photo", "paper", "doc", "color"} else "photo",
                "file": filename,
                "credit": beat.get("image_credit") or "",
                "license": beat.get("image_license") or "",
                "license_url": beat.get("image_license_url") or "",
                "source": beat.get("image_source_url") or "",
                "license_ok": bool(beat.get("image_license")),
            })
        words = re.findall(r"[A-Za-z]+", spoken)
        lines.append({
            "id": line_id,
            "text": paragraph,
            "spoken": spoken,
            "hero": str(beat.get("visual") or paragraph)[:180],
            "typed": str(beat.get("on_screen_text") or ""),
        })
        prepared_beats.append({
            **beat,
            "id": line_id,
            "title": title,
            "typed": str(beat.get("on_screen_text") or title),
            "spoken": spoken,
            "focus_word": words[-1] if words else "",
            "photo_key": photo_key,
        })
        cursor = end

    (project / "script.json").write_text(json.dumps({
        "title": project_title,
        "takes": [{"take": "T01_section", "lines": lines}],
        "fact_notes": [],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (project / "photos.json").write_text(json.dumps({
        "grade": "bw" if video_type == "story" else "natural",
        "photos": photos,
        "recreations": [],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (audio_dir / "timing.json").write_text(json.dumps({
        "total_duration": float(duration_sec),
        "segments": segments,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    map_places = []
    for beat in prepared_beats:
        for place in beat.get("map_places", []) if isinstance(beat.get("map_places"), list) else []:
            name = " ".join(str(place).split())
            if name and name not in map_places:
                map_places.append(name)
    (project / "scene_data.json").write_text(json.dumps({
        "title": project_title,
        "look": _choose_look(project_title, video_type, render_mode),
        "render_mode": render_mode,
        "beats": prepared_beats,
        "map_places": map_places[:6],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (project / "scene.py").write_text(SCENE_SOURCE, encoding="utf-8")

    if map_places:
        from media.cinematic_assets import geocode_places

        places = geocode_places(map_places[:6])
        if places:
            (project / "map.json").write_text(json.dumps({
                "maps": [{
                    "name": "world",
                    "source": "https://cdn.jsdelivr.net/npm/world-atlas@2/countries-50m.json",
                    "object": "countries",
                    "projection": {"type": "equirect", "lon0": 0, "lat0": 15},
                    "places": places,
                }],
            }, ensure_ascii=False, indent=2), encoding="utf-8")


def _run_commons_credits(script: Path, project: Path) -> str:
    """The upstream Commons CLI uses a required subcommand before its --project flag."""
    command = [sys.executable, str(script), "credits", "--project", str(project)]
    result = subprocess.run(
        command,
        cwd=str(SKILL_SCRIPTS),
        capture_output=True,
        text=True,
        timeout=120,
        env={
            **os.environ,
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
            "TOKENIZERS_PARALLELISM": "false",
            "MALLOC_ARENA_MAX": "2",
        },
    )
    if result.returncode:
        details = (result.stderr or result.stdout or "credits command exited without diagnostics").strip()
        raise RuntimeError(f"fetch_commons.py credits failed: {details[-1800:]}")
    return (result.stdout or "").strip()


def _overlay_video_clips(
    draft: Path,
    video_clip_paths: list[Path | None] | None,
    paragraph_durations: list[float] | None,
    duration_sec: float,
    working_dir: Path,
) -> None:
    """Overlay reviewed user clips on their narration-aligned beat intervals.

    The app's original narration/music mix remains the only audio track. Uploaded
    clip audio is ignored. Short clips loop to fill their beat; long clips are
    trimmed. Missing beat clips leave the procedural scene untouched.
    """
    clips = list(video_clip_paths or [])
    if not any(clips):
        return
    durations = _normalise_durations(paragraph_durations, len(clips), max(0.8, duration_sec))
    inputs: list[str] = ["-i", str(draft)]
    filters = ["[0:v]setpts=PTS-STARTPTS[base0]"]
    previous = "[base0]"
    source_index = 1
    cursor = 0.0
    has_overlay = False

    for beat_index, (clip, beat_duration) in enumerate(zip(clips, durations)):
        start = cursor
        end = cursor + beat_duration
        cursor = end
        if clip is None:
            continue
        clip = Path(clip)
        if not clip.is_file():
            raise FileNotFoundError(f"uploaded beat clip is missing: {clip}")

        inputs.extend(["-stream_loop", "-1", "-i", str(clip)])
        clip_label = f"beat_clip_{beat_index}"
        mixed_label = f"beat_mix_{beat_index}"
        filters.append(
            f"[{source_index}:v]"
            "scale=1280:720:force_original_aspect_ratio=increase,"
            "crop=1280:720,setsar=1,fps=30,"
            f"trim=duration={beat_duration:.4f},"
            f"setpts=PTS-STARTPTS+{start:.4f}/TB"
            f"[{clip_label}]"
        )
        filters.append(
            f"{previous}[{clip_label}]"
            "overlay=0:0:eof_action=pass:shortest=0:"
            f"enable='between(t,{start:.4f},{end:.4f})'"
            f"[{mixed_label}]"
        )
        previous = f"[{mixed_label}]"
        source_index += 1
        has_overlay = True

    if not has_overlay:
        return

    filters.append(f"{previous}format=yuv420p[outv]")
    overlaid = draft.with_name(f"{draft.stem}-with-clips{draft.suffix}")
    overlaid.unlink(missing_ok=True)
    command = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[outv]",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-movflags", "+faststart",
        str(overlaid),
    ]
    result = subprocess.run(
        command,
        cwd=working_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode or not overlaid.is_file() or overlaid.stat().st_size < 1024:
        details = (result.stderr or result.stdout or "ffmpeg produced no overlaid video").strip()
        overlaid.unlink(missing_ok=True)
        raise RuntimeError(f"beat clip compositing failed: {details[-1800:]}")
    os.replace(overlaid, draft)


def _overlay_png_layers(
    draft: Path,
    character_paths: list[Path | None] | None,
    foreground_paths: list[Path | None] | None,
    paragraph_durations: list[float] | None,
    duration_sec: float,
    working_dir: Path,
) -> None:
    """Composite transparent character sprites and independently moving foreground cutouts.

    Background scenes are rendered first. Foregrounds drift by a few pixels; character
    sprites enter with a short alpha fade and float subtly. These are intentionally
    lightweight 2D layers, not skeletal rigs or automatic lip-sync.
    """
    characters = list(character_paths or [])
    foregrounds = list(foreground_paths or [])
    beat_count = max(len(characters), len(foregrounds))
    if beat_count == 0 or not (any(characters) or any(foregrounds)):
        return
    characters.extend([None] * (beat_count - len(characters)))
    foregrounds.extend([None] * (beat_count - len(foregrounds)))
    durations = _normalise_durations(paragraph_durations, beat_count, max(0.8, duration_sec))

    inputs: list[str] = ["-i", str(draft)]
    filters = ["[0:v]setpts=PTS-STARTPTS[base0]"]
    previous = "[base0]"
    source_index = 1
    cursor = 0.0
    has_overlay = False

    for beat_index, beat_duration in enumerate(durations):
        start = cursor
        end = cursor + beat_duration
        cursor = end
        # Background cutout first; the character then sits in front of it.
        for asset_kind, asset_path in (
            ("foreground", foregrounds[beat_index]),
            ("character", characters[beat_index]),
        ):
            if asset_path is None:
                continue
            asset_path = Path(asset_path)
            if not asset_path.is_file():
                raise FileNotFoundError(f"uploaded {asset_kind} PNG is missing: {asset_path}")

            inputs.extend([
                "-loop", "1",
                "-framerate", "30",
                "-t", f"{beat_duration:.4f}",
                "-i", str(asset_path),
            ])
            layer_label = f"{asset_kind}_{beat_index}"
            mixed_label = f"layer_mix_{asset_kind}_{beat_index}"
            fade_out_start = max(0.0, beat_duration - 0.45)
            if asset_kind == "foreground":
                transform = (
                    "scale=1280:720:force_original_aspect_ratio=decrease,"
                    "pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x00000000,"
                )
                x_expr = "8*sin(2*PI*t/9)"
                y_expr = "0"
            else:
                transform = "scale=520:620:force_original_aspect_ratio=decrease,"
                x_expr = "W-w-64"
                y_expr = "H-h-54+7*sin(2*PI*t/4)"

            filters.append(
                f"[{source_index}:v]{transform}"
                "format=rgba,fps=30,"
                "fade=t=in:st=0:d=0.35:alpha=1,"
                f"fade=t=out:st={fade_out_start:.4f}:d=0.35:alpha=1,"
                f"setpts=PTS-STARTPTS+{start:.4f}/TB"
                f"[{layer_label}]"
            )
            filters.append(
                f"{previous}[{layer_label}]"
                f"overlay=x='{x_expr}':y='{y_expr}':eof_action=pass:shortest=0:"
                f"enable='between(t,{start:.4f},{end:.4f})'"
                f"[{mixed_label}]"
            )
            previous = f"[{mixed_label}]"
            source_index += 1
            has_overlay = True

    if not has_overlay:
        return

    filters.append(f"{previous}format=yuv420p[outv]")
    overlaid = draft.with_name(f"{draft.stem}-with-layers{draft.suffix}")
    overlaid.unlink(missing_ok=True)
    command = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[outv]",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-movflags", "+faststart",
        str(overlaid),
    ]
    result = subprocess.run(
        command,
        cwd=working_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode or not overlaid.is_file() or overlaid.stat().st_size < 1024:
        details = (result.stderr or result.stdout or "ffmpeg produced no layered video").strip()
        overlaid.unlink(missing_ok=True)
        raise RuntimeError(f"transparent overlay compositing failed: {details[-1800:]}")
    os.replace(overlaid, draft)


def render_full_skill_video(
    *,
    story_text: str,
    audio_path: Path,
    output_path: Path,
    duration_sec: float,
    paragraph_durations: list[float] | None,
    visual_plan: list[dict] | None,
    image_paths: list[Path | None],
    project_title: str,
    section_position: int,
    video_clip_paths: list[Path | None] | None = None,
    character_paths: list[Path | None] | None = None,
    foreground_paths: list[Path | None] | None = None,
    video_type: str | None = None,
    render_mode: str = "documentary",
    research_sources: list[dict] | None = None,
) -> Path:
    """Prepare and run the vendored upstream Cinematic Skill, including audio and attribution."""
    render_mode = normalize_render_mode(render_mode)
    audio_path = Path(audio_path).resolve()
    output_path = Path(output_path).resolve()
    project = (output_path.parent / f"cinematic-skill-section-{section_position}").resolve()
    if project.exists():
        shutil.rmtree(project, ignore_errors=True)
    project.mkdir(parents=True, exist_ok=True)
    _write_project(
        project=project,
        story_text=story_text,
        audio_path=audio_path,
        duration_sec=duration_sec,
        paragraph_durations=paragraph_durations,
        visual_plan=visual_plan,
        image_paths=image_paths,
        project_title=project_title,
        video_type=video_type,
        render_mode=render_mode,
    )

    # Run the upstream asset and scene workflow as separate bounded processes. Only one
    # full engine render worker is used on Render's small RAM plan.
    get_fonts = SKILL_SCRIPTS / "get_fonts.py"
    prep_assets = SKILL_SCRIPTS / "prep_assets.py"
    make_map = SKILL_SCRIPTS / "make_map.py"
    render = SKILL_SCRIPTS / "render.py"
    build_sfx = SKILL_SCRIPTS / "build_sfx.py"
    mix_soundtrack = SKILL_SCRIPTS / "mix_soundtrack.py"
    fetch_commons = SKILL_SCRIPTS / "fetch_commons.py"
    burn_captions = SKILL_SCRIPTS / "burn_captions.py"

    if (project / "map.json").exists():
        _run(make_map, project, timeout=240)
    _run(get_fonts, project, timeout=180)
    _run(prep_assets, project, timeout=360)
    _run(render, project, "--cues", timeout=240)
    _run(build_sfx, project, timeout=max(300, int(duration_sec * 8)))
    mix_args = [
        "--voice", "audio/narration.mp3",
        "--sfx", "audio/sfx.wav",
        "--out", "audio/mix.m4a",
    ]
    if render_mode == "sleep":
        ambient = project / "audio" / "ambient-bed.wav"
        generate_sleep_ambient_bed(ambient, duration_sec)
        mix_args.extend([
            "--music", "audio/ambient-bed.wav",
            "--music-db", "-18",
            "--sfx-db", "-30",
            "--lufs", "-19",
            "--fade-in", str(min(7.0, max(0.5, duration_sec * 0.15))),
            "--fade-out", str(min(9.0, max(0.5, duration_sec * 0.18))),
            "--duck-ratio", "2",
            "--duck-threshold", "0.008",
        ])
    _run(mix_soundtrack, project, *mix_args, timeout=max(300, int(duration_sec * 8)))
    draft = project / "out" / "section.mp4"
    _run(
        render, project,
        "--size", "1280x720",
        "--workers", "1",
        "--crf", "18",
        "--out", str(draft),
        "--audio", "audio/mix.m4a",
        timeout=max(600, int(duration_sec * 80)),
    )
    credits = project / "photos.json"
    if credits.exists():
        _run_commons_credits(fetch_commons, project)
    credits_markdown = project / "credits.md"
    if research_sources:
        with credits_markdown.open("a", encoding="utf-8") as handle:
            handle.write("\n## Research sources\n\n")
            seen = set()
            for source in research_sources:
                url = str(source.get("url") or "").strip()
                title = " ".join(str(source.get("title") or "Research source").split())
                if not url or url in seen:
                    continue
                seen.add(url)
                domain = str(source.get("domain") or "").strip()
                handle.write(f"- [{title}]({url})" + (f" — {domain}" if domain else "") + "\n")
    if credits_markdown.exists() and (project / "map.json").exists():
        with credits_markdown.open("a", encoding="utf-8") as handle:
            handle.write(
                "\n## Map data\n\n"
                "- Place lookup: OpenStreetMap Nominatim; © OpenStreetMap contributors (ODbL).\n"
                "- Map boundaries: Natural Earth data distributed through world-atlas.\n"
            )
    subtitle = project / "out" / "section.srt"
    _run(burn_captions, project, "--srt-only", "--out", str(subtitle), timeout=180)

    if not draft.is_file() or draft.stat().st_size < 1024:
        raise RuntimeError("upstream Cinematic Skill renderer did not create a valid MP4")
    if video_clip_paths:
        _overlay_video_clips(
            draft,
            video_clip_paths,
            paragraph_durations,
            duration_sec,
            project,
        )
    if character_paths or foreground_paths:
        _overlay_png_layers(
            draft,
            character_paths,
            foreground_paths,
            paragraph_durations,
            duration_sec,
            project,
        )
    shutil.copy2(draft, output_path)
    # Sidecars are retained beside the MP4 for the API to upload alongside the scene.
    if (project / "credits.md").exists():
        shutil.copy2(project / "credits.md", output_path.with_suffix(".credits.md"))
    if subtitle.exists():
        shutil.copy2(subtitle, output_path.with_suffix(".srt"))
    return Path(output_path)
