"""ActionCableListener — Chatwoot's event -> Redis pub/sub bridge.

Port of ``reference/chatwoot/app/listeners/action_cable_listener.rb``.

Rails registers this listener on the ``SyncDispatcher``: when the
``EventDispatcher`` fires, the method runs inline in the request cycle,
uses the request's ActiveRecord connection to resolve tokens, then
enqueues ``ActionCableBroadcastJob.perform_later(tokens, event, data)``
which later publishes to Redis pub/sub.

We collapse the job-queue hop: this listener resolves tokens AND
publishes directly to Redis. The wire shape on the Redis channel stays
identical to Chatwoot's — ``{event, data}`` with the standard
``account_id`` + ``performer`` merge — so a subscriber sees the same
frames whether the listener ran inline or queued. Re-introducing arq
for the broadcast step is a drop-in optimization we can take later if
broadcast volume ever justifies it.

Channel naming (matches RoomChannel subscribe params):

  * ``<pubsub_token>`` — per-user channel for agents/admins.
  * ``<pubsub_token>`` — per-contact-inbox channel for website visitors.
    Rails sends them the agents' payload; ours is their own, with only what
    their window shows (F22, ``app.domains.web_widget.presenters``).
  * ``account_<id>``   — broadcast channel; used for ``CONTACT_*``
    events in Chatwoot (Phase 4b.1 doesn't ship those handlers yet —
    Contacts live in Phase 3 scope without realtime fan-out).

Covered events in 4b.1 (subset of Ruby listener's 18):

  * ``CONVERSATION_CREATED``
  * ``CONVERSATION_UPDATED``
  * ``CONVERSATION_STATUS_CHANGED``
  * ``MESSAGE_CREATED``
  * ``MESSAGE_UPDATED`` (a voice note got its text, F8; a WhatsApp
    reaction, edit or deletion)
  * ``FIRST_REPLY_CREATED``

The other events (assignee_changed/team_changed/typing/read/mentioned/
notification_*) land when their source-side callers are ported in
4b.3/4b.4/9/etc. Unknown events are a no-op — matches Rails'
``ActionCableListener`` silently ignoring events it has no method for.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.current import current_user_ctx
from app.core.realtime import RealtimeBroadcaster, get_broadcaster
from app.domains.contacts.models import ContactInbox
from app.domains.conversations import events as ev
from app.domains.conversations.models import (
    Conversation,
    Message,
)
from app.domains.conversations.presenters import (
    _user_push_event_data,
    present_conversation,
    present_message_push_event,
)
from app.domains.inboxes.models import CHANNEL_TYPE_WEB_WIDGET, Inbox, InboxMember
from app.domains.users.models import (
    ACCOUNT_USER_ROLE_ADMINISTRATOR,
    AccountUser,
    User,
)

log = logging.getLogger(__name__)


class ActionCableListener:
    """One-shot listener bound to a single dispatch.

    Instantiated per-event by :func:`broadcast_event` rather than kept
    as a singleton because each dispatch carries its own session +
    performer context.
    """

    def __init__(
        self,
        session: AsyncSession,
        broadcaster: RealtimeBroadcaster,
        performer: User | None = None,
    ) -> None:
        self._session = session
        self._broadcaster = broadcaster
        self._performer = performer

    # ---------------------------------------------------------------- entry
    async def dispatch(self, event_name: str, **data: Any) -> None:
        """Route ``event_name`` to its handler. Unknown names are a
        no-op, like Rails ``ActionCableListener`` silently ignoring
        methods it doesn't declare.

        Listener errors must NEVER break the request — mirrors Rails'
        ``SyncDispatcher#rescue_from_any_error``. Broken pub/sub should
        log loud and let the HTTP response succeed.
        """
        handler = _HANDLERS.get(event_name)
        if handler is None:
            return
        try:
            await handler(self, **data)
        except Exception:
            log.exception("action_cable_listener.error event=%s", event_name)

    # ---------------------------------------------------------- event impls
    async def _conversation_created(self, *, conversation: Conversation) -> None:
        await self._broadcast(
            conversation.account_id,
            await self._user_tokens(conversation),
            ev.CONVERSATION_CREATED,
            present_conversation(conversation),
        )

    async def _conversation_updated(
        self,
        *,
        conversation: Conversation,
        changed_attributes: dict[str, Any] | None = None,
    ) -> None:
        data = present_conversation(conversation)
        if changed_attributes is not None:
            # Mirror Rails' ``conversation.push_event_data.merge(
            #   changed_attributes: event.data[:changed_attributes])``
            # in ``conversation_updated``.
            data = {**data, "changed_attributes": changed_attributes}
        await self._broadcast(
            conversation.account_id,
            await self._user_tokens(conversation),
            ev.CONVERSATION_UPDATED,
            data,
        )

    async def _conversation_status_changed(self, *, conversation: Conversation) -> None:
        from app.domains.web_widget.presenters import present_visitor_conversation

        await self._broadcast(
            conversation.account_id,
            await self._user_tokens(conversation),
            ev.CONVERSATION_STATUS_CHANGED,
            present_conversation(conversation),
        )
        await self._publish(
            await self._visitor_tokens(conversation),
            ev.CONVERSATION_STATUS_CHANGED,
            present_visitor_conversation(conversation),
        )

    async def _message_created(self, *, message: Message) -> None:
        conversation = message.conversation
        if conversation is None:
            return
        # The whole row, not just ``attachments``. The presenter is sync, so
        # any attribute it reads that needs IO raises MissingGreenlet — and
        # the timestamps carry a server-side ``onupdate``, which means any
        # UPDATE to the message during the post-create callbacks expires
        # them before this runs. Refreshing only the relationship left
        # ``updated_at`` unloaded, and the broadcast died there: the email
        # landed in the database and no browser was ever told, so a new
        # conversation only appeared on a manual reload.
        await self._session.refresh(message)
        # Who wrote it: the message reaching here is not always the one the
        # service stashed the sender on, and without it the panel's live
        # notice can't say the customer's name.
        if (
            getattr(message, "_resolved_sender", None) is None
            and getattr(message, "sender_id", None) is not None
        ):
            from app.domains.conversations.service import _attach_resolved_sender

            try:
                await _attach_resolved_sender(
                    self._session, message=message, conversation=conversation
                )
            except Exception:  # noqa: BLE001 — the name is extra, the message must go out
                log.debug("action_cable_listener.sender_unresolved message_id=%s", message.id)
        await self._broadcast(
            message.account_id,
            await self._user_tokens(conversation),
            ev.MESSAGE_CREATED,
            present_message_push_event(message),
        )
        await self._message_to_visitor(conversation, message, ev.MESSAGE_CREATED)

    async def _message_updated(self, *, message: Message) -> None:
        """A message changed after it was sent — a voice note got its text
        (F8), or a WhatsApp reaction, edit or deletion landed on it. Same
        audience and payload as ``message.created``, under
        Chatwoot's ``message.updated`` name; the panel refetches the thread."""
        conversation = message.conversation
        if conversation is None:
            return
        await self._session.refresh(message)
        # Raised by the transcription worker, where nothing loaded the
        # conversation's messages (the unread count) or its contact inbox;
        # async code cannot load them later, inside the presenter.
        await self._session.refresh(conversation, ["messages", "contact_inbox"])
        await self._broadcast(
            message.account_id,
            await self._user_tokens(conversation),
            ev.MESSAGE_UPDATED,
            present_message_push_event(message),
        )
        await self._message_to_visitor(conversation, message, ev.MESSAGE_UPDATED)

    async def _message_to_visitor(
        self, conversation: Conversation, message: Message, event_name: str
    ) -> None:
        from app.domains.web_widget.presenters import (
            present_visitor_message,
            senders_for_visitor,
            visible_to_visitor,
        )

        if not visible_to_visitor(message):
            return
        tokens = await self._visitor_tokens(conversation)
        if tokens:
            senders = await senders_for_visitor(self._session, [message])
            await self._publish(
                tokens, event_name, present_visitor_message(message, senders=senders)
            )

    async def _conversation_typing_on(
        self,
        *,
        conversation: Conversation,
        user: Any,
        is_private: bool = False,
    ) -> None:
        await self._broadcast_typing(
            conversation=conversation,
            user=user,
            is_private=is_private,
            event_name=ev.CONVERSATION_TYPING_ON,
        )

    async def _conversation_typing_off(
        self,
        *,
        conversation: Conversation,
        user: Any,
        is_private: bool = False,
    ) -> None:
        await self._broadcast_typing(
            conversation=conversation,
            user=user,
            is_private=is_private,
            event_name=ev.CONVERSATION_TYPING_OFF,
        )

    async def _broadcast_typing(
        self,
        *,
        conversation: Conversation,
        user: Any,
        is_private: bool,
        event_name: str,
    ) -> None:
        """Mirror ``ActionCableListener#typing_event_listener_tokens``.

        The inbox's people, minus whoever is typing (so they don't see
        their own bubble), get the conversation push-event + the typer's
        push-event + ``is_private``. The visitor of a website chat is only
        told that somebody is writing to them, never a private note.
        """
        from app.domains.web_widget.presenters import sender_for_visitor

        typist = user if isinstance(user, User) else None
        payload = {
            "conversation": present_conversation(conversation),
            "user": _user_push_event_data(user) if user is not None else None,
            "is_private": bool(is_private),
        }
        tokens = await self._user_tokens(conversation)
        await self._broadcast(
            conversation.account_id,
            [t for t in tokens if typist is None or t != typist.pubsub_token],
            event_name,
            payload,
        )
        if typist is not None and not is_private:
            await self._publish(
                await self._visitor_tokens(conversation),
                event_name,
                {"sender": sender_for_visitor(typist)},
            )

    async def _first_reply_created(self, *, message: Message) -> None:
        conversation = message.conversation
        if conversation is None:
            return
        tokens = await self._user_tokens(conversation)
        await self._broadcast(
            message.account_id,
            tokens,
            ev.FIRST_REPLY_CREATED,
            present_message_push_event(message),
        )

    # --------------------------------------------------------- token helpers
    async def _user_tokens(self, conversation: Conversation) -> list[str]:
        """Tokens for inbox members + account administrators.

        Rails path:
          ``(inbox.members.pluck(:pubsub_token) +
             account.administrators.pluck(:pubsub_token)).uniq``
        """
        member_tokens = await self._inbox_member_tokens(conversation.inbox_id)
        admin_tokens = await self._administrator_tokens(conversation.account_id)
        return list({*member_tokens, *admin_tokens})

    async def _inbox_member_tokens(self, inbox_id: int | None) -> list[str]:
        if inbox_id is None:
            return []
        stmt = (
            select(User.pubsub_token)
            .join(InboxMember, InboxMember.user_id == User.id)  # type: ignore[arg-type]
            .join(Inbox, Inbox.id == InboxMember.inbox_id)  # type: ignore[arg-type]
            .join(
                AccountUser,
                (AccountUser.user_id == User.id) & (AccountUser.account_id == Inbox.account_id),  # type: ignore[arg-type]
            )
            .where(InboxMember.inbox_id == inbox_id)
        )
        rows = (await self._session.exec(stmt)).all()
        return [t for t in rows if t]

    async def _administrator_tokens(self, account_id: int | None) -> list[str]:
        if account_id is None:
            return []
        stmt = (
            select(User.pubsub_token)
            .join(AccountUser, AccountUser.user_id == User.id)  # type: ignore[arg-type]
            .where(
                AccountUser.account_id == account_id,
                AccountUser.role == ACCOUNT_USER_ROLE_ADMINISTRATOR,
            )
        )
        rows = (await self._session.exec(stmt)).all()
        return [t for t in rows if t]

    async def _contact_inbox_tokens(self, contact_inbox: ContactInbox) -> list[str]:
        """Mirror of ``contact_inbox_tokens(contact_inbox)``.

        Rails ternary:
          ``contact_inbox.hmac_verified? ?
             contact.contact_inboxes.where(hmac_verified: true)
                 .filter_map(&:pubsub_token) :
             [contact_inbox.pubsub_token]``
        """
        if not contact_inbox.hmac_verified:
            return [contact_inbox.pubsub_token] if contact_inbox.pubsub_token else []
        stmt = select(ContactInbox.pubsub_token).where(
            ContactInbox.contact_id == contact_inbox.contact_id,
            # The business may have another site: its window isn't this chat.
            ContactInbox.inbox_id == contact_inbox.inbox_id,
            ContactInbox.hmac_verified.is_(True),
        )
        rows = (await self._session.exec(stmt)).all()
        return [t for t in rows if t]

    async def _visitor_tokens(self, conversation: Conversation) -> list[str]:
        """The visitor's windows, on a website chat. The contacts of the
        other channels have a token too, but nobody listens on it."""
        inbox = await self._session.get(Inbox, conversation.inbox_id)
        if inbox is None or inbox.channel_type != CHANNEL_TYPE_WEB_WIDGET:
            return []
        if conversation.contact_inbox is None:
            return []
        return await self._contact_inbox_tokens(conversation.contact_inbox)

    # --------------------------------------------------------------- broadcast
    async def _broadcast(
        self,
        account_id: int | None,
        tokens: list[str],
        event_name: str,
        data: dict[str, Any],
    ) -> None:
        """Mirror of ``broadcast(account, tokens, event_name, data)`` in
        the Ruby listener.

        Merges ``account_id`` + optional ``performer`` onto the payload,
        then publishes once per token.
        """
        payload: dict[str, Any] = {**data, "account_id": account_id}
        if self._performer is not None:
            payload["performer"] = _user_push_event_data(self._performer)
        await self._publish(tokens, event_name, payload)

    async def _publish(
        self, tokens: list[str], event_name: str, payload: dict[str, Any]
    ) -> None:
        if not tokens:
            return
        # After the commit, as Rails' ``after_commit`` does: a browser that
        # refetches on this event must find the change in the database
        # (audit of 2026-11-26, H1). Dropped if it rolls back. With no
        # transaction to wait for, it goes now.
        if not _publish_after_commit(
            self._session, self._broadcaster, tokens, event_name, payload
        ):
            await self._broadcaster.publish(tokens, event_name, payload)


