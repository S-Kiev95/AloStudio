"""Voice notes and images to text (F8): which still need it, and where the text goes.

The transcription worker (:mod:`app.workers.transcription`) holds the model;
this module holds the data:

* :func:`pending_audio` — audio attachments with no text yet, newest first:
  recent conversations are the ones people search, and the same loop
  backfills the old ones, as the meaning vectors do;
* :func:`save_transcript` — the text on the attachment
  (``meta["transcribed_text"]``, which the API already sends for audio, as
  Chatwoot does) and on its message (``messages.transcript``, which the
  search reads). The message's meaning vector is dropped so the next
  embeddings run makes it again with the words of the note, and the panel is
  told the message changed;
* :func:`mark_failed` / :func:`mark_skipped` — a file that will not download
  or decode is tried :data:`MAX_ATTEMPTS` times, a note longer than
  :data:`MAX_SECONDS` is never started.

Images go the same way (:func:`pending_images`, :func:`save_image_text`):
the text OCR reads in them — a screenshot, a receipt, a flyer — goes to
the attachment under the same key and to ``messages.image_text``. The API
does not send it (only audio carries ``transcribed_text``) and the panel
shows nothing new, so the panel is not told; an image without text is
done with ``""``.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import and_, delete, func, not_, or_
from sqlalchemy.orm.attributes import flag_modified
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.conversations.events import MESSAGE_UPDATED, dispatcher
from app.domains.conversations.message_embeddings import MessageEmbedding
from app.domains.conversations.models import (
    FILE_TYPE_AUDIO,
    FILE_TYPE_IMAGE,
    MESSAGE_TYPE_INCOMING,
    MESSAGE_TYPE_OUTGOING,
    Attachment,
    Message,
)

log = logging.getLogger(__name__)

TEXT_KEY = "transcribed_text"
STATE_KEY = "transcription"
STATUS_DONE = "done"
STATUS_FAILED = "failed"
STATUS_SKIPPED = "skipped"
MAX_ATTEMPTS = 3
# ~15 minutes of CPU at the 0.7x real time measured on the VPS; a note that
# long is rare and would hold the worker from every other one.
MAX_SECONDS = 10 * 60
# WhatsApp caps audio at 16 MB; anything bigger is not a voice note.
MAX_BYTES = 25 * 1024 * 1024
OCR_MODEL = "tesseract"
VOICE_PURPOSE = "voice_transcription"
IMAGE_PURPOSE = "image_ocr"


def _state(attachment: Attachment) -> dict[str, Any]:
    return dict((attachment.meta or {}).get(STATE_KEY) or {})


async def pending_audio(
    session: AsyncSession, *, limit: int, exclude: set[int] | None = None
) -> list[Attachment]:
    """Audio attachments to transcribe, newest first.

    Skips the ones already done, given up on or skipped, the ones a message
    deletion emptied, and ``exclude`` (tried already in this run)."""
    return await _pending(session, FILE_TYPE_AUDIO, limit=limit, exclude=exclude)


async def pending_images(
    session: AsyncSession, *, limit: int, exclude: set[int] | None = None
) -> list[Attachment]:
    """Images to read with OCR, newest first, by the same rules."""
    return await _pending(session, FILE_TYPE_IMAGE, limit=limit, exclude=exclude)


async def _pending(
    session: AsyncSession, file_type: int, *, limit: int, exclude: set[int] | None
) -> list[Attachment]:
    status = Attachment.meta[STATE_KEY]["status"].astext  # type: ignore[index]
    attempts = func.coalesce(
        Attachment.meta[STATE_KEY]["attempts"].as_integer(),  # type: ignore[index]
        0,
    )
    stmt = (
        select(Attachment)
        .join(Message, Message.id == Attachment.message_id)
        .where(
            Attachment.file_type == file_type,
            Attachment.external_url.is_not(None),  # type: ignore[union-attr]
            Message.message_type.in_(  # type: ignore[attr-defined]
                [MESSAGE_TYPE_INCOMING, MESSAGE_TYPE_OUTGOING]
            ),
            not_(
                func.coalesce(
                    Message.content_attributes["deleted"].astext == "true",  # type: ignore[index]
                    False,
                )
            ),
            not_(func.coalesce(Attachment.meta.has_key(TEXT_KEY), False)),  # type: ignore[union-attr]
            or_(
                status.is_(None),
                and_(status == STATUS_FAILED, attempts < MAX_ATTEMPTS),
            ),
        )
        .order_by(Attachment.id.desc())  # type: ignore[union-attr]
        .limit(limit)
    )
    if exclude:
        stmt = stmt.where(Attachment.id.not_in(exclude))  # type: ignore[union-attr]
    return list((await session.exec(stmt)).all())


async def save_transcript(
    session: AsyncSession,
    attachment: Attachment,
    *,
    text: str,
    language: str | None,
    seconds: float,
    model: str,
) -> Message | None:
    """Store what the note says and tell the panel. Commit is the caller's."""
    meta = dict(attachment.meta or {})
    meta[TEXT_KEY] = text
    meta[STATE_KEY] = {
        "status": STATUS_DONE,
        "model": model,
        "language": language,
        "seconds": round(seconds, 1),
    }
    attachment.meta = meta
    flag_modified(attachment, "meta")
    session.add(attachment)
    await session.flush()

    # Read again, whole: the message that came along with the attachment
    # has neither its attachments nor its conversation loaded, and neither
    # can load later inside async code — the realtime event needs both.
    message = (
        await session.exec(
            select(Message)
            .where(Message.id == attachment.message_id)
            .execution_options(populate_existing=True)
        )
    ).first()
    if message is None:
        return None
    # Every voice note of the message, in order: usually one.
    texts = [
        (a.meta or {}).get(TEXT_KEY) or ""
        for a in sorted(message.attachments or [], key=lambda a: a.id or 0)
        if a.file_type == FILE_TYPE_AUDIO
    ]
    message.transcript = "\n".join(t for t in texts if t) or None
    session.add(message)
    # Made without the note's words (or not made at all): the next run of
    # the embeddings cron makes it again from content and transcript.
    await session.exec(
        delete(MessageEmbedding).where(MessageEmbedding.message_id == message.id)  # type: ignore[arg-type]
    )
    await _record_usage(
        session,
        attachment=attachment,
        message=message,
        category=VOICE_PURPOSE,
        seconds=seconds,
        model=model or "whisper",
    )
    await session.flush()
    await dispatcher.dispatch(session, MESSAGE_UPDATED, message=message)
    return message


