# Stillroom — Agentic Video Studio

Stillroom turns any topic or narration brief into an editable video project. The app is Next.js + TypeScript; LangChain.js and LangGraph.js coordinate specialist agents; Three.js and Remotion create animated scenes; FFmpeg/Remotion render MP4; Postgres stores projects and jobs; Supabase Storage stores media.

## Existing deployment configuration

The app reuses the five environment variables already present on the Render service:

- DATABASE_URL
- GROQ_API_KEY
- SUPABASE_URL
- SUPABASE_SERVICE_KEY
- TAVILY_API_KEY

The code does not contain secret values. The new migration removes the previous app's known application tables and creates `video_studio_*` tables. It leaves unrelated Postgres objects and all Supabase Storage buckets/objects intact.

## Render + local PC worker

Render Free hosts the Next.js dashboard and API. It does **not** run the media worker because Chromium/Three.js video rendering is too heavy for the free instance.

The local app on your Windows PC runs the worker and shares the same Postgres queue and Supabase Storage. This means you can create a project from the hosted Render website and let your PC pick up the job, generate media, render the MP4 and upload the result. Keep the local app running while jobs are processing.

1. Copy `.env.example` to `.env.local`.
2. Copy the five existing secret values from the Render Dashboard (Second Account → `kukkapet king ghidorah` → Environment) into `.env.local`. Do not commit `.env.local`.
3. Install Node.js 22 and FFmpeg. Ensure `ffmpeg` is on PATH.
4. Run `npm install`.
5. Run `npm run dev` and leave it running. The local worker starts automatically because `VIDEO_WORKER_ENABLED=true`.
6. Use either the local app at http://localhost:3000 or the hosted Render URL. Both use the same project database when configured with the same credentials.

To run only the hosted UI, leave the Docker worker disabled. The hosted UI can enqueue jobs, but a local worker must be online to process them.

## Agents and production

The first integrated production flow has a research agent, content/script agent, fact-check step, director/storyboard agent, a deterministic Three.js scene specialist, a visual generation agent, an audio/TTS agent and a revision agent. LangGraph coordinates research → script → verification → direction. The worker executes media tasks sequentially.

- Tavily research is used when configured; Wikipedia is the fallback.
- Wikimedia Commons is the default reusable visual source and attribution is stored with each scene.
- Configure a local ComfyUI API workflow for AI-generated images. The Visual Agent submits the workflow and polls for the generated image.
- Three.js adds procedural 3D geometry, particles, lighting and camera motion to every rendered scene; Remotion composes scene visuals, captions and optional narration into MP4.
- Groq Orpheus TTS is supported but usage-billed. It is off by default. Set `GROQ_TTS_ENABLED=true` locally only when you want to incur the current provider charges.
- If TTS is off, the film still renders with on-screen narration captions but no spoken voice track.

## Editing

Every project stores chapters, scenes, media references and a timeline separately. Use the project chat to request a revision, such as “rewrite chapter 2 and make its visuals more cinematic”. The Revision Agent targets the changed chapter; unaffected scene IDs and already-generated media are retained.

## Preview and export

The storyboard can be previewed in the embedded Remotion Player. After approval, the worker generates missing visuals/audio, renders the master MP4 and uploads it to the existing Supabase video bucket. The final video and SRT captions are previewable/downloadable in the project.

## Remotion licensing

Remotion has a license policy. The worker uses the free-license setting for eligible personal/non-commercial use. Review https://www.remotion.dev/license before using it commercially or in an organization; configure `REMOTION_LICENSE_KEY` when required.

## Notes

- Rendering is sequential at 1280×720, 24 FPS by default to fit the laptop.
- ComfyUI at `127.0.0.1:8188` works for the local worker. A remote Render service cannot access your PC's localhost.
- Generated image/video services may have their own quotas or costs. The local orchestration and editing code is open-source and has no separate license fee beyond third-party provider/model terms.
