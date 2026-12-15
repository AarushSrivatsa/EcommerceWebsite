import { config } from "../config";
import type { Source } from "../types";

function domainOf(url: string) {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return ""; }
}

export class ResearchAgent {
  async research(topic: string, limit = 8): Promise<Source[]> {
    if (config.tavilyApiKey) {
      try {
        const response = await fetch("https://api.tavily.com/search", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ api_key: config.tavilyApiKey, query: topic, search_depth: "advanced", max_results: limit, include_answer: true }),
          signal: AbortSignal.timeout(45_000),
        });
        if (response.ok) {
          const data = await response.json() as { answer?: string; results?: Array<{title?:string;url?:string;content?:string}> };
          const sources = (data.results ?? []).filter((r)=>r.url).map((r)=>({
            title: r.title ?? r.url!, url: r.url!, domain: domainOf(r.url!), excerpt: r.content ?? "",
          }));
          if (data.answer) sources.unshift({ title: "Tavily research summary", url: "https://tavily.com", domain: "tavily.com", excerpt: data.answer });
          if (sources.length) return sources.slice(0, limit + 1);
        }
      } catch { /* fall through to Wikipedia */ }
    }

    const params = new URLSearchParams({ action: "query", generator: "search", gsrsearch: topic, gsrlimit: String(limit), prop: "extracts|info", exintro: "1", explaintext: "1", inprop: "url", format: "json", origin: "*" });
    const response = await fetch(`https://en.wikipedia.org/w/api.php?${params}`, {
      headers: { "User-Agent": "StillroomVideoStudio/1.0 (research assistant)" },
      signal: AbortSignal.timeout(30_000),
    });
    if (!response.ok) throw new Error("Research failed: neither Tavily nor Wikipedia returned results.");
    const data = await response.json() as { query?: { pages?: Record<string,{title?:string;fullurl?:string;extract?:string}> } };
    return Object.values(data.query?.pages ?? {}).map((page)=>({
      title: page.title ?? topic, url: page.fullurl ?? "https://en.wikipedia.org/wiki/Main_Page",
      domain: "en.wikipedia.org", excerpt: (page.extract ?? "").slice(0, 3000),
    }));
  }
}
