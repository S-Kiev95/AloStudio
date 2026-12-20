"""«Pasar todas a la IA»: every open conversation of the account to the AI
that answers its inbox, in one go (a holiday, a closed week).

Same result as picking the AI in each «Asignado»: Meta's agent on the
WhatsApp numbers that have it, AloStudio's AI on the inboxes where it is
live. Inboxes with neither keep their conversations, and so do the snoozed
ones (someone chose to wait).

Meta is asked once per conversation, so it runs in the worker
(:mod:`app.workers.all_to_ai`), each conversation in its own transaction.
The progress lives in Redis, for the panel to follow.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, or_
from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core import llm
from app.core.current import current_user_ctx
from app.core.realtime import get_broadcaster
from app.domains.ai_agent.gate import inbox_ai_bot, is_live, meta_answers_inbox
from app.domains.ai_agent.service import assign_to_ai, assignable_bot
from app.domains.contacts.models import Contact
from app.domains.conversations.models import CONVERSATION_STATUS_OPEN, Conversation
from app.domains.inboxes.models import Inbox
from app.domains.users.models import User

log = logging.getLogger(__name__)

# AloStudio's AI answers what was left unanswered, unless it's this old.
ANSWER_WITHIN = timedelta(hours=24)
# In a row: Meta is down or the number's token expired. The rest would fail too.
MAX_FAILURES_IN_A_ROW = 10
# Renewed on each conversation, so a worker that dies doesn't block the button.
_RUNNING_SECONDS = 300
_FINISHED_SECONDS = 600


def _key(account_id: int) -> str:
    return f"all_to_ai:{account_id}"


async def _condition(session: AsyncSession, account_id: int) -> ColumnElement[bool] | None:
    """The open conversations some AI can take and doesn't have yet, or None
    when no inbox of the account has an AI answering."""
    meta: list[int] = []
    own: list[int] = []
    inboxes = (await session.exec(select(Inbox).where(Inbox.account_id == account_id))).all()
    for inbox in inboxes:
        assert inbox.id is not None
        if await meta_answers_inbox(session, inbox):
            meta.append(inbox.id)
        elif llm.embedding_search_enabled() and is_live(await inbox_ai_bot(session, inbox.id)):
            own.append(inbox.id)
    if not meta and not own:
        return None
    # Late import: the WhatsApp domain imports the conversations service.
    from app.domains.whatsapp.business_agent import OWNER_AI_AGENT

    owner = Conversation.additional_attributes["thread_control"]["owner"].astext  # type: ignore[index]
    return and_(
        col(Conversation.account_id) == account_id,
        col(Conversation.status) == CONVERSATION_STATUS_OPEN,
        col(Contact.blocked).is_not(True),
        or_(
            and_(
                col(Conversation.inbox_id).in_(meta),
                func.coalesce(Contact.phone_number, "") != "",
                or_(
                    col(Conversation.assignee_id).is_not(None),
                    owner.is_distinct_from(OWNER_AI_AGENT),
                ),
            ),
            col(Conversation.inbox_id).in_(own),
        ),
    )


async def _state(account_id: int) -> dict[str, Any] | None:
    raw = await (await get_broadcaster()).redis.get(_key(account_id))
    return json.loads(raw) if raw else None


async def _save(account_id: int, state: dict[str, Any]) -> None:
    await (await get_broadcaster()).redis.set(
        _key(account_id),
        json.dumps(state),
        ex=_RUNNING_SECONDS if state["running"] else _FINISHED_SECONDS,
    )


async def status(session: AsyncSession, account_id: int) -> dict[str, Any]:
    """For the button: whether the account has an AI to take them, how many
    it would take, and the run in progress (or the one that just ended)."""
    condition = await _condition(session, account_id)
    pending = 0
    if condition is not None:
        pending = (
            await session.exec(
                select(func.count(col(Conversation.id)))
                .join(Contact, col(Contact.id) == Conversation.contact_id)
                .where(condition)
            )
        ).one()
    return {
        "available": condition is not None,
        "pending": pending,
        "run": await _state(account_id),
    }


async def start(session: AsyncSession, account_id: int, user_id: int) -> dict[str, Any]:
    """Queue the run, unless one is going or there is nothing to hand over."""
    from app.workers.all_to_ai import enqueue_all_to_ai

    current = await status(session, account_id)
    if current["pending"] and not (current["run"] or {}).get("running"):
        await _save(
            account_id, {"running": True, "total": current["pending"], "done": 0, "failed": 0}
        )
        await enqueue_all_to_ai(account_id=account_id, user_id=user_id)
        current["run"] = await _state(account_id)
    return current


async def _hand_over(session: AsyncSession, conversation: Conversation, user_name: str) -> None:
    """What picking the AI in «Asignado» does."""
    from app.domains.conversations.service import update_assignee
    from app.domains.whatsapp.business_agent import OWNER_AI_AGENT, return_to_ai, thread_owner

    inbox = await session.get(Inbox, conversation.inbox_id)
    assert inbox is not None
    if await meta_answers_inbox(session, inbox):
        if thread_owner(conversation) != OWNER_AI_AGENT:
            await return_to_ai(session, conversation=conversation, user_name=user_name)
        if conversation.assignee_id is not None:
            await update_assignee(session, conversation=conversation, assignee_id=None)
        return
    bot = await assignable_bot(session, conversation)
    if bot is not None:
        await assign_to_ai(
            session,
            conversation,
            bot_id=bot.id,  # type: ignore[arg-type]
            user_name=user_name,
            answer_since=datetime.now(UTC) - ANSWER_WITHIN,
        )


async def run(session: AsyncSession, *, account_id: int, user_id: int) -> dict[str, Any]:
    """Hand them over one by one. One that fails (Meta refused) stays with
    the team and the rest go on."""
    state = {"running": True, "total": 0, "done": 0, "failed": 0}
    try:
        user = await session.get(User, user_id)
        user_name = user.name if user is not None else ""
        current_user_ctx.set(user)
        condition = await _condition(session, account_id)
        ids: list[int] = []
        if condition is not None:
            ids = list(
                (
                    await session.exec(
                        select(Conversation.id)
                        .join(Contact, col(Contact.id) == Conversation.contact_id)
                        .where(condition)
                        .order_by(col(Conversation.id))
                    )
                ).all()
            )  # type: ignore[assignment]
        state["total"] = len(ids)
        in_a_row = 0
        for conversation_id in ids:
            await _save(account_id, state)
            try:
                conversation = (
                    await session.exec(
                        select(Conversation)
                        .where(Conversation.id == conversation_id)
                        .execution_options(populate_existing=True)
                    )
                ).first()
                # Resolved or snoozed while the others were handed over.
                if conversation is not None and conversation.status == CONVERSATION_STATUS_OPEN:
                    await _hand_over(session, conversation, user_name)
                await session.commit()
                state["done"] += 1
                in_a_row = 0
            except Exception as exc:  # noqa: BLE001
                await session.rollback()
                # The rollback expired the performer: the next activity reads it.
                current_user_ctx.set(await session.get(User, user_id))
                log.warning("all_to_ai.failed conversation=%s err=%s", conversation_id, exc)
                state["failed"] += 1
                in_a_row += 1
                if in_a_row >= MAX_FAILURES_IN_A_ROW:
                    state["failed"] = len(ids) - state["done"]
                    break
    finally:
        state["running"] = False
        await _save(account_id, state)
    log.info("all_to_ai account=%s %s", account_id, state)
    return state


__all__ = ["ANSWER_WITHIN", "run", "start", "status"]
