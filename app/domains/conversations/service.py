"""Conversation + Message services.

Ported from:
  reference/chatwoot/app/builders/conversation_builder.rb
  reference/chatwoot/app/builders/messages/message_builder.rb
  reference/chatwoot/app/models/conversation.rb  (state machine methods)
  reference/chatwoot/app/models/message.rb        (post-create callbacks)

Phase 4a scope:

  * ``ConversationBuilder``    — create or reuse-latest when inbox
    ``lock_to_single_conversation`` is true.
  * ``MessageBuilder``          — create a message + its Attachments,
    apply API-channel-only validation (``incoming`` requires API inbox),
    echo back ``echo_id`` and ``source_id`` on the wire.
  * ``toggle_status`` / ``toggle_priority`` / ``bot_handoff`` — mirror
    Chatwoot's state machine methods.
  * ``apply_message_post_create`` — the Rails
    ``execute_after_create_commit_callbacks`` cascade, minus:
      - liquid email rendering (Phase 5b)
      - SendReplyJob          (Phase 4b — realtime + job queue)
      - MessageTemplateHooks  (Phase 5)
      - searchkick re-index   (Phase 10)
    What stays:
      - ``reopen_conversation`` (snoozed/resolved → open on incoming).
      - ``mark_pending_conversation_as_open_for_human_response`` (stub —
        Captain assistant not in scope, ``captain_pending_conversation?``
        is hard-coded ``False`` in Rails today anyway).
      - ``set_conversation_activity`` (bump ``last_activity_at``).
      - ``dispatch_create_events`` (no-op dispatcher → logs).
      - ``update_waiting_since`` / ``first_reply_created_at``.
      - ``update_contact_activity``.

Deferred explicitly:
  * ``AssignmentHandler`` team-scope guard (``ensure_assignee_is_from_team``)
    — Phase 4c.
  * ``AutoAssignmentHandler``                              — Phase 4c.
  * ``ActivityMessageHandler`` fan-out (priority/team/label) — Phase 4b.
  * ``validate_referer_url`` — trivial; lands with 4b.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from app.domains.contacts.models import Contact, ContactInbox
    from app.domains.teams.models import Team
    from app.domains.users.models import User

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import lazyload
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.after_commit import AfterCommit
from app.core.current import current_user_ctx
from app.core.errors import ChatwootHTTPException
from app.core.storage import belongs_to, stored_key
from app.domains.ai_agent.gate import taker_for
from app.domains.conversations.activities import (
    assignee_change_activity_content,
    create_activity_message,
    label_change_activity_content,
    mute_change_activity_content,
    priority_change_activity_content,
    status_change_activity_content,
    team_change_activity_content,
)
from app.domains.conversations.events import (
    ASSIGNEE_CHANGED,
    CONVERSATION_BOT_HANDOFF,
    CONVERSATION_CREATED,
    CONVERSATION_OPENED,
    CONVERSATION_RESOLVED,
    CONVERSATION_STATUS_CHANGED,
    CONVERSATION_UPDATED,
    FIRST_REPLY_CREATED,
    MESSAGE_CREATED,
    MESSAGE_UPDATED,
    REPLY_CREATED,
    TEAM_CHANGED,
    dispatcher,
)
from app.domains.conversations.models import (
    CONTENT_TYPE_TEXT,
    CONVERSATION_STATUS_OPEN,
    CONVERSATION_STATUS_PENDING,
    CONVERSATION_STATUS_RESOLVED,
    CONVERSATION_STATUS_SNOOZED,
    MESSAGE_STATUS_FAILED,
    MESSAGE_TYPE_INCOMING,
    MESSAGE_TYPE_OUTGOING,
    SENDER_TYPE_AGENT_BOT,
    SENDER_TYPE_CONTACT,
    SENDER_TYPE_USER,
    Attachment,
    Conversation,
    Message,
    content_type_from_str,
    conversation_priority_from_str,
    conversation_status_from_str,
    file_type_from_str,
    message_status_from_str,
    message_type_from_str,
)
from app.domains.handoff.service import activity_text, resolve_target
from app.domains.inboxes.models import (
    CHANNEL_TYPE_API,
    CHANNEL_TYPE_EMAIL,
    CHANNEL_TYPE_FACEBOOK,
    CHANNEL_TYPE_INSTAGRAM,
    CHANNEL_TYPE_SMS,
    CHANNEL_TYPE_TELEGRAM,
    CHANNEL_TYPE_TWILIO_SMS,
    CHANNEL_TYPE_WEB_WIDGET,
    CHANNEL_TYPE_WHATSAPP,
    Inbox,
)
from app.domains.users.models import AccountUser

log = logging.getLogger(__name__)

# Rails' ``Limits.conversation_message_per_minute_limit`` — Chatwoot sets
# this via ``config/initializers/limits.rb`` (default 20). Mirrored here
# because it's a hard cap enforced in the model's ``before_validation``.
CONVERSATION_MESSAGE_PER_MINUTE_LIMIT = 20

# Rails ``Message::NUMBER_OF_PERMITTED_ATTACHMENTS`` constant.
NUMBER_OF_PERMITTED_ATTACHMENTS = 15


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _current_user_name() -> str | None:
    """Mirror Rails ``Current.user&.name``.

    The name is set via the ``account_context`` dependency (see
    ``app.core.deps``) which seeds ``current_user_ctx``. Returning
    ``None`` when no user is in scope mirrors the Rails behaviour: the
    activity-message generators drop the row rather than emitting a
    nameless string.
    """
    user = current_user_ctx.get()
    return user.name if user is not None else None


def _is_self_assign(user_id: int | None, assignee_id: int | None) -> bool:
    """Mirror ``AssignmentHandler#self_assign?``.

    Returns True when the actor and the new assignee are the same
    person — controls the ``self_assigned`` template branch.
    """
    return assignee_id is not None and user_id is not None and user_id == assignee_id


def _parse_label_csv(csv: str | None) -> list[str]:
    """Mirror ``Conversation#cached_label_list_array``.

    Splits on comma, strips whitespace, drops blanks. Order is
    preserved — Chatwoot's label list is conceptually unordered but the
    cached CSV is read back as-is.
    """
    if not csv:
        return []
    return [part.strip() for part in csv.split(",") if part.strip()]


# =========================================================================
# ConversationBuilder
# =========================================================================
@dataclass
class ConversationBuilderParams:
    """Inputs for :func:`create_conversation` — mirrors the Rails
    builder's permitted params set."""

    additional_attributes: dict[str, Any] | None = None
    custom_attributes: dict[str, Any] | None = None
    status: str | None = None
    snoozed_until: datetime | None = None
    assignee_id: int | None = None
    team_id: int | None = None


async def create_conversation(
    session: AsyncSession,
    *,
    contact_inbox: ContactInbox,
    params: ConversationBuilderParams,
) -> Conversation:
    """Port of ``ConversationBuilder#perform``.

    If ``contact_inbox.inbox.lock_to_single_conversation`` is True and a
    prior conversation exists on this ContactInbox, return the latest
    one (Chatwoot's single-session-per-contact behaviour). Otherwise
    create a fresh ``Conversation`` with the builder params applied.
    """
    # ``ContactInbox.inbox`` is selectin-loaded, but that only applies to
    # rows fetched by a query. On one just created in this session the
    # attribute is unloaded, and touching it asks SQLAlchemy to emit IO
    # lazily — which raises MissingGreenlet under async and took an
    # inbound email down with it. The fallback below existed for this and
    # was unreachable, because the attribute access raised instead of
    # returning None.
    from sqlalchemy import inspect as sa_inspect

    unloaded = sa_inspect(contact_inbox).unloaded
    inbox = None if "inbox" in unloaded else contact_inbox.inbox
    if inbox is None:
        inbox = (
            await session.exec(select(Inbox).where(Inbox.id == contact_inbox.inbox_id))
        ).one()

    if inbox.lock_to_single_conversation:
        prior = (
            await session.exec(
                select(Conversation)
                .where(Conversation.contact_inbox_id == contact_inbox.id)
                .order_by(Conversation.id.desc())
                .limit(1)
            )
        ).first()
        if prior is not None:
            return prior

    status_int: int = CONVERSATION_STATUS_OPEN
    if params.status is not None:
        status_int = conversation_status_from_str(params.status)
    # AloStudio's AI (PLAN.agente-ia.md, 2b): a live AI bot on the inbox
    # takes the new conversation as ``pending``, which auto-assignment skips.
    # A blocked contact's starts closed. Not one a person starts from the
    # panel (they are on it), nor one an automatic mail opens: the team sees it.
    ai_bot = None
    if params.status is None and params.assignee_id is None and current_user_ctx.get() is None:
        from app.domains.contacts.models import Contact

        contact = await session.get(Contact, contact_inbox.contact_id)
        if contact is not None and contact.blocked:
            status_int = CONVERSATION_STATUS_RESOLVED
        elif not (params.additional_attributes or {}).get("auto_reply"):
            ai_bot = await taker_for(session, inbox)
            if ai_bot is not None:
                status_int = CONVERSATION_STATUS_PENDING

    conv = Conversation(
        account_id=inbox.account_id,
        inbox_id=contact_inbox.inbox_id,
        contact_id=contact_inbox.contact_id,
        contact_inbox_id=contact_inbox.id,
        additional_attributes=params.additional_attributes or {},
        custom_attributes=params.custom_attributes or {},
        status=status_int,
        snoozed_until=params.snoozed_until,
        assignee_id=params.assignee_id,
        assignee_agent_bot_id=ai_bot.id if ai_bot is not None else None,
        team_id=params.team_id,
        last_activity_at=_utcnow(),
        waiting_since=_utcnow(),  # mirrors ``ensure_waiting_since`` before_create
    )
    session.add(conv)
    await session.flush()
    # ``display_id`` + ``uuid`` are server-assigned; refresh to pull them.
    await session.refresh(conv)
    # The contact's origin (F11): their first conversation sets it.
    from app.domains.crm.origin import stamp_from_conversation

    await stamp_from_conversation(session, conv, inbox.channel_type)

    await dispatcher.dispatch(session, CONVERSATION_CREATED, conversation=conv)
    # Mirror Rails' ``after_save :run_auto_assignment`` — skipped when
    # the builder set an assignee explicitly (the handler's
    # ``should_run_auto_assignment?`` guard catches that internally,
    # but we keep the call site readable).
    from app.domains.conversations.auto_assignment import maybe_run_auto_assignment

    await maybe_run_auto_assignment(session, conversation=conv)
    return conv


