"""Production profile and cinematic project-contract tests."""
import json
from pathlib import Path

from media.cinematic_skill_runtime import (
    SCENE_SOURCE,
    _choose_look,
    _normalise_durations,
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
