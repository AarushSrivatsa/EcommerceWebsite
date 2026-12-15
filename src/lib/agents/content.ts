import { getModel, messageText, parseJson } from "../llm";
import type { DraftChapter, Source, VideoFormat } from "../types";

type ScriptResult = { title: string; logline: string; chapters: DraftChapter[]; verificationNotes?: string[] };

export class ContentAgent {
  async createScript(input: {
    prompt: string; format: VideoFormat; minutes: number; style: string; sources: Source[];
  }): Promise<ScriptResult> {
    const model = getModel(0.45);
    const words = Math.max(350, input.minutes * 125);
    const system = `You are an excellent documentary writer and story architect. Write original, factual, engaging scripts for a general-purpose video studio. Follow the requested format. Do not invent quotations, statistics, dates or attributed claims. Use the supplied research and cite source IDs in a final notes array where useful. Return ONLY valid JSON with keys title, logline, chapters, verificationNotes. chapters is an array of {title,summary,narration}. Narration must be spoken prose, not production instructions. Use a natural opening hook and a memorable conclusion. Avoid repeating the same fact in multiple chapters.`;
    const prompt = `SUBJECT / USER BRIEF:\n${input.prompt}\n\nFORMAT: ${input.format}\nSTYLE: ${input.style}\nTARGET WORD COUNT: approximately ${words}\n\nRESEARCH:\n${input.sources.map((s,i)=>`[S${i+1}] ${s.title} — ${s.url}\n${s.excerpt}`).join("\n\n")}\n\nCreate 4–8 coherent chapters for this runtime. For solo narration, use one chapter unless the brief clearly benefits from sections. Make each chapter substantial enough for the target runtime.`;
    const response = await model.invoke([{ role: "system", content: system }, { role: "user", content: prompt }]);
    const fallback: ScriptResult = {
      title: input.prompt.slice(0, 100), logline: input.prompt,
      chapters: [{ title: "The Story", summary: "An exploration of the subject.", narration: input.prompt }],
      verificationNotes: ["The model response could not be parsed; this is a fallback draft."],
    };
    const parsed = parseJson<ScriptResult>(messageText(response.content), fallback);
    const chapters = Array.isArray(parsed.chapters) ? parsed.chapters.filter((c) => c?.title && c?.narration) : [];
    if (!chapters.length) throw new Error("The Script Agent did not return any usable chapters.");
    return { ...parsed, chapters };
  }

  async verifyScript(chapters: DraftChapter[], sources: Source[]) {
    const model = getModel(0.1);
    const excerpt = chapters.map((c,i)=>`CHAPTER ${i+1}: ${c.title}\n${c.narration}`).join("\n\n");
    const response = await model.invoke([
      { role: "system", content: "You are a careful fact-checking editor. Do not invent verification. Compare factual claims only with provided sources. Return JSON: {notes:string[], unsupportedClaims:string[], overall:string}. If sources do not establish a claim, say so." },
      { role: "user", content: `SCRIPT:\n${excerpt}\n\nSOURCES:\n${sources.map((s)=>`${s.title} — ${s.url}\n${s.excerpt}`).join("\n\n")}\n\nIdentify specific claims that need review. Be concise.` },
    ]);
    return parseJson(messageText(response.content), { notes: ["Fact-check review unavailable."], unsupportedClaims: [], overall: "unreviewed" });
  }
}
