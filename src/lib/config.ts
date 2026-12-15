import path from "node:path";

export const config = {
  databaseUrl: process.env.DATABASE_URL ?? "",
  groqApiKey: process.env.GROQ_API_KEY ?? "",
  groqModel: process.env.GROQ_MODEL ?? "llama-3.3-70b-versatile",
  tavilyApiKey: process.env.TAVILY_API_KEY ?? "",
  supabaseUrl: (process.env.SUPABASE_URL ?? "").replace(/\/$/, ""),
  supabaseServiceKey: process.env.SUPABASE_SERVICE_KEY ?? "",
  imagesBucket: process.env.IMAGES_BUCKET ?? "images",
  videosBucket: process.env.VIDEOS_BUCKET ?? "videos",
  audiosBucket: process.env.AUDIOS_BUCKET ?? "audios",
  bucketsPublic: (process.env.SUPABASE_BUCKETS_PUBLIC ?? "true").toLowerCase() === "true",
  signedUrlSeconds: Number(process.env.SIGNED_URL_SECONDS ?? 3600),
  comfyBaseUrl: (process.env.COMFYUI_BASE_URL ?? "http://127.0.0.1:8188").replace(/\/$/, ""),
  comfyWorkflowPath: process.env.COMFYUI_WORKFLOW_PATH ?? "workflows/image-api.json",
  comfyPromptNodeId: process.env.COMFYUI_PROMPT_NODE_ID ?? "",
  comfyPromptField: process.env.COMFYUI_PROMPT_FIELD ?? "text",
  comfyOutputNodeId: process.env.COMFYUI_OUTPUT_NODE_ID ?? "",
  ttsEnabled: process.env.GROQ_TTS_ENABLED === "true",
  ttsModel: process.env.GROQ_TTS_MODEL ?? "canopylabs/orpheus-v1-english",
  ttsVoice: process.env.GROQ_TTS_VOICE ?? "troy",
  workerEnabled: process.env.VIDEO_WORKER_ENABLED !== "false",
  outputDir: path.resolve(process.env.OUTPUT_DIR ?? "./renders"),
  width: Number(process.env.VIDEO_WIDTH ?? 1280),
  height: Number(process.env.VIDEO_HEIGHT ?? 720),
  fps: Number(process.env.VIDEO_FPS ?? 24),
};

export function missingCoreConfig() {
  return [
    ["DATABASE_URL", config.databaseUrl],
    ["GROQ_API_KEY", config.groqApiKey],
    ["SUPABASE_URL", config.supabaseUrl],
    ["SUPABASE_SERVICE_KEY", config.supabaseServiceKey],
  ].filter(([, value]) => !value).map(([key]) => key as string);
}
