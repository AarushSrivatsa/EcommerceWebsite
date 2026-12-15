import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { config } from "../config";
import { uploadBuffer } from "../storage";
import { runBinary } from "../media/ffmpeg";

function splitText(text: string, max = 185) {
  const sentences = text.match(/[^.!?]+[.!?]+|[^.!?]+$/g) ?? [text];
  const chunks: string[] = [];
  let current = "";
  for (const sentence of sentences) {
    const next = current ? current + " " + sentence.trim() : sentence.trim();
    if (next.length > max && current) { chunks.push(current); current = sentence.trim(); }
    else current = next;
    while (current.length > max) { chunks.push(current.slice(0,max)); current = current.slice(max); }
  }
  if (current.trim()) chunks.push(current.trim());
  return chunks;
}

export class AudioAgent {
  async narrate(text: string, projectId: string, sceneId: string): Promise<string | null> {
    if (!config.ttsEnabled) return null;
    if (!config.groqApiKey) throw new Error("GROQ_API_KEY is required when GROQ_TTS_ENABLED=true.");
    const workDir=await fs.mkdtemp(path.join(os.tmpdir(),"stillroom-tts-"));
    try {
      const parts: string[]=[];
      for (const [index,chunk] of splitText(text).entries()) {
        const response = await fetch("https://api.groq.com/openai/v1/audio/speech", {
          method: "POST",
          headers: { Authorization: "Bearer " + config.groqApiKey, "Content-Type": "application/json" },
          body: JSON.stringify({ model: config.ttsModel, input: chunk, voice: config.ttsVoice, response_format: "wav" }),
          signal: AbortSignal.timeout(120_000),
        });
        if (!response.ok) throw new Error("Groq TTS failed (" + response.status + "): " + (await response.text()).slice(0,400));
        const file=path.join(workDir,String(index).padStart(4,"0")+".wav");
        await fs.writeFile(file,Buffer.from(await response.arrayBuffer()));
        parts.push(file);
      }
      if (!parts.length) return null;
      let output=parts[0];
      if(parts.length>1){
        const manifest=path.join(workDir,"concat.txt");
        const content=parts.map((file)=>"file '" + file.replace(/'/g,"'\\''") + "'").join("\n");
        await fs.writeFile(manifest,content,"utf8");
        output=path.join(workDir,"joined.wav");
        await runBinary("ffmpeg",["-y","-hide_banner","-loglevel","error","-f","concat","-safe","0","-i",manifest,"-c:a","pcm_s16le",output],10*60*1000);
      }
      const bytes=await fs.readFile(output);
      const objectPath=projectId+"/"+sceneId+".wav";
      await uploadBuffer(config.audiosBucket,objectPath,bytes,"audio/wav");
      return objectPath;
    } finally {
      await fs.rm(workDir,{recursive:true,force:true});
    }
  }
}
