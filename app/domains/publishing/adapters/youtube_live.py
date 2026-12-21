"""YouTube live streams: the YouTube Live Streaming API calls.

AloStudio schedules the live and reads its chat; the video itself is sent
by an encoder such as OBS to the address and key YouTube gives.

  * ``liveBroadcasts.insert`` (the event people see), ``liveStreams.insert``
    (where the video goes in) and ``liveBroadcasts.bind`` (one to the other).
    ``enableAutoStart`` puts it on air when the video arrives. Every live gets
    its own stream key: with a shared one, turning OBS on would also start
    the other lives scheduled with it.
  * ``liveChatMessages.list`` and ``.insert``: the chat, as the channel.

They all take the ``youtube.force-ssl`` permission the channel already gives
for its comments. Quota, shared by the whole installation (10,000 units a
day): 1 per broadcast or stream call, 5 per chat read, 20 per chat message.
"""

from __future__ import annotations

import contextlib
from datetime import datetime
from typing import Any

import httpx
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.publishing.adapters.base import mark_reconnect
from app.domains.publishing.adapters.youtube import (
    API_BASE,
    YouTubeAdapter,
    _error_of,
    _YouTubeError,
)
from app.domains.publishing.models import PublishingChannel

CHAT_TEXT_MAX = 200
CHAT_PAGE = 200

# ``errors[0].reason`` of the live endpoints → message in Spanish.
_LIVE_REASONS = {
    "liveStreamingNotEnabled": (
        "El canal no tiene habilitados los vivos. Activalos en youtube.com/features "
        "(YouTube pide verificar el teléfono) y probá de nuevo."
    ),
    "livePermissionBlocked": "YouTube le bloqueó los vivos a este canal por ahora.",
    "insufficientLivePermissions": "Esta cuenta no tiene permiso para hacer vivos en el canal.",
    "invalidScheduledStartTime": "YouTube no aceptó la fecha: tiene que ser futura y cercana.",
    "userRequestsExceedRateLimit": "Se crearon muchos vivos seguidos; esperá un rato.",
    "userBroadcastsExceedLimit": "El canal llegó al límite de vivos que YouTube deja crear.",
    "liveBroadcastNotFound": "El vivo ya no está en YouTube.",
    "invalidTransition": "YouTube no puede terminar el vivo en este momento.",
    "liveChatDisabled": "Este vivo tiene el chat desactivado.",
    "liveChatEnded": "El chat de este vivo ya terminó.",
    "liveChatNotFound": "Este vivo ya no tiene chat.",
    "rateLimitExceeded": "Se mandaron mensajes muy seguido; esperá unos segundos.",
}

GONE = "liveBroadcastNotFound"
CHAT_OVER = ("liveChatDisabled", "liveChatEnded", "liveChatNotFound")


class LiveError(Exception):
    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


