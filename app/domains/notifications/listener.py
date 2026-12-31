"""NotificationListener — creates Notification rows on dispatcher events.

Ports:
  reference/chatwoot/app/listeners/notification_listener.rb

Subscribes to these dispatcher events (three from Phase v2.5):

  * ``conversation.created`` → ``conversation_creation`` for every
    inbox member except the performer.
  * ``assignee.changed``     → ``conversation_assignment`` for the
    new assignee, skipping when the assignee performed the change
    themselves.
  * ``message.created``      → ``assigned_conversation_new_message``
    for the conversation's assignee when the message is incoming
    AND the assignee isn't the sender (defensive — Contact senders
    can never match an assignee, but the check costs nothing), and
    ``participating_conversation_new_message`` for everyone else who
    participates in the conversation.
  * Neither ``conversation.created`` nor ``message.created`` notifies
    anybody when the team blocked the contact.
  * ``conversation.bot_handoff`` → ``conversation_bot_handoff`` (AloStudio)
    for the assignee, or every inbox member when nobody is assigned (the
    account administrators when the inbox has no members): the bot handed
    the chat to the team and someone has to answer.

Once each insert is committed, also fires an ActionCable broadcast to
the assignee's account stream so the bell badge updates without the
client polling. Failure-isolated per row so one bad insert doesn't
sink the others.

Skipped:

  * ``conversation_mention``     — needs a mention parser on message
    content; deferred until we ship the mention service.
  * SLA-missed notifications     — SLA not ported (PLAN.parity-review §7).
  * Push / email side-effects    — Chatwoot delivers notifications via
    Firebase + ActionMailer here; the in-app surface ships standalone
    and the push/email worker is a future ARQ job.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.after_commit import AfterCommit
from app.core.realtime import get_broadcaster
from app.domains.conversations import events as ev
from app.domains.conversations.models import (
    MESSAGE_TYPE_INCOMING,
    Conversation,
    Message,
)
from app.domains.conversations.participants import list_participant_users
from app.domains.inboxes.models import InboxMember
from app.domains.notifications.models import (
    NOTIFICATION_TYPE_ASSIGNED_CONVERSATION_NEW_MESSAGE,
    NOTIFICATION_TYPE_CONVERSATION_ASSIGNMENT,
    NOTIFICATION_TYPE_CONVERSATION_BOT_HANDOFF,
    NOTIFICATION_TYPE_CONVERSATION_CREATION,
    NOTIFICATION_TYPE_PARTICIPATING_CONVERSATION_NEW_MESSAGE,
    Notification,
)
from app.domains.notifications.presenters import present_notification
from app.domains.notifications.service import (
    create_notification,
    enqueue_notification,
    get_deliverable,
)
from app.domains.notifications.whatsapp import enqueue_notification_whatsapp
from app.domains.users.models import (
    ACCOUNT_USER_ROLE_ADMINISTRATOR,
    AccountUser,
    User,
)

log = logging.getLogger(__name__)


async def fan_out_to_notifications(
    session: AsyncSession, event_name: str, **payload: Any
) -> None:
    """Entry point called from the conversations dispatcher."""
    try:
        if event_name == ev.CONVERSATION_CREATED:
            await _on_conversation_created(session, payload)
        elif event_name == ev.ASSIGNEE_CHANGED:
            await _on_assignee_changed(session, payload)
        elif event_name == ev.MESSAGE_CREATED:
            await _on_message_created(session, payload)
        elif event_name == ev.CONVERSATION_BOT_HANDOFF:
            await _on_bot_handoff(session, payload)
    except Exception:
        log.exception("notifications.listener.error event=%s", event_name)


# ---------------------------------------------------------------------------
# Per-event handlers
# ---------------------------------------------------------------------------
async def _on_conversation_created(
    session: AsyncSession, payload: dict[str, Any]
) -> None:
    conversation = payload.get("conversation")
    if not isinstance(conversation, Conversation) or conversation.muted:
        return
    performer_id = _performer_id(payload)
    member_ids = await _inbox_member_ids(session, conversation.inbox_id)
    for uid in member_ids:
        if uid == performer_id:
            continue
        notification = await create_notification(
            session,
            account_id=conversation.account_id,
            user_id=uid,
            notification_type=NOTIFICATION_TYPE_CONVERSATION_CREATION,
            primary_actor_type="Conversation",
            primary_actor_id=conversation.id,  # type: ignore[arg-type]
        )
        await _broadcast_created(session, notification, conversation)


async def _on_assignee_changed(
    session: AsyncSession, payload: dict[str, Any]
) -> None:
    conversation = payload.get("conversation")
    if not isinstance(conversation, Conversation):
        return
    assignee_id = conversation.assignee_id
    if assignee_id is None:
        return
    performer_id = _performer_id(payload)
    if performer_id == assignee_id:
        # User assigned themselves — they already know.
        return
    notification = await create_notification(
        session,
        account_id=conversation.account_id,
        user_id=assignee_id,
        notification_type=NOTIFICATION_TYPE_CONVERSATION_ASSIGNMENT,
        primary_actor_type="Conversation",
        primary_actor_id=conversation.id,  # type: ignore[arg-type]
    )
    await _broadcast_created(session, notification, conversation)


async def _on_bot_handoff(
    session: AsyncSession, payload: dict[str, Any]
) -> None:
    conversation = payload.get("conversation")
    if not isinstance(conversation, Conversation):
        return
    if conversation.assignee_id is not None:
        recipients = [conversation.assignee_id]
    else:
        recipients = await _inbox_member_ids(session, conversation.inbox_id)
    if not recipients:
        # An inbox nobody was added to would swallow the notice: someone
        # has to answer, so the account's administrators get it.
        recipients = await _account_admin_ids(session, conversation.account_id)
    for uid in recipients:
        notification = await create_notification(
            session,
            account_id=conversation.account_id,
            user_id=uid,
            notification_type=NOTIFICATION_TYPE_CONVERSATION_BOT_HANDOFF,
            primary_actor_type="Conversation",
            primary_actor_id=conversation.id,  # type: ignore[arg-type]
        )
        await _broadcast_created(session, notification, conversation)
        # WhatsApp is only offered for handoffs (a paid template per send).
        if notification.id is not None:
            await enqueue_notification_whatsapp(notification.id)


async def _on_message_created(
    session: AsyncSession, payload: dict[str, Any]
) -> None:
    message = payload.get("message")
    if not isinstance(message, Message):
        return
    if message.message_type != MESSAGE_TYPE_INCOMING:
        return
    if message.private:
        return
    conversation = message.conversation
    if not isinstance(conversation, Conversation) or conversation.muted:
        return
    # Once each: an assignee who participates too hears of it as theirs.
    types = {
        user.id: NOTIFICATION_TYPE_PARTICIPATING_CONVERSATION_NEW_MESSAGE
        for user in await list_participant_users(
            session, conversation_id=conversation.id  # type: ignore[arg-type]
        )
    }
    if conversation.assignee_id is not None:
        types[conversation.assignee_id] = NOTIFICATION_TYPE_ASSIGNED_CONVERSATION_NEW_MESSAGE
    # Defensive: contact senders won't match any of them anyway, but
    # the explicit check keeps the rule visible.
    if message.sender_type == "User":
        types.pop(message.sender_id, None)
    for user_id, notification_type in types.items():
        notification = await create_notification(
            session,
            account_id=conversation.account_id,
            user_id=user_id,  # type: ignore[arg-type]
            notification_type=notification_type,
            primary_actor_type="Conversation",
            primary_actor_id=conversation.id,  # type: ignore[arg-type]
            secondary_actor_type="Message",
            secondary_actor_id=message.id,
        )
        await _broadcast_created(session, notification, conversation)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
async def _inbox_member_ids(
    session: AsyncSession, inbox_id: int | None
) -> list[int]:
    if inbox_id is None:
        return []
    stmt = select(InboxMember.user_id).where(InboxMember.inbox_id == inbox_id)
    return [
        uid
        for uid in (await session.exec(stmt)).all()
        if uid is not None
    ]


async def _account_admin_ids(session: AsyncSession, account_id: int) -> list[int]:
    stmt = select(AccountUser.user_id).where(
        AccountUser.account_id == account_id,
        AccountUser.role == ACCOUNT_USER_ROLE_ADMINISTRATOR,
    )
    return [uid for uid in (await session.exec(stmt)).all() if uid is not None]


def _performer_id(payload: dict[str, Any]) -> int | None:
    """Pull the acting user id out of the dispatcher payload.

    The dispatcher passes ``performer`` keyed on the current user
    when there is one (HTTP request flow). Background-job dispatches
    leave it ``None`` and we don't suppress notifications then —
    safer to over-notify than to miss the assignee.
    """
    performer = payload.get("performer")
    return getattr(performer, "id", None)


async def _announce(items: list[tuple[int, str | None, dict[str, Any]]]) -> None:
    for notification_id, token, payload in items:
        # Email, web-push and Telegram — best-effort ARQ enqueues that run
        # regardless of whether the recipient has a live cable connection for
        # the badge (each send task re-checks the user's own subscription
        # preference).
        await enqueue_notification(notification_id)
        if not token:
            continue
        try:
            broadcaster = await get_broadcaster()
            await broadcaster.publish([token], "notification.created", payload)
        except Exception:
            log.exception("notifications.broadcast.error notification_id=%s", notification_id)


# After the commit: the email and the push read the row, and one that was
# undone must reach nobody.
_announcements = AfterCommit("notifications", _announce)


async def _broadcast_created(
    session: AsyncSession,
    notification: Notification,
    conversation: Conversation | None = None,
) -> None:
    """Push a ``notification.created`` event to the recipient's cable
    channel so the dashboard bell badge updates live.

    The cable layer subscribes on the user's ``pubsub_token`` (see
    ``app/domains/conversations/listeners.py``'s broadcaster pattern);
    we publish to that single channel rather than an account-wide one
    so an admin watching multiple accounts doesn't get cross-talk."""
    if notification.id is None or await get_deliverable(session, notification.id) is None:
        return
    user = await session.get(User, notification.user_id)
    payload = {
        "account_id": notification.account_id,
        "notification": present_notification(notification, primary_actor=conversation),
    }
    _announcements.add(
        session, (notification.id, user.pubsub_token if user is not None else None, payload)
    )


__all__ = ["fan_out_to_notifications"]