# =========================================================================
# State-machine methods
# =========================================================================
async def toggle_status(
    session: AsyncSession,
    *,
    conversation: Conversation,
    status: str | None = None,
    snoozed_until: datetime | None = None,
) -> Conversation:
    """Port of ``Conversation#toggle_status`` + the controller's
    ``toggle_status`` action, which accepts an optional ``status`` kwarg
    plus a ``snoozed_until`` datetime.

    Semantics (from the Ruby ``toggle_status`` method + controller):

      * No ``status`` param and the conversation is ``open``       → resolved
      * No ``status`` param and the conversation is ``resolved``   → open
      * No ``status`` param and ``pending`` or ``snoozed``         → open
      * ``status='snoozed'`` + ``snoozed_until`` datetime           → snoozed
      * ``status=<anything>`` just sets that status.

    Side-effects:
      * ``waiting_since`` is cleared on resolve (parity with
        ``handle_resolved_status_change``).
      * ``snoozed_until`` is cleared when the new status is not snoozed
        (parity with ``ensure_snooze_until_reset``).
      * Dispatches ``CONVERSATION_OPENED``, ``CONVERSATION_RESOLVED``,
        ``CONVERSATION_STATUS_CHANGED``.
    """
    prev_status = conversation.status

    if status is None:
        # Toggle without explicit target — mirror Ruby `toggle_status`.
        if conversation.status == CONVERSATION_STATUS_OPEN:
            new_status = CONVERSATION_STATUS_RESOLVED
        else:
            new_status = CONVERSATION_STATUS_OPEN
    else:
        new_status = conversation_status_from_str(status)

    conversation.status = new_status
    if new_status == CONVERSATION_STATUS_SNOOZED:
        conversation.snoozed_until = snoozed_until
    else:
        conversation.snoozed_until = None

    if new_status == CONVERSATION_STATUS_RESOLVED:
        conversation.waiting_since = None

    session.add(conversation)
    await session.flush()
    await session.refresh(conversation, ["updated_at"])

    changed = prev_status != new_status
    if changed:
        await dispatcher.dispatch(
            session, CONVERSATION_STATUS_CHANGED, conversation=conversation
        )
        if new_status == CONVERSATION_STATUS_OPEN:
            await dispatcher.dispatch(
                session, CONVERSATION_OPENED, conversation=conversation
            )
        elif new_status == CONVERSATION_STATUS_RESOLVED:
            await dispatcher.dispatch(
                session, CONVERSATION_RESOLVED, conversation=conversation
            )
        from app.domains.conversations.models import conversation_status_to_str

        await dispatcher.dispatch(
            session,
            CONVERSATION_UPDATED,
            conversation=conversation,
            # Enum names, as Rails' ``previous_changes`` reports them.
            changed_attributes={
                "status": [
                    conversation_status_to_str(prev_status),
                    conversation_status_to_str(new_status),
                ]
            },
        )
        # Activity row — mirrors ``ActivityMessageHandler#handle_status_change``.
        content = status_change_activity_content(
            status=conversation_status_to_str(new_status),
            user_name=_current_user_name(),
        )
        if content:
            await create_activity_message(
                session, conversation=conversation, content=content
            )

        # When the conversation re-opens, re-run auto-assignment if the
        # current assignee is no longer a member of the inbox (matches
        # the v1 ``run_auto_assignment`` guard ``assignee.blank? ||
        # inbox.members.exclude?(assignee)``).
        if new_status == CONVERSATION_STATUS_OPEN:
            from app.domains.conversations.auto_assignment import (
                maybe_run_auto_assignment,
            )

            await maybe_run_auto_assignment(
                session, conversation=conversation
            )
    return conversation


async def toggle_priority(
    session: AsyncSession,
    *,
    conversation: Conversation,
    priority: str | None,
) -> Conversation:
    """Port of ``Conversation#toggle_priority``.

    ``priority=None`` clears the priority (matches Rails' ``.presence``
    nil-coerce on blank strings).
    """
    prev = conversation.priority
    conversation.priority = conversation_priority_from_str(priority)
    session.add(conversation)
    await session.flush()
    await session.refresh(conversation, ["updated_at"])
    if prev != conversation.priority:
        from app.domains.conversations.models import (
            conversation_priority_to_str,
        )

        await dispatcher.dispatch(
            session,
            CONVERSATION_UPDATED,
            conversation=conversation,
            # Enum names, as Rails' ``previous_changes`` reports them.
            changed_attributes={
                "priority": [
                    conversation_priority_to_str(prev),
                    conversation_priority_to_str(conversation.priority),
                ]
            },
        )
        # Activity row — mirrors ``PriorityActivityMessageHandler``.
        content = priority_change_activity_content(
            user_name=_current_user_name(),
            old_priority=conversation_priority_to_str(prev),
            new_priority=conversation_priority_to_str(conversation.priority),
        )
        if content:
            await create_activity_message(
                session, conversation=conversation, content=content
            )
    return conversation


async def bot_handoff(
    session: AsyncSession, *, conversation: Conversation, allow_ai: bool = False
) -> Conversation:
    """Port of ``Conversation#bot_handoff!``.

    Opens the conversation and stamps ``waiting_since`` if blank. When
    nobody is assigned, the handoff responsible (AloStudio: chat, label,
    inbox or account, see :mod:`app.domains.handoff`) takes it first, so
    the handoff notice reaches them, with a line saying which rule chose.
    With ``allow_ai`` (Meta's agent hands off, not AloStudio's AI) the
    responsible may be AloStudio's AI, which then holds it as ``pending``.
    """
    if conversation.assignee_id is None:
        target = await resolve_target(session, conversation, allow_ai=allow_ai)
        if target is not None and target.to_ai:
            from app.domains.ai_agent.service import hand_to_ai

            if await hand_to_ai(session, conversation, reason=activity_text(target)):
                return conversation
        if target is not None and target.user_id is not None:
            assigned = await update_assignee(
                session, conversation=conversation, assignee_id=target.user_id
            )
            reason = activity_text(target)
            if assigned is not None and reason:
                await create_activity_message(
                    session, conversation=conversation, content=reason
                )
    if conversation.waiting_since is None:
        conversation.waiting_since = _utcnow()
    conversation.status = CONVERSATION_STATUS_OPEN
    session.add(conversation)
    await session.flush()
    await session.refresh(conversation)
    await dispatcher.dispatch(session, CONVERSATION_BOT_HANDOFF, conversation=conversation)
    return conversation


async def update_custom_attributes(
    session: AsyncSession,
    *,
    conversation: Conversation,
    custom_attributes: dict[str, Any],
) -> Conversation:
    """Controller endpoint: replace the ``custom_attributes`` JSONB."""
    conversation.custom_attributes = custom_attributes
    session.add(conversation)
    await session.flush()
    await session.refresh(conversation)
    await dispatcher.dispatch(
        session,
        CONVERSATION_UPDATED,
        conversation=conversation,
        changed_attributes={"custom_attributes": [None, custom_attributes]},
    )
    return conversation


# =========================================================================
# Assignment / team / label / mute — paths that fire activity messages.
# All ported from the same Ruby source that drives ``ActivityMessageHandler``:
#   reference/chatwoot/app/services/conversations/assignment_service.rb
#   reference/chatwoot/app/controllers/api/v1/accounts/conversations/{
#     assignments_controller, labels_controller}.rb
#   reference/chatwoot/app/models/concerns/{conversation_mute_helpers,
#     labelable, assignment_handler}.rb
# =========================================================================
async def update_assignee(
    session: AsyncSession,
    *,
    conversation: Conversation,
    assignee_id: int | None,
) -> User | None:
    """Port of ``Conversations::AssignmentService#assign_agent``.

    Sets ``conversation.assignee_id`` (None to unassign), saves, fires
    ``ASSIGNEE_CHANGED`` + ``CONVERSATION_UPDATED``, and inserts the
    assignee activity row. AgentBot assignment is Phase 8.

    Returns the resolved User instance (or None if unassigned / lookup
    failed) so the controller can render the agent partial.
    """
    from app.domains.users.models import User

    prev_id = conversation.assignee_id
    # AloStudio's AI held it (agente-ia, 2b): now the team does.
    ai_held = (
        conversation.assignee_agent_bot_id is not None
        and conversation.status == CONVERSATION_STATUS_PENDING
    )

    new_user: User | None = None
    if assignee_id is not None:
        # Mirror Rails: ``conversation.account.users.find_by(id: assignee_id)``.
        # Out-of-account users yield None (silently ignored, like Rails).
        new_user = (
            await session.exec(
                select(User)
                .join(AccountUser, AccountUser.user_id == User.id)
                .where(
                    User.id == assignee_id,
                    AccountUser.account_id == conversation.account_id,
                )
            )
        ).first()
        if new_user is None:
            return None
        conversation.assignee_id = new_user.id
    else:
        conversation.assignee_id = None
    conversation.assignee_agent_bot_id = None  # mirrors Rails' nil-out

    session.add(conversation)
    await session.flush()
    await session.refresh(conversation)

    if prev_id != conversation.assignee_id:
        await dispatcher.dispatch(
            session, ASSIGNEE_CHANGED, conversation=conversation
        )
        await dispatcher.dispatch(
            session,
            CONVERSATION_UPDATED,
            conversation=conversation,
            changed_attributes={
                "assignee_id": [prev_id, conversation.assignee_id]
            },
        )
        actor_user = current_user_ctx.get()
        actor_id = actor_user.id if actor_user is not None else None
        content = assignee_change_activity_content(
            user_name=_current_user_name(),
            assignee_name=new_user.name if new_user is not None else None,
            self_assigned=_is_self_assign(actor_id, conversation.assignee_id),
            is_assigned=conversation.assignee_id is not None,
        )
        if content:
            await create_activity_message(
                session, conversation=conversation, content=content
            )
    if ai_held:
        await toggle_status(session, conversation=conversation, status="open")
    return new_user


