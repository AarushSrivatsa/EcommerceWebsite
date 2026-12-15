import { ensureSchema } from "./lib/db";
import { startWorker } from "./lib/worker";

export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  if (process.env.VIDEO_WORKER_ENABLED === "false") return;
  if (!process.env.DATABASE_URL) return;
  await ensureSchema();
  startWorker();
}
