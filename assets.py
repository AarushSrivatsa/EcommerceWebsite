from pathlib import Path
import httpx
from config import IMAGES_BUCKET
from storage import upload_file

USER_AGENT = "SleepyStudio/1.0 (creator video workflow)"

def find_commons_image(query: str, project_id: str, scene_id: str, scratch: Path):
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}",
        "gsrnamespace": 6,
        "gsrlimit": 8,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata|size|mime",
        "iiurlwidth": 1600,
        "format": "json",
    }
    try:
        response = httpx.get(
            "https://commons.wikimedia.org/w/api.php",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=30,
        )
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
        candidates = sorted(pages.values(), key=lambda p: (p.get("index", 999), p.get("title","")))
    except Exception:
        return None, None

    for page in candidates:
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        url = info.get("thumburl") or info.get("url")
        mime = info.get("mime", "")
        if not url or not mime.startswith("image/") or mime == "image/svg+xml":
            continue
        try:
            with httpx.stream("GET", url, headers={"User-Agent": USER_AGENT}, timeout=httpx.Timeout(40, connect=15)) as file_response:
                file_response.raise_for_status()
                content_type = file_response.headers.get("content-type", mime).split(";")[0]
                suffix = ".png" if "png" in content_type else ".webp" if "webp" in content_type else ".jpg"
                local = scratch / f"{scene_id}{suffix}"
                size = 0
                with local.open("wb") as out:
                    for block in file_response.iter_bytes(256 * 1024):
                        size += len(block)
                        if size > 12 * 1024 * 1024:
                            raise ValueError("Commons image exceeds 12 MB")
                        out.write(block)
            credit = {
                "title": page.get("title", "").removeprefix("File:"),
                "artist": (meta.get("Artist") or {}).get("value", ""),
                "license": (meta.get("LicenseShortName") or {}).get("value", ""),
                "license_url": (meta.get("LicenseUrl") or {}).get("value", ""),
                "source_url": info.get("descriptionurl", ""),
            }
            path = f"{project_id}/scenes/{scene_id}{suffix}"
            upload_file(IMAGES_BUCKET, path, local, content_type)
            return path, credit
        except Exception:
            continue
    return None, None
