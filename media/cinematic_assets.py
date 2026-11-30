"""Automatic, licence-aware photo sourcing for Cinematic Skill scenes.

Searches Wikimedia Commons for reusable photography. Search results are ranked by
metadata relevance and image quality, while only Public Domain, CC0, CC BY and
CC BY-SA material is selected automatically.
"""
from __future__ import annotations

import logging
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger("cinematic_assets")
MAX_DOWNLOAD_BYTES = 18 * 1024 * 1024
MIN_IMAGE_WIDTH = 500
MIN_IMAGE_HEIGHT = 300
MAX_SEARCH_VARIANTS = 4
MAX_PAGES_PER_QUERY = 2
RESULTS_PER_PAGE = 50
UA = "script-to-video/1.1 (+https://github.com/AarushSrivatsa/EcommerceWebsite)"

_SKILL_SCRIPTS = (
    pathlib.Path(__file__).resolve().parents[1]
    / "vendor"
    / "cinematic_skill"
    / "skills"
    / "cinematic-film"
    / "scripts"
)
if str(_SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SKILL_SCRIPTS))

# Reuse the upstream Commons API client and metadata extraction.
from fetch_commons import IIPROP, api, info  # noqa: E402


class CommonsSearchUnavailable(RuntimeError):
    """Raised when every Wikimedia Commons API request fails."""


class CommonsDownloadFailed(RuntimeError):
    """Raised when reusable candidates were found but none could be downloaded."""


_NON_REUSABLE_LICENSE = re.compile(
    r"\b(?:nc|nd|non[- ]?commercial|no[- ]?derivatives?)\b", re.IGNORECASE
)
_REUSABLE_LICENSE = re.compile(
    r"\bpublic\s+domain\b|\bpd(?:-|\b)|\bcc0\b|\bcc\s*by(?:-sa)?\b|"
    r"creative\s+commons\s+attribution",
    re.IGNORECASE,
)
_STOP_WORDS = {
    "the", "and", "for", "from", "with", "that", "this", "into", "over",
    "under", "about", "image", "photo", "photograph", "picture", "show",
    "showing", "scene", "of", "in", "on", "at", "to", "a", "an",
}


def _is_reusable_license(value: str | None) -> bool:
    """Accept only the application's explicitly approved reuse licences."""
    license_text = str(value or "").strip()
    if not license_text or _NON_REUSABLE_LICENSE.search(license_text):
        return False
    return bool(_REUSABLE_LICENSE.search(license_text))


def _query_variants(query: str | list[str] | tuple[str, ...]) -> list[str]:
    """Build a few distinct searches from the image prompt, title and narration."""
    raw_queries = list(query) if isinstance(query, (list, tuple)) else [query]
    variants: list[str] = []

    def add(value: object) -> None:
        clean = " ".join(str(value or "").split())[:180]
        key = clean.casefold()
        if len(clean) >= 3 and key not in {item.casefold() for item in variants}:
            variants.append(clean)

    for value in raw_queries:
        add(value)
        if len(variants) >= MAX_SEARCH_VARIANTS:
            break

    # A shorter archival-style phrase helps when the full prompt is overly specific.
    if raw_queries and len(variants) < MAX_SEARCH_VARIANTS:
        first = " ".join(str(raw_queries[0] or "").split())
        words = [word for word in first.split() if word.casefold() not in _STOP_WORDS]
        if len(words) >= 4:
            add(" ".join(words[:4]))

    return variants[:MAX_SEARCH_VARIANTS]


def _candidate_score(item: dict, query: str) -> float:
    """Rank returned Commons hits without rejecting solely on wording differences."""
    title = str(item.get("title") or "").casefold()
    description = str(item.get("desc") or "").casefold()
    terms = [
        word for word in re.findall(r"[a-z0-9]{3,}", query.casefold())
        if word not in _STOP_WORDS
    ]
    haystack = f"{title} {description}"
    overlap = sum(1 for word in set(terms) if word in haystack)

    width, height = int(item.get("w") or 0), int(item.get("h") or 0)
    if width < MIN_IMAGE_WIDTH or height < MIN_IMAGE_HEIGHT:
        return -1000
    if "svg" in str(item.get("mime") or "").casefold():
        return -1000

    ratio = width / max(height, 1)
    search_rank = max(0, int(item.get("_search_rank") or 0))
    # Commons has already relevance-ranked these hits. Metadata overlap improves
    # ranking but is deliberately not a hard gate: archives use different wording.
    score = overlap * 4.0
    score += min((width * height) / 1_000_000, 8.0) * 0.2
    score += max(0.0, 1.5 - search_rank * 0.015)
    if ratio < 0.45 or ratio > 2.4:
        score -= 1.0
    return score


def _download(url: str, destination: pathlib.Path) -> bool:
    """Download a bounded image file, retrying transient Commons throttling."""
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=50) as response:
                declared = response.headers.get("Content-Length")
                if declared and int(declared) > MAX_DOWNLOAD_BYTES:
                    log.warning("Commons image exceeds download limit (%s bytes)", declared)
                    break
                data = response.read(MAX_DOWNLOAD_BYTES + 1)
            if not data or len(data) > MAX_DOWNLOAD_BYTES:
                log.warning("Commons returned an empty or oversized image download")
                break
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            return True
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            log.warning("Commons image download refused: HTTP %s", exc.code)
            break
        except Exception as exc:
            log.warning("Commons image download failed: %s", exc)
            break
    destination.unlink(missing_ok=True)
    return False


