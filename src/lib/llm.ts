import { ChatGroq } from "@langchain/groq";
import { config } from "./config";

let cached: ChatGroq | undefined;

export function getModel(temperature = 0.35) {
  if (!config.groqApiKey) throw new Error("GROQ_API_KEY is missing. Add it to the Render service or local .env.local.");
  cached ??= new ChatGroq({
    apiKey: config.groqApiKey,
    model: config.groqModel,
    temperature,
    maxRetries: 2,
    timeout: 120_000,
  });
  return cached.withConfig({ configurable: { temperature } });
}

export function messageText(content: unknown): string {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    return content.map((part) => typeof part === "string" ? part :
      part && typeof part === "object" && "text" in part ? String((part as {text: unknown}).text) : ""
    ).join("\n");
  }
  return String(content ?? "");
}

export function parseJson<T>(raw: string, fallback: T): T {
  const clean = raw.replace(/^﻿/, "").replace(/^```(?:json)?/i, "").replace(/```$/i, "").trim();
  const start = clean.indexOf("{");
  const end = clean.lastIndexOf("}");
  if (start < 0 || end <= start) return fallback;
  try { return JSON.parse(clean.slice(start, end + 1)) as T; }
  catch { return fallback; }
}