async def save_image_text(
    session: AsyncSession, attachment: Attachment, *, text: str, seconds: float
) -> Message | None:
    """Store the text read in an image (``""``: it has none). Commit is the
    caller's."""
    meta = dict(attachment.meta or {})
    meta[TEXT_KEY] = text
    meta[STATE_KEY] = {"status": STATUS_DONE, "model": OCR_MODEL, "seconds": round(seconds, 1)}
    attachment.meta = meta
    flag_modified(attachment, "meta")
    session.add(attachment)
    await session.flush()

    message = (
        await session.exec(
            select(Message)
            .where(Message.id == attachment.message_id)
            .execution_options(populate_existing=True)
        )
    ).first()
    if message is None:
        return None
    # Every image of the message, in order: an album sends several.
    texts = [
        (a.meta or {}).get(TEXT_KEY) or ""
        for a in sorted(message.attachments or [], key=lambda a: a.id or 0)
        if a.file_type == FILE_TYPE_IMAGE
    ]
    image_text = "\n".join(t for t in texts if t) or None
    if image_text != message.image_text:
        message.image_text = image_text
        session.add(message)
        # Made without these words: the embeddings cron makes it again.
        await session.exec(
            delete(MessageEmbedding).where(MessageEmbedding.message_id == message.id)  # type: ignore[arg-type]
        )
    await _record_usage(
        session,
        attachment=attachment,
        message=message,
        category=IMAGE_PURPOSE,
        seconds=0,
        model=OCR_MODEL,
    )
    await session.flush()
    return message


