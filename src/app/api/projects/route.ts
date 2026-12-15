import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { createProject, listProjects } from "@/lib/repository";
import { ensureSchema } from "@/lib/db";

export const runtime = "nodejs";
const createSchema = z.object({
  prompt: z.string().trim().min(8).max(4000),
  format: z.enum(["documentary","narration","facts"]).default("documentary"),
  style: z.string().trim().min(2).max(80).default("cinematic"),
  targetMinutes: z.number().int().min(1).max(90).default(5),
});

export async function GET() {
  try {
    await ensureSchema();
    return NextResponse.json({projects:await listProjects()});
  } catch (error) {
    return NextResponse.json({error:error instanceof Error?error.message:"Could not load projects."},{status:503});
  }
}

export async function POST(request: NextRequest) {
  try {
    await ensureSchema();
    const input = createSchema.parse(await request.json());
    const id = await createProject(input);
    return NextResponse.json({id,status:"queued"}, {status:202});
  } catch (error) {
    const message = error instanceof z.ZodError ? error.issues.map((issue)=>issue.message).join("; ") : error instanceof Error ? error.message : "Could not create project.";
    return NextResponse.json({error:message},{status:400});
  }
}
