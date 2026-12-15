"""Production profile and cinematic project-contract tests."""
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from media.cinematic_skill_runtime import (
    SCENE_SOURCE,
    _choose_look,
    _normalise_durations,
    _overlay_video_clips,
    _overlay_png_layers,
    _write_project,
)
from media.production_styles import RENDER_MODES, normalize_render_mode, style_instructions


def test_every_production_mode_has_a_distinct_look():
    expected = {
        "documentary": "wall",
        "explainer": "blueprint",
        "motion_graphics": "slate",
        "map_timeline": "wall",
        "living_illustration": "paper",
        "editorial": "paper",
        "cinematic": "charcoal",
        "sleep": "night",
    }
    assert set(RENDER_MODES) == {"image", *expected}
    assert {mode: _choose_look("anything", "facts", mode) for mode in expected} == expected


def test_generated_scene_program_is_valid_python():
    compile(SCENE_SOURCE, "generated_scene.py", "exec")
    assert 'mode == "sleep"' in SCENE_SOURCE
    assert 'mode == "cinematic"' in SCENE_SOURCE
    assert 'motion_graphics' in SCENE_SOURCE
    assert 'mode == "map_timeline"' in SCENE_SOURCE
    assert 'mode in {"cinematic", "living_illustration"}' in SCENE_SOURCE


def test_unknown_mode_falls_back_safely():
    assert normalize_render_mode(None) == "documentary"
    assert normalize_render_mode("not-a-real-style") == "documentary"
    assert normalize_render_mode("SLEEP") == "sleep"


def test_style_instructions_are_applied_to_the_requested_voice():
    assert "unhurried" in style_instructions("sleep").lower()
    assert "narrative" in style_instructions("sleep", "story").lower()
    assert "diagram" in style_instructions("explainer").lower()
    assert "kinetic typography" in style_instructions("motion_graphics").lower()
    assert "real place names" in style_instructions("map_timeline").lower()
    assert "paintings" in style_instructions("living_illustration").lower()
    assert "document recreations" in style_instructions("editorial").lower()


def test_paragraph_durations_are_normalised_without_changing_total():
    durations = _normalise_durations([2.0, 3.0, 5.0], 3, 30.0)
    assert durations == [6.0, 9.0, 15.0]
    assert sum(durations) == 30.0




def test_reviewed_beat_clip_overlays_only_its_narration_interval(tmp_path: Path, monkeypatch):
    draft = tmp_path / "section.mp4"
    clip = tmp_path / "generated-clip.mp4"
    draft.write_bytes(b"base-video")
    clip.write_bytes(b"uploaded-clip")
    captured = {}

    def fake_ffmpeg(command, **kwargs):
        captured["command"] = command
        Path(command[-1]).write_bytes(b"x" * 2048)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("media.cinematic_skill_runtime.subprocess.run", fake_ffmpeg)
    _overlay_video_clips(
        draft,
        [None, clip],
        [4.0, 6.0],
        10.0,
        tmp_path,
    )

    command = captured["command"]
    graph = command[command.index("-filter_complex") + 1]
    assert "trim=duration=6.0000" in graph
    assert "setpts=PTS-STARTPTS+4.0000/TB" in graph
    assert "enable='between(t,4.0000,10.0000)'" in graph
    assert "-map" in command
    assert "0:a?" in command
    assert len(draft.read_bytes()) == 2048




def test_transparent_character_and_foreground_layers_move_independently(tmp_path: Path, monkeypatch):
    draft = tmp_path / "section.mp4"
    character = tmp_path / "character.png"
    foreground = tmp_path / "foreground.png"
    draft.write_bytes(b"base-video")
    character.write_bytes(b"character-layer")
    foreground.write_bytes(b"foreground-layer")
    captured = {}

    def fake_ffmpeg(command, **kwargs):
        captured["command"] = command
        Path(command[-1]).write_bytes(b"x" * 2048)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("media.cinematic_skill_runtime.subprocess.run", fake_ffmpeg)
    _overlay_png_layers(
        draft,
        [character],
        [foreground],
        [8.0],
        8.0,
        tmp_path,
    )

    command = captured["command"]
    graph = command[command.index("-filter_complex") + 1]
    assert "format=rgba" in graph
    assert "8*sin(2*PI*t/9)" in graph
    assert "7*sin(2*PI*t/4)" in graph
    assert "enable='between(t,0.0000,8.0000)'" in graph
    assert graph.index("foreground_0") < graph.index("character_0")
    assert "0:a?" in command
    assert draft.read_bytes() == b"x" * 2048




def _run_test_ffmpeg(*args: str) -> None:
    result = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]


def _make_test_base_video(path: Path) -> None:
    _run_test_ffmpeg(
        "-f", "lavfi", "-i", "color=c=blue:s=1280x720:r=30:d=2",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2",
        "-shortest",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k",
        str(path),
    )


def _sample_rgb(path: Path, timestamp: float, x: int, y: int) -> tuple[int, int, int]:
    result = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(path), "-ss", str(timestamp),
            "-frames:v", "1", "-vf", f"crop=1:1:{x}:{y}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
        ],
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")[-1000:]
    assert len(result.stdout) == 3
    return tuple(result.stdout)


