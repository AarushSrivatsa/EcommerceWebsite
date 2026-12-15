import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { ensureSchema, getDb } from "@/lib/db";
import { enqueueJob, setProject } from "@/lib/repository";
import { getProject } from "@/lib/repository";

export const runtime = "nodejs";
const bodySchema = z.object({stage:z.enum(["storyboard","render"])}).default({stage:"storyboard"});

export async function POST(request:NextRequest,context:{params:Promise<{id:string}>}) {
  try {
    await ensureSchema();
    const {id} = await context.params;
    const body = bodySchema.parse(await request.json().catch(()=>({})));
    const project = await getProject(id);
    if (!project) return NextResponse.json({error:"Project not found."},{status:404});
    if (project.status !== "awaiting_review") return NextResponse.json({error:"This project is not waiting for approval."},{status:409});
    await setProject(id,{status:"queued",stage:"render",progress:60,message:"Storyboard approved. Production is starting."});
    await enqueueJob(id,"render");
    return NextResponse.json({ok:true,status:"queued"});
  } catch (error) {
    const message=error instanceof Error?error.message:"Could not approve storyboard.";
    return NextResponse.json({error:message},{status:400});
  }
}