def search_and_download(
    query: str | list[str] | tuple[str, ...],
    destination_dir: pathlib.Path,
    asset_id: str,
    exclude_titles: set[str] | None = None,
    *,
    raise_errors: bool = False,
) -> dict | None:
    """Find and download the best reusable Commons image, including attribution.

    Returns None when no image can be sourced. Set raise_errors=True to distinguish
    an unavailable search service and failed downloads from a genuine no-match result.
    The default preserves the best-effort behavior used by normal section generation.
    """
    search_queries = _query_variants(query)
    if not search_queries:
        log.info("Commons image search skipped: no usable search query")
        return None

    excluded = {str(title).casefold() for title in (exclude_titles or set()) if title}
    candidates: dict[str, dict] = {}
    successful_searches = 0
    failed_searches = 0
    rejected_license = 0
    rejected_quality = 0
    excluded_previous = 0
    image_props = dict(IIPROP)
    # A 1600 px thumbnail is ample for a section video and avoids huge originals.
    image_props["iiurlwidth"] = 1600

    for search_query in search_queries:
        continuation: dict = {}
        for _page_number in range(MAX_PAGES_PER_QUERY):
            try:
                response = api(
                    action="query",
                    generator="search",
                    gsrsearch=search_query,
                    gsrnamespace=6,
                    gsrlimit=RESULTS_PER_PAGE,
                    **image_props,
                    **continuation,
                )
                successful_searches += 1
            except Exception as exc:
                failed_searches += 1
                log.warning("Wikimedia Commons search failed: %s", exc)
                break

            pages = (response.get("query") or {}).get("pages", [])
            for page in sorted(pages, key=lambda value: value.get("index", 0)):
                try:
                    metadata = info(page)
                except Exception as exc:
                    log.debug("Could not read Commons image metadata: %s", exc)
                    continue

                title = str(metadata.get("title") or "")
                if title.casefold() in excluded:
                    excluded_previous += 1
                    continue
                if not _is_reusable_license(metadata.get("license")):
                    rejected_license += 1
                    continue

                mime = str(metadata.get("mime") or "").casefold()
                if mime not in {"image/jpeg", "image/png", "image/webp"}:
                    rejected_quality += 1
                    continue

                metadata["_search_rank"] = int(page.get("index") or 0)
                metadata["_query"] = search_query
                metadata["_score"] = _candidate_score(metadata, search_query)
                if metadata["_score"] <= -1000:
                    rejected_quality += 1
                    continue

                key = title.casefold()
                current = candidates.get(key)
                if current is None or metadata["_score"] > current["_score"]:
                    candidates[key] = metadata

            next_values = response.get("continue")
            if not isinstance(next_values, dict) or not pages:
                break
            continuation = next_values

    log.info(
        "Commons search summary: variants=%d successful_requests=%d failed_requests=%d "
        "candidates=%d rejected_license=%d rejected_quality=%d excluded_previous=%d",
        len(search_queries), successful_searches, failed_searches, len(candidates),
        rejected_license, rejected_quality, excluded_previous,
    )

    if successful_searches == 0 and failed_searches:
        if raise_errors:
            raise CommonsSearchUnavailable("All Wikimedia Commons search requests failed")
        log.warning("Commons unavailable; continuing without an automatic image")
        return None
    if not candidates:
        return None

    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", asset_id)[:24]
    download_attempts = 0
    for selected in sorted(
        candidates.values(),
        key=lambda item: item.get("_score", 0),
        reverse=True,
    ):
        width = int(selected.get("w") or 0)
        url = (selected.get("thumb") if width > 1600 else None) or selected.get("url")
        if not url:
            continue

        suffix = pathlib.Path(urllib.parse.urlparse(url).path).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            suffix = ".jpg"
        destination = pathlib.Path(destination_dir) / f"{safe_id}{suffix}"
        download_attempts += 1
        if not _download(url, destination):
            continue

        log.info(
            "Selected Commons image %r (licence=%r, score=%.2f)",
            selected.get("title"), selected.get("license"), selected.get("_score", 0),
        )
        return {
            "id": asset_id,
            "path": str(destination),
            "filename": destination.name,
            "title": selected.get("title"),
            "credit": selected.get("credit") or "Creator not named on Commons",
            "license": selected.get("license"),
            "license_url": selected.get("license_url"),
            "source_url": selected.get("source"),
            "date": selected.get("date"),
            "description": selected.get("desc"),
            "query": selected.get("_query") or search_queries[0],
            "width": width,
            "height": int(selected.get("h") or 0),
        }

    if download_attempts:
        message = f"All {download_attempts} eligible Commons image downloads failed"
        if raise_errors:
            raise CommonsDownloadFailed(message)
        log.warning("%s; continuing without an automatic image", message)
    return None


def geocode_places(names: list[str]) -> dict[str, list[float]]:
    """Resolve explicitly named places using OpenStreetMap Nominatim, politely and conservatively."""
    import json

    resolved: dict[str, list[float]] = {}
    for name in dict.fromkeys(" ".join(str(value).split()) for value in names if str(value).strip()):
        params = urllib.parse.urlencode({"q": name, "format": "jsonv2", "limit": 1})
        request = urllib.request.Request(
            f"https://nominatim.openstreetmap.org/search?{params}",
            headers={"User-Agent": UA, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                rows = json.loads(response.read().decode("utf-8"))
            if rows:
                resolved[name] = [float(rows[0]["lat"]), float(rows[0]["lon"])]
        except Exception as exc:
            log.info("place lookup failed for %r: %s", name, exc)
        time.sleep(1.1)  # respect the public Nominatim service's usage policy
    return resolved