async def update_team(
    session: AsyncSession,
    *,
    conversation: Conversation,
    team_id: int | None,
) -> Team | None:
    """Port of the ``set_team`` branch of ``AssignmentsController#create``.

    Rails resolves ``Current.account.teams.find_by(id: team_id)`` and
    nil-coerces an unknown id (no error). We mirror that and additionally
    enforce ``ensure_assignee_is_from_team`` from ``AssignmentHandler``:
    if the new team's members don't include the current assignee, clear
    the assignee. (We DO NOT auto-assign from the team — the
    ``AutoAssignment::AgentAssignmentService`` round-robin lands in 4c.)
    """
    from app.domains.teams.models import Team, TeamMember

    prev_team_id = conversation.team_id
    prev_assignee_id = conversation.assignee_id

    new_team: Team | None = None
    if team_id is not None:
        new_team = (
            await session.exec(
                select(Team).where(
                    Team.id == team_id,
                    Team.account_id == conversation.account_id,
                )
            )
        ).first()
        # Rails: nil team is allowed (find_by returns nil) — the update
        # then clears team_id. Match that.

    conversation.team_id = new_team.id if new_team is not None else None

    # ensure_assignee_is_from_team — if the assignee isn't a member of
    # the new team, drop them. Skipped when we're clearing the team.
    if new_team is not None and conversation.assignee_id is not None:
        is_member = (
            await session.exec(
                select(TeamMember).where(
                    TeamMember.team_id == new_team.id,
                    TeamMember.user_id == conversation.assignee_id,
                )
            )
        ).first()
        if is_member is None:
            conversation.assignee_id = None

    session.add(conversation)
    await session.flush()
    await session.refresh(conversation)

    team_changed = prev_team_id != conversation.team_id
    assignee_changed = prev_assignee_id != conversation.assignee_id

    if team_changed:
        await dispatcher.dispatch(
            session, TEAM_CHANGED, conversation=conversation
        )
        await dispatcher.dispatch(
            session,
            CONVERSATION_UPDATED,
            conversation=conversation,
            changed_attributes={"team_id": [prev_team_id, conversation.team_id]},
        )

        # Resolve previous-team name (used in the "Unassigned from X"
        # template) before we leave the function.
        prev_team_name: str | None = None
        if prev_team_id is not None:
            prev_team_obj = (
                await session.exec(
                    select(Team).where(Team.id == prev_team_id)
                )
            ).first()
            if prev_team_obj is not None:
                prev_team_name = prev_team_obj.name

        # If the assignee was kept, look it up so the template can
        # interpolate ``assignee_name``. (We cleared it above when
        # team membership broke — leave assignee_name blank in that
        # case so the "_with_assignee" branch doesn't fire.)
        assignee_name: str | None = None
        if (
            assignee_changed
            and conversation.assignee_id is not None
        ):
            from app.domains.users.models import User as _User

            user = await session.get(_User, conversation.assignee_id)
            assignee_name = user.name if user is not None else None

        content = team_change_activity_content(
            user_name=_current_user_name(),
            new_team_name=new_team.name if new_team is not None else None,
            previous_team_name=prev_team_name,
            assignee_name=assignee_name,
            assignee_changed=assignee_changed,
        )
        if content:
            await create_activity_message(
                session, conversation=conversation, content=content
            )

        # Mirror ``after_save :run_auto_assignment`` — when team membership
        # cleared the assignee (or the conversation never had one), pick
        # a fresh agent from the team∩inbox intersection.
        from app.domains.conversations.auto_assignment import (
            maybe_run_auto_assignment,
        )

        await maybe_run_auto_assignment(session, conversation=conversation)
    return new_team


async def update_labels(
    session: AsyncSession,
    *,
    conversation: Conversation,
    titles: list[str],
) -> list[str]:
    """Port of ``Labelable#update_labels`` + ``acts_as_taggable_on`` write.

    Replaces the conversation's label set with ``titles``:
      * Lower-cases each title (Rails ``before_validation`` on Label).
      * Auto-creates missing :class:`Label` rows on this account
        (acts-as-taggable-on creates ``Tag`` rows transparently — we do
        the same here for labels).
      * Replaces the rows in ``conversation_labels`` to match the new
        set.
      * Updates the denormalised ``cached_label_list`` CSV.

    Fires ``CONVERSATION_UPDATED`` with a ``label_list`` change diff
    and inserts ``added`` / ``removed`` activity rows (mirrors
    ``LabelActivityMessageHandler``).

    Returns the canonical (lower-cased, deduped) label list.
    """
    from app.domains.conversations.models import ConversationLabel
    from app.domains.labels.models import Label

    # Normalise input — lower-case + dedupe (preserve first-seen order).
    seen: set[str] = set()
    new_titles: list[str] = []
    for t in titles:
        if not isinstance(t, str):
            continue
        norm = t.strip().lower()
        if not norm or norm in seen:
            continue
        seen.add(norm)
        new_titles.append(norm)

    prev_titles = _parse_label_csv(conversation.cached_label_list)
    prev_set = set(prev_titles)
    next_set = set(new_titles)

    if prev_set == next_set:
        # No diff — Rails still calls ``update!`` but ``saved_change_to_label_list?``
        # returns false so no activity / event fires. Mirror that.
        return new_titles

    # Resolve / create Label rows for ``new_titles``.
    label_ids: list[int] = []
    for title in new_titles:
        existing = (
            await session.exec(
                select(Label).where(
                    Label.title == title,
                    Label.account_id == conversation.account_id,
                )
            )
        ).first()
        if existing is None:
            existing = Label(
                title=title,
                account_id=conversation.account_id,
            )
            session.add(existing)
            await session.flush()
            await session.refresh(existing)
        assert existing.id is not None
        label_ids.append(existing.id)

    # Replace the join rows. We could compute deltas but a full sync is
    # simpler and runs at most ``len(titles)`` deletes + inserts.
    existing_joins = list(
        (
            await session.exec(
                select(ConversationLabel).where(
                    ConversationLabel.conversation_id == conversation.id
                )
            )
        ).all()
    )
    for join in existing_joins:
        await session.delete(join)
    await session.flush()

    for lid in label_ids:
        session.add(
            ConversationLabel(
                conversation_id=conversation.id,
                label_id=lid,
            )
        )

    # Refresh the denormalised CSV cache.
    conversation.cached_label_list = ",".join(new_titles) if new_titles else None
    session.add(conversation)
    await session.flush()
    await session.refresh(conversation, ["updated_at"])

    added = [t for t in new_titles if t not in prev_set]
    removed = [t for t in prev_titles if t not in next_set]

    await dispatcher.dispatch(
        session,
        CONVERSATION_UPDATED,
        conversation=conversation,
        changed_attributes={"label_list": [prev_titles, new_titles]},
    )

    user_name = _current_user_name()
    if added:
        content = label_change_activity_content(
            user_name=user_name, change_type="added", labels=added
        )
        if content:
            await create_activity_message(
                session, conversation=conversation, content=content
            )
    if removed:
        content = label_change_activity_content(
            user_name=user_name, change_type="removed", labels=removed
        )
        if content:
            await create_activity_message(
                session, conversation=conversation, content=content
            )
    return new_titles


async def mute_conversation_with_activity(
    session: AsyncSession, *, conversation: Conversation
) -> None:
    """Port of ``ConversationMuteHelpers#mute!``.

    Resolves the conversation, blocks the contact, and writes the
    ``muted`` activity row. Was previously inlined in the router (4a)
    without the activity emission — promoting it here for parity with
    the Ruby helper.
    """
    if conversation.contact is None:
        return
    await toggle_status(session, conversation=conversation, status="resolved")
    await _set_contact_blocked(session, conversation.contact, blocked=True)
    content = mute_change_activity_content(
        user_name=_current_user_name(), change_type="muted"
    )
    if content:
        await create_activity_message(
            session, conversation=conversation, content=content
        )


async def unmute_conversation_with_activity(
    session: AsyncSession, *, conversation: Conversation
) -> None:
    """Port of ``ConversationMuteHelpers#unmute!``."""
    if conversation.contact is None:
        return
    await _set_contact_blocked(session, conversation.contact, blocked=False)
    content = mute_change_activity_content(
        user_name=_current_user_name(), change_type="unmuted"
    )
    if content:
        await create_activity_message(
            session, conversation=conversation, content=content
        )


