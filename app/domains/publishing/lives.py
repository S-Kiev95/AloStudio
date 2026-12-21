"""Live streams scheduled from AloStudio (YouTube).

There is no background job: YouTube is asked only while someone has the
live open, and what it answers is kept on the row, so ten people watching
the same chat cost the same as one. The quota belongs to the installation,
not to the account.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.domains.publishing.adapters import youtube_live as yt
from app.domains.publishing.adapters.youtube import (
    DESCRIPTION_MAX,
    PRIVACY_STATUSES,
    TITLE_MAX,
    YouTubeAdapter,
)
from app.domains.publishing.models import (
    CHANNEL_STATUS_ACTIVE,
    LIVE_STATE_CANCELED,
    LIVE_STATE_ENDED,
    LIVE_STATE_LIVE,
    LIVE_STATE_SCHEDULED,
    LiveBroadcast,
    PublishingChannel,
)

CHAT_EVERY = timedelta(seconds=15)
STATUS_EVERY = timedelta(seconds=15)
# On air the state changes once: it is asked for less often than the chat.
STATUS_EVERY_LIVE = timedelta(seconds=60)
# How far from its date a scheduled live is worth asking about in the list.
AROUND = timedelta(hours=12)
CHAT_KEEP = 300
LIST_MAX = 100

_STATES = {
    "liveStarting": LIVE_STATE_LIVE,
    "live": LIVE_STATE_LIVE,
    "complete": LIVE_STATE_ENDED,
    "revoked": LIVE_STATE_ENDED,
}


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _parse(raw: Any) -> datetime | None:
    try:
        return _aware(datetime.fromisoformat(str(raw))) if raw else None
    except ValueError:
        return None


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def _bad_gateway(exc: yt.LiveError) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=502, detail={"message": exc.message})


def _check(*, title: str, description: str, scheduled_for: datetime, privacy_status: str) -> None:
    if not title:
        raise _unprocessable("Poné el título del vivo.")
    if len(title) > TITLE_MAX:
        raise _unprocessable(f"El título no puede pasar de {TITLE_MAX} caracteres.")
    if len(description) > DESCRIPTION_MAX:
        raise _unprocessable(f"La descripción no puede pasar de {DESCRIPTION_MAX} caracteres.")
    if any(c in title + description for c in "<>"):
        raise _unprocessable("El título y la descripción no pueden tener los signos < ni >.")
    if privacy_status not in PRIVACY_STATUSES:
        raise _unprocessable("Elegí quién puede ver el vivo.")
    if scheduled_for <= _now():
        raise _unprocessable("La fecha del vivo tiene que ser futura.")


async def _channel_of(session: AsyncSession, live: LiveBroadcast) -> PublishingChannel:
    channel = await session.get(PublishingChannel, live.channel_id)
    assert channel is not None  # the row goes with its channel (cascade)
    return channel


async def get_live(session: AsyncSession, *, account_id: int, live_id: int) -> LiveBroadcast | None:
    return (
        await session.exec(
            select(LiveBroadcast).where(
                LiveBroadcast.id == live_id, LiveBroadcast.account_id == account_id
            )
        )
    ).first()


async def list_lives(session: AsyncSession, *, account_id: int) -> list[LiveBroadcast]:
    """The account's lives, latest date first; the ones that may have
    started or ended since are asked about."""
    rows = list(
        (
            await session.exec(
                select(LiveBroadcast)
                .where(LiveBroadcast.account_id == account_id)
                .order_by(col(LiveBroadcast.scheduled_for).desc())
                .limit(LIST_MAX)
            )
        ).all()
    )
    for row in rows:
        near = abs(_aware(row.scheduled_for) - _now()) < AROUND
        if row.state == LIVE_STATE_LIVE or (row.state == LIVE_STATE_SCHEDULED and near):
            await refresh(session, row, status_every=STATUS_EVERY_LIVE)
    return rows


async def create_live(
    session: AsyncSession,
    *,
    account_id: int,
    user_id: int | None,
    channel_id: int,
    title: str,
    description: str,
    scheduled_for: datetime,
    privacy_status: str,
    made_for_kids: bool,
    auto_stop: bool,
    thumbnail_media_id: int | None,
) -> tuple[LiveBroadcast, str | None]:
    """Schedule it on YouTube. The second value is what went wrong with the
    thumbnail, which never undoes the live."""
    title, description = title.strip(), description.strip()
    scheduled_for = _aware(scheduled_for)
    _check(
        title=title,
        description=description,
        scheduled_for=scheduled_for,
        privacy_status=privacy_status,
    )
    channel = await session.get(PublishingChannel, channel_id)
    if channel is None or channel.account_id != account_id or channel.network != "youtube":
        raise _unprocessable("Elegí un canal de YouTube conectado.")
    if channel.status != CHANNEL_STATUS_ACTIVE:
        raise _unprocessable(channel.status_message or "Volvé a conectar el canal de YouTube.")
    try:
        created = await yt.create_broadcast(
            session,
            channel,
            title=title,
            description=description,
            scheduled_for=scheduled_for,
            privacy_status=privacy_status,
            made_for_kids=made_for_kids,
            auto_stop=auto_stop,
        )
    except yt.LiveError as exc:
        await session.commit()  # keeps "reconnect" and the renewed token
        raise _bad_gateway(exc) from exc
    live = LiveBroadcast(
        account_id=account_id,
        channel_id=channel_id,
        created_by_id=user_id,
        title=title,
        description=description or None,
        scheduled_for=scheduled_for,
        privacy_status=privacy_status,
        made_for_kids=made_for_kids,
        auto_stop=auto_stop,
        **created,
    )
    session.add(live)
    await session.flush()
    warning = None
    if thumbnail_media_id is not None:
        warning = await _set_thumbnail(session, channel, live, thumbnail_media_id)
    return live, warning


async def _set_thumbnail(
    session: AsyncSession, channel: PublishingChannel, live: LiveBroadcast, media_id: int
) -> str | None:
    adapter = YouTubeAdapter()
    token = await adapter._access_token(session, channel)  # just renewed: doesn't ask
    async with httpx.AsyncClient(timeout=60.0) as client:
        return await adapter._set_thumbnail(
            session,
            client,
            {"Authorization": f"Bearer {token}"},
            live.account_id,
            live.external_id,
            media_id,
        )


async def update_live(
    session: AsyncSession,
    live: LiveBroadcast,
    *,
    title: str,
    description: str,
    scheduled_for: datetime,
    privacy_status: str,
) -> None:
    if live.state != LIVE_STATE_SCHEDULED:
        raise _unprocessable("Solo se puede cambiar un vivo que todavía no empezó.")
    changes = {
        "title": title.strip(),
        "description": description.strip(),
        "scheduled_for": _aware(scheduled_for),
        "privacy_status": privacy_status,
    }
    _check(**changes)  # type: ignore[arg-type]
    channel = await _channel_of(session, live)
    try:
        await yt.update_broadcast(session, channel, live.external_id, **changes)
    except yt.LiveError as exc:
        await session.commit()
        raise _bad_gateway(exc) from exc
    for name, value in changes.items():
        setattr(live, name, value)
    session.add(live)
    await session.flush()


async def end_live(session: AsyncSession, live: LiveBroadcast) -> None:
    if live.state != LIVE_STATE_LIVE:
        raise _unprocessable("El vivo no está en el aire.")
    try:
        await yt.end_broadcast(session, await _channel_of(session, live), live.external_id)
    except yt.LiveError as exc:
        await session.commit()
        raise _bad_gateway(exc) from exc
    live.state = LIVE_STATE_ENDED
    live.ended_at = _now()
    live.receiving = False
    session.add(live)
    await session.flush()


async def delete_live(session: AsyncSession, live: LiveBroadcast) -> None:
    """A scheduled live is taken off YouTube too; the recording of one that
    already ended stays on the channel."""
    if live.state == LIVE_STATE_SCHEDULED:
        # It may be on air already, with nobody looking: never cut that.
        await refresh(session, live, status_every=timedelta(0))
    if live.state == LIVE_STATE_LIVE:
        raise _unprocessable("El vivo está en el aire: terminalo antes de borrarlo.")
    if live.state == LIVE_STATE_SCHEDULED:
        problem = await yt.delete_broadcast(
            session, await _channel_of(session, live), live.external_id, live.stream_id
        )
        if problem:
            await session.commit()
            raise _bad_gateway(yt.LiveError(problem))
    await session.delete(live)
    await session.flush()


async def refresh(
    session: AsyncSession, live: LiveBroadcast, *, status_every: timedelta | None = None
) -> str | None:
    """Bring its state, and on air its chat, up to date when what is kept got
    old. Returns the problem, if any: the page still shows what it had."""
    if live.state in (LIVE_STATE_ENDED, LIVE_STATE_CANCELED):
        return None
    every = status_every
    if every is None:
        every = STATUS_EVERY_LIVE if live.state == LIVE_STATE_LIVE else STATUS_EVERY
    if not _due(live.status_read_at, every) and not _chat_due(live):
        return None
    # Someone else reading it right now is enough for everyone.
    locked = (
        await session.exec(
            select(LiveBroadcast)
            .where(LiveBroadcast.id == live.id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
    ).first()
    if locked is None:
        return None
    channel = await _channel_of(session, live)
    problem = None
    try:
        if _due(live.status_read_at, every):
            live.status_read_at = _now()
            _apply_status(
                live,
                await yt.read_status(session, channel, live.external_id, live.stream_id),
            )
        if _chat_due(live):
            await _read_chat(session, channel, live)
    except yt.LiveError as exc:
        problem = exc.message
    session.add(live)
    await session.flush()
    return problem


def _due(read_at: datetime | None, every: timedelta) -> bool:
    return read_at is None or _now() - _aware(read_at) >= every


def _chat_due(live: LiveBroadcast) -> bool:
    if live.state != LIVE_STATE_LIVE or not live.chat_id or live.chat.get("over"):
        return False
    wait = timedelta(milliseconds=int(live.chat.get("wait_ms") or 0))
    return _due(_parse(live.chat.get("read_at")), max(CHAT_EVERY, wait))


def _apply_status(live: LiveBroadcast, status: dict[str, Any]) -> None:
    if status["life_cycle"] is None:
        live.state = LIVE_STATE_CANCELED
        live.receiving = False
        return
    live.state = _STATES.get(str(status["life_cycle"]), LIVE_STATE_SCHEDULED)
    live.chat_id = status["chat_id"] or live.chat_id
    live.started_at = _parse(status["started_at"]) or live.started_at
    live.ended_at = _parse(status["ended_at"]) or live.ended_at
    live.receiving = bool(status["receiving"])


def _add_messages(live: LiveBroadcast, fresh: list[dict[str, Any]], **state: Any) -> None:
    kept = list(live.chat.get("messages") or [])
    known = {m["id"] for m in kept}
    kept += [m for m in fresh if m["id"] not in known]
    # A new dict: SQLAlchemy doesn't notice changes inside the JSON.
    live.chat = {**live.chat, **state, "messages": kept[-CHAT_KEEP:]}


async def _read_chat(
    session: AsyncSession, channel: PublishingChannel, live: LiveBroadcast
) -> None:
    assert live.chat_id is not None
    # Counted before asking, so a failure also waits for its turn.
    live.chat = {**live.chat, "read_at": _now().isoformat()}
    try:
        page = await yt.read_chat(session, channel, live.chat_id, live.chat.get("next_page_token"))
    except yt.LiveError as exc:
        if exc.code in yt.CHAT_OVER:
            live.chat = {**live.chat, "over": True}
        raise
    _add_messages(
        live,
        page["messages"],
        next_page_token=page["next_page_token"] or live.chat.get("next_page_token"),
        wait_ms=page["wait_ms"],
    )


async def send_chat(session: AsyncSession, live: LiveBroadcast, *, text: str) -> None:
    text = text.strip()
    if not text:
        raise _unprocessable("Escribí el mensaje.")
    if len(text) > yt.CHAT_TEXT_MAX:
        raise _unprocessable(f"El mensaje no puede pasar de {yt.CHAT_TEXT_MAX} caracteres.")
    if live.state != LIVE_STATE_LIVE or not live.chat_id:
        raise _unprocessable("El chat se abre cuando empieza el vivo.")
    channel = await _channel_of(session, live)
    try:
        sent = await yt.send_chat(session, channel, live.chat_id, text)
    except yt.LiveError as exc:
        await session.commit()
        raise _bad_gateway(exc) from exc
    if sent is not None:
        # The chat may have been read while this was being sent.
        await session.refresh(live, with_for_update=True)
        _add_messages(live, [sent])
        session.add(live)
        await session.flush()


def present_live(live: LiveBroadcast) -> dict[str, Any]:
    """What everyone in the account sees; the stream key goes apart."""
    return {
        "id": live.id,
        "channel_id": live.channel_id,
        "title": live.title,
        "description": live.description,
        "scheduled_for": _aware(live.scheduled_for).isoformat(),
        "privacy_status": live.privacy_status,
        "made_for_kids": live.made_for_kids,
        "auto_stop": live.auto_stop,
        "state": live.state,
        "receiving": live.receiving,
        "started_at": _aware(live.started_at).isoformat() if live.started_at else None,
        "ended_at": _aware(live.ended_at).isoformat() if live.ended_at else None,
        "permalink": f"https://www.youtube.com/watch?v={live.external_id}",
    }


def present_chat(live: LiveBroadcast) -> dict[str, Any]:
    return {
        "messages": live.chat.get("messages") or [],
        "open": live.state == LIVE_STATE_LIVE and bool(live.chat_id) and not live.chat.get("over"),
    }
