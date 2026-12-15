import { NextResponse } from "next/server";
import { ensureSchema } from "@/lib/db";
import { getProject } from "@/lib/repository";
import { getAssetUrl } from "@/lib/storage";
import { config } from "@/lib/config";

export const runtime = "nodejs";
export async function GET(_request: Request, context: {params:Promise<{id:string}>}) {
  try {
    await ensureSchema();
    const {id} = await context.params;
    const project = await getProject(id);
    if (!project) return NextResponse.json({error:"Project not found."},{status:404});
    const [finalVideoUrl,captionsUrl,scenes] = await Promise.all([
      getAssetUrl(config.videosBucket,project.finalVideoUrl),
      getAssetUrl(config.videosBucket,project.captionsUrl),
      Promise.all(project.scenes.map(async (scene)=>({
        ...scene,
        imageUrl:await getAssetUrl(config.imagesBucket,scene.imagePath),
        videoUrl:await getAssetUrl(config.videosBucket,scene.videoPath),
        audioUrl:await getAssetUrl(config.audiosBucket,scene.audioPath),
      }))),
    ]);
    return NextResponse.json({...project,finalVideoUrl,captionsUrl,scenes});
  } catch (error) {
    return NextResponse.json({error:error instanceof Error?error.message:"Could not load project."},{status:503});
  }
}
