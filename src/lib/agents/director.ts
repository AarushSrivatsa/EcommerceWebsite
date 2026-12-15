import { getModel, messageText, parseJson } from "../llm";
import type { DraftChapter, DraftScene } from "../types";

export class DirectorAgent {
  async storyboard(chapters: DraftChapter[], style: string): Promise<DraftScene[]> {
    const model = getModel(0.55);
    const scenes: DraftScene[] = [];
    for (const [index, chapter] of chapters.entries()) {
      const response = await model.invoke([
        { role: "system", content: `You are a film director and storyboard artist for a general-purpose AI video studio. Translate narration into visual beats. Make shots visually specific, cinematic and relevant. Return ONLY JSON: {scenes:[{narration,visualPrompt,motionPrompt,sceneType,duration}]}. sceneType must be image, video, or three. Use 3–6 scenes per chapter depending on narration length. visualPrompt describes one frame/shot, not vague keywords. motionPrompt tells an animator how the shot should move. Keep characters, setting, era and objects consistent. Style: ${style}.` },
        { role: "user", content: `CHAPTER ${index + 1}: ${chapter.title}\nSUMMARY: ${chapter.summary}\nNARRATION:\n${chapter.narration}\n\nCreate a shot-by-shot storyboard. Keep narration phrases intact and in their original order.` },
      ]);
      const parsed = parseJson<{ scenes: Array<Record<string, unknown>> }>(messageText(response.content), { scenes: [] });
      const chapterScenes = (parsed.scenes ?? []).filter((s)=>typeof s.visualPrompt === "string").map((s): DraftScene=>({
        chapterPosition: index + 1,
        narration: String(s.narration ?? chapter.narration).slice(0, 3000),
        visualPrompt: String(s.visualPrompt).slice(0, 1800),
        motionPrompt: String(s.motionPrompt ?? "Slow cinematic camera push-in; atmospheric environmental movement.").slice(0, 1200),
        sceneType: (["image","video","three"].includes(String(s.sceneType)) ? String(s.sceneType) : "image") as DraftScene["sceneType"],
        duration: Math.max(4, Math.min(18, Number(s.duration) || 7)),
      }));
      scenes.push(...(chapterScenes.length ? chapterScenes : [{
        chapterPosition: index + 1, narration: chapter.narration,
        visualPrompt: `Cinematic ${style} visual illustrating: ${chapter.title}. ${chapter.summary}`,
        motionPrompt: "Slow dolly forward, gentle parallax, subtle atmospheric particles and natural environmental movement.",
        sceneType: "image" as const, duration: Math.max(6, Math.min(18, chapter.narration.split(/\s+/).length / 2.3)),
      }]));
    }
    return scenes;
  }
}
