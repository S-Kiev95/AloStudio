"""Signed public links for uploaded post media.

Instagram's Content Publishing API takes ``image_url`` / ``video_url`` and
downloads the file from Meta's own side, so media staged for a post has to be
reachable without a session — our object store is internal-only and the
dashboard's proxy is cookie-gated.

Unlike the DM-attachment link (minutes), these are long-lived on purpose: a
post can be *scheduled*, and Meta only fetches at publish time, which may be
days after the upload. The trade is deliberate — the bytes are an image the
user is about to publish publicly on Instagram anyway, and the link is still
signed (unguessable) and expiring.
"""

from __future__ import annotations

import mimetypes
import re
from typing import Annotated

import httpx
from fastapi import APIRouter, Query, Request
from fastapi.responses import PlainTextResponse, Response

from app.core.config import get_settings
from app.core.errors import ChatwootHTTPException
from app.core.signed_links import expiry_from_now, is_valid, sign
from app.core.storage import presigned_put_url, serve_file

router = APIRouter(prefix="/public/media", tags=["uploads"])

# Long enough to cover a scheduled post (see module docstring).
PUBLIC_MEDIA_TTL_SECONDS = 30 * 24 * 3600


def _payload(key: str) -> str:
    """Namespaced so this signature can't be replayed against the
    attachment route (or vice versa)."""
    return f"media:{key}"


def public_media_url(
    key: str, *, ttl_seconds: int = PUBLIC_MEDIA_TTL_SECONDS
) -> str:
    """A signed, expiring URL Meta can fetch the object at."""
    expires_at = expiry_from_now(ttl_seconds)
    sig = sign(_payload(key), expires_at)
    base = get_settings().app_base_url.rstrip("/")
    from urllib.parse import quote

    return (
        f"{base}/public/media"
        f"?key={quote(key, safe='')}&exp={expires_at}&sig={sig}"
    )


@router.get("")
async def serve_public_media(
    key: Annotated[str, Query()],
    exp: Annotated[int, Query()],
    sig: Annotated[str, Query()],
    request: Request,
) -> Response:
    """Stream an object-store blob to an unauthenticated caller holding a
    valid signature.

    Always 404 (never 401/403) so the endpoint never confirms which keys
    exist to someone probing it. The signature covers the key, so this can't
    be walked into an arbitrary-object read.
    """
    not_found = ChatwootHTTPException(
        status_code=404, detail={"error": "Resource could not be found"}
    )
    if not is_valid(_payload(key), exp, sig):
        raise not_found
    try:
        return await serve_file(
            presigned_put_url(key, method="GET"),
            part=request.headers.get("range"),
            content_type=mimetypes.guess_type(key)[0],
            cache="public, max-age=3600",
        )
    except httpx.HTTPError as exc:
        raise not_found from exc


__all__ = ["PUBLIC_MEDIA_TTL_SECONDS", "public_media_url", "router"]


# TikTok checks that we own the site's URL prefix (the legal pages and
# these links) by fetching a signature file it hands out. The frontend
# forwards ``/tiktok….txt`` at the site's root here (``next.config.mjs``). Its
# name and content are set in Ajustes → Instalación; until then (or for any
# other name) this answers 404 like an unknown path.
verification_router = APIRouter(tags=["uploads"])


def _listed(value: str) -> list[str]:
    """A setting that holds one or several entries, separated by commas,
    spaces or line breaks (production and each sandbox of the TikTok app
    have their own file)."""
    return [item for item in re.split(r"[\s,]+", value) if item]


@verification_router.get("/public/tiktok{code}.txt", include_in_schema=False)
async def serve_tiktok_verification(code: str) -> PlainTextResponse:
    settings = get_settings()
    names = _listed(settings.tiktok_verification_file)
    contents = _listed(settings.tiktok_verification_content)
    if f"tiktok{code}.txt" not in names or not contents:
        raise ChatwootHTTPException(
            status_code=404, detail={"error": "Resource could not be found"}
        )
    # Each file holds the code its name carries; a single content is
    # served as is.
    matching = [c for c in contents if c.endswith(f"={code}")]
    return PlainTextResponse(matching[0] if matching else contents[0])