# ---------------------------------------------------------------------------
# Publishing after commit
# ---------------------------------------------------------------------------
# The same contract as the webhooks (``app.domains.webhooks.listener``): each
# event waits for the outermost commit and is dropped when the transaction,
# or the savepoint it was raised in, rolls back. Typing events go through
# here too; they carry no data to wait for, but their request commits at
# once anyway.
_PENDING_KEY = "cable_after_commit"
_in_flight: set[asyncio.Task[None]] = set()


def _publish_after_commit(
    session: AsyncSession,
    broadcaster: RealtimeBroadcaster,
    tokens: list[str],
    event_name: str,
    payload: dict[str, Any],
) -> bool:
    """Queue the event for the session's commit. False when there is no
    transaction to wait for (no session, or none begun)."""
    sync = getattr(session, "sync_session", None)
    if sync is None:
        return False
    transaction = sync.get_nested_transaction() or sync.get_transaction()
    if transaction is None:
        return False
    sync.info.setdefault(_PENDING_KEY, []).append(
        (transaction, (broadcaster, tokens, event_name, payload))
    )
    return True


def _within(transaction: Any, closed: Any) -> bool:
    while transaction is not None:
        if transaction is closed:
            return True
        transaction = transaction.parent
    return False


@event.listens_for(Session, "after_soft_rollback")
def _drop_rolled_back_broadcasts(session: Session, previous_transaction: Any) -> None:
    pending = session.info.get(_PENDING_KEY)
    if pending:
        session.info[_PENDING_KEY] = [
            (tx, item) for tx, item in pending if not _within(tx, previous_transaction)
        ]