async def _set_contact_blocked(
    session: AsyncSession, contact: Contact, *, blocked: bool
) -> None:
    """``contact.update!(blocked: …)`` — which in Rails also fires
    ``contact.updated``."""
    # Late import: contacts depends on conversations, not the other way.
    from app.domains.contacts.service import (
        contact_snapshot,
        dispatch_contact_updated,
    )

    before = contact_snapshot(contact)
    contact.blocked = blocked
    session.add(contact)
    await session.flush()
    await dispatch_contact_updated(session, contact, before)


# =========================================================================
# MessageBuilder
# =========================================================================
@dataclass
class _AttachmentSpec:
    """Incoming attachment payload — mirrors Rails' ``@attachments``.

    Phase 4a accepts only ``external_url``-style attachments (no multipart
    file upload). The MinIO-backed upload endpoint + ActiveStorage
    equivalent land in Phase 10.
    """

    file_type: str = "file"
    external_url: str | None = None
    fallback_title: str | None = None
    coordinates_lat: float | None = None
    coordinates_long: float | None = None
    meta: dict[str, Any] | None = None
    extension: str | None = None


@dataclass
class MessageBuilderParams:
    content: str | None = None
    message_type: str = "outgoing"
    content_type: str | None = None
    content_attributes: dict[str, Any] | None = None
    additional_attributes: dict[str, Any] | None = None
    private: bool = False
    source_id: str | None = None
    echo_id: str | None = None
    sender_id: int | None = None  # for message_type='incoming' or Bot
    sender_type: str | None = None
    attachments: list[_AttachmentSpec] | None = None
    external_created_at: datetime | None = None
    campaign_id: int | None = None
    template_params: dict[str, Any] | None = None
    # cc/bcc/to only honoured for Email inboxes — Phase 5b. 4a parses
    # but stores verbatim.
    cc_emails: str | None = None
    bcc_emails: str | None = None
    to_emails: str | None = None


def _validate_message_type_for_inbox(
    *, inbox: Inbox, message_type_str: str
) -> None:
    """Port of ``MessageBuilder#message_type`` guard.

    Rails raises ``StandardError`` directly, the controller converts to
    422. Skip straight to 422 here.

    The Rails validation only allows ``incoming`` from the agent-side
    MessageBuilder when the inbox is ``Channel::Api``. The widget, SMS,
    WhatsApp etc. controllers BYPASS MessageBuilder entirely (they call
    ``conversation.messages.new(...)`` directly) — but our service
    layer is shared, so we extend the allow-list to channels that
    legitimately receive incoming messages from contacts via our own
    code paths. Web_widget joins the list as of 5a.3.
    """
    incoming_capable = {
        CHANNEL_TYPE_API,
        CHANNEL_TYPE_EMAIL,
        CHANNEL_TYPE_FACEBOOK,
        CHANNEL_TYPE_INSTAGRAM,
        CHANNEL_TYPE_SMS,
        CHANNEL_TYPE_TELEGRAM,
        CHANNEL_TYPE_TWILIO_SMS,
        CHANNEL_TYPE_WEB_WIDGET,
        CHANNEL_TYPE_WHATSAPP,
    }
    if (
        inbox.channel_type not in incoming_capable
        and message_type_str == "incoming"
    ):
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Incoming messages are only allowed in Api inboxes"},
        )


def _resolve_sender(
    *,
    conversation: Conversation,
    message_type_str: str,
    user_id: int | None,
) -> tuple[str | None, int | None]:
    """Mirror of ``MessageBuilder#sender``.

    For outgoing: sender is the currently authenticated User (Phase 4a
    doesn't support AgentBot senders — that's Phase 8).
    For incoming: sender is the Contact on this conversation.
    """
    if message_type_str == "outgoing":
        if user_id is None:
            return None, None
        return SENDER_TYPE_USER, user_id
    # incoming
    return SENDER_TYPE_CONTACT, conversation.contact_id


async def _apply_attachments(
    session: AsyncSession,
    *,
    message: Message,
    specs: list[_AttachmentSpec] | None,
) -> None:
    if not specs:
        return
    if len(specs) > NUMBER_OF_PERMITTED_ATTACHMENTS:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "attachments: exceeded maximum allowed"},
        )
    for spec in specs:
        key = stored_key(spec.external_url or "")
        if key is not None and not belongs_to(key, message.account_id):
            raise ChatwootHTTPException(
                status_code=422, detail={"message": "attachments: invalid file"}
            )
        att = Attachment(
            account_id=message.account_id,
            message_id=message.id,
            file_type=file_type_from_str(spec.file_type),
            external_url=spec.external_url,
            fallback_title=spec.fallback_title,
            coordinates_lat=spec.coordinates_lat or 0.0,
            coordinates_long=spec.coordinates_long or 0.0,
            meta=spec.meta,
            extension=spec.extension,
        )
        session.add(att)


def _template_header_attachment(
    template_params: dict[str, Any] | None,
) -> list[_AttachmentSpec] | None:
    """The image / video / document of a template's header
    (``processed_params.header.media_url``), as the message's attachment."""
    processed = (template_params or {}).get("processed_params")
    header = processed.get("header") if isinstance(processed, dict) else None
    if not isinstance(header, dict) or not header.get("media_url"):
        return None
    media_type = str(header.get("media_type") or "").lower()
    return [
        _AttachmentSpec(
            file_type=media_type if media_type in ("image", "video") else "file",
            external_url=str(header["media_url"]),
            fallback_title=str(header["media_name"]) if header.get("media_name") else None,
        )
    ]


async def _apply_email_fields(
    *, message: Message, inbox: Inbox, params: MessageBuilderParams
) -> None:
    """Port of ``MessageBuilder#process_emails``.

    Phase 4a stores the comma-split addresses verbatim in
    ``content_attributes`` — no SMTP validation (lands with Phase 5b).
    """
    if inbox.channel_type == CHANNEL_TYPE_API:
        return
    if inbox.channel_type != "Channel::Email":
        return

    def split(s: str | None) -> list[str]:
        if not s:
            return []
        return [part for part in s.replace(" ", "").split(",") if part]

    ca = dict(message.content_attributes or {})
    ca["cc_emails"] = split(params.cc_emails)
    ca["bcc_emails"] = split(params.bcc_emails)
    ca["to_emails"] = split(params.to_emails)
    message.content_attributes = ca


async def _enforce_flooding_cap(
    session: AsyncSession, *, conversation_id: int
) -> None:
    """Port of ``Message#prevent_message_flooding``."""
    from datetime import timedelta

    from sqlalchemy import func as sa_func

    one_min_ago = _utcnow() - timedelta(minutes=1)
    count = int(
        (
            await session.exec(
                select(sa_func.count())
                .select_from(Message)
                .where(Message.conversation_id == conversation_id)
                .where(Message.created_at >= one_min_ago)
            )
        ).one()
        or 0
    )
    if count >= CONVERSATION_MESSAGE_PER_MINUTE_LIMIT:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Too many messages", "code": "too_many_messages"},
        )


async def create_message(
    session: AsyncSession,
    *,
    conversation: Conversation,
    params: MessageBuilderParams,
    user_id: int | None,
    agent_bot_id: int | None = None,
) -> Message:
    """Port of ``Messages::MessageBuilder#perform`` + the subset of
    ``Message``'s post-create callbacks listed in the module docstring.

    Returns the persisted Message with attachments loaded.
    """
    inbox = conversation.inbox

    _validate_message_type_for_inbox(inbox=inbox, message_type_str=params.message_type)
    await _enforce_flooding_cap(session, conversation_id=conversation.id)

    sender_type, sender_id = _resolve_sender(
        conversation=conversation,
        message_type_str=params.message_type,
        user_id=user_id,
    )
    if agent_bot_id is not None and params.message_type == "outgoing":
        # AloStudio's AI writes as its bot (PLAN.agente-ia.md, 2b).
        sender_type, sender_id = SENDER_TYPE_AGENT_BOT, agent_bot_id

    content_type_int = (
        content_type_from_str(params.content_type)
        if params.content_type
        else CONTENT_TYPE_TEXT
    )
    message_type_int = message_type_from_str(params.message_type)

    additional_attrs = dict(params.additional_attributes or {})
    if params.campaign_id is not None:
        additional_attrs["campaign_id"] = params.campaign_id
    if params.template_params is not None:
        additional_attrs["template_params"] = params.template_params

    content_attrs = dict(params.content_attributes or {})
    if "quick_replies" in content_attrs:
        # F21: buttons under an Instagram text; refused here, not by Meta.
        from app.domains.instagram.quick_replies import normalize as normalize_quick_replies

        content_attrs["quick_replies"] = normalize_quick_replies(
            content_attrs["quick_replies"], content=params.content
        )
    if "instagram_cards" in content_attrs:
        # F21: cards or a carousel on Instagram (a generic template).
        from app.domains.instagram.cards import normalize as normalize_cards

        content_attrs["instagram_cards"] = normalize_cards(content_attrs["instagram_cards"])
    if "instagram_buttons" in content_attrs:
        # F21: buttons inside an Instagram message (a button template).
        from app.domains.instagram.buttons import normalize as normalize_buttons

        content_attrs["instagram_buttons"] = normalize_buttons(
            content_attrs["instagram_buttons"], content=params.content
        )
    if params.external_created_at is not None:
        content_attrs["external_created_at"] = params.external_created_at.isoformat()

    processed_message_content = params.content
    if content_attrs:
        # Rails ``ensure_processed_message_content`` picks quoted email
        # text first, then raw content. Phase 4a has no quoted-email
        # logic (Phase 5b) so we just truncate ``content``.
        pass
    if processed_message_content and len(processed_message_content) > 150_000:
        processed_message_content = processed_message_content[:150_000]

    msg = Message(
        account_id=conversation.account_id,
        inbox_id=conversation.inbox_id,
        conversation_id=conversation.id,
        sender_type=sender_type,
        sender_id=sender_id,
        message_type=message_type_int,
        content_type=content_type_int,
        content=params.content,
        processed_message_content=processed_message_content,
        content_attributes=content_attrs,
        additional_attributes=additional_attrs,
        private=params.private,
        source_id=params.source_id,
    )
    session.add(msg)
    await session.flush()

    # Email fields (no-op unless Email inbox).
    await _apply_email_fields(message=msg, inbox=inbox, params=params)

    # Attachments — needs msg.id, so flush first. A template's header file
    # shows like one (it goes out inside the template, not on its own).
    await _apply_attachments(
        session,
        message=msg,
        specs=params.attachments or _template_header_attachment(params.template_params),
    )
    await session.flush()

    # ---- post-create callbacks ----
    await _apply_message_post_create(session, message=msg, conversation=conversation)

    await session.refresh(msg)
    # Attach the resolved polymorphic sender so the presenter can emit the
    # ``sender`` block. Rails gets this for free via ``belongs_to :sender``;
    # SQLAlchemy has no polymorphic relationship for us to lean on.
    await _attach_resolved_sender(session, message=msg, conversation=conversation)
    return msg


