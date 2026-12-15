import { StateGraph, StateSchema, START, END } from "@langchain/langgraph";
import { z } from "zod";
import { ResearchAgent } from "./agents/research";
import { ContentAgent } from "./agents/content";
import { DirectorAgent } from "./agents/director";
import { ThreeJsSpecialist } from "./agents/threejs-specialist";
import type { DraftChapter, Source, VideoFormat } from "./types";

const researchAgent = new ResearchAgent();
const contentAgent = new ContentAgent();
const directorAgent = new DirectorAgent();
const threeAgent = new ThreeJsSpecialist();

const ProductionState = new StateSchema({
  prompt: z.string(),
  format: z.enum(["documentary", "narration", "facts"]),
  style: z.string(),
  targetMinutes: z.number(),
  sources: z.array(z.any()).default([]),
  chapters: z.array(z.any()).default([]),
  scenes: z.array(z.any()).default([]),
  verification: z.any().default({}),
});

const productionGraph = new StateGraph(ProductionState)
  .addNode("research", async (state) => ({
    sources: await researchAgent.research(state.prompt, 9),
  }))
  .addNode("script", async (state) => {
    const result = await contentAgent.createScript({
      prompt: state.prompt,
      format: state.format as VideoFormat,
      minutes: state.targetMinutes,
      style: state.style,
      sources: state.sources as Source[],
    });
    const verification = await contentAgent.verifyScript(result.chapters, state.sources as Source[]);
    return {
      chapters: result.chapters as DraftChapter[],
      verification: { ...verification, title: result.title, logline: result.logline, notes: result.verificationNotes ?? [] },
    };
  })
  .addNode("direct", async (state) => {
    const scenes = await directorAgent.storyboard(state.chapters as DraftChapter[], state.style);
    const specs = scenes.map((scene, index) => ({
      ...scene,
      threeSpec: threeAgent.createSceneSpec(scene, state.style, index + 1),
    }));
    return { scenes: specs };
  })
  .addEdge(START, "research")
  .addEdge("research", "script")
  .addEdge("script", "direct")
  .addEdge("direct", END)
  .compile();

export async function produceProject(input: {
  prompt: string; format: VideoFormat; style: string; targetMinutes: number;
}) {
  return productionGraph.invoke({ ...input, sources: [], chapters: [], scenes: [], verification: {} });
}

export { researchAgent, contentAgent, directorAgent, threeAgent };