@event.listens_for(Session, "after_commit")
def _publish_committed(session: Session) -> None:
    pending = session.info.pop(_PENDING_KEY, None)
    if not pending:
        return
    task = asyncio.get_running_loop().create_task(_publish_all([item for _, item in pending]))
    _in_flight.add(task)
    task.add_done_callback(_in_flight.discard)


async def _publish_all(items: list[tuple[RealtimeBroadcaster, list[str], str, dict[str, Any]]]) -> None:
    for broadcaster, tokens, event_name, payload in items:
        try:
            await broadcaster.publish(tokens, event_name, payload)
        except Exception:
            log.exception("action_cable_listener.publish_failed event=%s", event_name)


async def wait_for_pending_broadcasts() -> None:
    """Await the post-commit publishes still running (tests, shutdown)."""
    if _in_flight:
        await asyncio.gather(*list(_in_flight), return_exceptions=True)


# Populated below the class so each handler is visible as a function.
# Signature: ``async def(listener, **event_payload) -> None``.
_HANDLERS: dict[str, Callable[..., Awaitable[None]]] = {
    ev.CONVERSATION_CREATED: ActionCableListener._conversation_created,
    ev.CONVERSATION_UPDATED: ActionCableListener._conversation_updated,
    ev.CONVERSATION_STATUS_CHANGED: ActionCableListener._conversation_status_changed,
    ev.CONVERSATION_TYPING_ON: ActionCableListener._conversation_typing_on,
    ev.CONVERSATION_TYPING_OFF: ActionCableListener._conversation_typing_off,
    ev.MESSAGE_CREATED: ActionCableListener._message_created,
    ev.MESSAGE_UPDATED: ActionCableListener._message_updated,
    ev.FIRST_REPLY_CREATED: ActionCableListener._first_reply_created,
}


