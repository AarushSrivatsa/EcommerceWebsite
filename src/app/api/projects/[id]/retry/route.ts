import { NextResponse } from "next/server";
import { ensureSchema, getDb } from "@/lib/db";
import { enqueueJob, getProject, setProject } from "@/lib/repository";

export const runtime = "nodejs";
export async function POST(_request:Request,context:{params:Promise<{id:string}>}) {
  try {
    await ensureSchema();
    const {id}=await context.params;
    const project=await getProject(id);
    if(!project) return NextResponse.json({error:"Project not found."},{status:404});
    if(project.status!=="failed") return NextResponse.json({error:"Only failed projects can be retried."},{status:409});
    const sql=getDb();
    const [previous]=await sql`SELECT kind,payload FROM video_studio_jobs WHERE project_id=${id} AND status='failed' ORDER BY created_at DESC LIMIT 1`;
    const kind=previous?.kind ?? (project.stage==="render"?"render":project.stage==="revise"?"revise":"produce");
    const payload=(previous?.payload ?? {}) as Record<string,unknown>;
    await setProject(id,{status:"queued",message:"Retry queued from the last failed stage.",error:null});
    await enqueueJob(id,kind,payload);
    return NextResponse.json({ok:true,status:"queued"});
  } catch(error) {
    return NextResponse.json({error:error instanceof Error?error.message:"Retry failed."},{status:400});
  }
}
