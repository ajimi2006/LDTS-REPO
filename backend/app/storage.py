"""Private file storage: local disk (default) or a private Supabase Storage bucket (when SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY are set).
Files are never served from a public URL: every download goes through an authorised API route."""
import os
import secrets
from pathlib import Path
from urllib.parse import quote

import httpx

from . import config
from .errors import HttpError, bad_request

ALLOWED = {"image/jpeg": [".jpg", ".jpeg"], "image/png": [".png"], "image/webp": [".webp"], "application/pdf": [".pdf"]}


def _magic_ok(mime: str, b: bytes) -> bool:
    if mime == "image/jpeg":
        return b[:2] == b"\xff\xd8"
    if mime == "image/png":
        return b[:4] == b"\x89PNG"
    if mime == "image/webp":
        return b[:4] == b"RIFF" and b[8:12] == b"WEBP"
    if mime == "application/pdf":
        return b[:5] == b"%PDF-"
    return False


def validate_upload(filename: str, mime: str, data: bytes):
    """Type whitelist (mime + extension), size cap, and a magic-byte check so a renamed executable cannot pass as an image/PDF."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED.get(mime, []):
        raise bad_request("Only JPG, PNG, WebP images or PDF files are allowed")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HttpError(400, f"File is too large (max {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB)", "upload")
    if not _magic_ok(mime, data):
        raise bad_request("File content does not match its type")


# --- Supabase REST (httpx). `_transport` lets tests inject httpx.MockTransport. ---
_transport: httpx.BaseTransport | None = None
SB_PREFIX = "sb://"


def _sb_client() -> httpx.Client:
    return httpx.Client(transport=_transport, timeout=30, headers={"Authorization": f"Bearer {config.SUPABASE_SERVICE_ROLE_KEY}", "apikey": config.SUPABASE_SERVICE_ROLE_KEY})


def _sb_url(key: str) -> str:
    return f"{config.SUPABASE_URL}/storage/v1/object/{config.SUPABASE_BUCKET}/{quote(key, safe='/')}"


def save_file(business_id: str, folder: str, filename: str, mime: str, data: bytes) -> str:
    """Validate and store under <businessId>/<folder>/<random>.<ext>. Returns the stored path (prefixed sb:// for Supabase)."""
    validate_upload(filename, mime, data)
    key = f"{business_id}/{folder}/{secrets.token_hex(16)}{ALLOWED[mime][0]}"
    if config.USE_SUPABASE_STORAGE:
        with _sb_client() as c:
            r = c.post(_sb_url(key), content=data, headers={"Content-Type": mime, "x-upsert": "false"})
        if r.status_code >= 300:
            raise HttpError(502, "File storage is unavailable. Please try again.", "storage")
        return SB_PREFIX + key
    p = _local(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    os.chmod(p, 0o640)
    return key


def _local(rel: str) -> Path:
    p = (config.UPLOAD_DIR / rel).resolve()
    if config.UPLOAD_DIR not in p.parents:
        raise bad_request("Invalid path")
    return p


def read_file(path: str) -> bytes:
    if path.startswith(SB_PREFIX):
        with _sb_client() as c:
            r = c.get(_sb_url(path[len(SB_PREFIX):]))
        if r.status_code >= 300:
            raise HttpError(404, "File not found", "not_found")
        return r.content
    p = _local(path)
    if not p.exists():
        raise HttpError(404, "File not found", "not_found")
    return p.read_bytes()


def delete_file(path: str | None):
    if not path:
        return
    try:
        if path.startswith(SB_PREFIX):
            with _sb_client() as c:
                c.delete(_sb_url(path[len(SB_PREFIX):]))
        else:
            _local(path).unlink(missing_ok=True)
    except Exception:  # best effort: a leftover blob must never fail the request
        pass
