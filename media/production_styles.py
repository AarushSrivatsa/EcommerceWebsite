"""Shared production-style profiles for writing, visual direction, and rendering.

Content structure (facts/story) is intentionally independent from production style.
"""
from __future__ import annotations

from typing import Final

RENDER_MODES: Final[tuple[str, ...]] = (
    "image",  # legacy still-image renderer; retained for existing projects
    "documentary",
    "explainer",
    "motion_graphics",
    "map_timeline",
    "living_illustration",
    "editorial",
    "cinematic",
    "sleep",
)

STYLE_PROFILES: Final[dict[str, dict[str, object]]] = {
    "image": {
        "label": "Still image",
        "description": "Legacy single-image preview with narration.",
        "look": "charcoal",
        "target_wpm": 150,
        "script_direction": "Use a clear, natural explanatory tone.",
        "visual_direction": "Use a relevant real image with a restrained title treatment.",
    },
    "documentary": {
        "label": "Cinematic documentary",
        "description": "Archival imagery, evidence-board compositions, maps, purposeful camera moves, and restrained sound design.",
        "look": "wall",
        "target_wpm": 145,
        "script_direction": (
            "Write like a well-researched documentary narrator: concrete, vivid, measured, "
            "and grounded. Build a clear progression and make each paragraph hand naturally "
            "to the next. Avoid sensational claims."
        ),
        "visual_direction": (
            "Use archival photographs, places, objects, maps, dates, source documents, and "
            "evidence-board compositions. Every visual should explain or substantiate the spoken idea."
        ),
    },
    "explainer": {
        "label": "Modern YouTube explainer",
        "description": "Clear diagrams, animated maps, counters, highlighted ideas, and brisk visual changes.",
        "look": "blueprint",
        "target_wpm": 155,
        "script_direction": (
            "Explain one idea at a time in plain language. Use concrete examples, short transitions, "
            "and a strong question-to-answer progression. Do not pad with generic hype."
        ),
        "visual_direction": (
            "Prefer diagrams, maps, process cards, labelled objects, counters, comparisons, and "
            "simple visual metaphors. Make the visual teach the idea, not merely decorate it."
        ),
    },
    "motion_graphics": {
        "label": "Animated motion graphics",
        "description": "Kinetic typography, animated diagrams, counters, timelines, and connected visual explanations.",
        "look": "slate",
        "target_wpm": 150,
        "script_direction": (
            "Write a clear, energetic but unhurried visual explainer. Build one idea at a time, "
            "use concrete comparisons, and make each paragraph introduce a visual change. Avoid "
            "filler, exaggerated hooks, and unsupported numbers."
        ),
        "visual_direction": (
            "Treat every paragraph as a designed motion-graphics scene. Prefer labelled diagrams, "
            "animated sequences, comparisons, timelines, counters only when explicitly supported, "
            "kinetic typography, and lines that connect related ideas. Keep text short and make the "
            "graphics teach the point rather than decorate it."
        ),
    },
    "map_timeline": {
        "label": "Animated map timeline",
        "description": "Source-backed map routes, event markers, dates and a chronological visual journey.",
        "look": "wall",
        "target_wpm": 145,
        "script_direction": (
            "Write a clear chronological or geographic documentary. Keep the order of events precise, "
            "explain why each location matters, and distinguish known dates from approximate periods. "
            "Do not invent a sequence merely to fill a timeline."
        ),
        "visual_direction": (
            "Build a map-led sequence. Use only real place names and dates explicitly stated in the narration; "
            "the visual planner does not infer missing dates. Leave timeline dates blank when absent. Give each "
            "paragraph one concise event label and use routes only when the narration describes travel, "
            "movement, expansion or a geographic connection."
        ),
    },
    "living_illustration": {
        "label": "Living illustrations",
        "description": "Painterly and illustrated scenes with gentle camera travel, picture framing and narration-led pacing.",
        "look": "paper",
        "target_wpm": 135,
        "script_direction": (
            "Write vivid but accurate narration that gives each visual beat one memorable image or "
            "metaphor. Keep the pace measured and sensory without inventing details or presenting "
            "artistic interpretation as documentary evidence."
        ),
        "visual_direction": (
            "Prefer paintings, engravings, illustrated scientific plates, public-domain artwork and "
            "cohesive illustrated scenes from reusable sources. Give each paragraph a distinct visual "
            "composition. Use gentle camera travel and restrained framing; do not claim the artwork "
            "depicts an exact historical moment unless its source supports that claim."
        ),
    },
    "editorial": {
        "label": "Editorial motion graphics",
        "description": "Paper textures, newspaper-style layouts, recreated documents, typography, and visual annotations.",
        "look": "paper",
        "target_wpm": 145,
        "script_direction": (
            "Use precise, thoughtfully paced editorial narration. Make the sequence feel like a "
            "well-designed magazine feature: strong observations, useful context, and clean transitions."
        ),
        "visual_direction": (
            "Use paper, clippings, timelines, document recreations, typography, annotations, and "
            "clearly labelled data cards. Never present a recreated document as an authentic source."
        ),
    },
    "cinematic": {
        "label": "Cinematic storytelling",
        "description": "Image-led scenes, dramatic composition, deliberate camera movement, and atmospheric sound.",
        "look": "charcoal",
        "target_wpm": 135,
        "script_direction": (
            "Write for cinematic storytelling: sensory but factual, emotionally engaging without "
            "invented details, with deliberate reveals and a satisfying narrative arc."
        ),
        "visual_direction": (
            "Use image-led hero scenes, strong compositions, slow pushes and pulls, selective titles, "
            "and meaningful visual transitions. Keep overlays sparse so the imagery carries the story."
        ),
    },
    "sleep": {
        "label": "Facts to fall asleep to",
        "description": "Gentle narration, dark serene imagery, slow camera drift, soft ambient sound, and no startling effects.",
        "look": "night",
        "target_wpm": 110,
        "script_direction": (
            "Write calm, comforting, unhurried factual narration for a listener winding down or falling "
            "asleep. Keep facts genuinely interesting but avoid alarming, violent, graphic, shocking, "
            "or emotionally intense framing. Use soft transitions and gentle curiosity. Do not use "
            "cliffhangers, urgent hooks, exclamation marks, dramatic stakes, or calls to action. "
            "Never sacrifice factual accuracy for soothing language."
        ),
        "visual_direction": (
            "Choose serene, low-arousal imagery: night skies, oceans, forests, quiet landscapes, "
            "gentle scientific close-ups, observatories, libraries, and atmospheric archival images. "
            "No rapid cuts, flashing elements, bright warning colours, large text, counters, or dramatic "
            "stamps. Prefer one calm image with an almost imperceptible camera drift."
        ),
    },
}


def normalize_render_mode(value: str | None) -> str:
    mode = (value or "documentary").strip().lower()
    return mode if mode in RENDER_MODES else "documentary"


def style_profile(value: str | None) -> dict[str, object]:
    return STYLE_PROFILES[normalize_render_mode(value)]


def style_instructions(value: str | None, video_type: str | None = None) -> str:
    profile = style_profile(value)
    writing = str(profile["script_direction"])
    if normalize_render_mode(value) == "sleep" and video_type == "story":
        writing = (
            "Write a gentle, unhurried narrative suitable for listening while falling asleep. "
            "Keep the story coherent and interesting without urgent hooks, cliffhangers, frightening "
            "details, graphic imagery, or emotionally intense framing. Use calm transitions and "
            "sensory detail only when it is supported by the story's evidence."
        )
    return (
        f"Production style: {profile['label']}\n"
        f"Writing direction: {writing}\n"
        f"Visual direction: {profile['visual_direction']}"
    )


def cinematic_look(value: str | None) -> str:
    return str(style_profile(value)["look"])
