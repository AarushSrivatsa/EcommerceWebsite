import { getDb, ensureSchema } from "./db";
import { getProject, setProject, updateSceneAsset, replaceScenes, replaceChapters, type SceneInsert } from "./repository";
import { produceProject, directorAgent, threeAgent } from "./production";
import { RevisionAgent } from "./agents/revision";
import { VisualGenerationAgent } from "./agents/visual";
import { AudioAgent } from "./agents/audio";
import { renderProject } from "./media/render";
import { config } from "./config";
import type { DraftChapter } from "./types";

declare global {
  // eslint-disable-next-line no-var
  var __stillroomWorkerStarted: boolean | undefined;
}
let stopping = false;
const revisionAgent = new RevisionAgent();
const visualAgent = new VisualGenerationAgent();
const audioAgent = new AudioAgent();
const sleep = (ms:number) => new Promise((resolve)=>setTimeout(resolve,ms));

async function claimJob() {
  const sql = getDb();
  const [job] = await sql.unsafe(
    `WITH candidate AS (
      SELECT id FROM video_studio_jobs
      WHERE status = 'queued'
      ORDER BY created_at
      FOR UPDATE SKIP LOCKED LIMIT 1
    )
    UPDATE video_studio_jobs AS j
    SET status = 'processing', attempts = j.attempts + 1, started_at = now(), error = NULL
    FROM candidate
    WHERE j.id = candidate.id
    RETURNING j.*`,
    [],
  );
  return job as { id:string; project_id:string; kind:string; payload:Record<string,unknown>; attempts:number } | undefined;
}

async function processProduction(projectId: string) {
  const project = await getProject(projectId);
  if (!project) throw new Error("Project not found.");
  await setProject(projectId,{status:"researching",stage:"research",progress:5,message:"Research agent is gathering sources.",error:null});
  const state = await produceProject({
    prompt: project.prompt, format: project.format, style: project.style, targetMinutes: project.targetMinutes,
  });
  const chapters = state.chapters as DraftChapter[];
  const scenes = state.scenes as Array<{
    chapterPosition:number;narration:string;visualPrompt:string;motionPrompt:string;sceneType:string;duration:number;
  }>;
  if (!chapters.length || !scenes.length) throw new Error("The agents returned an empty script or storyboard.");

  // Persist the entire storyboard before publishing the review state. The UI must never
  // see "awaiting review" while chapter/scene rows are still being written.
  await replaceChapters(projectId,chapters);
  await replaceScenes(projectId,scenes);
  await setProject(projectId,{
    title: String((state.verification as {title?:string})?.title || project.title).slice(0,180),
    status:"awaiting_review", stage:"storyboard", progress:58,
    message:"Script and storyboard are ready. Review the chapters and scenes, then approve production.",
    research:state.sources, script:state.verification, storyboard:scenes, error:null,
  });
}

async function processRevision(projectId: string, instruction: string) {
  const project = await getProject(projectId);
  if (!project) throw new Error("Project not found.");
  const changed = await revisionAgent.revise(project.chapters,instruction);
  const sql = getDb();
  const changedPositions = new Set(changed.map((chapter)=>chapter.position));
  const kept: SceneInsert[] = project.scenes.filter((scene)=>!changedPositions.has(scene.chapterPosition)).map((scene)=>({
    id:scene.id,chapterPosition:scene.chapterPosition,narration:scene.narration,visualPrompt:scene.visualPrompt,
    motionPrompt:scene.motionPrompt,sceneType:scene.sceneType,duration:scene.duration,
    imagePath:scene.imagePath,videoPath:scene.videoPath,audioPath:scene.audioPath,imageCredit:scene.imageCredit,status:scene.status,
  }));
  const replacementScenes: SceneInsert[] = [];
  for (const chapter of changed) {
    const existing = project.chapters.find((item)=>item.position===chapter.position);
    if (!existing) continue;
    await sql`
      UPDATE video_studio_chapters
      SET title = ${chapter.title.slice(0,180)}, summary = ${chapter.summary},
          narration = ${chapter.narration}, status = 'revised', updated_at = now()
      WHERE id = ${existing.id}
    `;
    const scenes = await directorAgent.storyboard([chapter],project.style);
    for (const scene of scenes) {
      const spec = threeAgent.createSceneSpec(scene,project.style,scene.chapterPosition);
      replacementScenes.push({
        ...scene, chapterPosition:chapter.position,
        visualPrompt:scene.visualPrompt + " [visual seed " + spec.seed + "]",
      });
    }
  }
  const combined=[...kept,...replacementScenes].sort((a,b)=>a.chapterPosition-b.chapterPosition);
  await replaceScenes(projectId,combined);
  await setProject(projectId,{
    status:"awaiting_review", stage:"revision", progress:60,
    message:"Your requested changes are ready for review. Only affected chapters were rewritten and re-directed.",
    final_video_path:null, captions_path:null, error:null,
  });
}