async def broadcast_event(
    session: AsyncSession,
    name: str,
    **payload: Any,
) -> None:
    """Entry point called from :class:`EventDispatcher.dispatch`.

    Fans out to every registered listener — currently:

      * :class:`ActionCableListener` — the realtime broadcast layer.
      * :func:`app.domains.automation.listener.fan_out_to_automation`
        — runs matching AutomationRules (Phase 6.4).

    Each listener wraps its own work in a try/except so a failure on
    one side never blocks the other.
    """
    broadcaster = await get_broadcaster()
    performer = current_user_ctx.get()
    listener = ActionCableListener(session, broadcaster, performer)
    await listener.dispatch(name, **payload)
    # Automation rules subscribe to the same events. Late-import so the
    # `conversations` package stays import-clean when automation isn't
    # used (and avoids any circular reference from automation_listener
    # touching ``app.domains.conversations`` indirectly).
    from app.domains.automation.listener import fan_out_to_automation

    try:
        await fan_out_to_automation(session, name, **payload)
    except Exception:
        log.exception("automation_listener.error event=%s", name)
    # CSAT survey emitter (Phase 6.5) — runs on ``CONVERSATION_RESOLVED``
    # only. Same failure-isolation contract as the automation listener.
    from app.domains.csat.listener import fan_out_to_csat

    try:
        await fan_out_to_csat(session, name, **payload)
    except Exception:
        log.exception("csat_listener.error event=%s", name)
    # Meta Business Agent handoff — a resolved conversation the team owned
    # goes back to the AI on WhatsApp numbers it answers.
    from app.domains.whatsapp.listener import fan_out_to_whatsapp

    try:
        await fan_out_to_whatsapp(session, name, **payload)
    except Exception:
        log.exception("whatsapp_listener.error event=%s", name)
    # Voice AI (F7 paso 3): resolving a conversation it handed over gives it
    # back to the AI for the next call.
    from app.domains.calls.voice import fan_out_to_voice

    try:
        await fan_out_to_voice(session, name, **payload)
    except Exception:
        log.exception("voice_listener.error event=%s", name)
    # Reporting event emitter (Phase 7.1) — writes a ReportingEvent row
    # on resolve / first reply / reply / open. Source for dashboards.
    from app.domains.reporting.listener import fan_out_to_reporting

    try:
        await fan_out_to_reporting(session, name, **payload)
    except Exception:
        log.exception("reporting_listener.error event=%s", name)
    # AgentBot relay (Phase 8.2) — POSTs the standard webhook envelope
    # to each bot attached to the inbox / assigned to the conversation.
    from app.domains.agent_bots.listener import fan_out_to_agent_bots

    try:
        await fan_out_to_agent_bots(session, name, **payload)
    except Exception:
        log.exception("agent_bot_listener.error event=%s", name)
    # AloStudio's AI (agente-ia, 2b) — a customer message queues its
    # answer; a person's reply makes it step aside.
    if name == ev.MESSAGE_CREATED and isinstance(payload.get("message"), Message):
        from app.domains.ai_agent.service import on_message_created
        from app.domains.campaigns import opt_out

        # «BAJA» / «ALTA» for campaigns: handled, the AI doesn't answer it.
        try:
            handled = await opt_out.on_message_created(session, payload["message"])
        except Exception:
            handled = False
            log.exception("campaigns_opt_out_listener.error event=%s", name)
        try:
            if not handled:
                await on_message_created(session, payload["message"])
        except Exception:
            log.exception("ai_agent_listener.error event=%s", name)
    # In-app notifications inbox (v2.5) — inserts a Notification row
    # per recipient (inbox members on create, assignee on assign /
    # new incoming message) and broadcasts ``notification.created``
    # to the recipient's cable channel so the bell badge updates live.
    from app.domains.notifications.listener import fan_out_to_notifications

    try:
        await fan_out_to_notifications(session, name, **payload)
    except Exception:
        log.exception("notifications_listener.error event=%s", name)
    # Webhook delivery (Phase 8.3) — POSTs to every account-configured
    # Webhook subscribed to the event.
    from app.domains.webhooks.listener import fan_out_to_webhooks

    try:
        await fan_out_to_webhooks(session, name, **payload)
    except Exception:
        log.exception("webhook_listener.error event=%s", name)
    # Decisions in shadow mode (F10): a customer's message schedules one.
    from app.domains.decisions.listener import fan_out_to_decisions

    try:
        await fan_out_to_decisions(session, name, **payload)
    except Exception:
        log.exception("decisions_listener.error event=%s", name)
    # Contact lifecycle (F17): a first message puts the contact in the
    # default stage.
    from app.domains.lifecycle.listener import fan_out_to_lifecycle

    try:
        await fan_out_to_lifecycle(session, name, **payload)
    except Exception:
        log.exception("lifecycle_listener.error event=%s", name)


__all__ = ["ActionCableListener", "broadcast_event"]