async def forget_text(session: AsyncSession, message: Message) -> None:
    """A deleted message: what its voice notes and images said goes with it,
    and so does its meaning vector, so the search no longer finds it by
    them. The message is already in the session (no ``add``: that would
    cascade to attachments a bulk delete just removed). Commit is the
    caller's."""
    message.transcript = None
    message.image_text = None
    await session.exec(
        delete(MessageEmbedding).where(MessageEmbedding.message_id == message.id)  # type: ignore[arg-type]
    )


async def _record_usage(
    session: AsyncSession,
    *,
    attachment: Attachment,
    message: Message,
    category: str,
    seconds: float,
    model: str,
) -> None:
    """A local reading in Gastos, at no cost: a voice note heard or an image
    read."""
    if attachment.id is None:
        return
    try:
        from datetime import UTC, datetime
        from decimal import Decimal

        from sqlalchemy.dialects.postgresql import insert

        from app.domains.usage.models import KIND_AI, UsageRecord

        now = datetime.now(UTC)
        values = {
            "account_id": message.account_id,
            "kind": KIND_AI,
            "occurred_at": now,
            "inbox_id": message.inbox_id,
            "category": category,
            "pricing_type": "local",
            "model": model,
            "audio_seconds": max(1, round(seconds)) if seconds > 0 else 0,
            "cost": Decimal("0"),
            "currency": "USD",
            "source_id": f"attachment:{attachment.id}",
        }
        stmt = insert(UsageRecord.__table__).values(  # type: ignore[attr-defined]
            **values, created_at=now, updated_at=now
        )
        async with session.begin_nested():
            await session.exec(  # type: ignore[call-overload]
                stmt.on_conflict_do_update(
                    constraint="uniq_usage_records_source",
                    set_={
                        "model": stmt.excluded.model,
                        "audio_seconds": stmt.excluded.audio_seconds,
                        "updated_at": stmt.excluded.updated_at,
                    },
                )
            )
    except Exception:
        log.exception("transcription.usage_record_failed attachment_id=%s", attachment.id)


async def mark_failed(session: AsyncSession, attachment: Attachment, *, reason: str) -> None:
    """One more failed try; after :data:`MAX_ATTEMPTS` it is never picked again."""
    state = _state(attachment)
    attempts = int(state.get("attempts") or 0) + 1
    state.update({"status": STATUS_FAILED, "attempts": attempts, "reason": reason[:120]})
    _write_state(session, attachment, state)
    log.warning(
        "transcription.failed attachment_id=%s attempts=%s reason=%s",
        attachment.id,
        attempts,
        reason,
    )


async def mark_skipped(session: AsyncSession, attachment: Attachment, *, reason: str) -> None:
    state = _state(attachment)
    state.update({"status": STATUS_SKIPPED, "reason": reason})
    _write_state(session, attachment, state)
    log.info("transcription.skipped attachment_id=%s reason=%s", attachment.id, reason)


def _write_state(session: AsyncSession, attachment: Attachment, state: dict[str, Any]) -> None:
    meta = dict(attachment.meta or {})
    meta[STATE_KEY] = state
    attachment.meta = meta
    flag_modified(attachment, "meta")
    session.add(attachment)


__all__ = [
    "IMAGE_PURPOSE",
    "MAX_ATTEMPTS",
    "MAX_BYTES",
    "MAX_SECONDS",
    "OCR_MODEL",
    "STATE_KEY",
    "TEXT_KEY",
    "VOICE_PURPOSE",
    "forget_text",
    "mark_failed",
    "mark_skipped",
    "pending_audio",
    "pending_images",
    "save_image_text",
    "save_transcript",
]