# =========================================================================
# Imported history (a channel's past chats, brought in when it connects)
# =========================================================================
async def quiet_conversation(
    session: AsyncSession, *, contact_inbox: ContactInbox, at: datetime
) -> Conversation:
    """The contact's latest conversation on this inbox, or a resolved one
    dated ``at`` for an old chat. Created without events: months-old
    messages must not wake bots, run automations or assign agents."""
    latest = (
        await session.exec(
            select(Conversation)
            .where(Conversation.contact_inbox_id == contact_inbox.id)
            .order_by(Conversation.id.desc())  # type: ignore[union-attr]
            .limit(1)
        )
    ).first()
    if latest is not None:
        return latest
    inbox = await session.get(Inbox, contact_inbox.inbox_id)
    assert inbox is not None
    conversation = Conversation(
        account_id=inbox.account_id,
        inbox_id=inbox.id,
        contact_id=contact_inbox.contact_id,
        contact_inbox_id=contact_inbox.id,
        status=CONVERSATION_STATUS_RESOLVED,
        last_activity_at=at,
        waiting_since=None,
        created_at=at,
    )
    session.add(conversation)
    await session.flush()
    await session.refresh(conversation)
    return conversation


async def store_imported_message(
    session: AsyncSession,
    *,
    conversation: Conversation,
    content: str | None,
    outgoing: bool,
    source_id: str,
    at: datetime,
    attachments: list[_AttachmentSpec] | None = None,
    status: int | None = None,
    content_attributes: dict[str, Any] | None = None,
) -> Message | None:
    """One message of an imported history, with its original date and
    no events (see :func:`quiet_conversation`). ``external_echo`` keeps it
    from ever being sent; ``status`` is the delivery state the network
    reported, when it did; ``content_attributes`` adds to the import's own.
    ``None`` when another request stored it first."""
    message = Message(
        account_id=conversation.account_id,
        inbox_id=conversation.inbox_id,
        conversation_id=conversation.id,
        sender_type=None if outgoing else SENDER_TYPE_CONTACT,
        sender_id=None if outgoing else conversation.contact_id,
        message_type=MESSAGE_TYPE_OUTGOING if outgoing else MESSAGE_TYPE_INCOMING,
        content_type=CONTENT_TYPE_TEXT,
        content=content or None,
        processed_message_content=content or None,
        content_attributes={
            "external_echo": True,
            "imported_history": True,
            **(content_attributes or {}),
        },
        source_id=source_id,
        created_at=at,
        updated_at=at,
    )
    if status is not None:
        message.status = status
    try:
        async with session.begin_nested():
            session.add(message)
            await session.flush()
            if attachments:
                await _apply_attachments(session, message=message, specs=attachments)
                await session.flush()
    except IntegrityError:
        return None
    return message


async def _attach_resolved_sender(
    session: AsyncSession,
    *,
    message: Message,
    conversation: Conversation,
) -> None:
    """Look up the polymorphic sender and stash it on ``message._resolved_sender``.

    The presenter reads this non-ORM attribute; Rails' ``belongs_to :sender``
    would resolve it automatically, but SQLAlchemy requires a manual lookup
    because Chatwoot uses ``sender_type``/``sender_id`` without a formal
    polymorphic association mapper.
    """
    if message.sender_type is None or message.sender_id is None:
        message._resolved_sender = None
        return
    if message.sender_type == SENDER_TYPE_CONTACT:
        # The conversation's contact is the only contact that can send on it.
        if conversation.contact is not None and conversation.contact.id == message.sender_id:
            message._resolved_sender = conversation.contact
            return
        from app.domains.contacts.models import Contact

        contact = await session.get(Contact, message.sender_id)
        message._resolved_sender = contact
        return
    if message.sender_type == SENDER_TYPE_USER:
        from app.domains.users.models import User

        user = await session.get(User, message.sender_id)
        message._resolved_sender = user
        return
    if message.sender_type == SENDER_TYPE_AGENT_BOT:
        from app.domains.agent_bots.models import AgentBot

        message._resolved_sender = await session.get(AgentBot, message.sender_id)
        return
    message._resolved_sender = None


async def attach_resolved_senders(
    session: AsyncSession, *, messages: Sequence[Message], conversation: Conversation
) -> None:
    """:func:`_attach_resolved_sender` for a page of messages, in at most one
    query per kind of sender. The conversation comes with its contact and its
    assignee, who wrote most of them."""
    from app.domains.agent_bots.models import AgentBot
    from app.domains.contacts.models import Contact
    from app.domains.users.models import User

    senders: dict[tuple[str | None, int | None], Any] = {
        (SENDER_TYPE_CONTACT, conversation.contact_id): conversation.contact,
        (SENDER_TYPE_USER, conversation.assignee_id): conversation.assignee,
    }
    for kind, model in (
        (SENDER_TYPE_CONTACT, Contact),
        (SENDER_TYPE_USER, User),
        (SENDER_TYPE_AGENT_BOT, AgentBot),
    ):
        missing = {
            m.sender_id
            for m in messages
            if m.sender_type == kind and (kind, m.sender_id) not in senders
        }
        if missing:
            rows = await session.exec(
                select(model).where(col(model.id).in_(missing)).options(lazyload("*"))
            )
            senders |= {(kind, row.id): row for row in rows.all()}
    for message in messages:
        message._resolved_sender = senders.get((message.sender_type, message.sender_id))


async def _apply_message_post_create(
    session: AsyncSession, *, message: Message, conversation: Conversation
) -> None:
    """Port of the subset of ``Message#execute_after_create_commit_callbacks``
    that Phase 4a ships. See module docstring for deferrals."""

    # 1. reopen_conversation -------------------------------------------
    # What a blocked contact writes is kept, and the conversation stays closed.
    if message.message_type == MESSAGE_TYPE_INCOMING and not conversation.muted:
        if conversation.status == CONVERSATION_STATUS_SNOOZED:
            conversation.status = CONVERSATION_STATUS_OPEN
            conversation.snoozed_until = None
        elif conversation.status == CONVERSATION_STATUS_RESOLVED:
            # Rails chooses between ``pending`` (bot inbox) and ``open``.
            # AloStudio's live AI takes it back when nobody owns it
            # (PLAN.agente-ia.md, 2b); everything else opens.
            ai_bot = (
                await taker_for(session, conversation.inbox)
                if conversation.assignee_id is None
                and not conversation.ai_mode
                and conversation.inbox is not None
                and not message.auto_reply_email
                else None
            )
            if ai_bot is not None:
                conversation.status = CONVERSATION_STATUS_PENDING
                conversation.assignee_agent_bot_id = ai_bot.id
            else:
                conversation.status = CONVERSATION_STATUS_OPEN

    # 2. set_conversation_activity -------------------------------------
    conversation.last_activity_at = message.created_at or _utcnow()
    session.add(conversation)
    await session.flush()

    # 3. dispatch_create_events + waiting_since / first_reply bookkeeping
    await dispatcher.dispatch(session, MESSAGE_CREATED, message=message)

    if _valid_first_reply(message=message, conversation=conversation):
        await dispatcher.dispatch(session, FIRST_REPLY_CREATED, message=message)
        conversation.first_reply_created_at = message.created_at
        conversation.waiting_since = None
        session.add(conversation)
        await session.flush()
    else:
        await _update_waiting_since(session, message=message, conversation=conversation)

    # 4. Outbound to the channel --------------------------------------
    # Email goes to the worker after commit, like Rails'
    # ``ConversationReplyEmailWorker``; the other channels send from here.
    # ``external_echo``: another responder on the number already sent it.
    if (
        message.message_type == MESSAGE_TYPE_OUTGOING
        and not message.private
        and not (message.content_attributes or {}).get("external_echo")
    ):
        await _maybe_send_outbound_email(
            session, message=message, conversation=conversation
        )
        await _send_to_channel(session, message=message, conversation=conversation)


_SENT_FROM_HERE = (
    CHANNEL_TYPE_FACEBOOK,
    CHANNEL_TYPE_INSTAGRAM,
    CHANNEL_TYPE_SMS,
    CHANNEL_TYPE_TELEGRAM,
    CHANNEL_TYPE_TWILIO_SMS,
    CHANNEL_TYPE_WHATSAPP,
)


