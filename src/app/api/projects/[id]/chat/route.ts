import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { ensureSchema } from "@/lib/db";
import { enqueueJob, getProject, setProject } from "@/lib/repository";

export const runtime = "nodejs";
const schema = z.object({instruction:z.string().trim().min(4).max(3000)});

export async function POST(request:NextRequest,context:{params:Promise<{id:string}>}) {
  try {
    await ensureSchema();
    const {id}=await context.params;
    const {instruction}=schema.parse(await request.json());
    const project=await getProject(id);
    if(!project) return NextResponse.json({error:"Project not found."},{status:404});
    if(["queued","researching","writing","directing","rendering"].includes(project.status)) {
      return NextResponse.json({error:"The current production task is still running. Wait until it finishes before requesting a revision."},{status:409});
    }
    await setProject(id,{status:"queued",stage:"revision",progress:3,message:"Revision agent is interpreting your instruction.",error:null});
    await enqueueJob(id,"revise",{instruction});
    return NextResponse.json({ok:true,status:"queued"});
  } catch(error) {
    const message=error instanceof Error?error.message:"Could not submit revision.";
    return NextResponse.json({error:message},{status:400});
  }
}
