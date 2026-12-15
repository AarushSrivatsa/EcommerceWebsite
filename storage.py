from pathlib import Path
from urllib.parse import quote
import httpx
from config import SUPABASE_URL, SUPABASE_SERVICE_KEY, SUPABASE_BUCKETS_PUBLIC, SIGNED_URL_SECONDS

def _headers(content_type=None):
    headers = {"apikey": SUPABASE_SERVICE_KEY, "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}"}
    if content_type:
        headers["Content-Type"] = content_type
    return headers

def _object_url(bucket, path):
    safe = "/".join(quote(part, safe="") for part in path.split("/"))
    return f"{SUPABASE_URL}/storage/v1/object/{bucket}/{safe}"

def upload_file(bucket: str, path: str, local_path: Path, content_type: str):
    with local_path.open("rb") as handle:
        response = httpx.put(
            _object_url(bucket, path),
            headers={**_headers(content_type), "x-upsert": "true"},
            content=handle,
            timeout=httpx.Timeout(180, connect=20),
        )
    response.raise_for_status()
    return path

def download_file(bucket: str, path: str, destination: Path):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with httpx.stream("GET", _object_url(bucket, path), headers=_headers(), timeout=httpx.Timeout(180, connect=20)) as response:
        response.raise_for_status()
        with destination.open("wb") as out:
            for block in response.iter_bytes(1024 * 1024):
                out.write(block)
    return destination

def asset_url(bucket: str, path: str | None):
    if not path:
        return None
    if SUPABASE_BUCKETS_PUBLIC:
        safe = "/".join(quote(part, safe="") for part in path.split("/"))
        return f"{SUPABASE_URL}/storage/v1/object/public/{bucket}/{safe}"
    response = httpx.post(
        f"{SUPABASE_URL}/storage/v1/object/sign/{bucket}/{quote(path, safe='/')}",
        headers=_headers("application/json"),
        json={"expiresIn": SIGNED_URL_SECONDS},
        timeout=20,
    )
    response.raise_for_status()
    signed = response.json().get("signedURL") or response.json().get("signedUrl")
    if not signed:
        raise RuntimeError("Supabase did not return a signed media URL")
    return signed if signed.startswith("http") else SUPABASE_URL + "/storage/v1" + signed

def upload_bytes(bucket: str, path: str, data: bytes, content_type: str):
    response = httpx.put(
        _object_url(bucket, path),
        headers={**_headers(content_type), "x-upsert": "true"},
        content=data,
        timeout=120,
    )
    response.raise_for_status()
    return path