async def _send_to_channel(
    session: AsyncSession, *, message: Message, conversation: Conversation
) -> None:
    """Send the message once it is saved, so the customer never gets one the
    panel doesn't show, and save right away what the channel answered: the
    notice of its delivery can be on its way. Written inside a savepoint (an
    automation, a campaign, the Agent) it goes out when the caller commits."""
    inbox = conversation.inbox
    if inbox is None or inbox.channel_type not in _SENT_FROM_HERE:
        return
    if session.in_nested_transaction():
        _sends.add(session, (session.bind, message.id))
        return
    await session.commit()
    await _maybe_send_outbound_whatsapp(
        session, message=message, conversation=conversation
    )
    await _maybe_send_outbound_facebook(
        session, message=message, conversation=conversation
    )
    await _maybe_send_outbound_instagram(
        session, message=message, conversation=conversation
    )
    await _maybe_send_outbound_twilio(
        session, message=message, conversation=conversation
    )
    await _maybe_send_outbound_bandwidth(
        session, message=message, conversation=conversation
    )
    await _maybe_send_outbound_telegram(
        session, message=message, conversation=conversation
    )
    if message.status == MESSAGE_STATUS_FAILED:
        # The delivery of an earlier file of it must not hide the failure.
        message.source_id = None
        await session.flush()
        # Whoever has the conversation open saw it before it failed.
        await dispatcher.dispatch(session, MESSAGE_UPDATED, message=message)
    await session.commit()


async def _send_saved(items: list[tuple[Any, int]]) -> None:
    """The messages of one commit, in order, each in a session of its own."""
    for bind, message_id in items:
        try:
            async with AsyncSession(bind, expire_on_commit=False, autoflush=False) as session:
                message = await session.get(Message, message_id)
                if message is not None:
                    await _send_to_channel(
                        session, message=message, conversation=message.conversation
                    )
        except Exception:
            log.exception("messages.send_failed message_id=%s", message_id)


_sends = AfterCommit("channel_sends", _send_saved)
wait_for_pending_sends = _sends.wait


async def finish_sends(session: AsyncSession) -> list[str]:
    """For a caller that writes inside a savepoint and needs to know how it
    went: commits, waits for its messages to go out and returns why each one
    that failed did. Without messages to send it does nothing."""
    ids = [message_id for _, message_id in _sends.pending(session)]
    if not ids:
        return []
    await session.commit()
    await wait_for_pending_sends(session)
    rows = await session.exec(
        select(Message.content_attributes).where(
            Message.id.in_(ids),  # type: ignore[union-attr]
            Message.status == MESSAGE_STATUS_FAILED,
        )
    )
    return [(attrs or {}).get("external_error") or "" for attrs in rows.all()]


async def _maybe_send_outbound_email(
    session: AsyncSession,
    *,
    message: Message,
    conversation: Conversation,
) -> None:
    """Queue the email for the worker when the inbox sends by SMTP.

    The worker sends it once this transaction commits
    (:func:`deliver_email_reply`): an SMTP server can take up to 20 s, and
    the request used to wait for it (audit of 2026-11-26, H7). Defensive:
    the inbox might not be Email, the channel row might be missing, SMTP
    might be off — each gate returns without raising.
    """
    inbox = conversation.inbox
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_EMAIL:
        return
    from app.domains.email.mailer import send_email_reply_after_commit
    from app.domains.inboxes.models import EmailChannel

    channel = await session.get(EmailChannel, inbox.channel_id)
    if channel is None or not channel.smtp_enabled:
        return
    if message.id is not None:
        send_email_reply_after_commit(session, message_id=message.id)


async def deliver_email_reply(session: AsyncSession, *, message_id: int) -> str:
    """Send one queued email reply (``send_email_reply_task``).

    Checks again what the request checked: while it waited the message may
    have been deleted, already sent by an earlier try, or the mailbox's
    SMTP switched off. Returns the mailer's outcome (``sent``, ``skipped``
    or ``failed``)."""
    from app.domains.email.mailer import send_email_reply
    from app.domains.inboxes.models import EmailChannel

    message = await session.get(Message, message_id)
    if (
        message is None
        or message.private
        or message.message_type != MESSAGE_TYPE_OUTGOING
        or message.source_id
        or (message.content_attributes or {}).get("deleted")
    ):
        return "skipped"
    conversation = message.conversation
    inbox = conversation.inbox if conversation is not None else None
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_EMAIL:
        return "skipped"
    channel = await session.get(EmailChannel, inbox.channel_id)
    if channel is None:
        return "skipped"
    await _attach_resolved_sender(session, message=message, conversation=conversation)
    return await send_email_reply(
        session, message=message, conversation=conversation, channel=channel
    )


async def _maybe_send_outbound_whatsapp(
    session: AsyncSession,
    *,
    message: Message,
    conversation: Conversation,
) -> None:
    """Route the message through the WhatsApp channel when applicable.

    Mirrors the email-side router in shape: short-circuits on
    non-WhatsApp inboxes, missing channel rows, or unsupported
    providers. 360dialog outbound lands in 5c.6.

    The contact's phone is the destination — Meta wants it without a
    leading ``+`` for the ``to`` field, so we strip it here. Stamping
    the WAMID on ``source_id`` happens inside :func:`send_text_message
    _cloud` so callers (including the message-create cascade) don't
    have to thread the response back manually.
    """
    inbox = conversation.inbox
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_WHATSAPP:
        return
    from app.domains.inboxes.models import (
        WHATSAPP_PROVIDER_360DIALOG,
        WHATSAPP_PROVIDER_CLOUD,
        WhatsappChannel,
    )

    channel = await session.get(WhatsappChannel, inbox.channel_id)
    if channel is None:
        return

    contact = conversation.contact
    if contact is None or not contact.phone_number:
        return
    # Both Cloud and 360dialog want the bare wa_id (no ``+``).
    to_phone = contact.phone_number.lstrip("+")

    # A message carrying ``template_params`` (campaign sends, or an agent
    # sending a pre-approved template outside the 24h window) goes out as a
    # WhatsApp *template* rather than free-form text. Falls through to text
    # when the params don't resolve to an approved template on this channel.
    template_params = (message.additional_attributes or {}).get(
        "template_params"
    )

    # On a number answered by Meta Business Agent, an agent's reply first
    # takes the conversation from the AI so both never answer at once.
    # Campaigns, automations and bots don't take it.
    if message.sender_type == "User":
        from app.domains.whatsapp.business_agent import take_over_before_reply

        try:
            await take_over_before_reply(
                session,
                conversation=conversation,
                channel=channel,
                to_phone=to_phone,
                user_name=_current_user_name(),
            )
        except Exception:
            import logging

            logging.getLogger(__name__).exception(
                "whatsapp.send.take_over_failed message_id=%s", message.id
            )

    try:
        # Products from the Meta catalogue go out as an interactive message.
        products = (message.content_attributes or {}).get("whatsapp_products")
        if (
            isinstance(products, dict)
            and not template_params
            and channel.provider == WHATSAPP_PROVIDER_CLOUD
        ):
            from app.domains.whatsapp.catalog import interactive_for
            from app.domains.whatsapp.cloud_provider import (
                send_interactive_message_cloud,
            )

            interactive = interactive_for(products)
            if interactive is not None:
                await send_interactive_message_cloud(
                    session,
                    channel=channel,
                    message=message,
                    to_phone=to_phone,
                    interactive=interactive,
                )
                return

        # A form (F20) goes out as a message whose button opens it.
        form = (message.content_attributes or {}).get("whatsapp_form")
        if (
            isinstance(form, dict)
            and not template_params
            and channel.provider == WHATSAPP_PROVIDER_CLOUD
        ):
            from app.domains.forms.service import interactive_for as form_interactive
            from app.domains.whatsapp.cloud_provider import (
                send_interactive_message_cloud,
            )

            interactive = form_interactive(form)
            if interactive is not None:
                await send_interactive_message_cloud(
                    session,
                    channel=channel,
                    message=message,
                    to_phone=to_phone,
                    interactive=interactive,
                )
                return

        # A poll (F20) goes out as reply buttons or a list.
        poll = (message.content_attributes or {}).get("whatsapp_poll")
        if (
            isinstance(poll, dict)
            and not template_params
            and channel.provider == WHATSAPP_PROVIDER_CLOUD
        ):
            from app.domains.polls.service import interactive_for as poll_interactive
            from app.domains.whatsapp.cloud_provider import (
                send_interactive_message_cloud,
            )

            interactive = poll_interactive(poll)
            if interactive is not None:
                await send_interactive_message_cloud(
                    session,
                    channel=channel,
                    message=message,
                    to_phone=to_phone,
                    interactive=interactive,
                )
                return

        # Buttons, a list or a link (F25), under the message's image.
        if (
            (message.content_attributes or {}).get("whatsapp_buttons")
            and not template_params
            and channel.provider == WHATSAPP_PROVIDER_CLOUD
        ):
            from app.domains.conversations.attachments_router import public_attachment_url
            from app.domains.whatsapp.buttons import interactive_for as buttons_interactive
            from app.domains.whatsapp.cloud_provider import send_interactive_message_cloud

            files = await _files_of(session, message)
            interactive = buttons_interactive(
                message.content or "",
                message.content_attributes,
                image=public_attachment_url(files[0].id) if files else None,  # type: ignore[arg-type]
            )
            if interactive is not None:
                await send_interactive_message_cloud(
                    session,
                    channel=channel,
                    message=message,
                    to_phone=to_phone,
                    interactive=interactive,
                )
                return

        if template_params:
            from app.domains.usage.limits import limit_reached

            if await limit_reached(session, message.account_id, "whatsapp"):
                # Over the month's WhatsApp spend cap (F6): the template
                # isn't sent; the message shows why.
                attrs = dict(message.content_attributes or {})
                attrs["external_error"] = (
                    "Se llegó al tope mensual de gasto de WhatsApp (Gastos)."
                )
                message.content_attributes = attrs
                message.status = MESSAGE_STATUS_FAILED
                session.add(message)
                await session.flush()
                return

            from app.domains.whatsapp.template_processor import (
                process_template_params,
            )
            from app.domains.whatsapp.templates import send_template_message

            template_info = process_template_params(
                template_params, channel.message_templates
            )
            if template_info is not None:
                await send_template_message(
                    session,
                    channel=channel,
                    message=message,
                    to_phone=to_phone,
                    template_info=template_info,
                )
                return

        # A message with attachments goes out as WhatsApp media (image /
        # audio / video / document), with the text content as the caption.
        # Load them explicitly — a lazy-load here would MissingGreenlet.
        if not template_params and channel.provider == WHATSAPP_PROVIDER_CLOUD:
            from app.domains.conversations.models import Attachment

            attachments = list(
                (
                    await session.exec(
                        select(Attachment).where(
                            Attachment.message_id == message.id
                        )
                    )
                ).all()
            )
            if attachments:
                from app.domains.whatsapp.cloud_provider import (
                    send_media_message_cloud,
                )

                # A failure stops there: the delivery of a later one would
                # hide it.
                for att in attachments:
                    if not await send_media_message_cloud(
                        session,
                        channel=channel,
                        message=message,
                        to_phone=to_phone,
                        attachment=att,
                    ):
                        return
                return

        if channel.provider == WHATSAPP_PROVIDER_CLOUD:
            from app.domains.whatsapp.cloud_provider import (
                send_text_message_cloud,
            )

            await send_text_message_cloud(
                session,
                channel=channel,
                message=message,
                to_phone=to_phone,
            )
        elif channel.provider == WHATSAPP_PROVIDER_360DIALOG:
            from app.domains.whatsapp.dialog360_provider import (
                send_text_message_360dialog,
            )

            if not await _text_can_go(session, message):
                return
            await send_text_message_360dialog(
                session,
                channel=channel,
                message=message,
                to_phone=to_phone,
            )
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "whatsapp.send.dispatch_error message_id=%s message_id=%s",
            message.id,
            channel.id,
        )


