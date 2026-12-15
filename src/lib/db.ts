import postgres, { type Sql } from "postgres";
import { config } from "./config";

declare global {
  // eslint-disable-next-line no-var
  var __stillroomSql: Sql | undefined;
  // eslint-disable-next-line no-var
  var __stillroomSchemaReady: Promise<void> | undefined;
}

export function getDb(): Sql {
  if (!config.databaseUrl) throw new Error("DATABASE_URL is not configured.");
  if (!globalThis.__stillroomSql) {
    globalThis.__stillroomSql = postgres(config.databaseUrl, {
      max: 5,
      idle_timeout: 20,
      connect_timeout: 15,
      ssl: "require",
      prepare: false,
      onnotice: () => undefined,
    });
  }
  return globalThis.__stillroomSql;
}

export async function ensureSchema() {
  if (!config.databaseUrl) return;
  if (globalThis.__stillroomSchemaReady) return globalThis.__stillroomSchemaReady;

  globalThis.__stillroomSchemaReady = (async () => {
    const sql = getDb();
    await sql.begin(async (tx) => {
      await tx.unsafe(`
        CREATE TABLE IF NOT EXISTS video_studio_migrations (
          version text PRIMARY KEY,
          applied_at timestamptz NOT NULL DEFAULT now()
        )
      `);
      const [done] = await tx`SELECT version FROM video_studio_migrations WHERE version = 'v1_initial_reset'`;
      if (!done) {
        // The owner explicitly authorized replacing the previous app. Only its known
        // application tables are removed; unrelated database objects and Supabase
        // Storage buckets/objects are intentionally preserved.
        await tx.unsafe(`
          DROP TABLE IF EXISTS
            studio_jobs, studio_sources, studio_scenes, studio_chapters,
            studio_projects, studio_schema_migrations,
            youtube_channels, research_chunks, sections, states
          CASCADE
        `);
        await tx`
          INSERT INTO video_studio_migrations(version) VALUES ('v1_initial_reset')
          ON CONFLICT DO NOTHING
        `;
      }
      await tx.unsafe(`
        CREATE TABLE IF NOT EXISTS video_studio_projects (
          id text PRIMARY KEY,
          title text NOT NULL,
          prompt text NOT NULL,
          format text NOT NULL DEFAULT 'documentary',
          style text NOT NULL DEFAULT 'cinematic',
          target_minutes integer NOT NULL DEFAULT 5,
          status text NOT NULL DEFAULT 'queued',
          stage text NOT NULL DEFAULT 'queued',
          progress integer NOT NULL DEFAULT 0,
          message text NOT NULL DEFAULT 'Queued',
          error text,
          research jsonb NOT NULL DEFAULT '[]'::jsonb,
          script jsonb NOT NULL DEFAULT '{}'::jsonb,
          storyboard jsonb NOT NULL DEFAULT '[]'::jsonb,
          timeline jsonb NOT NULL DEFAULT '[]'::jsonb,
          final_video_path text,
          captions_path text,
          thumbnail_path text,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS video_studio_chapters (
          id text PRIMARY KEY,
          project_id text NOT NULL REFERENCES video_studio_projects(id) ON DELETE CASCADE,
          position integer NOT NULL,
          title text NOT NULL,
          summary text NOT NULL DEFAULT '',
          narration text NOT NULL DEFAULT '',
          status text NOT NULL DEFAULT 'draft',
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE(project_id, position)
        );
        CREATE TABLE IF NOT EXISTS video_studio_scenes (
          id text PRIMARY KEY,
          project_id text NOT NULL REFERENCES video_studio_projects(id) ON DELETE CASCADE,
          chapter_id text REFERENCES video_studio_chapters(id) ON DELETE SET NULL,
          position integer NOT NULL,
          chapter_position integer NOT NULL DEFAULT 1,
          narration text NOT NULL DEFAULT '',
          visual_prompt text NOT NULL DEFAULT '',
          motion_prompt text NOT NULL DEFAULT '',
          scene_type text NOT NULL DEFAULT 'image',
          image_path text,
          video_path text,
          audio_path text,
          image_credit jsonb,
          duration numeric NOT NULL DEFAULT 6,
          status text NOT NULL DEFAULT 'planned',
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE(project_id, position)
        );
        CREATE TABLE IF NOT EXISTS video_studio_jobs (
          id text PRIMARY KEY,
          project_id text NOT NULL REFERENCES video_studio_projects(id) ON DELETE CASCADE,
          kind text NOT NULL,
          payload jsonb NOT NULL DEFAULT '{}'::jsonb,
          status text NOT NULL DEFAULT 'queued',
          attempts integer NOT NULL DEFAULT 0,
          error text,
          created_at timestamptz NOT NULL DEFAULT now(),
          started_at timestamptz,
          finished_at timestamptz
        );
        CREATE INDEX IF NOT EXISTS video_studio_jobs_queue_idx
          ON video_studio_jobs(status, created_at);
        CREATE INDEX IF NOT EXISTS video_studio_scenes_project_idx
          ON video_studio_scenes(project_id, position);
      `);
    });
  })().catch((error) => {
    globalThis.__stillroomSchemaReady = undefined;
    throw error;
  });
  return globalThis.__stillroomSchemaReady;
}