def _assert_audio_stream(path: Path) -> None:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "audio"


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg is not installed")
def test_real_mp4_clip_compositing_preserves_audio_and_beat_timing(tmp_path: Path):
    base = tmp_path / "base.mp4"
    clip = tmp_path / "clip.mp4"
    _make_test_base_video(base)
    _run_test_ffmpeg(
        "-f", "lavfi", "-i", "color=c=red:s=320x180:r=30:d=0.5",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip),
    )

    _overlay_video_clips(base, [None, clip, None], [0.5, 1.0, 0.5], 2.0, tmp_path)

    before = _sample_rgb(base, 0.25, 640, 360)
    during = _sample_rgb(base, 1.0, 640, 360)
    after = _sample_rgb(base, 1.75, 640, 360)
    assert before[2] > before[0] * 1.5
    assert during[0] > during[2] * 1.5
    assert after[2] > after[0] * 1.5
    _assert_audio_stream(base)


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg is not installed")
def test_real_transparent_png_layers_composite_over_video(tmp_path: Path):
    base = tmp_path / "base.mp4"
    character = tmp_path / "character.png"
    foreground = tmp_path / "foreground.png"
    _make_test_base_video(base)

    sprite = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sprite)
    draw.ellipse((20, 20, 140, 140), fill=(255, 0, 0, 255))
    sprite.save(character)

    landscape = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw = ImageDraw.Draw(landscape)
    draw.rectangle((300, 300, 450, 450), fill=(0, 255, 0, 255))
    landscape.save(foreground)

    _overlay_png_layers(base, [character], [foreground], [2.0], 2.0, tmp_path)

    green_pixel = _sample_rgb(base, 0.9, 350, 350)
    red_pixel = _sample_rgb(base, 0.9, 1136, 586)
    untouched_pixel = _sample_rgb(base, 0.9, 100, 100)
    assert green_pixel[1] > green_pixel[0] * 1.5
    assert red_pixel[0] > red_pixel[1] * 1.5
    assert untouched_pixel[2] > untouched_pixel[0] * 1.5
    _assert_audio_stream(base)



def test_map_timeline_preserves_explicit_event_dates(tmp_path: Path):
    audio = tmp_path / "input.mp3"
    audio.write_bytes(b"test audio placeholder")
    project = tmp_path / "project"
    project.mkdir()
    paragraph = "In 1969, the first crewed Moon landing changed how people viewed spaceflight."
    plan = [{
        "narration": paragraph,
        "visual": "Apollo-era lunar surface illustration",
        "image_search_query": "Apollo 11 moon landing",
        "hero_type": "scene",
        "image_kind": "photo",
        "map_places": [],
        "timeline_date": "1969",
        "timeline_label": "First crewed Moon landing",
    }]

    _write_project(
        project=project,
        story_text=paragraph,
        audio_path=audio,
        duration_sec=12.0,
        paragraph_durations=[12.0],
        visual_plan=plan,
        image_paths=[None],
        project_title="A Journey to the Moon",
        video_type="facts",
        render_mode="map_timeline",
    )

    scene = json.loads((project / "scene_data.json").read_text(encoding="utf-8"))
    beat = scene["beats"][0]
    assert scene["render_mode"] == "map_timeline"
    assert beat["timeline_date"] == "1969"
    assert beat["timeline_label"] == "First crewed Moon landing"


def test_living_illustration_uses_illustration_profile_and_camera_moves():
    assert "paper" in style_instructions("living_illustration").lower() or _choose_look(
        "anything", "story", "living_illustration"
    ) == "paper"
    assert 'mode in {"cinematic", "living_illustration"}' in SCENE_SOURCE


def test_sleep_project_writes_one_beat_per_narration_paragraph(tmp_path: Path):
    audio = tmp_path / "input.mp3"
    audio.write_bytes(b"test audio placeholder")
    project = tmp_path / "project"
    project.mkdir()
    paragraphs = [
        "The ocean carries gentle currents through the deep.",
        "Some animals create their own light in the darkness.",
    ]
    plan = [
        {
            "narration": paragraph,
            "visual": f"Serene underwater scene {index + 1}",
            "image_search_query": "deep ocean",
            "hero_type": "quiet",
            "image_kind": "photo",
            "on_screen_text": "",
            "map_places": [],
        }
        for index, paragraph in enumerate(paragraphs)
    ]

    _write_project(
        project=project,
        story_text="\n\n".join(paragraphs),
        audio_path=audio,
        duration_sec=20.0,
        paragraph_durations=[9.0, 11.0],
        visual_plan=plan,
        image_paths=[None, None],
        project_title="A Quiet Ocean",
        video_type="facts",
        render_mode="sleep",
    )

    scene = json.loads((project / "scene_data.json").read_text(encoding="utf-8"))
    timing = json.loads((project / "audio" / "timing.json").read_text(encoding="utf-8"))
    assert scene["render_mode"] == "sleep"
    assert scene["look"] == "night"
    assert len(scene["beats"]) == 2
    assert timing["total_duration"] == 20.0
    assert (project / "audio" / "narration.mp3").read_bytes() == audio.read_bytes()
    assert "film.auto_cues = False" in (project / "scene.py").read_text(encoding="utf-8")