async def _files_of(session: AsyncSession, message: Message) -> list[Attachment]:
    """The message's attachments that carry a file (a location has none).
    Loaded explicitly: a lazy-load in this cascade would MissingGreenlet."""
    rows = await session.exec(
        select(Attachment)
        .where(Attachment.message_id == message.id)
        .order_by(Attachment.id)
    )
    return [att for att in rows.all() if att.external_url]


async def _text_can_go(session: AsyncSession, message: Message) -> bool:
    """For a channel we only send text through: marks a message with files
    as failed, so the agent knows they did not go. ``False`` when there is
    no text left to send."""
    if not await _files_of(session, message):
        return True
    has_text = bool((message.content or "").strip())
    reason = "Por este canal solo sale texto: el archivo no se envió."
    if has_text:
        reason = "Por este canal solo sale texto: el archivo no se envió, el texto sí."
    await update_message_status(
        session, message=message, status="failed", external_error=reason
    )
    return has_text


async def _maybe_send_outbound_facebook(
    session: AsyncSession,
    *,
    message: Message,
    conversation: Conversation,
) -> None:
    """Route the outgoing message through the Messenger Graph API.

    Mirrors the email + WhatsApp routers in shape — short-circuits
    on non-Facebook inboxes, missing channel rows, missing PSID,
    or transport failures.

    The recipient's PSID lives on ``ContactInbox.source_id`` (5d.3
    seeds it on inbound). We look it up by joining contact + inbox
    so we don't have to drag the contact_inbox into the post-create
    plumbing.
    """
    inbox = conversation.inbox
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_FACEBOOK:
        return
    from app.domains.contacts.models import ContactInbox
    from app.domains.facebook.sender import (
        send_attachment_message_facebook,
        send_text_message_facebook,
    )
    from app.domains.inboxes.models import FacebookPage

    channel = await session.get(FacebookPage, inbox.channel_id)
    if channel is None:
        return
    if conversation.contact_id is None:
        return

    # Resolve the PSID via the ContactInbox row keyed on this contact +
    # inbox. Mirrors Rails' ``contact.get_source_id(inbox.id)``.
    ci = (
        await session.exec(
            select(ContactInbox).where(
                ContactInbox.contact_id == conversation.contact_id,
                ContactInbox.inbox_id == inbox.id,
            )
        )
    ).first()
    if ci is None or not ci.source_id:
        return

    try:
        # One per send, then the text. A failure stops there: the delivery of
        # a later send would hide it.
        files = await _files_of(session, message)
        for att in files:
            if not await send_attachment_message_facebook(
                session,
                channel=channel,
                message=message,
                to_psid=str(ci.source_id),
                attachment=att,
            ):
                return
        if files and not (message.content or "").strip():
            return
        await send_text_message_facebook(
            session,
            channel=channel,
            message=message,
            to_psid=str(ci.source_id),
        )
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "facebook.send.dispatch_error message_id=%s channel_id=%s",
            message.id,
            channel.id,
        )


async def _maybe_send_outbound_instagram(
    session: AsyncSession,
    *,
    message: Message,
    conversation: Conversation,
) -> None:
    """Route the outgoing message through the Instagram Graph API.

    Mirrors the FB router shape — short-circuits on non-IG inboxes,
    missing channel rows, missing IGSID, or transport failures. The
    IGSID lives on ``ContactInbox.source_id`` (5e.3 seeds it on
    inbound). Attachments each go as their own send before the text,
    mirroring ``Instagram::BaseSendService#perform_reply``.
    """
    inbox = conversation.inbox
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_INSTAGRAM:
        return
    from app.domains.contacts.models import ContactInbox
    from app.domains.inboxes.models import InstagramChannel
    from app.domains.instagram.sender import (
        send_attachment_message_instagram,
        send_cards_instagram,
        send_products_instagram,
        send_text_message_instagram,
    )

    channel = await session.get(InstagramChannel, inbox.channel_id)
    if channel is None:
        return
    if conversation.contact_id is None:
        return

    ci = (
        await session.exec(
            select(ContactInbox).where(
                ContactInbox.contact_id == conversation.contact_id,
                ContactInbox.inbox_id == inbox.id,
            )
        )
    ).first()
    if ci is None or not ci.source_id:
        return

    try:
        # Rails' ``perform_reply``: attachments first — Meta takes one per
        # message, so each becomes its own send — then the text if there is
        # any. A failure stops there, as on Messenger. Load them explicitly;
        # a lazy-load here would MissingGreenlet.
        from app.domains.conversations.models import Attachment

        attachments = list(
            (
                await session.exec(
                    select(Attachment).where(
                        Attachment.message_id == message.id
                    )
                )
            ).all()
        )
        for att in attachments:
            if not await send_attachment_message_instagram(
                session,
                channel=channel,
                message=message,
                to_igsid=str(ci.source_id),
                attachment=att,
            ):
                return
        # F21: catalogue products go as Meta's product template; the
        # content is only the inbox's summary of them.
        if (message.content_attributes or {}).get("instagram_products"):
            await send_products_instagram(
                session,
                channel=channel,
                message=message,
                to_igsid=str(ci.source_id),
            )
        elif (message.content or "").strip():
            await send_text_message_instagram(
                session,
                channel=channel,
                message=message,
                to_igsid=str(ci.source_id),
            )
        # F21: cards go after the text; a template has no text of its own.
        if (message.content_attributes or {}).get("instagram_cards"):
            await send_cards_instagram(
                session,
                channel=channel,
                message=message,
                to_igsid=str(ci.source_id),
            )
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "instagram.send.dispatch_error message_id=%s channel_id=%s",
            message.id,
            channel.id,
        )


async def _maybe_send_outbound_twilio(
    session: AsyncSession,
    *,
    message: Message,
    conversation: Conversation,
) -> None:
    """Route the outgoing message through Twilio's REST API.

    Mirrors the FB / IG router shape — short-circuits on non-Twilio
    inboxes, missing channel rows, missing recipient phone, or
    transport failures. The recipient phone lives on
    ``ContactInbox.source_id`` (5f.2 seeds it on inbound).

    SMS-medium-only for now — the WhatsApp medium ships in 5f.6
    with its own ``whatsapp:+number`` ``To`` shape.
    """
    inbox = conversation.inbox
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_TWILIO_SMS:
        return
    from app.domains.contacts.models import ContactInbox
    from app.domains.inboxes.models import (
        TWILIO_MEDIUM_SMS,
        TwilioSmsChannel,
    )
    from app.domains.twilio.sender import send_sms_twilio

    channel = await session.get(TwilioSmsChannel, inbox.channel_id)
    if channel is None:
        return
    if channel.medium != TWILIO_MEDIUM_SMS:
        # WhatsApp medium routes via 5f.6's branch.
        return
    if conversation.contact_id is None:
        return

    ci = (
        await session.exec(
            select(ContactInbox).where(
                ContactInbox.contact_id == conversation.contact_id,
                ContactInbox.inbox_id == inbox.id,
            )
        )
    ).first()
    if ci is None or not ci.source_id:
        return

    try:
        if not await _text_can_go(session, message):
            return
        await send_sms_twilio(
            session,
            channel=channel,
            message=message,
            to_phone=str(ci.source_id),
        )
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "twilio.send.dispatch_error message_id=%s channel_id=%s",
            message.id,
            channel.id,
        )


