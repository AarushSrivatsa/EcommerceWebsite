import fs from "node:fs/promises";
import path from "node:path";
import { config } from "../config";
import { uploadBuffer } from "../storage";

type VisualResult = { path: string; credit: Record<string, unknown>; mime: string };

export class VisualGenerationAgent {
  async generateImage(prompt: string, projectId: string, sceneId: string): Promise<VisualResult> {
    if (config.comfyPromptNodeId && config.comfyOutputNodeId) {
      try { return await this.generateWithComfy(prompt, projectId, sceneId); }
      catch (error) { console.warn("ComfyUI failed; falling back to Commons:", error); }
    }
    return this.generateCommons(prompt, projectId, sceneId);
  }

  private async generateWithComfy(prompt: string, projectId: string, sceneId: string): Promise<VisualResult> {
    const workflowPath = path.resolve(process.cwd(), config.comfyWorkflowPath);
    const workflow = JSON.parse(await fs.readFile(workflowPath, "utf8")) as Record<string, {inputs?:Record<string,unknown>}>;
    const promptNode = workflow[config.comfyPromptNodeId];
    if (!promptNode?.inputs) throw new Error("Configured ComfyUI prompt node is missing from the workflow.");
    promptNode.inputs[config.comfyPromptField] = prompt;
    const submitted = await fetch(`${config.comfyBaseUrl}/prompt`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: workflow }), signal: AbortSignal.timeout(30_000),
    });
    if (!submitted.ok) throw new Error(`ComfyUI queue rejected workflow: ${submitted.status} ${await submitted.text()}`);
    const { prompt_id } = await submitted.json() as { prompt_id: string };
    if (!prompt_id) throw new Error("ComfyUI did not return a prompt ID.");
    let output: Record<string, unknown> | undefined;
    for (let attempt = 0; attempt < 240; attempt++) {
      await new Promise((resolve) => setTimeout(resolve, 3000));
      const historyResponse = await fetch(`${config.comfyBaseUrl}/history/${prompt_id}`, { signal: AbortSignal.timeout(15_000) });
      if (!historyResponse.ok) continue;
      const history = await historyResponse.json() as Record<string, { outputs?: Record<string, { images?: Array<{filename:string;subfolder:string;type:string}> }> }>;
      output = history[prompt_id]?.outputs?.[config.comfyOutputNodeId];
      if (output?.images?.length) break;
    }
    const image = (output?.images as Array<{filename:string;subfolder:string;type:string}> | undefined)?.[0];
    if (!image) throw new Error("ComfyUI job timed out or returned no image.");
    const query = new URLSearchParams({ filename: image.filename, subfolder: image.subfolder, type: image.type });
    const imageResponse = await fetch(`${config.comfyBaseUrl}/view?${query}`, { signal: AbortSignal.timeout(60_000) });
    if (!imageResponse.ok) throw new Error("Could not download the generated ComfyUI image.");
    const bytes = Buffer.from(await imageResponse.arrayBuffer());
    const ext = image.filename.toLowerCase().endsWith(".webp") ? "webp" : "png";
    const objectPath = `${projectId}/${sceneId}.${ext}`;
    await uploadBuffer(config.imagesBucket, objectPath, bytes, ext === "webp" ? "image/webp" : "image/png");
    return { path: objectPath, mime: ext === "webp" ? "image/webp" : "image/png", credit: { provider: "ComfyUI", prompt } };
  }

  private async generateCommons(prompt: string, projectId: string, sceneId: string): Promise<VisualResult> {
    const params = new URLSearchParams({
      action: "query", generator: "search", gsrsearch: prompt.slice(0, 220), gsrnamespace: "6", gsrlimit: "8",
      prop: "imageinfo", iiprop: "url|extmetadata", iiurlwidth: "1920", format: "json",
    });
    const response = await fetch(`https://commons.wikimedia.org/w/api.php?${params}`, {
      headers: { "User-Agent": "StillroomVideoStudio/2.0 (media sourcing)" },
      signal: AbortSignal.timeout(35_000),
    });
    if (!response.ok) throw new Error("Wikimedia Commons search failed.");
    const data = await response.json() as { query?: { pages?: Record<string, { title:string; imageinfo?:Array<{thumburl?:string;url?:string;extmetadata?:Record<string,{value?:string}>}> }> } };
    const pages = Object.values(data.query?.pages ?? {});
    const candidates = pages.filter((p)=>p.imageinfo?.[0]?.thumburl || p.imageinfo?.[0]?.url);
    if (!candidates.length) throw new Error(`No reusable visual found for: ${prompt.slice(0,100)}`);
    const chosen = candidates[0];
    const info = chosen.imageinfo![0];
    const sourceUrl = info.thumburl ?? info.url!;
    const media = await fetch(sourceUrl, { signal: AbortSignal.timeout(60_000) });
    if (!media.ok) throw new Error("Could not download the selected Wikimedia image.");
    const bytes = Buffer.from(await media.arrayBuffer());
    const mime = media.headers.get("content-type")?.split(";")[0] ?? "image/jpeg";
    const ext = mime.includes("png") ? "png" : mime.includes("webp") ? "webp" : "jpg";
    const objectPath = `${projectId}/${sceneId}.${ext}`;
    await uploadBuffer(config.imagesBucket, objectPath, bytes, mime);
    const meta = info.extmetadata ?? {};
    const credit = {
      provider: "Wikimedia Commons", title: chosen.title,
      artist: meta.Artist?.value?.replace(/<[^>]*>/g,"").slice(0,500) ?? "Unknown",
      license: meta.LicenseShortName?.value ?? "See source page",
      sourceUrl: info.url ?? sourceUrl, creditRequired: true,
    };
    return { path: objectPath, mime, credit };
  }
}
