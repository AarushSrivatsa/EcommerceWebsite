# Stillroom — AI-assisted video production studio

Stillroom turns a topic into a researched, narrated, illustrated and assembled video. The creator makes the editorial decisions; the studio handles production.

## Human-in-the-loop, not human-as-editor

The workflow has four approvals:

1. **Outline:** approve the angle and chapter plan.
2. **Script:** review the complete narration and its source links; edit words only if needed.
3. **Visual direction:** inspect a read-only preview of the automatically directed scenes. Approve once; there is no timeline or animation editor.
4. **Final cut:** watch the finished film and approve the production pack.

After the visual-direction approval, the application automatically sources reusable images, creates scene compositions and motion, synthesizes narration, builds an ambience bed, renders each scene, stitches the film, writes captions, creates a thumbnail and prepares upload metadata. No external editor is required.

## Stack

- FastAPI application and a single persisted Postgres job queue.
- Groq agent calls for research planning, film outline, chapter writing, scene direction and publishing metadata.
- Tavily research where configured, with a Wikipedia fallback.
- Wikimedia Commons for reusable visual assets with attribution metadata.
- Phonon 31M Q8 for local narration generation.
- Pillow + FFmpeg for automatically composed scenes, gentle camera motion, audio mixing, captions and final assembly.
- Supabase Storage for durable images, narration, scene videos, final films, captions and thumbnails.

## Render free-tier design

- One Uvicorn worker and one sequential job worker.
- One scene rendered at a time; one FFmpeg encoder thread.
- Short TTS windows (180 characters) instead of full-script audio arrays.
- A small scratch directory under /tmp. Only small temporary scene files are held locally.
- Rendered scene clips are uploaded immediately to storage. Final assembly streams scene objects from the existing video bucket.
- Postgres stores jobs and stage state. If the free service restarts, processing jobs and scenes are returned to a retryable state at startup.
- The browser polls while work is active, keeping the web service receiving requests during a long production. If the tab is closed and the free instance suspends, reopen the project and retry the interrupted stage.

Free-tier CPU/RAM and execution time still limit long films. The pipeline is sequential and resumable; very long 60–120 minute videos may need multiple resumptions and should be split into separate episodes when practical.

## Environment variables

Keep these existing Render variables and their values:

- DATABASE_URL
- GROQ_API_KEY
- SUPABASE_URL
- SUPABASE_SERVICE_KEY
- TAVILY_API_KEY (optional; Wikipedia is the fallback)

Optional settings have defaults in config.py. The default storage buckets are images, audios and videos.

## Data reset and storage preservation

The startup migration creates a dedicated studio schema and drops the former application's owned tables (states, sections, research_chunks and youtube_channels) once. This clears the old projects and rows while leaving Postgres extensions, unrelated database tables, and all Supabase buckets and objects untouched. Existing bucket names are reused; buckets are neither deleted nor recreated.

## Local development

1. Set the five environment variables above in a local .env file.
2. Install FFmpeg and the Python dependencies.
3. Run `pip install -r requirements.txt`.
4. Run `uvicorn app:app --reload`.
5. Open http://localhost:8000.

The Docker image pre-downloads the Phonon Q8 model at build time to avoid a model download on the first scene render.