async def _maybe_send_outbound_bandwidth(
    session: AsyncSession,
    *,
    message: Message,
    conversation: Conversation,
) -> None:
    """Route the outgoing message through Bandwidth's API.

    Same shape as the Twilio router. The recipient phone lives on
    ``ContactInbox.source_id`` (5f.4 seeds it on inbound).
    """
    inbox = conversation.inbox
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_SMS:
        return
    from app.domains.contacts.models import ContactInbox
    from app.domains.inboxes.models import SmsChannel
    from app.domains.sms_bandwidth.sender import send_sms_bandwidth

    channel = await session.get(SmsChannel, inbox.channel_id)
    if channel is None:
        return
    if conversation.contact_id is None:
        return

    ci = (
        await session.exec(
            select(ContactInbox).where(
                ContactInbox.contact_id == conversation.contact_id,
                ContactInbox.inbox_id == inbox.id,
            )
        )
    ).first()
    if ci is None or not ci.source_id:
        return

    try:
        if not await _text_can_go(session, message):
            return
        await send_sms_bandwidth(
            session,
            channel=channel,
            message=message,
            to_phone=str(ci.source_id),
        )
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "bandwidth.send.dispatch_error message_id=%s channel_id=%s",
            message.id,
            channel.id,
        )


async def _maybe_send_outbound_telegram(
    session: AsyncSession,
    *,
    message: Message,
    conversation: Conversation,
) -> None:
    """Route the outgoing message through Telegram's Bot API.

    Same shape as the FB / IG / Twilio routers — short-circuits on
    non-Telegram inboxes, missing channel rows, missing chat_id, or
    transport failures.

    Telegram identifies a destination by ``chat_id`` rather than a
    ContactInbox ``source_id``; the inbound processor (5g.2) stamps
    ``conversation.additional_attributes['chat_id']`` so the sender
    can read it back here.
    """
    inbox = conversation.inbox
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_TELEGRAM:
        return
    from app.domains.inboxes.models import TelegramChannel
    from app.domains.telegram.sender import (
        chat_id_for,
        send_attachment_telegram,
        send_text_telegram,
    )

    channel = await session.get(TelegramChannel, inbox.channel_id)
    if channel is None:
        return
    chat_id = chat_id_for(conversation)
    if chat_id is None:
        return

    try:
        files = await _files_of(session, message)
        for att in files:
            if not await send_attachment_telegram(
                session,
                channel=channel,
                message=message,
                chat_id=chat_id,
                attachment=att,
            ):
                return
        if files and not (message.content or "").strip():
            return
        await send_text_telegram(
            session,
            channel=channel,
            message=message,
            chat_id=chat_id,
        )
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "telegram.send.dispatch_error message_id=%s channel_id=%s",
            message.id,
            channel.id,
        )


def _is_human_response(message: Message) -> bool:
    """Port of ``Message#human_response?`` (subset).

    Phase 4a has no AgentBot or Campaigns, so ``automation_rule_id`` /
    ``campaign_id`` / ``AgentBot`` branches collapse to a simple check:
    outgoing + sender is a User.
    """
    if message.message_type != MESSAGE_TYPE_OUTGOING:
        return False
    if (message.additional_attributes or {}).get("campaign_id"):
        return False
    if (message.content_attributes or {}).get("automation_rule_id"):
        return False
    return message.sender_type == SENDER_TYPE_USER


def _valid_first_reply(*, message: Message, conversation: Conversation) -> bool:
    """Port of ``Message#valid_first_reply?``.

    4a simplification: we don't do the "≤1 prior outgoing non-bot
    message" check (requires a non-trivial query). In practice the
    ``first_reply_created_at is None`` guard already prevents the flag
    from firing twice.
    """
    if not _is_human_response(message):
        return False
    if message.private:
        return False
    if conversation.first_reply_created_at is not None:
        return False
    return True


async def _update_waiting_since(
    session: AsyncSession, *, message: Message, conversation: Conversation
) -> None:
    """Port of ``Message#update_waiting_since``."""
    changed = False
    if conversation.waiting_since is not None and not message.private:
        if _is_human_response(message):
            await dispatcher.dispatch(
                session,
                REPLY_CREATED,
                waiting_since=conversation.waiting_since,
                message=message,
            )
            conversation.waiting_since = None
            changed = True
        # bot_response branch: Phase 8
    # set_waiting_since_on_incoming_message
    if (
        message.message_type == MESSAGE_TYPE_INCOMING
        and conversation.waiting_since is None
    ):
        conversation.waiting_since = message.created_at or _utcnow()
        changed = True
    if changed:
        session.add(conversation)
        await session.flush()


# =========================================================================
# Destructive / lifecycle helpers
# =========================================================================
async def soft_delete_message(
    session: AsyncSession, *, message: Message, deleted_content: str
) -> Message:
    """Port of the controller's ``destroy`` action.

    Chatwoot doesn't actually delete the row — it overwrites
    ``content`` + sets ``content_attributes.deleted = true`` so the
    timeline keeps the activity slot. We do the same.
    """
    from app.domains.conversations.transcription import forget_text

    message.content = deleted_content
    ca = dict(message.content_attributes or {})
    ca["deleted"] = True
    message.content_attributes = ca
    session.add(message)
    await forget_text(session, message)
    await session.flush()
    await session.refresh(message)
    return message


async def update_message_status(
    session: AsyncSession,
    *,
    message: Message,
    status: str,
    external_error: str | None = None,
) -> Message:
    """Port of ``Messages::StatusUpdateService#perform``.

    Status enum: ``sent`` / ``delivered`` / ``read`` / ``failed``.
    Transition guard mirrors Rails:
      * unknown status -> reject (we raise ChatwootHTTPException(422)).
      * already ``read`` and target ``delivered`` -> silent no-op
        (Rails' ``return false``; controller renders the show partial
        of the unmodified message).
      * ``failed`` carries ``external_error``; other transitions clear it.
    """
    try:
        new_status = message_status_from_str(status)
    except ValueError as exc:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": f"Invalid message status: {status!r}"},
        ) from exc

    from app.domains.conversations.models import (
        MESSAGE_STATUS_DELIVERED,
        MESSAGE_STATUS_READ,
    )

    if message.status == MESSAGE_STATUS_READ and new_status == MESSAGE_STATUS_DELIVERED:
        # Silent no-op — Rails returns ``false`` and the controller
        # still renders the unchanged message.
        return message

    message.status = new_status
    ca = dict(message.content_attributes or {})
    if new_status == MESSAGE_STATUS_FAILED:
        if external_error is not None:
            ca["external_error"] = external_error
    else:
        # Status moved away from ``failed`` — drop the lingering error.
        ca.pop("external_error", None)
    message.content_attributes = ca
    session.add(message)
    await session.flush()
    await session.refresh(message)
    return message


# =========================================================================
# Contact-merge closure (Phase 3 deferral)
# =========================================================================
async def reassign_mergee_conversations(
    session: AsyncSession, *, mergee_contact_id: int, base_contact_id: int
) -> None:
    """Port of the conversation/message half of
    ``ContactMergeActionService``.

    Moves every ``Conversation`` + every ``Contact``-sender ``Message``
    from the mergee contact onto the base contact. Called from
    :class:`app.domains.contacts.service.ContactMergeAction` now that
    the Phase 4 tables exist.

    ``ContactInbox`` reassignment stays in :class:`ContactMergeAction`
    (``_merge_contact_inboxes``) to keep the cross-domain responsibility
    split clean: contacts owns the ContactInbox reassignment + notes +
    the mergee delete, conversations owns conversation + message moves.
    """
    from sqlalchemy import update

    await session.exec(
        update(Conversation)
        .where(Conversation.contact_id == mergee_contact_id)
        .values(contact_id=base_contact_id)
    )
    await session.exec(
        update(Message)
        .where(Message.sender_type == SENDER_TYPE_CONTACT)
        .where(Message.sender_id == mergee_contact_id)
        .values(sender_id=base_contact_id)
    )
    await session.flush()


# =========================================================================
# WhatsApp's 24 h window
# =========================================================================
# WhatsApp only accepts free text within 24 h of the contact's last message;
# after that only an approved template goes out.
WHATSAPP_REPLY_WINDOW = timedelta(hours=24)


async def whatsapp_window_closes_at(
    session: AsyncSession, conversation: Conversation
) -> datetime | None:
    """When free text stops going out in ``conversation``: the contact's
    last message plus 24 h. ``None`` if the contact never wrote."""
    from sqlalchemy import func as sa_func

    last_incoming = (
        await session.exec(
            select(sa_func.max(Message.created_at)).where(
                Message.conversation_id == conversation.id,
                Message.message_type == MESSAGE_TYPE_INCOMING,
            )
        )
    ).first()
    return None if last_incoming is None else last_incoming + WHATSAPP_REPLY_WINDOW


__all__ = [
    "CONVERSATION_MESSAGE_PER_MINUTE_LIMIT",
    "WHATSAPP_REPLY_WINDOW",
    "ConversationBuilderParams",
    "MessageBuilderParams",
    "_AttachmentSpec",
    "attach_resolved_senders",
    "bot_handoff",
    "create_conversation",
    "create_message",
    "mute_conversation_with_activity",
    "quiet_conversation",
    "reassign_mergee_conversations",
    "soft_delete_message",
    "store_imported_message",
    "toggle_priority",
    "toggle_status",
    "unmute_conversation_with_activity",
    "update_assignee",
    "update_custom_attributes",
    "update_labels",
    "update_message_status",
    "update_team",
    "whatsapp_window_closes_at",
]
