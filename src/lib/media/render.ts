import fs from "node:fs/promises";
import path from "node:path";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";
import { config } from "../config";
import { getAssetUrl, getLocalAsset, uploadBuffer } from "../storage";
import { getDb } from "../db";

type SceneRow = {
  id:string; position:number; chapter_position:number; narration:string;
  visual_prompt:string; motion_prompt:string; scene_type:string; image_path:string|null;
  video_path:string|null; audio_path:string|null; duration:number; image_credit:Record<string,unknown>|null;
};

async function renderDataUrl(bucket: string, objectPath: string) {
  if (!config.supabaseUrl) {
    const bytes = await getLocalAsset(bucket, objectPath);
    const ext = path.extname(objectPath).toLowerCase();
    const mime = ext === ".png" ? "image/png" : ext === ".webp" ? "image/webp" : ext === ".wav" ? "audio/wav" : "image/jpeg";
    return "data:" + mime + ";base64," + bytes.toString("base64");
  }
  return await getAssetUrl(bucket, objectPath);
}

export async function renderProject(projectId: string, progress: (percent:number,message:string)=>Promise<void>) {
  const sql = getDb();
  const rows = await sql.unsafe<SceneRow[]>("SELECT * FROM video_studio_scenes WHERE project_id = $1 ORDER BY position", [projectId]);
  if (!rows.length) throw new Error("There are no scenes to render.");
  const chapters = await sql.unsafe<{position:number;title:string}[]>("SELECT position,title FROM video_studio_chapters WHERE project_id = $1 ORDER BY position", [projectId]);
  const chapterNames = new Map(chapters.map((c)=>[Number(c.position), String(c.title)]));
  const inputScenes = [];
  for (const [index, scene] of rows.entries()) {
    await progress(72 + Math.round((index / rows.length) * 12), "Preparing visual " + (index + 1) + " of " + rows.length);
    let imageUrl: string | null = null;
    let audioUrl: string | null = null;
    if (scene.image_path) imageUrl = await renderDataUrl(config.imagesBucket, scene.image_path);
    if (scene.audio_path) audioUrl = await renderDataUrl(config.audiosBucket, scene.audio_path);
    inputScenes.push({
      id: scene.id, title: chapterNames.get(scene.chapter_position) ?? "",
      caption: scene.narration, visualPrompt: scene.visual_prompt,
      motionPrompt: scene.motion_prompt, imageUrl, audioUrl,
      durationSeconds: Math.max(4, Number(scene.duration) || 6),
      seed: index + 1, style: "cinematic",
    });
  }

  await fs.mkdir(config.outputDir, { recursive: true });
  const projectDir = path.join(config.outputDir, projectId);
  await fs.mkdir(projectDir, { recursive: true });
  const outputPath = path.join(projectDir, "master.mp4");
  await progress(85, "Rendering the film with Three.js motion layers");
  const serveUrl = await bundle({
    entryPoint: path.resolve(process.cwd(), "src/remotion/index.tsx"),
    webpackOverride: (webpackConfig) => webpackConfig,
  });
  const inputProps = { scenes: inputScenes, width: config.width, height: config.height, fps: config.fps };
  const browserExecutable = process.env.CHROME_BIN || undefined;
  const chromiumOptions = { disableWebSecurity: true, gl: "angle" as const };
  const composition = await selectComposition({
    serveUrl, id: "StillroomVideo", inputProps, browserExecutable, chromiumOptions,
  });
  await renderMedia({
    composition, serveUrl, codec: "h264", outputLocation: outputPath,
    inputProps, concurrency: 1, pixelFormat: "yuv420p",
    browserExecutable, chromiumOptions,
    licenseKey: process.env.REMOTION_LICENSE_KEY || "free-license",
    onProgress: ({ progress: pct }) => {
      void progress(85 + Math.floor(pct * 12), "Rendering frames · " + Math.floor(pct * 100) + "%");
    },
  });

  const output = await fs.readFile(outputPath);
  const videoPath = projectId + "/master.mp4";
  await uploadBuffer(config.videosBucket, videoPath, output, "video/mp4");

  const captions = inputScenes.map((scene, index) => {
    const start = inputScenes.slice(0,index).reduce((sum,s)=>sum+s.durationSeconds,0);
    const end = start + scene.durationSeconds;
    const stamp = (seconds:number) => {
      const h = Math.floor(seconds/3600), m = Math.floor((seconds%3600)/60), s = Math.floor(seconds%60), ms = Math.floor((seconds%1)*1000);
      return String(h).padStart(2,"0") + ":" + String(m).padStart(2,"0") + ":" + String(s).padStart(2,"0") + "," + String(ms).padStart(3,"0");
    };
    return (index+1) + "\n" + stamp(start) + " --> " + stamp(end) + "\n" + scene.caption + "\n";
  }).join("\n");
  const captionPath = projectId + "/captions.srt";
  await uploadBuffer(config.videosBucket, captionPath, Buffer.from(captions,"utf8"), "application/x-subrip");

  await progress(99, "Uploading preview and caption files");
  await sql.unsafe(
    "UPDATE video_studio_projects SET final_video_path = $1, captions_path = $2, timeline = $3::jsonb, updated_at = now() WHERE id = $4",
    [videoPath, captionPath, JSON.stringify(inputScenes), projectId],
  );
  return { videoPath, captionPath, outputPath };
}