async def _call(
    session: AsyncSession,
    channel: PublishingChannel,
    method: str,
    path: str,
    *,
    params: dict[str, Any],
    json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One call to the API as the channel; :class:`LiveError` if it fails."""
    try:
        token = await YouTubeAdapter()._access_token(session, channel)
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.request(
                method,
                f"{API_BASE}/{path}",
                params=params,
                json=json,
                headers={"Authorization": f"Bearer {token}"},
            )
        error = _error_of(resp)
        if error is not None:
            raise error
        body: dict[str, Any] = resp.json() if resp.content else {}
        return body
    except _YouTubeError as exc:
        if exc.reconnect:
            await mark_reconnect(session, channel.id, exc.message)  # type: ignore[arg-type]
        raise LiveError(_LIVE_REASONS.get(exc.code or "", exc.message), exc.code) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise LiveError("No se pudo conectar con YouTube; probá de nuevo.", "network") from exc


def _event(
    *, title: str, description: str, scheduled_for: datetime, privacy_status: str
) -> dict[str, Any]:
    return {
        "snippet": {
            "title": title,
            "description": description,
            "scheduledStartTime": scheduled_for.isoformat(),
        },
        "status": {"privacyStatus": privacy_status},
    }


async def create_broadcast(
    session: AsyncSession,
    channel: PublishingChannel,
    *,
    title: str,
    description: str,
    scheduled_for: datetime,
    privacy_status: str,
    made_for_kids: bool,
    auto_stop: bool,
) -> dict[str, Any]:
    """Schedule the live and get where to send the video. A failure halfway
    takes the event down, so the channel doesn't keep one nobody can use."""
    event = _event(
        title=title,
        description=description,
        scheduled_for=scheduled_for,
        privacy_status=privacy_status,
    )
    event["status"]["selfDeclaredMadeForKids"] = made_for_kids
    event["contentDetails"] = {
        "enableAutoStart": True,
        "enableAutoStop": auto_stop,
        # Without the preview stage the live goes straight on air.
        "monitorStream": {"enableMonitorStream": False},
    }
    broadcast = await _call(
        session,
        channel,
        "POST",
        "liveBroadcasts",
        params={"part": "snippet,status,contentDetails"},
        json=event,
    )
    broadcast_id = str(broadcast.get("id") or "")
    if not broadcast_id:
        raise LiveError("YouTube no devolvió el vivo creado.")
    stream_id: str | None = None
    try:
        stream = await _call(
            session,
            channel,
            "POST",
            "liveStreams",
            params={"part": "snippet,cdn,contentDetails"},
            json={
                "snippet": {"title": title},
                "cdn": {
                    "ingestionType": "rtmp",
                    "resolution": "variable",
                    "frameRate": "variable",
                },
                "contentDetails": {"isReusable": False},
            },
        )
        stream_id = str(stream.get("id") or "") or None
        ingestion = (stream.get("cdn") or {}).get("ingestionInfo") or {}
        address = ingestion.get("rtmpsIngestionAddress") or ingestion.get("ingestionAddress")
        key = ingestion.get("streamName")
        if not stream_id or not address or not key:
            raise LiveError("YouTube no devolvió la clave para transmitir.")
        await _call(
            session,
            channel,
            "POST",
            "liveBroadcasts/bind",
            params={"id": broadcast_id, "streamId": stream_id, "part": "id"},
        )
    except LiveError:
        await delete_broadcast(session, channel, broadcast_id, stream_id)
        raise
    return {
        "external_id": broadcast_id,
        "stream_id": stream_id,
        "chat_id": (broadcast.get("snippet") or {}).get("liveChatId"),
        "ingest": {"address": str(address), "key": str(key)},
    }


async def update_broadcast(
    session: AsyncSession, channel: PublishingChannel, broadcast_id: str, **event: Any
) -> None:
    await _call(
        session,
        channel,
        "PUT",
        "liveBroadcasts",
        params={"part": "snippet,status"},
        json={"id": broadcast_id, **_event(**event)},
    )


async def end_broadcast(
    session: AsyncSession, channel: PublishingChannel, broadcast_id: str
) -> None:
    try:
        await _call(
            session,
            channel,
            "POST",
            "liveBroadcasts/transition",
            params={"id": broadcast_id, "broadcastStatus": "complete", "part": "id"},
        )
    except LiveError as exc:
        if exc.code != "redundantTransition":  # it had just ended by itself
            raise


async def delete_broadcast(
    session: AsyncSession,
    channel: PublishingChannel,
    broadcast_id: str,
    stream_id: str | None,
) -> str | None:
    """Take the live off the channel, with its stream key. Returns the
    problem when the live is still there; a leftover key is harmless."""
    problem: str | None = None
    try:
        await _call(session, channel, "DELETE", "liveBroadcasts", params={"id": broadcast_id})
    except LiveError as exc:
        if exc.code != GONE:
            problem = exc.message
    if stream_id and problem is None:
        with contextlib.suppress(LiveError):
            await _call(session, channel, "DELETE", "liveStreams", params={"id": stream_id})
    return problem


async def read_status(
    session: AsyncSession, channel: PublishingChannel, broadcast_id: str, stream_id: str | None
) -> dict[str, Any]:
    """YouTube's own state of the live (``None`` when it was deleted there),
    its chat, and whether video is arriving."""
    body = await _call(
        session,
        channel,
        "GET",
        "liveBroadcasts",
        params={"part": "snippet,status", "id": broadcast_id},
    )
    items = body.get("items") or []
    if not items:
        return {"life_cycle": None}
    snippet = items[0].get("snippet") or {}
    life_cycle = (items[0].get("status") or {}).get("lifeCycleStatus")
    receiving = False
    if stream_id and life_cycle not in ("complete", "revoked"):
        body = await _call(
            session, channel, "GET", "liveStreams", params={"part": "status", "id": stream_id}
        )
        streams = body.get("items") or []
        receiving = bool(streams) and (
            (streams[0].get("status") or {}).get("streamStatus") == "active"
        )
    return {
        "life_cycle": life_cycle,
        "chat_id": snippet.get("liveChatId"),
        "started_at": snippet.get("actualStartTime"),
        "ended_at": snippet.get("actualEndTime"),
        "receiving": receiving,
    }


def _message_of(raw: dict[str, Any]) -> dict[str, Any] | None:
    snippet = raw.get("snippet") or {}
    text = snippet.get("displayMessage")
    if not raw.get("id") or not text:
        return None
    author = raw.get("authorDetails") or {}
    return {
        "id": str(raw["id"]),
        "author": author.get("displayName"),
        "author_avatar": author.get("profileImageUrl"),
        "from_channel": bool(author.get("isChatOwner")),
        "text": str(text),
        "published_at": snippet.get("publishedAt"),
    }


async def read_chat(
    session: AsyncSession, channel: PublishingChannel, chat_id: str, page_token: str | None
) -> dict[str, Any]:
    """The messages since ``page_token`` (the recent ones without it)."""
    params: dict[str, Any] = {
        "liveChatId": chat_id,
        "part": "snippet,authorDetails",
        "maxResults": CHAT_PAGE,
        "hl": "es",
    }
    if page_token:
        params["pageToken"] = page_token
    body = await _call(session, channel, "GET", "liveChat/messages", params=params)
    messages = [_message_of(m) for m in body.get("items") or [] if isinstance(m, dict)]
    return {
        "messages": [m for m in messages if m is not None],
        "next_page_token": body.get("nextPageToken"),
        "wait_ms": int(body.get("pollingIntervalMillis") or 0),
    }


async def send_chat(
    session: AsyncSession, channel: PublishingChannel, chat_id: str, text: str
) -> dict[str, Any] | None:
    body = await _call(
        session,
        channel,
        "POST",
        "liveChat/messages",
        params={"part": "snippet,authorDetails"},
        json={
            "snippet": {
                "liveChatId": chat_id,
                "type": "textMessageEvent",
                "textMessageDetails": {"messageText": text},
            }
        },
    )
    return _message_of(body)