async function processRender(projectId: string) {
  const project = await getProject(projectId);
  if (!project) throw new Error("Project not found.");
  const sql = getDb();
  const scenes = await sql`SELECT * FROM video_studio_scenes WHERE project_id = ${projectId} ORDER BY position`;
  if (!scenes.length) throw new Error("No storyboard scenes to render.");

  for (const [index,scene] of scenes.entries()) {
    if (scene.scene_type !== "three" && !scene.image_path) {
      await setProject(projectId,{status:"rendering",stage:"visuals",progress:60+Math.floor(index/scenes.length*9),message:"Generating visual " + (index+1) + " of " + scenes.length});
      const visual = await visualAgent.generateImage(scene.visual_prompt,projectId,scene.id);
      await updateSceneAsset(scene.id,{imagePath:visual.path,credit:visual.credit,status:"visual_ready"});
    }
    if (config.ttsEnabled && !scene.audio_path) {
      await setProject(projectId,{status:"rendering",stage:"audio",progress:69+Math.floor(index/scenes.length*3),message:"Generating narration " + (index+1) + " of " + scenes.length});
      const audioPath = await audioAgent.narrate(scene.narration,projectId,scene.id);
      if (audioPath) await updateSceneAsset(scene.id,{audioPath,status:"audio_ready"});
    }
  }

  await setProject(projectId,{status:"rendering",stage:"render",progress:72,message:"Composing scenes and rendering the MP4 preview."});
  const result = await renderProject(projectId,async(percent,message)=>{
    await setProject(projectId,{status:"rendering",stage:"render",progress:percent,message});
  });
  await setProject(projectId,{
    status:"complete",stage:"complete",progress:100,
    message:"Your video is ready to preview and download.",
    final_video_path:result.videoPath,captions_path:result.captionPath,error:null,
  });
}

async function processJob(job: {id:string;project_id:string;kind:string;payload:Record<string,unknown>}) {
  const sql = getDb();
  try {
    if (job.kind === "produce") await processProduction(job.project_id);
    else if (job.kind === "revise") await processRevision(job.project_id,String(job.payload?.instruction ?? ""));
    else if (job.kind === "render") await processRender(job.project_id);
    else throw new Error("Unknown job type: " + job.kind);
    await sql`UPDATE video_studio_jobs SET status = 'complete', finished_at = now() WHERE id = ${job.id}`;
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    await sql`UPDATE video_studio_jobs SET status = 'failed', error = ${message}, finished_at = now() WHERE id = ${job.id}`;
    await setProject(job.project_id,{status:"failed",stage:job.kind, message:"Production paused because a task failed. Retry is available.",error:message});
    console.error("[Stillroom worker]",job.kind,job.project_id,error);
  }
}

async function workerLoop() {
  while (!stopping) {
    try {
      const job = await claimJob();
      if (!job) { await sleep(1800); continue; }
      await processJob(job);
    } catch (error) {
      console.error("[Stillroom worker loop]",error);
      await sleep(4000);
    }
  }
}

export function startWorker() {
  if (globalThis.__stillroomWorkerStarted || !config.workerEnabled || !config.databaseUrl) return;
  globalThis.__stillroomWorkerStarted = true;
  stopping = false;
  void ensureSchema().then(()=>workerLoop()).catch((error)=>{
    console.error("[Stillroom worker] Could not initialize:",error);
    globalThis.__stillroomWorkerStarted = false;
  });
}
