import { getDb } from "./db";
import { id } from "./ids";
import type { Chapter, Project, Scene, Source, VideoFormat } from "./types";

export async function enqueueJob(projectId: string, kind: string, payload: Record<string, unknown> = {}) {
  const sql = getDb();
  await sql`
    INSERT INTO video_studio_jobs(id, project_id, kind, payload)
    VALUES (${id()}, ${projectId}, ${kind}, ${JSON.stringify(payload)}::jsonb)
  `;
}

export async function createProject(input: { prompt: string; format: VideoFormat; style: string; targetMinutes: number }) {
  const sql = getDb();
  const projectId = id();
  const title = input.prompt.trim().slice(0, 180);
  await sql.begin(async (tx) => {
    await tx`
      INSERT INTO video_studio_projects(id,title,prompt,format,style,target_minutes,status,stage,progress,message)
      VALUES (${projectId},${title},${input.prompt.trim()},${input.format},${input.style},${input.targetMinutes},'queued','researching',1,'Queued for research')
    `;
    await tx`
      INSERT INTO video_studio_jobs(id,project_id,kind,payload)
      VALUES (${id()},${projectId},'produce','{}'::jsonb)
    `;
  });
  return projectId;
}

export async function setProject(projectId: string, values: Record<string, unknown>) {
  const sql = getDb();
  const jsonFields = new Set(["research","script","storyboard","timeline"]);
  const allowed = new Set(["title","status","stage","progress","message","error","research","script","storyboard","timeline","final_video_path","captions_path","thumbnail_path"]);
  const entries = Object.entries(values).filter(([key]) => allowed.has(key));
  if (!entries.length) return;
  const params: unknown[] = [projectId];
  const assignments = entries.map(([key,value]) => {
    params.push(jsonFields.has(key) ? JSON.stringify(value ?? (key === "research" || key === "storyboard" || key === "timeline" ? [] : {})) : value);
    return key + " = $" + params.length + (jsonFields.has(key) ? "::jsonb" : "");
  });
  assignments.push("updated_at = now()");
  await sql.unsafe("UPDATE video_studio_projects SET " + assignments.join(", ") + " WHERE id = $1", params);
}

export async function replaceChapters(projectId: string, chapters: Array<{ title: string; summary: string; narration: string }>) {
  const sql = getDb();
  await sql.begin(async (tx) => {
    await tx`DELETE FROM video_studio_chapters WHERE project_id = ${projectId}`;
    for (const [index, chapter] of chapters.entries()) {
      await tx`
        INSERT INTO video_studio_chapters(id,project_id,position,title,summary,narration,status)
        VALUES (${id()},${projectId},${index + 1},${chapter.title.slice(0,180)},${chapter.summary},${chapter.narration},'draft')
      `;
    }
  });
}

export type SceneInsert = {
  id?:string; chapterPosition:number; narration:string; visualPrompt:string; motionPrompt:string;
  sceneType:string; duration:number; imagePath?:string|null; videoPath?:string|null; audioPath?:string|null;
  imageCredit?:Record<string,unknown>|null; status?:string;
};

export async function replaceScenes(projectId: string, scenes: SceneInsert[]) {
  const sql = getDb();
  await sql.begin(async (tx) => {
    await tx`DELETE FROM video_studio_scenes WHERE project_id = ${projectId}`;
    const chapters = await tx`SELECT id, position FROM video_studio_chapters WHERE project_id = ${projectId}`;
    for (const [index, scene] of scenes.entries()) {
      const chapter = chapters.find((c) => Number(c.position) === scene.chapterPosition);
      await tx`
        INSERT INTO video_studio_scenes(
          id,project_id,chapter_id,position,chapter_position,narration,visual_prompt,motion_prompt,
          scene_type,image_path,video_path,audio_path,image_credit,duration,status
        )
        VALUES (
          ${scene.id ?? id()},${projectId},${chapter?.id ?? null},${index + 1},${scene.chapterPosition},
          ${scene.narration},${scene.visualPrompt},${scene.motionPrompt},${scene.sceneType},
          ${scene.imagePath ?? null},${scene.videoPath ?? null},${scene.audioPath ?? null},
          ${scene.imageCredit ? JSON.stringify(scene.imageCredit) : null}::jsonb,${scene.duration},${scene.status ?? "planned"}
        )
      `;
    }
  });
}

export async function getProject(projectId: string): Promise<Project | null> {
  const sql = getDb();
  const [p] = await sql`SELECT * FROM video_studio_projects WHERE id = ${projectId}`;
  if (!p) return null;
  const chapters = await sql`SELECT * FROM video_studio_chapters WHERE project_id = ${projectId} ORDER BY position`;
  const scenes = await sql`SELECT * FROM video_studio_scenes WHERE project_id = ${projectId} ORDER BY position`;
  const research = (p.research ?? []) as Source[];
  return {
    id: p.id, title: p.title, prompt: p.prompt, format: p.format as VideoFormat,
    style: p.style, targetMinutes: p.target_minutes, status: p.status,
    stage: p.stage, progress: p.progress, message: p.message, error: p.error,
    research,
    chapters: chapters.map((c): Chapter => ({
      id: c.id, position: c.position, title: c.title, summary: c.summary,
      narration: c.narration, status: c.status,
    })),
    scenes: scenes.map((s): Scene => ({
      id: s.id, position: s.position, chapterId: s.chapter_id, chapterPosition: s.chapter_position,
      narration: s.narration, visualPrompt: s.visual_prompt, motionPrompt: s.motion_prompt,
      sceneType: s.scene_type, imagePath: s.image_path, videoPath: s.video_path, audioPath: s.audio_path,
      imageCredit: s.image_credit, duration: Number(s.duration), status: s.status,
    })),
    finalVideoUrl: p.final_video_path, captionsUrl: p.captions_path, thumbnailUrl: p.thumbnail_path,
    createdAt: new Date(p.created_at).toISOString(), updatedAt: new Date(p.updated_at).toISOString(),
  };
}

export async function listProjects() {
  const sql = getDb();
  const rows = await sql`
    SELECT id,title,prompt,status,stage,progress,message,updated_at
    FROM video_studio_projects ORDER BY updated_at DESC LIMIT 60
  `;
  return rows.map((p) => ({
    id: p.id, title: p.title, prompt: p.prompt, status: p.status,
    stage: p.stage, progress: p.progress, message: p.message,
    updatedAt: new Date(p.updated_at).toISOString(),
  }));
}

export async function updateSceneAsset(sceneId: string, update: { imagePath?: string; videoPath?: string; audioPath?: string; credit?: Record<string, unknown> | null; status?: string }) {
  const sql = getDb();
  await sql`
    UPDATE video_studio_scenes SET
      image_path = COALESCE(${update.imagePath ?? null}, image_path),
      video_path = COALESCE(${update.videoPath ?? null}, video_path),
      audio_path = COALESCE(${update.audioPath ?? null}, audio_path),
      image_credit = COALESCE(${update.credit ? JSON.stringify(update.credit) : null}::jsonb, image_credit),
      status = COALESCE(${update.status ?? null}, status),
      updated_at = now()
    WHERE id = ${sceneId}
  `;
}
