"""The account's own Instagram posts, read from Meta, to pick one for a raffle."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.domains.inboxes.models import InstagramChannel
from app.domains.instagram.graph import graph_base, meta_error_text

log = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(20.0, connect=10.0)
_FIELDS = "id,caption,permalink,media_type,media_url,thumbnail_url,timestamp,username"
_RECENT = 24


class MediaError(Exception):
    """Meta didn't give the posts; the text is for the person."""


async def _get(channel: InstagramChannel, path: str, params: dict[str, Any]) -> dict[str, Any]:
    if not channel.access_token:
        raise MediaError("La cuenta de Instagram no tiene token: volvé a conectarla.")
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(
                f"{graph_base()}/{path}",
                params={**params, "access_token": channel.access_token},
            )
    except httpx.HTTPError as exc:
        # The type only: the URL carries the token.
        log.warning("raffles.media.transport err=%s", type(exc).__name__)
        raise MediaError("No se pudo conectar con Instagram.") from None
    if resp.status_code >= 400:
        raise MediaError(meta_error_text(resp))
    try:
        payload = resp.json()
    except ValueError:
        raise MediaError("Instagram respondió algo que no se pudo leer.") from None
    return payload if isinstance(payload, dict) else {}


def _present(raw: dict[str, Any]) -> dict[str, Any]:
    is_video = str(raw.get("media_type") or "").upper() == "VIDEO"
    return {
        "id": str(raw["id"]),
        "caption": raw.get("caption"),
        "permalink": raw.get("permalink"),
        "image_url": raw.get("thumbnail_url") or (None if is_video else raw.get("media_url")),
        "published_at": raw.get("timestamp"),
        "username": raw.get("username"),
    }


async def recent_media(channel: InstagramChannel) -> list[dict[str, Any]]:
    payload = await _get(
        channel, f"{channel.instagram_id}/media", {"fields": _FIELDS, "limit": _RECENT}
    )
    return [_present(m) for m in payload.get("data") or [] if isinstance(m, dict) and m.get("id")]


async def one_media(channel: InstagramChannel, ig_media_id: str) -> dict[str, Any]:
    payload = await _get(channel, ig_media_id, {"fields": _FIELDS})
    if not payload.get("id"):
        raise MediaError("No se encontró esa publicación en Instagram.")
    return _present(payload)


__all__ = ["MediaError", "one_media", "recent_media"]
