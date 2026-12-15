import type { DraftScene } from "../types";

/**
 * Three.js Specialist: translates a director's shot into deterministic 3D scene settings.
 * This is deliberately a code specialist, not another LLM call: its job is to turn
 * visual intent into a safe, renderable Three.js scene configuration.
 */
export type ThreeSceneSpec = {
  seed: number; mood: "calm" | "dramatic" | "bright" | "mysterious";
  particleCount: number; geometry: "orb" | "rings" | "icosahedron" | "torus";
  cameraMove: "push" | "pan-left" | "pan-right" | "orbit";
  accent: string; background: string;
};

export class ThreeJsSpecialist {
  createSceneSpec(scene: DraftScene, projectStyle: string, index: number): ThreeSceneSpec {
    const prompt = `${scene.visualPrompt} ${scene.motionPrompt} ${projectStyle}`.toLowerCase();
    const mood: ThreeSceneSpec["mood"] = /dark|mystery|horror|night|secret/.test(prompt) ? "mysterious"
      : /bright|sun|celebrat|joy|color/.test(prompt) ? "bright"
      : /epic|war|storm|dramatic|intense/.test(prompt) ? "dramatic" : "calm";
    const cameraMove: ThreeSceneSpec["cameraMove"] = /orbit|circular|around/.test(prompt) ? "orbit"
      : /pan left|left to right/.test(prompt) ? "pan-left"
      : /pan right|right to left/.test(prompt) ? "pan-right" : "push";
    const geometry: ThreeSceneSpec["geometry"] = /planet|space|orb|moon/.test(prompt) ? "orb"
      : /ring|cycle|loop|orbit/.test(prompt) ? "rings"
      : /technology|science|crystal|geometry/.test(prompt) ? "icosahedron" : "torus";
    const palette = mood === "mysterious" ? ["#8b7bd2","#111526"] : mood === "dramatic" ? ["#f1a46b","#261716"]
      : mood === "bright" ? ["#f1cf89","#182a39"] : ["#a6e6d4","#12232c"];
    return {
      seed: (index * 2654435761) >>> 0, mood, particleCount: mood === "dramatic" ? 140 : 90,
      geometry, cameraMove, accent: palette[0], background: palette[1],
    };
  }
}
