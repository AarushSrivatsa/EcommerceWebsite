"""Narration should begin with the subject, not editor metadata."""
from media.narration import clean_spoken_narration


def test_strips_repeated_fact_and_chapter_labels():
    assert clean_spoken_narration(
        "Fact 1: Chapter 1 — The ocean has a hidden river."
    ) == "The ocean has a hidden river."


def test_strips_legacy_heading_but_preserves_story_text():
    assert clean_spoken_narration(
        "Chapter 12. When Mira opened the door, the room was empty."
    ) == "When Mira opened the door, the room was empty."


def test_does_not_remove_labels_inside_the_narration():
    text = "The first chapter explains the setting. Fact 2 is revealed later."
    assert clean_spoken_narration(text) == text


def test_handles_blank_and_unlabelled_text():
    assert clean_spoken_narration("  \n  Fact 3: A real opening.  ") == "A real opening."
    assert clean_spoken_narration("The story begins here.") == "The story begins here."
