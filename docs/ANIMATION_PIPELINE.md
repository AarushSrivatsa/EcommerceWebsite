# Animation implementation roadmap

This project already has a procedural renderer. The goal is to grow it into a human-reviewed video-production workspace, not to automatically publish interchangeable AI clips.

## Capability map

| Animation approach | Current state | Planned next step |
|---|---|---|
| Motion graphics and kinetic typography | **Available** as the `motion_graphics` production style. It uses the Skia engine's timed text, cards, counters, lines, map elements and camera movement. | Add richer reusable diagram primitives and preview controls. |
| Animated maps and timelines | **Available** as the `map_timeline` production style, alongside existing map support in documentary/explainer scenes. It uses source-backed place names, animated pins/routes and narration-aligned event markers. Dates are shown only when explicitly supported. | Add route chapters and stronger source/date validation. |
| Animated illustrations / parallax | **Living illustrations and 2D foreground parallax are available.** Upload a transparent foreground PNG for a beat; it drifts independently over the rendered background. The layers are creator-prepared rather than automatically segmented. | Add multiple depth planes and AI-assisted subject separation; retain a reduced-motion option. |
| Character-led 2D scenes | **Character sprite overlays are available**: attach a transparent PNG to a beat, reuse the same sprite across beats, and the renderer gives it a timed entrance and subtle floating motion. This is 2D sprite animation, not rigging or lip-sync. | Add a project-level character library, pose variants and optional mouth/face states. |
| AI-generated cinematic video | **Provider-neutral clip import is available**: generate a short MP4 in an external tool, upload it to the matching storyboard beat, preview/replace/remove it, and composite it over that beat's narration interval. Clip audio is ignored; the app narration remains. | Optional provider adapters can automate generation later; retain user approval, provider cost controls and provenance. |
| Ambient / sleep visuals | **Available** through the `sleep` style's low-arousal camera drift and ambient audio bed; imported MP4 clips can add gentle moving visuals to individual beats. | Add explicit seamless-loop validation and cross-beat ambient continuity. |

## Storage and database compatibility

Animation assets reuse the application's existing Supabase Storage buckets: user MP4 clips are stored in the existing videos bucket, and transparent PNG overlays are stored in the existing images bucket. No new bucket or storage setup is required.

Beat asset paths and provenance are stored as optional keys inside the existing `sections.visual_plan` JSONB value. This feature adds no database columns and requires no migration. The FastAPI lifespan calls `initialize_database()` before serving traffic; that startup routine creates missing tables and synchronizes missing model columns for future schema additions.

## Build order

1. **Motion graphics** — first-class style and a reusable procedural visual language.
2. **Maps and timelines** — strengthen the existing geographic primitives and add event chronology.
3. **Illustration and parallax** — transparent foreground layers are available; expand to multiple independently moving depth planes.
4. **Character scenes** — transparent reusable sprite overlays are available; expand to pose variants and optional face states.
5. **Generated video clips** — reviewed clip imports are available; optional provider integration can automate generation later.
6. **Ambient loops** — extend the sleep renderer with seamless, non-distracting motion.

## Human-in-the-loop gates

- The creator approves the outline/script before rendering.
- Factual numbers, locations, dates and map routes must be grounded in the research material.
- The creator reviews each storyboard beat and can replace an asset.
- Character/foreground overlays must be transparent PNGs prepared or approved by the creator; the renderer does not segment subjects automatically.
- Generated video clips are optional inputs, not a mandatory dependency; review them for visual errors, licence terms and consistency.
- The final cut, captions, sources and credits are reviewed before upload.

## Guardrails

- Keep procedural animation deterministic and testable.
- Never use a generated visual as proof of a factual claim.
- Retain the source, licence and credit metadata for reusable assets.
- Do not silently fall back to the same stock scene for every paragraph.
- Avoid mass-producing near-identical scripts or templates; the visual plan must follow the specific narration.
- Sleep content should keep its low-stimulation pacing and should not inherit kinetic typography or startling effects.
