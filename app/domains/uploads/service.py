"""Attachment upload presigning — shared by the dashboard + widget.

Builds the account-namespaced object key and the pre-signed PUT URL a
client uploads directly to, plus the stable ``file_url`` to persist as the
attachment's ``external_url``. Kept channel-agnostic so both the
authenticated dashboard (``account_context``) and the public widget
(``widget_context``) surfaces reuse the exact same shape.
"""

from __future__ import annotations

import mimetypes
import re
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import httpx
from fastapi import UploadFile

from app.core.errors import ChatwootHTTPException
from app.core.storage import object_url, presigned_put_url

UPLOAD_TTL_SECONDS = 900
# A phone video for a reel fits: a file goes to the store in pieces. An image
# is decoded in memory, so it gets a much lower cap.
MAX_UPLOAD_BYTES = 200 * 1024 * 1024
MAX_IMAGE_BYTES = 30 * 1024 * 1024
_PIECE = 1024 * 1024
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_PUT_TIMEOUT = httpx.Timeout(60.0, connect=10.0)


def safe_filename(name: str | None) -> str:
    """Strip any path components + collapse unsafe chars so the key can't
    escape the account prefix."""
    base = (name or "file").strip().rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    cleaned = _UNSAFE.sub("-", base).strip("-.") or "file"
    return cleaned[:120]


VIDEO_EXTENSIONS = (".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv")


def looks_like_video(file: UploadFile) -> bool:
    """Content-type first, extension as the fallback — browsers leave the
    type empty for some containers (notably .mov on Windows)."""
    if (file.content_type or "").lower().startswith("video/"):
        return True
    return (file.filename or "").lower().endswith(VIDEO_EXTENSIONS)


def check_upload_size(file: UploadFile, *, limit: int | None = None) -> None:
    """Refuse an oversized file before it is read into memory (Starlette
    keeps it on disk). Without a ``limit``, the one of a video or an image."""
    if limit is None:
        limit = MAX_UPLOAD_BYTES if looks_like_video(file) else MAX_IMAGE_BYTES
    if file.size is not None and file.size > limit:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": f"El archivo supera los {limit // (1024 * 1024)} MB."},
        )


def video_filename(name: str | None) -> str:
    """The name to keep a video under. The public route infers the type from
    the extension (Meta is picky about it), so it always has a video one."""
    safe = safe_filename(name or "video.mp4")
    if safe.lower().endswith(VIDEO_EXTENSIONS):
        return safe
    if (mimetypes.guess_type(safe)[0] or "").startswith("video/"):
        return safe
    return f"{safe}.mp4"


def presign_upload(account_id: int, filename: str | None) -> dict[str, Any]:
    """Return ``{key, upload_url, file_url, expires_in}`` for a fresh
    attachment upload, namespaced under ``account_id``."""
    key = (
        f"accounts/{account_id}/uploads/"
        f"{uuid4().hex}/{safe_filename(filename)}"
    )
    return {
        "key": key,
        "upload_url": presigned_put_url(key, expires=UPLOAD_TTL_SECONDS),
        "file_url": object_url(key),
        "expires_in": UPLOAD_TTL_SECONDS,
    }


async def _pieces(file: UploadFile) -> AsyncIterator[bytes]:
    await file.seek(0)
    while piece := await file.read(_PIECE):
        yield piece


async def store_file(
    key: str, data: bytes | UploadFile, *, content_type: str | None
) -> str:
    """Store ``data`` as ``key`` and return its ``file_url``. An
    ``UploadFile`` goes in pieces: it is never whole in memory."""
    put_url = presigned_put_url(key, expires=UPLOAD_TTL_SECONDS)
    whole = isinstance(data, bytes)
    async with httpx.AsyncClient(timeout=_PUT_TIMEOUT) as client:
        resp = await client.put(
            put_url,
            content=data if whole else _pieces(data),
            headers={
                "Content-Type": content_type or "application/octet-stream",
                "Content-Length": str(len(data) if whole else data.size),
            },
        )
        resp.raise_for_status()
    return object_url(key)


async def store_upload_blob(
    account_id: int,
    *,
    filename: str | None,
    content_type: str | None,
    data: bytes | UploadFile,
) -> dict[str, Any]:
    """Store ``data`` server-side and return ``{key, file_url}``.

    Unlike :func:`presign_upload` (browser → object store directly), this
    takes the bytes through our API — the only workable path when the object
    store is internal-only and unreachable from the browser.
    """
    key = (
        f"accounts/{account_id}/uploads/"
        f"{uuid4().hex}/{safe_filename(filename)}"
    )
    return {"key": key, "file_url": await store_file(key, data, content_type=content_type)}


__all__ = [
    "MAX_IMAGE_BYTES",
    "MAX_UPLOAD_BYTES",
    "UPLOAD_TTL_SECONDS",
    "VIDEO_EXTENSIONS",
    "check_upload_size",
    "looks_like_video",
    "presign_upload",
    "safe_filename",
    "store_file",
    "store_upload_blob",
    "video_filename",
]
