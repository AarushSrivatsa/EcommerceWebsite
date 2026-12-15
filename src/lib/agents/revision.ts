import { getModel, messageText, parseJson } from "../llm";
import type { Chapter } from "../types";

export class RevisionAgent {
  async revise(chapters: Chapter[], instruction: string): Promise<Array<{ position: number; title: string; narration: string; summary: string }>> {
    const model = getModel(0.35);
    const response = await model.invoke([
      { role: "system", content: "You are a precise video-project revision agent. Apply the user's requested edit while preserving every unrelated chapter. Return ONLY JSON: {chapters:[{position,title,summary,narration}]}. Include only chapters that actually changed. Preserve facts and citations where possible. Do not rewrite the whole project unless asked." },
      { role: "user", content: `CURRENT CHAPTERS:\n${chapters.map((c)=>JSON.stringify({position:c.position,title:c.title,summary:c.summary,narration:c.narration})).join("\n")}\n\nUSER REVISION:\n${instruction}\n\nReturn only changed chapters with their complete replacement narration.` },
    ]);
    const parsed = parseJson<{ chapters: Array<{position:number;title:string;summary:string;narration:string}> }>(messageText(response.content), { chapters: [] });
    const valid = (parsed.chapters ?? []).filter((c)=>Number.isInteger(c.position) && c.title && c.narration);
    if (!valid.length) throw new Error("The Revision Agent could not identify a safe, specific chapter change. Try mentioning the chapter or scene.");
    return valid;
  }
}
