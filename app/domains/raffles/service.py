"""Instagram raffles: create one, draw it and tell the winner.

Nothing is sent by itself: the draw only ranks people, and a person
confirms each winner before anything goes out.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.core.i18n import t
from app.domains.inboxes.models import CHANNEL_TYPE_INSTAGRAM, Inbox, InstagramChannel
from app.domains.instagram import comments_client, graph
from app.domains.instagram import publishing_service as ig
from app.domains.instagram.autoreply import _fold
from app.domains.instagram.comments_client import CommentNode
from app.domains.raffles import media
from app.domains.raffles.models import (
    STATUS_DRAWING,
    STATUS_DRAWN,
    STATUS_OPEN,
    InstagramRaffle,
    InstagramRaffleEntry,
)

log = logging.getLogger(__name__)

MAX_WINNERS = 10
MAX_TERMS = 5000
MAX_MESSAGE = 1000
# Meta's window for a private reply, counted from the comment.
PRIVATE_REPLY_WINDOW = timedelta(days=7)
# 50 comments a page. Past this the draw refuses instead of leaving people out.
MAX_COMMENT_PAGES = 400
# A draw whose worker died can be started again after this.
DRAW_STALE_AFTER = timedelta(minutes=20)


def unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


# ---------------------------------------------------------------------------
# Who takes part, and in which order
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Participant:
    key: str
    username: str | None
    ig_comment_id: str
    text: str | None
    commented_at: datetime


def participants(
    comments: Iterable[CommentNode],
    *,
    closes_at: datetime,
    keyword: str | None,
    own_ids: set[str],
    own_username: str | None,
) -> list[Participant]:
    """One per person: top-level comments made before the close, with the
    word when one is asked for, without hidden ones or the account's own.

    A person's latest comment is the one kept: Meta only takes a private
    reply for 7 days after the comment, so it leaves the most time.
    """
    word = _fold(keyword.strip()) if keyword else ""
    own = own_username.lower() if own_username else None
    by_person: dict[str, Participant] = {}
    for node in comments:
        if node.parent_comment_id or node.hidden:
            continue
        at = ig._parse_ig_timestamp(node.timestamp)
        username = node.username.lower() if node.username else None
        # The username first: Meta gives it on every comment, the id not always.
        key = username or node.from_id
        if at is None or key is None or at > closes_at:
            continue
        if (own and username == own) or (node.from_id and node.from_id in own_ids):
            continue
        if word and word not in _fold(node.text or ""):
            continue
        kept = by_person.get(key)
        if kept is None or at > kept.commented_at:
            by_person[key] = Participant(key, node.username, node.ig_comment_id, node.text, at)
    return list(by_person.values())


def ticket(seed: str, key: str) -> str:
    return hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()


def rank(people: Iterable[Participant], seed: str) -> list[tuple[str, Participant]]:
    return sorted(((ticket(seed, p.key), p) for p in people), key=lambda pair: pair[0])


# ---------------------------------------------------------------------------
# Create and read
# ---------------------------------------------------------------------------
async def instagram_channel(
    session: AsyncSession, account_id: int, inbox_id: int
) -> InstagramChannel:
    inbox = (
        await session.exec(
            select(Inbox).where(
                Inbox.id == inbox_id,
                Inbox.account_id == account_id,
                Inbox.channel_type == CHANNEL_TYPE_INSTAGRAM,
            )
        )
    ).first()
    channel = await session.get(InstagramChannel, inbox.channel_id) if inbox else None
    if channel is None:
        raise unprocessable("Elegí una cuenta de Instagram conectada.")
    return channel


async def recent_media(session: AsyncSession, channel: InstagramChannel) -> list[dict[str, Any]]:
    with graph.graph_host(await ig._graph_host_for_channel(session, channel)):
        try:
            return await media.recent_media(channel)
        except media.MediaError as exc:
            raise unprocessable(str(exc)) from None


async def create_raffle(
    session: AsyncSession,
    *,
    account_id: int,
    user_id: int | None,
    inbox_id: int,
    ig_media_id: str,
    title: str,
    prize: str,
    terms: str,
    closes_at: datetime,
    keyword: str | None = None,
    winners: int = 1,
) -> InstagramRaffle:
    title, prize, terms = title.strip(), prize.strip(), terms.strip()
    keyword = (keyword or "").strip() or None
    if not title or len(title) > 120:
        raise unprocessable("Escribí un nombre de hasta 120 caracteres.")
    if not prize or len(prize) > MAX_MESSAGE:
        raise unprocessable("Escribí el premio.")
    if not terms or len(terms) > MAX_TERMS:
        raise unprocessable("Escribí las bases y condiciones, de hasta 5000 caracteres.")
    if keyword and len(keyword) > 64:
        raise unprocessable("La palabra puede tener hasta 64 caracteres.")
    if not 1 <= winners <= MAX_WINNERS:
        raise unprocessable(f"Puede haber entre 1 y {MAX_WINNERS} ganadores.")
    if closes_at.tzinfo is None:
        raise unprocessable("La fecha de cierre necesita su zona horaria.")
    if closes_at <= datetime.now(UTC):
        raise unprocessable("La fecha de cierre tiene que ser futura.")
    # It goes in a Graph URL: digits only.
    if not (ig_media_id.isascii() and ig_media_id.isdigit()):
        raise unprocessable("Elegí una publicación.")

    channel = await instagram_channel(session, account_id, inbox_id)
    with graph.graph_host(await ig._graph_host_for_channel(session, channel)):
        try:
            post = await media.one_media(channel, ig_media_id)
        except media.MediaError as exc:
            raise unprocessable(str(exc)) from None
    raffle = InstagramRaffle(
        account_id=account_id,
        user_id=user_id,
        channel_instagram_id=channel.id,
        ig_media_id=ig_media_id,
        owner_username=post["username"],
        permalink=post["permalink"],
        caption=post["caption"],
        title=title,
        prize=prize,
        terms=terms,
        keyword=keyword,
        winners=winners,
        closes_at=closes_at,
    )
    session.add(raffle)
    await session.flush()
    await session.refresh(raffle)
    return raffle


async def get_raffle(
    session: AsyncSession, account_id: int, raffle_id: int, *, lock: bool = False
) -> InstagramRaffle:
    stmt = select(InstagramRaffle).where(
        InstagramRaffle.id == raffle_id, InstagramRaffle.account_id == account_id
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    raffle = (await session.exec(stmt)).first()
    if raffle is None:
        raise ChatwootHTTPException(
            status_code=404, detail={"error": "Resource could not be found"}
        )
    return raffle


def present_raffle(raffle: InstagramRaffle, entries: int) -> dict[str, Any]:
    return {
        "id": raffle.id,
        "title": raffle.title,
        "prize": raffle.prize,
        "terms": raffle.terms,
        "keyword": raffle.keyword,
        "winners": raffle.winners,
        "closes_at": raffle.closes_at.isoformat(),
        "status": raffle.status,
        "drawn_at": raffle.drawn_at.isoformat() if raffle.drawn_at else None,
        "seed": raffle.seed,
        "error": raffle.error,
        "permalink": raffle.permalink,
        "caption": raffle.caption,
        "entries": entries,
    }


async def list_raffles(session: AsyncSession, account_id: int) -> list[dict[str, Any]]:
    count = (
        select(InstagramRaffleEntry.raffle_id, func.count().label("n"))
        .where(InstagramRaffleEntry.account_id == account_id)
        .group_by(InstagramRaffleEntry.raffle_id)
        .subquery()
    )
    rows = await session.exec(
        select(InstagramRaffle, count.c.n)
        .outerjoin(count, count.c.raffle_id == InstagramRaffle.id)
        .where(InstagramRaffle.account_id == account_id)
        .order_by(InstagramRaffle.id.desc())  # type: ignore[union-attr]
    )
    return [present_raffle(raffle, n or 0) for raffle, n in rows.all()]


async def _entries(
    session: AsyncSession, raffle: InstagramRaffle, limit: int | None = None
) -> list[InstagramRaffleEntry]:
    stmt = (
        select(InstagramRaffleEntry)
        .where(InstagramRaffleEntry.raffle_id == raffle.id)
        .order_by(InstagramRaffleEntry.position)  # type: ignore[arg-type]
    )
    return list((await session.exec(stmt.limit(limit) if limit else stmt)).all())


async def _current(session: AsyncSession, raffle: InstagramRaffle) -> list[InstagramRaffleEntry]:
    """The winners as of now: the first places nobody discarded."""
    stmt = (
        select(InstagramRaffleEntry)
        .where(
            InstagramRaffleEntry.raffle_id == raffle.id,
            InstagramRaffleEntry.discarded_at.is_(None),  # type: ignore[union-attr]
        )
        .order_by(InstagramRaffleEntry.position)  # type: ignore[arg-type]
        .limit(raffle.winners)
    )
    return list((await session.exec(stmt)).all())


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def present_entry(entry: InstagramRaffleEntry) -> dict[str, Any]:
    until = entry.commented_at + PRIVATE_REPLY_WINDOW
    return {
        "id": entry.id,
        "position": entry.position,
        "username": entry.username,
        "text": entry.text,
        "commented_at": entry.commented_at.isoformat(),
        "discarded_at": _iso(entry.discarded_at),
        "discard_reason": entry.discard_reason,
        "public_replied_at": _iso(entry.public_replied_at),
        "private_replied_at": _iso(entry.private_replied_at),
        "private_until": until.isoformat(),
        "can_write_privately": datetime.now(UTC) < until,
    }


async def raffle_detail(session: AsyncSession, raffle: InstagramRaffle) -> dict[str, Any]:
    total = (
        await session.exec(
            select(func.count())
            .select_from(InstagramRaffleEntry)
            .where(InstagramRaffleEntry.raffle_id == raffle.id)
        )
    ).one()
    discarded = (
        await session.exec(
            select(InstagramRaffleEntry)
            .where(
                InstagramRaffleEntry.raffle_id == raffle.id,
                InstagramRaffleEntry.discarded_at.is_not(None),  # type: ignore[union-attr]
            )
            .order_by(InstagramRaffleEntry.position)  # type: ignore[arg-type]
        )
    ).all()
    return {
        **present_raffle(raffle, total),
        "current_winners": [present_entry(e) for e in await _current(session, raffle)],
        "discarded": [present_entry(e) for e in discarded],
    }


async def entries_table(
    session: AsyncSession, raffle: InstagramRaffle, locale: str
) -> tuple[list[str], list[list[Any]]]:
    headers = [
        t(f"raffles.export.{name}", locale)
        for name in ("position", "username", "comment", "date", "participant", "ticket", "seed")
    ]
    return headers, [
        [
            e.position,
            e.username or "",
            e.text or "",
            e.commented_at.isoformat(),
            e.participant,
            e.ticket,
            raffle.seed or "",
        ]
        for e in await _entries(session, raffle)
    ]


# ---------------------------------------------------------------------------
# Draw
# ---------------------------------------------------------------------------
async def start_draw(session: AsyncSession, raffle: InstagramRaffle) -> None:
    """Claim the draw. ``raffle`` comes locked; the caller commits, then queues it."""
    now = datetime.now(UTC)
    if raffle.status == STATUS_DRAWN:
        raise unprocessable("Este sorteo ya se hizo.")
    if raffle.closes_at > now:
        raise unprocessable("Todavía no cerró: se puede sortear desde la fecha de cierre.")
    if (
        raffle.status == STATUS_DRAWING
        and raffle.draw_started_at
        and now - raffle.draw_started_at < DRAW_STALE_AFTER
    ):
        raise unprocessable("El sorteo ya se está haciendo.")
    raffle.status = STATUS_DRAWING
    raffle.draw_started_at = now
    raffle.error = None
    session.add(raffle)
    await session.flush()


async def _read_people(
    session: AsyncSession, raffle: InstagramRaffle
) -> tuple[list[Participant], str | None]:
    channel = (
        await session.get(InstagramChannel, raffle.channel_instagram_id)
        if raffle.channel_instagram_id
        else None
    )
    if channel is None:
        return [], "La cuenta de Instagram del sorteo ya no está conectada."
    with graph.graph_host(await ig._graph_host_for_channel(session, channel)):
        res = await comments_client.fetch_comments(
            channel, ig_media_id=raffle.ig_media_id, max_pages=MAX_COMMENT_PAGES
        )
    if not res.ok:
        return [], f"Instagram no dio los comentarios: {res.error_message or res.error_code}"
    if res.has_more:
        # A draw over part of the list would leave people out.
        return [], "La publicación tiene demasiados comentarios para sortear desde acá."
    people = participants(
        res.comments,
        closes_at=raffle.closes_at,
        keyword=raffle.keyword,
        own_ids={channel.instagram_id},
        own_username=raffle.owner_username,
    )
    return people, None if people else "Nadie cumple las condiciones para participar."


async def run_draw(session: AsyncSession, raffle_id: int, started_at: datetime) -> bool:
    """Read every comment, rank the people and save it. Commits.

    ``started_at`` names the attempt: one that went stale and was started
    again must not finish over the new one."""

    def mine(row: InstagramRaffle | None) -> bool:
        return (
            row is not None
            and row.status == STATUS_DRAWING
            and row.draw_started_at == started_at
        )

    raffle = await session.get(InstagramRaffle, raffle_id)
    if raffle is None or not mine(raffle):
        return False
    try:
        people, error = await _read_people(session, raffle)
    except Exception:
        log.exception("raffles.draw_failed raffle=%s", raffle_id)
        people, error = [], "No se pudo hacer el sorteo. Probá de nuevo."

    raffle = (
        await session.exec(
            select(InstagramRaffle)
            .where(InstagramRaffle.id == raffle_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).first()
    if raffle is None or not mine(raffle):
        return False
    if error:
        raffle.status = STATUS_OPEN
        raffle.error = error
    else:
        # Picked with the list already closed, so it can't favour anyone.
        seed = secrets.token_hex(32)
        for position, (number, person) in enumerate(rank(people, seed), start=1):
            session.add(
                InstagramRaffleEntry(
                    account_id=raffle.account_id,
                    raffle_id=raffle_id,
                    position=position,
                    participant=person.key,
                    ticket=number,
                    username=person.username,
                    ig_comment_id=person.ig_comment_id,
                    text=person.text,
                    commented_at=person.commented_at,
                )
            )
        raffle.seed = seed
        raffle.status = STATUS_DRAWN
        raffle.drawn_at = datetime.now(UTC)
    session.add(raffle)
    await session.commit()
    log.info("raffles.draw raffle=%s people=%s ok=%s", raffle_id, len(people), not error)
    return not error


# ---------------------------------------------------------------------------
# Winners
# ---------------------------------------------------------------------------
async def _winner(
    session: AsyncSession, raffle: InstagramRaffle, entry_id: int
) -> InstagramRaffleEntry:
    """``raffle`` comes locked, which keeps two people off the same winner."""
    for entry in await _current(session, raffle):
        if entry.id == entry_id:
            await session.refresh(entry)
            return entry
    raise unprocessable("Esa persona no es ganadora en este momento.")


async def discard(
    session: AsyncSession, raffle: InstagramRaffle, entry_id: int, reason: str
) -> None:
    """Take a winner out; the next place goes in."""
    reason = reason.strip()
    if not reason or len(reason) > 300:
        raise unprocessable("Escribí el motivo, de hasta 300 caracteres.")
    entry = await _winner(session, raffle, entry_id)
    if entry.public_replied_at or entry.private_replied_at:
        raise unprocessable("A esta persona ya se le avisó que ganó.")
    entry.discarded_at = datetime.now(UTC)
    entry.discard_reason = reason
    session.add(entry)
    await session.flush()


async def notify(
    session: AsyncSession,
    raffle: InstagramRaffle,
    entry_id: int,
    *,
    public_message: str | None,
    private_message: str | None,
) -> list[str]:
    """Tell a winner: a reply under their comment, a private message, or both.

    Returns what failed. What already went out isn't sent again, so trying
    again only sends what is missing. Commits after the public reply, so a
    later failure can't forget it."""
    from app.domains.instagram.autoreply_service import record_private_reply
    from app.domains.instagram.sender import send_private_reply_instagram

    public = (public_message or "").strip()
    private = (private_message or "").strip()
    if not public and not private:
        raise unprocessable("Escribí al menos un mensaje.")
    if max(len(public), len(private)) > MAX_MESSAGE:
        raise unprocessable(f"Cada mensaje puede tener hasta {MAX_MESSAGE} caracteres.")
    entry = await _winner(session, raffle, entry_id)
    channel = (
        await session.get(InstagramChannel, raffle.channel_instagram_id)
        if raffle.channel_instagram_id
        else None
    )
    if channel is None:
        raise unprocessable("La cuenta de Instagram del sorteo ya no está conectada.")

    comment = await ig.upsert_comment(
        session,
        account_id=raffle.account_id,
        channel_instagram_id=channel.id,  # type: ignore[arg-type]
        ig_comment_id=entry.ig_comment_id,
        ig_media_id=raffle.ig_media_id,
        from_username=entry.username,
        text=entry.text,
        ig_created_at=entry.commented_at,
    )
    failed: list[str] = []

    if public and entry.public_replied_at is None:
        try:
            await ig.reply_comment_on_meta(
                session,
                channel=channel,
                account_id=raffle.account_id,
                parent_comment=comment,
                message=public,
            )
        except ChatwootHTTPException as exc:
            log.warning("raffles.public_reply_failed entry=%s err=%s", entry.id, exc.detail)
            failed.append("public")
        else:
            entry.public_replied_at = datetime.now(UTC)
            session.add(entry)
            await session.commit()
            # The commit dropped the lock: take it again for the private one.
            raffle = await get_raffle(session, raffle.account_id, raffle.id, lock=True)  # type: ignore[arg-type]
            await session.refresh(entry)

    if private and entry.private_replied_at is None:
        if datetime.now(UTC) >= entry.commented_at + PRIVATE_REPLY_WINDOW:
            failed.append("private_expired")
        else:
            with graph.graph_host(await ig._graph_host_for_channel(session, channel)):
                sent = await send_private_reply_instagram(
                    channel=channel, ig_comment_id=entry.ig_comment_id, text=private
                )
            if not sent.ok:
                failed.append("private")
            else:
                entry.private_replied_at = datetime.now(UTC)
                session.add(entry)
                await session.commit()
                if sent.recipient_igsid:
                    try:
                        await record_private_reply(
                            session,
                            comment=comment,
                            channel=channel,
                            text=private,
                            recipient_igsid=sent.recipient_igsid,
                            message_id=sent.message_id,
                            automation="instagram_raffle",
                        )
                    except Exception:
                        # Already delivered: only the copy in the inbox is missing.
                        log.exception("raffles.record_failed entry=%s", entry_id)
                        await session.rollback()
    await session.commit()
    return failed


__all__ = [
    "Participant",
    "create_raffle",
    "discard",
    "entries_table",
    "get_raffle",
    "instagram_channel",
    "list_raffles",
    "notify",
    "participants",
    "present_raffle",
    "raffle_detail",
    "rank",
    "recent_media",
    "run_draw",
    "start_draw",
    "ticket",
    "unprocessable",
]
