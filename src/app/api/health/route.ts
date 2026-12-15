import { NextResponse } from "next/server";
import { config, missingCoreConfig } from "@/lib/config";
import { ensureSchema } from "@/lib/db";

export const runtime = "nodejs";
export async function GET() {
  const missing = missingCoreConfig();
  let database = "not_configured";
  if (config.databaseUrl) {
    try { await ensureSchema(); database = "connected"; }
    catch (error) { return NextResponse.json({status:"degraded",database:"error",message:error instanceof Error?error.message:"Database error",missing}, {status:503}); }
  }
  return NextResponse.json({
    status: missing.length ? "setup_required" : "ok",
    database,
    agents: { groq: Boolean(config.groqApiKey), research: Boolean(config.tavilyApiKey), comfyui: Boolean(config.comfyPromptNodeId && config.comfyOutputNodeId), tts: config.ttsEnabled },
    missing,
  });
}
