import path from "node:path";
import fs from "node:fs/promises";
import { config } from "./config";

function safeObjectPath(value: string) {
  return value.split("/").map((part) => encodeURIComponent(part)).join("/");
}

export async function uploadBuffer(bucket: string, objectPath: string, data: Buffer, contentType: string) {
  if (!config.supabaseUrl || !config.supabaseServiceKey) {
    const local = path.join(config.outputDir, "storage", bucket, objectPath);
    await fs.mkdir(path.dirname(local), { recursive: true });
    await fs.writeFile(local, data);
    return objectPath;
  }
  const response = await fetch(`${config.supabaseUrl}/storage/v1/object/${bucket}/${safeObjectPath(objectPath)}`, {
    method: "POST",
    headers: {
      apikey: config.supabaseServiceKey,
      Authorization: `Bearer ${config.supabaseServiceKey}`,
      "Content-Type": contentType,
      "x-upsert": "true",
    },
    body: new Uint8Array(data),
    signal: AbortSignal.timeout(180_000),
  });
  if (!response.ok) throw new Error(`Supabase upload failed (${response.status}): ${(await response.text()).slice(0, 500)}`);
  return objectPath;
}

export async function getAssetUrl(bucket: string, objectPath?: string | null) {
  if (!objectPath) return null;
  if (!config.supabaseUrl || !config.supabaseServiceKey) {
    return `/api/local-assets/${encodeURIComponent(bucket)}/${objectPath.split("/").map(encodeURIComponent).join("/")}`;
  }
  if (config.bucketsPublic) {
    return `${config.supabaseUrl}/storage/v1/object/public/${bucket}/${safeObjectPath(objectPath)}`;
  }
  const response = await fetch(`${config.supabaseUrl}/storage/v1/object/sign/${bucket}/${safeObjectPath(objectPath)}`, {
    method: "POST",
    headers: { apikey: config.supabaseServiceKey, Authorization: `Bearer ${config.supabaseServiceKey}`, "Content-Type": "application/json" },
    body: JSON.stringify({ expiresIn: config.signedUrlSeconds }),
  });
  if (!response.ok) throw new Error(`Could not sign Supabase object: ${response.status}`);
  const body = await response.json() as { signedURL?: string; signedUrl?: string };
  const url = body.signedURL ?? body.signedUrl;
  if (!url) throw new Error("Supabase returned no signed URL.");
  return url.startsWith("http") ? url : `${config.supabaseUrl}/storage/v1${url}`;
}

export async function getLocalAsset(bucket: string, objectPath: string) {
  const root = path.resolve(config.outputDir, "storage", bucket);
  const target = path.resolve(root, objectPath);
  if (!target.startsWith(root + path.sep)) throw new Error("Invalid asset path.");
  return fs.readFile(target);
}
