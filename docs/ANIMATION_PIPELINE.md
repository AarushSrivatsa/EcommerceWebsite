# Animation implementation roadmap

This project already has a procedural renderer. The goal is to grow it into a human-reviewed video-production workspace, not to automatically publish interchangeable AI clips.

## Capability map

| Animation approach | Current state | Planned next step |
|---|---|---|
| Motion graphics and kinetic typography | **Available** as the `motion_graphics` production style. It uses the Skia engine's timed text, cards, counters, lines, map elements and camera movement. | Add richer reusable diagram primitives and preview controls. |
| Animated maps and timelines | **Available** as the `map_timeline` production style, alongside existing map support in documentary/explainer scenes. It uses source-backed place names, animated pins/routes and narration-aligned event markers. Dates are shown only when explicitly supported. | Add route chapters and stronger source/date validation. |
| Animated illustrations / parallax | **Living illustrations is available** for reusable paintings, engravings and illustrated scenes, with restrained camera travel. True multi-plane parallax still needs separate foreground/background layers. | Add a layered-image upload workflow and depth-aware movement; keep a reduced-motion option. |
| Character-led 2D scenes | Not yet a dedicated animation system. A character image can be used as an ordinary visual asset, but there is no rig, lip-sync or character-consistency system. | Add a reusable character sheet and limited pose/face library before attempting automated rigging. |
| AI-generated cinematic video | **Provider-neutral clip import is available**: generate a short MP4 in an external tool, upload it to the matching storyboard beat, preview/replace/remove it, and composite it over that beat's narration interval. Clip audio is ignored; the app narration remains. | Optional provider adapters can automate generation later; retain user approval, provider cost controls and provenance. |
| Ambient / sleep visuals | The `sleep` style already has low-arousal camera drift, fewer cues and an ambient audio bed. | Add optional seamless ambient loops and scene continuity checks. |

## Build order

1. **Motion graphics** — first-class style and a reusable procedural visual language.
2. **Maps and timelines** — strengthen the existing geographic primitives and add event chronology.
3. **Illustration and parallax** — layered image composition with controlled camera depth.
4. **Character scenes** — reusable character assets and limited repeatable actions.
5. **Generated video clips** — reviewed clip imports are available; optional provider integration can automate generation later.
6. **Ambient loops** — extend the sleep renderer with seamless, non-distracting motion.

## Human-in-the-loop gates

- The creator approves the outline/script before rendering.
- Factual numbers, locations, dates and map routes must be grounded in the research material.
- The creator reviews each storyboard beat and can replace an asset.
- Generated video clips are optional inputs, not a mandatory dependency; review them for visual errors, licence terms and consistency.
- The final cut, captions, sources and credits are reviewed before upload.

## Guardrails

- Keep procedural animation deterministic and testable.
- Never use a generated visual as proof of a factual claim.
- Retain the source, licence and credit metadata for reusable assets.
- Do not silently fall back to the same stock scene for every paragraph.
- Avoid mass-producing near-identical scripts or templates; the visual plan must follow the specific narration.
- Sleep content should keep its low-stimulation pacing and should not inherit kinetic typography or startling effects.
