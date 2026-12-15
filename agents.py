import json
import re
import httpx
from config import GROQ_API_KEY, TAVILY_API_KEY

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MANAGER_MODEL = "openai/gpt-oss-120b"
WRITER_MODEL = "openai/gpt-oss-120b"
DIRECTOR_MODEL = "openai/gpt-oss-20b"

def _json_from_text(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).removesuffix("```").strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The model did not return a JSON object")
    return json.loads(text[start:end + 1])

def ask(system: str, user: str, model=MANAGER_MODEL, temperature=0.35, max_tokens=5000, json_mode=True):
    payload = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    last_error = None
    for attempt in range(3):
        try:
            response = httpx.post(GROQ_URL, headers=headers, json=payload, timeout=httpx.Timeout(150, connect=20))
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            if not content:
                raise RuntimeError("The model returned an empty response")
            return _json_from_text(content) if json_mode else content.strip()
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Groq generation failed: {type(last_error).__name__}: {last_error}")

def research_topic(topic: str):
    queries = ask(
        "Create three focused web research queries for a well-sourced YouTube video. Cover the core facts, useful context, and a primary or counterpoint source. Return JSON with a queries array.",
        topic,
        model=DIRECTOR_MODEL,
        max_tokens=1200,
    ).get("queries", [topic])
    sources = []
    if TAVILY_API_KEY:
        for query in queries[:3]:
            try:
                response = httpx.post(
                    "https://api.tavily.com/search",
                    json={"api_key": TAVILY_API_KEY, "query": str(query)[:300], "max_results": 5, "search_depth": "basic"},
                    timeout=30,
                )
                response.raise_for_status()
                for item in response.json().get("results", []):
                    url = item.get("url")
                    if url and not any(source["url"] == url for source in sources):
                        sources.append({
                            "title": item.get("title") or url,
                            "url": url,
                            "domain": (httpx.URL(url).host or ""),
                            "excerpt": (item.get("content") or "")[:1600],
                        })
            except Exception:
                continue
    if not sources:
        response = httpx.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action":"query","list":"search","srsearch":topic,"srlimit":8,"format":"json"},
            headers={"User-Agent":"SleepyStudio/1.0 (research assistant)"},
            timeout=25,
        )
        response.raise_for_status()
        for item in response.json().get("query", {}).get("search", []):
            title = item.get("title", "")
            if title:
                page = httpx.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={"action":"query","prop":"extracts","exintro":1,"explaintext":1,"titles":title,"format":"json"},
                    headers={"User-Agent":"SleepyStudio/1.0"},
                    timeout=25,
                )
                page.raise_for_status()
                pages = page.json().get("query", {}).get("pages", {})
                extract = next(iter(pages.values()), {}).get("extract", "")
                sources.append({
                    "title": title,
                    "url": "https://en.wikipedia.org/wiki/" + title.replace(" ", "_"),
                    "domain": "wikipedia.org",
                    "excerpt": extract[:1600],
                })
    return sources[:12]

def create_outline(topic: str, video_type: str, style: str, target_minutes: int, wpm: int, sources: list):
    target_words = target_minutes * wpm
    chapter_count = max(3, min(45, round(target_minutes / (1.5 if video_type == "facts" else 3))))
    evidence = "\n\n".join(f"[{i+1}] {s['title']} | {s['url']}\n{s['excerpt'][:700]}" for i,s in enumerate(sources[:10]))
    prompt = f"""Topic: {topic}
Format: {video_type}
Production style: {style}
Target runtime: about {target_minutes} minutes at {wpm} words/minute ({target_words} spoken words).
Create around {chapter_count} coherent chapters. For facts, each chapter is one coherent cluster with distinct individual facts; do not repeat facts. For stories, use a clear chronological/narrative arc.
Make this feel like a thoughtful human-made documentary, not generic AI content. Avoid filler, fake suspense, repeated intros and calls to action. Stay inside the evidence below; never invent precise dates, statistics or quotes.
Evidence:
{evidence}
Return JSON: {{"working_title":"...","creative_direction":"...","chapters":[{{"title":"...","brief":"What this chapter must cover and how it advances the video."}}]}}"""
    result = ask("You are an experienced documentary showrunner. Plan a film, not a list of generic AI paragraphs. Return valid JSON only.", prompt, max_tokens=6500)
    chapters = result.get("chapters")
    if not isinstance(chapters, list) or len(chapters) < 2:
        raise RuntimeError("The outline did not contain enough chapters")
    return result

def write_chapter(project, outline_item, position, previous_summaries, sources):
    evidence = "\n\n".join(f"{s['title']} ({s['url']})\n{s['excerpt'][:900]}" for s in sources[:5])
    target_words = max(100, round(project.target_minutes * project.words_per_minute / max(1, len(project.outline))))
    instruction = (
        "Write spoken narration only. No headings, list numbering, stage directions, markdown or fake quotations. "
        "Use natural paragraph breaks. Be specific, vivid and calm where appropriate. Each paragraph is one visual beat. "
        "Do not recap earlier chapters. Avoid repetitive openings and generic transitions. Distinguish uncertain details from established facts."
    )
    user = f"""PROJECT: {project.topic}
FORMAT: {project.video_type}; style: {project.style}
CHAPTER {position}: {outline_item['title']}
CHAPTER BRIEF: {outline_item['brief']}
TARGET: roughly {target_words} words.
WHAT HAS ALREADY BEEN COVERED:
{chr(10).join(previous_summaries[-8:])}
RESEARCH EVIDENCE (cite links in the returned source list, not spoken text):
{evidence}
Return JSON with keys narration and summary. Narration should have 2-5 paragraphs, each a self-contained visual beat."""
    result = ask(instruction, user, model=WRITER_MODEL, temperature=0.65, max_tokens=2600)
    narration = str(result.get("narration", "")).strip()
    if len(narration.split()) < 50:
        raise RuntimeError(f"Chapter {position} came back too short")
    return narration, str(result.get("summary", outline_item["title"]))

def direct_scene(paragraph: str, style: str, chapter_title: str):
    result = ask(
        "You are a documentary art director. Turn the spoken paragraph into a single concrete, licensable visual search direction. Never invent documentary evidence or describe words to print on screen. Return JSON with visual_direction and image_query. Keep image_query short and searchable.",
        f"Style: {style}\nChapter: {chapter_title}\nNarration: {paragraph}",
        model=DIRECTOR_MODEL,
        max_tokens=700,
    )
    return {
        "visual_direction": str(result.get("visual_direction") or paragraph[:200])[:500],
        "image_query": str(result.get("image_query") or chapter_title)[:180],
    }

def create_publish_kit(topic: str, style: str, chapters: list):
    titles = [str(getattr(chapter, "title", chapter)) for chapter in chapters]
    try:
        result = ask(
            "You are a careful YouTube producer. Create metadata for an original educational/relaxing film. Avoid clickbait and false promises. Return JSON with title (max 95 chars), description (include chapter list and source note), tags (8-15), hashtags (3).",
            f"Topic: {topic}\nStyle: {style}\nChapters: {titles}",
            model=DIRECTOR_MODEL,
            max_tokens=1600,
        )
        return result
    except Exception:
        return {
            "title": topic[:95],
            "description": f"{topic}\n\nAn original narrated video. Sources are listed in the production project.",
            "tags": [topic, "education", "documentary", "relaxing facts"],
            "hashtags": ["#education", "#documentary", "#learn"],
        }
