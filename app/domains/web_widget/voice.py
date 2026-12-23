"""Talking to the AI from the website's chat (F22, step 3).

The visitor's browser offers its audio, the voice process (``app.voice``)
answers it, and the call is one more of the conversation (``calls``, with
``provider`` ``web``). The AI is the one that answers this chat in writing:
its instructions, knowledge bases and permissions, so there is nothing to
write twice; the inbox only says whether it talks, and with which voice.

Only for visitors with a verified email, ``VISITOR_SECONDS`` a day each: a
nameless one would get new minutes by clearing the browser. The inbox can also
limit what all of them talk in a day (``daily_minutes``). When the AI
can't help, a person goes on in writing, in the same chat.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.errors import ChatwootHTTPException
from app.domains.ai_agent.gate import taker_for
from app.domains.billing.service import plan_allows_calls
from app.domains.calls import service as calls
from app.domains.calls import voice
from app.domains.calls.models import (
    ACTIVE_STATUSES,
    AI_MODE_OFF,
    CALL_COMPLETED,
    PROVIDER_WEB,
    Call,
    CallInboxSettings,
)
from app.domains.contacts.models import Contact
from app.domains.conversations.models import (
    CONVERSATION_STATUS_OPEN,
    CONVERSATION_STATUS_SNOOZED,
    Conversation,
)
from app.domains.csat.service import rate_voice_call
from app.domains.inboxes.models import Inbox

log = logging.getLogger(__name__)

# What each visitor can talk in a day (owner, 2026-12-22).
VISITOR_SECONDS = 180
VISITOR_WINDOW = timedelta(days=1)
# With less than this left there is no time for a question and its answer.
LEAST_SECONDS = 20


def _refusal(status_code: int, code: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=status_code, detail={"message": code, "code": code})


async def seconds_offered(session: AsyncSession, inbox: Inbox) -> int:
    """How long this chat lets its visitors talk to the AI; 0, it doesn't:
    the inbox has it off, the plan doesn't include calls, there is no voice
    set up, or no AI answers this chat right now."""
    if not voice.ready() or inbox.id is None:
        return 0
    row = await calls.inbox_settings(session, inbox.id)
    if row is None or row.ai_mode == AI_MODE_OFF:
        return 0
    if not await plan_allows_calls(session, inbox.account_id):
        return 0
    left = await _chat_seconds_left(session, row)
    if left is not None and left < LEAST_SECONDS:
        return 0
    return VISITOR_SECONDS if await taker_for(session, inbox) is not None else 0


async def _chat_seconds_left(session: AsyncSession, row: CallInboxSettings) -> int | None:
    """What is left of the chat's ``daily_minutes``; None, it has no limit.
    A call under way counts whole: its length comes when it ends."""
    if row.daily_minutes is None:
        return None
    calls_today = await session.exec(
        select(Call.status, Call.duration_seconds).where(
            Call.inbox_id == row.inbox_id,
            Call.provider == PROVIDER_WEB,
            col(Call.created_at) > datetime.now(UTC) - VISITOR_WINDOW,
        )
    )
    used = sum(
        VISITOR_SECONDS if status in ACTIVE_STATUSES else seconds or 0
        for status, seconds in calls_today.all()
    )
    return max(row.daily_minutes * 60 - used, 0)


async def _web_calls(session: AsyncSession, contact_id: int) -> list[Call]:
    rows = await session.exec(
        select(Call).where(
            Call.contact_id == contact_id,
            Call.provider == PROVIDER_WEB,
            col(Call.created_at) > datetime.now(UTC) - VISITOR_WINDOW,
        )
    )
    return list(rows.all())


async def hang_up(session: AsyncSession, contact_id: int) -> None:
    """End what this visitor has under way. The voice process then brings
    the exact length (``calls.voice.ai_call_over``)."""
    for call in await _web_calls(session, contact_id):
        if call.status in ACTIVE_STATUSES:
            await voice.end_ai_call(call.provider_call_id)
            await calls.finish(session, call=call, status=CALL_COMPLETED)


async def rate(
    session: AsyncSession,
    contact_id: int,
    *,
    message_id: int,
    rating: int,
    feedback: str | None,
) -> None:
    """What this visitor thought of a call of theirs."""
    call = (
        await session.exec(
            select(Call).where(
                Call.message_id == message_id,
                Call.contact_id == contact_id,
                Call.provider == PROVIDER_WEB,
            )
        )
    ).first()
    if call is None:
        raise _refusal(404, "no_call")
    await rate_voice_call(session, call=call, rating=rating, feedback_message=feedback)
    await calls.broadcast_call(session, call)


async def start(
    session: AsyncSession,
    *,
    inbox: Inbox,
    contact: Contact,
    conversation: Conversation | None,
    sdp: str,
) -> tuple[Call, str, int]:
    """The AI answers this visitor. Returns the call (not saved yet: see
    :func:`keep`), our side of the audio and how many seconds it lasts."""
    if not await seconds_offered(session, inbox):
        raise _refusal(409, "voice_off")
    if conversation is not None and conversation.status in (
        CONVERSATION_STATUS_OPEN,
        CONVERSATION_STATUS_SNOOZED,
    ):
        raise _refusal(409, "with_a_person")
    from app.domains.usage.limits import limit_reached
    from app.domains.usage.models import KIND_AI

    if await limit_reached(session, inbox.account_id, KIND_AI):
        raise _refusal(409, "voice_off")
    assert contact.id is not None and inbox.id is not None
    # One at a time per person: two at once would each count the same minutes.
    # (``key_share``: the voice process can still write about this contact.)
    await session.exec(
        select(Contact.id).where(Contact.id == contact.id).with_for_update(key_share=True)
    )
    await hang_up(session, contact.id)
    used = sum(c.duration_seconds or 0 for c in await _web_calls(session, contact.id))
    left = VISITOR_SECONDS - used
    if left < LEAST_SECONDS:
        raise _refusal(429, "no_minutes")
    chosen = await calls.inbox_settings(session, inbox.id)
    if chosen is not None and chosen.daily_minutes is not None:
        # In turns, until this call is saved: the next one has to count it.
        await session.exec(
            select(CallInboxSettings.inbox_id)
            .where(CallInboxSettings.inbox_id == inbox.id)
            .with_for_update()
        )
        chat_left = await _chat_seconds_left(session, chosen) or 0
        if chat_left < LEAST_SECONDS:
            raise _refusal(409, "voice_off")
        left = min(left, chat_left)

    call = Call(
        account_id=inbox.account_id,
        inbox_id=inbox.id,
        contact_id=contact.id,
        provider=PROVIDER_WEB,
        provider_call_id=f"web.{uuid.uuid4().hex}",
    )
    row = await voice.settings_of(session, call)
    assert row is not None
    spec = await voice.call_spec(session, call, row, offer=sdp, max_seconds=left)
    try:
        answer = await voice.start_ai_call(spec)
    except voice.VoiceError as exc:
        log.warning("web_widget.voice.failed inbox_id=%s error=%s", inbox.id, exc)
        raise _refusal(503, "voice_busy") from exc
    return call, answer, left


async def keep(
    session: AsyncSession, *, call: Call, contact: Contact, conversation: Conversation
) -> Call:
    """Put the call the AI just answered in the conversation."""
    saved = await calls.start_inbound(
        session,
        conversation=conversation,
        contact=contact,
        provider=call.provider,
        provider_call_id=call.provider_call_id,
        from_number=None,
        to_number=None,
        sdp_offer=None,
        by_ai=True,
    )
    assert saved is not None
    await calls.mark_in_progress(session, call=saved)
    return saved


async def panel_state(session: AsyncSession, inbox: Inbox) -> dict[str, Any]:
    """Ajustes → the chat's inbox: what is chosen, and what is missing."""
    assert inbox.id is not None
    row = await calls.inbox_settings(session, inbox.id)
    return {
        "enabled": row is not None and row.ai_mode != AI_MODE_OFF,
        "ai_voice": voice.voice_of(row),
        "ai_voices": list(voice.voices()),
        "ai_available": voice.ready(),
        "ai_answers": await taker_for(session, inbox) is not None,
        "visitor_seconds": VISITOR_SECONDS,
        "daily_minutes": row.daily_minutes if row is not None else None,
        "model": get_settings().voice_ai_model,
    }


__all__ = [
    "LEAST_SECONDS",
    "VISITOR_SECONDS",
    "hang_up",
    "keep",
    "panel_state",
    "rate",
    "seconds_offered",
    "start",
]
