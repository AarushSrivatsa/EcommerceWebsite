# Video rendering workflows

## Active application workflow

The active FastAPI workflow has two rendering paths:

1. The legacy `image` mode calls `media.voice.build_image_video()` to make a still-image video.
2. Every production style (`documentary`, `explainer`, `motion_graphics`, `map_timeline`, `living_illustration`, `editorial`, `cinematic`, and `sleep`) calls `media.cinematic_renderer.render_cinematic_video()`.
3. The cinematic worker prepares a short-lived project under `media/cinematic_skill_runtime.py`, writes narration timing and one visual beat per paragraph, then invokes the vendored Skia renderer.
4. The renderer composites procedural scene elements (cards, labels, counters, map pins, routes, camera moves, and image treatments) at 30 fps, mixes narration with effects/ambience, and creates subtitle and credit sidecars.
5. `media.video_service.convert_into_video()` concatenates the rendered sections into the final video.

The scene renderer is procedural animation, not a text-to-video model. It animates images and vector elements with a camera, timed reveals, movement and sound design. Optional reviewed MP4 clips can be attached to individual storyboard beats; the renderer overlays each clip for that beat's narration interval and retains the app's original mixed audio. Clip generation itself remains external/provider-neutral.

## Available production styles

- `documentary` — evidence-board compositions, archival visuals, map pins/routes and source treatment.
- `explainer` — diagrams, comparisons, counters and teaching cards.
- `motion_graphics` — kinetic typography, linked diagrams, animated labels, supported counters and visual sequences.
- `map_timeline` — source-backed locations, animated map pins/routes and event markers aligned to narration.
- `living_illustration` — reusable paintings/engravings and illustrated scenes with restrained camera travel; this is not frame-by-frame character or object animation.
- Storyboard beat video — optional user-uploaded MP4 overrides for a single narration beat; clips are looped/trimmed to the beat duration, cropped to 16:9, and their audio is ignored.
- Transparent PNG overlays — attach one character sprite and one foreground cutout per beat. Character sprites float gently; foreground cutouts drift slightly. Both require transparent PNG files supplied by the creator and are composited without replacing the narration audio.
- `editorial` — paper-like layouts, document recreations, typography and annotations.
- `cinematic` — image-led scenes with slower camera movement and restrained overlays.
- `sleep` — low-arousal imagery, slow drift, reduced sound cues and an ambient bed.

Content structure (facts/story) is independent of production style. A user can write a factual explainer or a narrative documentary without changing the renderer.

## Separate Cinematic Skill integration

The vendored Cinematic Skill scripts are used by the active non-legacy rendering path. The application-generated scene program lives in `media/cinematic_skill_runtime.py`; the upstream engine, asset preparation, map, soundtrack, caption and attribution scripts live under `vendor/cinematic_skill/skills/cinematic-film/scripts`.

The skill is isolated in a short-lived subprocess so Skia rendering does not share the API's model memory. The retained scripts include:

- `engine.py` and `render.py` — procedural scene engine and video rendering.
- `get_fonts.py` and `prep_assets.py` — font and image/texture preparation.
- `make_map.py` — map assets when a scene contains locations.
- `build_sfx.py` and `mix_soundtrack.py` — sound-effect synthesis and soundtrack mixing.
- `fetch_commons.py` — Wikimedia Commons metadata, licence checks and credits.
- `burn_captions.py` and `captions.py` — subtitle generation.

## Deployment notes

Both rendering paths require FFmpeg. The procedural renderer also uses Skia via `skia-python`, NumPy and Pillow. The Docker image installs the pinned application dependencies from the root `requirements.txt`.

Before exposing the API to multiple users or the public internet, add Supabase Auth JWT verification and per-user ownership checks for projects, sections and YouTube channel operations. CORS is not authentication, and the current data model does not associate projects with authenticated users.
