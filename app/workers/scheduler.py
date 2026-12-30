"""Periodic scheduler — the ARQ-side port of Chatwoot's
``TriggerScheduledItemsJob``.

Ported from:
  reference/chatwoot/app/jobs/trigger_scheduled_items_job.rb
  reference/chatwoot/app/jobs/campaigns/trigger_oneoff_campaign_job.rb
  reference/chatwoot/app/jobs/conversations/reopen_snoozed_conversations_job.rb
  reference/chatwoot/config/schedule.yml

Two tasks run every 5 minutes:

  1. ``fire_due_oneoff_campaigns``  — find every ``one_off`` campaign
     in ``[now - 3d, now]`` (or already started) whose
     ``campaign_status == active``, deliver it to its audience (one
     outgoing message per Contact, via ``_deliver_oneoff_campaign``)
     for up to two minutes and within the WhatsApp daily limit (nothing
     while Meta blocks the number), and mark it ``completed`` once
     everyone got it.
  2. ``reopen_snoozed_conversations`` — flip every snoozed
     conversation whose ``snoozed_until <= now()`` back to ``open``.
     Mirrors ``Conversations::ReopenSnoozedConversationsJob``.

The functions are imported and called directly by tests; the ARQ
worker just wraps them in the scheduler cadence.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

from sqlalchemy import or_, update
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.campaigns.models import (
    CAMPAIGN_STATUS_ACTIVE,
    CAMPAIGN_STATUS_COMPLETED,
    CAMPAIGN_TYPE_ONE_OFF,
    Campaign,
)
from app.domains.conversations.models import (
    CONVERSATION_STATUS_SNOOZED,
    Conversation,
)

log = logging.getLogger(__name__)

# Chatwoot's window: 3 days back from now.
_ONEOFF_WINDOW_DAYS = 3
# A tick sends campaigns for at most this long; the rest goes out in the
# next ticks. The worker stops a job at 300 s, and a stop used to undo
# messages Meta had already delivered (sent again on the next tick).
_CAMPAIGN_TICK_SECONDS = 120
# ``Campaign.progress["state"]`` (F5).
PROGRESS_SENDING = "sending"
PROGRESS_WAITING_LIMIT = "waiting_limit"
PROGRESS_BLOCKED = "blocked"
PROGRESS_DONE = "done"


def _utcnow() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# One-off campaigns
# ---------------------------------------------------------------------------
async def fire_due_oneoff_campaigns(session: AsyncSession) -> int:
    """Send the one-off campaigns that are due, for at most
    ``_CAMPAIGN_TICK_SECONDS``, and mark ``completed`` the ones that
    reached their whole audience. Returns how many got completed.

    Due: scheduled in the [now - 3d, now] window (Chatwoot's), or already
    started and not finished: a big WhatsApp send can take days, paced by
    the daily limit of the number's business portfolio, or wait while
    Meta blocks the number. Never one switched off (``enabled`` false).

    Mirrors the campaign loop in
    ``TriggerScheduledItemsJob#perform``.
    """
    now = _utcnow()
    window_start = now - timedelta(days=_ONEOFF_WINDOW_DAYS)
    stmt = (
        select(Campaign)
        .where(
            Campaign.campaign_type == CAMPAIGN_TYPE_ONE_OFF,
            Campaign.campaign_status == CAMPAIGN_STATUS_ACTIVE,
            col(Campaign.enabled).is_(True),
            Campaign.scheduled_at.is_not(None),  # type: ignore[union-attr]
            Campaign.scheduled_at <= now,  # type: ignore[operator]
            or_(
                col(Campaign.scheduled_at) >= window_start,
                Campaign.progress["state"].astext.in_(  # type: ignore[index]
                    (PROGRESS_SENDING, PROGRESS_WAITING_LIMIT, PROGRESS_BLOCKED)
                ),
            ),
        )
        .order_by(Campaign.scheduled_at, Campaign.id)  # type: ignore[arg-type]
    )
    rows = list((await session.exec(stmt)).all())
    deadline = time.monotonic() + _CAMPAIGN_TICK_SECONDS
    completed = 0
    for campaign in rows:
        if time.monotonic() >= deadline:
            break
        progress = await _deliver_oneoff_campaign(session, campaign, deadline=deadline)
        values: dict[str, Any] = {"progress": progress}
        if progress["state"] == PROGRESS_DONE:
            values["campaign_status"] = CAMPAIGN_STATUS_COMPLETED
        # One statement: a campaign cancelled (deleted) meanwhile is just gone.
        saved = await session.exec(
            update(Campaign)
            .where(
                col(Campaign.id) == campaign.id,
                col(Campaign.campaign_status) == CAMPAIGN_STATUS_ACTIVE,
            )
            .values(**values)
        )
        await session.commit()
        if saved.rowcount and progress["state"] == PROGRESS_DONE:
            completed += 1
        log.info(
            "scheduler.campaign.progress campaign_id=%s display_id=%s progress=%s",
            campaign.id,
            campaign.display_id,
            progress,
        )
    return completed


async def _deliver_oneoff_campaign(
    session: AsyncSession, campaign: Campaign, *, deadline: float | None = None
) -> dict[str, Any]:
    """Send the campaign to the audience contacts that don't have it yet
    → its ``progress``: ``state`` is ``done`` once all of them got it (or
    were skipped).

    Ports ``Campaigns::CampaignConversationBuilder``: for each audience
    contact we find (or create) the ContactInbox in the campaign's inbox
    and leave the campaign message in its latest conversation (or a new
    one stamped with ``campaign_id``), once per contact. The sender is
    the campaign's ``sender_id`` (nil → an unattributed outgoing message,
    matching ``campaign.sender`` being nil in Rails).

    Each contact goes in its own savepoint and is committed right away:
    a failure is logged and skipped (the builder's ``rescue
    StandardError``), and a worker stopped half way never sends twice.
    A WhatsApp Cloud number stops at the daily limit Meta gives its
    business portfolio and goes on when the 24 h window frees room, and
    sends nothing while Meta blocks the number (``blocked``);
    any campaign stops at ``deadline`` and goes on next tick, and at once
    when it gets cancelled (deleted) or switched off half way. The audience is worked out
    again on every tick: a contact who joins one of its labels while a
    send is paused gets it too.
    """
    from app.domains.campaigns.builder import reached_contact_ids
    from app.domains.campaigns.service import resolve_audience_contact_ids
    from app.domains.conversations.service import wait_for_pending_sends
    from app.domains.inboxes.models import Inbox
    from app.domains.whatsapp.number_health import daily_capacity, sends_blocked

    inbox = (
        await session.exec(select(Inbox).where(Inbox.id == campaign.inbox_id))
    ).first()
    if inbox is None:
        return {
            "total": 0,
            "sent": 0,
            "state": PROGRESS_DONE,
            "limit": None,
            "resumes_at": None,
            "updated_at": _utcnow().isoformat(),
        }

    audience = await resolve_audience_contact_ids(session, campaign=campaign)
    reached = await reached_contact_ids(session, campaign)
    pending = [contact_id for contact_id in audience if contact_id not in reached]
    capacity = await daily_capacity(session, inbox) if pending else None
    blocked = await sends_blocked(session, inbox) if pending else False
    sent = len(audience) - len(pending)
    state = PROGRESS_DONE
    for contact_id in pending:
        if blocked:
            state = PROGRESS_BLOCKED
            break
        if capacity is not None and capacity.available == 0:
            state = PROGRESS_WAITING_LIMIT
            break
        if deadline is not None and time.monotonic() >= deadline:
            state = PROGRESS_SENDING
            break
        if not await _still_active(session, campaign):
            state = PROGRESS_SENDING  # switched off: goes on if switched on again
            break
        try:
            async with session.begin_nested():
                conv = await _send_campaign_to(session, campaign, inbox, contact_id)
            await session.commit()
            # It goes out now that it is saved; the next one, after it.
            await wait_for_pending_sends(session)
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "scheduler.campaign.contact_failed campaign_id=%s "
                "contact_id=%s err=%s",
                campaign.id,
                contact_id,
                exc,
            )
            continue
        sent += 1
        if conv is not None and capacity is not None:
            capacity.take()
    return {
        "total": len(audience),
        "sent": sent,
        "state": state,
        "limit": capacity.limit if capacity is not None else None,
        "resumes_at": (
            capacity.frees_at.isoformat()
            if state == PROGRESS_WAITING_LIMIT and capacity is not None and capacity.frees_at
            else None
        ),
        "updated_at": _utcnow().isoformat(),
    }


async def _still_active(session: AsyncSession, campaign: Campaign) -> bool:
    """Whether the campaign can still be sent: cancelling one deletes it,
    and it can be switched off half way."""
    row = (
        await session.exec(
            select(Campaign.id).where(
                Campaign.id == campaign.id,
                Campaign.campaign_status == CAMPAIGN_STATUS_ACTIVE,
                col(Campaign.enabled).is_(True),
            )
        )
    ).first()
    return row is not None


async def _send_campaign_to(
    session: AsyncSession, campaign: Campaign, inbox: Any, contact_id: int
) -> Conversation | None:
    """The campaign message for one contact → its conversation, or None
    when there was nothing to send (gone, or already reached)."""
    from app.domains.campaigns.builder import build_campaign_conversation
    from app.domains.contacts.models import Contact, ContactInbox
    from app.domains.contacts.service import ContactInboxBuilder

    contact = (
        await session.exec(
            select(Contact).where(
                Contact.id == contact_id,
                Contact.account_id == campaign.account_id,
            )
        )
    ).first()
    if contact is None:
        return None
    contact_inbox = (
        await session.exec(
            select(ContactInbox).where(
                ContactInbox.contact_id == contact.id,
                ContactInbox.inbox_id == inbox.id,
            )
        )
    ).first()
    if contact_inbox is None:
        contact_inbox = await ContactInboxBuilder(
            session=session, contact=contact, inbox=inbox
        ).perform()
    return await build_campaign_conversation(
        session,
        campaign=campaign,
        contact_inbox=contact_inbox,
        reuse_existing=True,
    )


# ---------------------------------------------------------------------------
# Reopen snoozed conversations
# ---------------------------------------------------------------------------
async def reopen_snoozed_conversations(session: AsyncSession) -> int:
    """Reopen every snoozed conversation whose ``snoozed_until`` has
    passed.

    Returns the number reopened. Mirrors
    ``Conversations::ReopenSnoozedConversationsJob`` — except the Rails
    version dispatches each as a separate background job; we batch
    inline since the operation is cheap (one UPDATE per row + a
    dispatcher event for downstream listeners).
    """
    from app.domains.conversations.service import toggle_status

    now = _utcnow()
    stmt = select(Conversation).where(
        Conversation.status == CONVERSATION_STATUS_SNOOZED,
        Conversation.snoozed_until.is_not(None),  # type: ignore[union-attr]
        Conversation.snoozed_until <= now,  # type: ignore[operator]
    )
    rows = list((await session.exec(stmt)).all())
    for conv in rows:
        await toggle_status(session, conversation=conv, status="open")
        log.info(
            "scheduler.conversation.reopened conversation_id=%s display_id=%s",
            conv.id,
            conv.display_id,
        )
    return len(rows)


# ---------------------------------------------------------------------------
# ARQ tick
# ---------------------------------------------------------------------------
async def _notify(
    session: AsyncSession, find: Callable[[AsyncSession], Awaitable[list[int]]]
) -> int:
    """Save the notifications ``find`` writes, then queue their mail and
    push: those jobs read the row back."""
    from app.domains.notifications.mailer import enqueue_notification_email
    from app.domains.notifications.push import enqueue_notification_push

    notification_ids = await find(session)
    await session.commit()
    for notification_id in notification_ids:
        await enqueue_notification_email(notification_id)
        await enqueue_notification_push(notification_id)
    return len(notification_ids)


async def tick_5min(ctx: dict[str, Any]) -> dict[str, int]:
    """The ARQ task body — runs every 5 minutes.

    Each piece gets its own session, and one that fails is logged and
    leaves the rest running: a broken campaign must not hold everybody's
    scheduled posts. Those go first, since the worker stops the whole job
    at 300 s. Returns the counts so the ARQ logs carry signal."""
    # Imported late: these domains would otherwise load in every process
    # that merely imports the scheduler.
    from app.domains.calls.tick import run as calls_tick
    from app.domains.complaints.assessment import assess_pending as assess_complaints
    from app.domains.conversions.service import send_pending as send_conversions
    from app.domains.crm.activities import remind_due_activities
    from app.domains.forecasts.alerts import notify_volume_alerts
    from app.domains.forecasts.service import notify_spend_forecasts
    from app.domains.google_calendar.service import sync_all as sync_google_calendars
    from app.domains.knowledge_graph.service import relink_due as relink_knowledge
    from app.domains.usage.limits import notify_limits
    from app.domains.whatsapp.business_agent import release_idle_conversations
    from app.workers.instagram import fire_due_instagram_posts
    from app.workers.publishing import fire_due_publications

    sessionmaker = async_sessionmaker(
        bind=_engine_from_ctx(ctx),
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async def step(name: str, work: Callable[[AsyncSession], Awaitable[Any]], empty: Any = 0) -> Any:
        try:
            async with sessionmaker() as session:
                result = await work(session)
                await session.commit()
                return result
        except Exception:
            log.exception("scheduler.step_failed step=%s", name)
            return empty

    done: dict[str, int] = {
        "instagram_posts_fired": len(await step("instagram_posts", fire_due_instagram_posts, [])),
        "publications_fired": len(await step("publications", fire_due_publications, [])),
        # One-off campaigns commit as they go: what reached Meta stays saved
        # even if the tick is cut short.
        "campaigns_fired": await step("campaigns", fire_due_oneoff_campaigns),
        "conversations_reopened": await step("snoozed", reopen_snoozed_conversations),
        # CRM tasks that fell due (F11).
        "crm_reminders": await step("crm", lambda s: _notify(s, remind_due_activities)),
    }
    # Spend caps (F6): admins hear about 80 % and 100 %, once per month; and
    # earlier (F18) when the forecast says the month ends past a cap, or when
    # today's conversations are far above or below it.
    await step("spend_limits", lambda s: _notify(s, notify_limits))
    await step("spend_forecasts", lambda s: _notify(s, notify_spend_forecasts))
    await step("volume_alerts", lambda s: _notify(s, notify_volume_alerts))
    # Meta Business Agent: conversations the team holds with no messages
    # for a day go back to Meta's AI, so it answers when the customer
    # comes back.
    released = await step("release_to_ai", release_idle_conversations, {"released": 0})
    # Calls (F7): close the ones whose end never reached us, and copy
    # recordings and transcripts a first attempt could not.
    calls = await step("calls", calls_tick, {"closed": 0})
    done |= {
        "released_to_ai": released["released"],
        "calls_closed": calls["closed"],
        # Conversions API (F17): tell Meta which ad conversations became
        # leads or sales (queued as they happen, sent here).
        "conversions_sent": await step("conversions", send_conversions),
        # Google Calendar (F17): each connected agent's appointments and tasks.
        "google_calendar_writes": await step("google_calendar", sync_google_calendars),
        # F12, the knowledge graph: relink the accounts whose products or
        # knowledge documents changed.
        "knowledge_relinked": await step("knowledge", relink_knowledge),
        # Complaints: the AI's view of the ones its own job could not write.
        "complaints_assessed": await step("complaints", assess_complaints),
    }
    log.info("scheduler.tick.done %s", " ".join(f"{k}={v}" for k, v in done.items()))
    return done


async def sync_ad_insights_task(ctx: dict[str, Any]) -> dict[str, int]:
    """Refresh cached Meta ad spend for every connected account, hourly.

    Imported late for the same reason the Instagram tasks are: pulling the
    ads domain in at module import would drag the integrations models into
    every process that merely imports the scheduler.

    A no-op when nobody has connected the integration, which is the normal
    state — the task exists so the figures are fresh once someone does.
    """
    from app.domains.ads.service import sync_all_connected_accounts

    engine = _engine_from_ctx(ctx)
    sessionmaker = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with sessionmaker() as session:
        rows = await sync_all_connected_accounts(session)
    log.info("scheduler.ads_sync.done rows=%s", rows)
    return {"ad_insight_rows": rows}


async def sync_whatsapp_costs_task(ctx: dict[str, Any]) -> dict[str, int]:
    """What Meta charged each WhatsApp number in the last days (F6), from
    ``pricing_analytics``. Several times a day: Meta's figures settle late."""
    from app.domains.usage.whatsapp import sync_recent_costs

    engine = _engine_from_ctx(ctx)
    sessionmaker = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with sessionmaker() as session:
        rows = await sync_recent_costs(session)
        await session.commit()
    log.info("scheduler.whatsapp_costs.done rows=%s", rows)
    return {"whatsapp_cost_rows": rows}


async def check_whatsapp_numbers_task(ctx: dict[str, Any]) -> dict[str, int]:
    """Quality, daily limit and send health of each WhatsApp number on
    Meta (F5), hourly. Administrators hear what got worse or recovered;
    the mail and push go out once the notifications are committed."""
    from app.domains.notifications.mailer import enqueue_notification_email
    from app.domains.notifications.push import enqueue_notification_push
    from app.domains.whatsapp.number_health import refresh_all

    engine = _engine_from_ctx(ctx)
    sessionmaker = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with sessionmaker() as session:
        alerts = await refresh_all(session)
        await session.commit()
    for notification_id in alerts:
        await enqueue_notification_email(notification_id)
        await enqueue_notification_push(notification_id)
    log.info("scheduler.whatsapp_numbers.done alerts=%s", len(alerts))
    return {"whatsapp_number_alerts": len(alerts)}


def _engine_from_ctx(ctx: dict[str, Any]) -> AsyncEngine:
    engine = ctx.get("engine")
    if engine is None:
        engine = create_async_engine(
            get_settings().database_url,
            pool_pre_ping=True,
        )
        ctx["engine"] = engine
    return engine


# ---------------------------------------------------------------------------
# ARQ WorkerSettings
# ---------------------------------------------------------------------------
class WorkerSettings:
    """ARQ entry point — ``arq app.workers.scheduler.WorkerSettings``.

    Cadence mirrors Chatwoot's ``trigger_scheduled_items_job`` cron
    (``*/5 * * * *``). ARQ's ``cron_jobs`` schedules tasks by
    minute-of-the-hour bitmask; we set 0, 5, 10, ... to match the
    same cadence in a deployment-agnostic way (no system cron
    required).
    """

    @staticmethod
    async def on_startup(ctx: dict[str, Any]) -> None:
        # Settings stored in the database override the environment, here as
        # in the web app. As there, a database that isn't up yet must not stop
        # the process.
        try:
            from app.core.db import get_session_factory
            from app.domains.installation import service as installation

            async with get_session_factory()() as session:
                overlay = await installation.apply_overlay(session)
            log.info("installation_config.loaded count=%s", len(overlay))
        except Exception as exc:  # noqa: BLE001
            log.warning("installation_config.load_failed err=%s", type(exc).__name__)
        ctx["engine"] = create_async_engine(
            get_settings().database_url,
            pool_pre_ping=True,
        )

    @staticmethod
    async def on_job_start(ctx: dict[str, Any]) -> None:
        # Settings saved from the dashboard after the worker started (a new
        # API key, say) reach it here, re-read at most every
        # REFRESH_INTERVAL_SECONDS. Before, only startup read them, so a key
        # loaded from Ajustes → Instalación did nothing until a restart. When
        # the settings are fresh this touches no connection at all.
        try:
            from app.core.db import get_session_factory
            from app.domains.installation import service as installation

            async with get_session_factory()() as session:
                await installation.refresh_if_stale(session)
        except Exception as exc:  # noqa: BLE001 - old settings beat a failed job
            log.warning("installation_config.refresh_failed err=%s", type(exc).__name__)

    @staticmethod
    async def on_shutdown(ctx: dict[str, Any]) -> None:
        from app.core.after_commit import drain

        await drain()
        engine = ctx.get("engine")
        if engine is not None:
            await engine.dispose()

    # ``tick_5min`` is the cron task; ``publish_instagram_post_task`` is
    # enqueued on-demand (immediate publish from the REST endpoint +
    # scheduled fires from ``fire_due_instagram_posts``).
    @staticmethod
    def _functions() -> list:
        from arq import func

        from app.domains.calls.voice import voice_answer_call_task
        from app.domains.email.mailer import (
            EMAIL_REPLY_MAX_TRIES,
            send_email_reply_task,
        )
        from app.domains.notifications.mailer import send_notification_email_task
        from app.domains.notifications.push import send_notification_push_task
        from app.domains.notifications.telegram import (
            send_notification_telegram_task,
        )
        from app.domains.notifications.whatsapp import (
            send_notification_whatsapp_task,
        )
        from app.domains.portals.embeddings import reindex_article_task
        from app.workers.ai_agent import ai_reply_task
        from app.workers.all_to_ai import JOB_TIMEOUT_SECONDS as ALL_TO_AI_TIMEOUT
        from app.workers.all_to_ai import all_to_ai_task
        from app.workers.business_agent import release_to_ai_task
        from app.workers.complaints import JOB_TIMEOUT_SECONDS as COMPLAINT_TIMEOUT
        from app.workers.complaints import assess_complaint_task
        from app.workers.contact_avatars import (
            refresh_contact_avatar_task,
            refresh_stale_avatars_task,
        )
        from app.workers.data_export import JOB_TIMEOUT_SECONDS as EXPORT_TIMEOUT
        from app.workers.data_export import export_account_task
        from app.workers.decisions import MAX_TRIES as DECIDE_MAX_TRIES
        from app.workers.decisions import decide_conversation_task
        from app.workers.deliver_webhook import (
            MAX_ATTEMPTS as WEBHOOK_MAX_ATTEMPTS,
        )
        from app.workers.deliver_webhook import deliver_webhook_task
        from app.workers.email_poll import fetch_imap_inboxes_task
        from app.workers.embeddings_backfill import backfill_gemma_embeddings_task
        from app.workers.flows import run_due_flows_task, run_flow_task
        from app.workers.guardian import guardian_action_task
        from app.workers.instagram import publish_instagram_post_task
        from app.workers.instagram_autoreply import (
            send_comment_answer_task,
            send_due_comment_answers_task,
        )
        from app.workers.instagram_history import import_instagram_history_task
        from app.workers.knowledge import JOB_TIMEOUT_SECONDS as KNOWLEDGE_TIMEOUT
        from app.workers.knowledge import process_knowledge_task
        from app.workers.meta_catalog import sync_meta_catalog_task
        from app.workers.publishing import (
            JOB_TIMEOUT_SECONDS as PUBLICATION_JOB_TIMEOUT_SECONDS,
        )
        from app.workers.publishing import publish_publication_task
        from app.workers.raffles import JOB_TIMEOUT_SECONDS as RAFFLE_TIMEOUT
        from app.workers.raffles import draw_raffle_task
        from app.workers.scheduled_messages import send_scheduled_messages_task

        return [
            tick_5min,
            # A carousel waits for Meta to process each video, past ARQ's
            # default timeout. Keeps no result: a retry uses the same job id.
            func(
                publish_instagram_post_task,
                keep_result=0,
                timeout=PUBLICATION_JOB_TIMEOUT_SECONDS,
            ),
            # Enqueued when a publication is due (scheduler) or published
            # now (REST); retries itself on rate limits. Longer timeout than
            # ARQ's default: one job publishes several channels.
            func(publish_publication_task, timeout=PUBLICATION_JOB_TIMEOUT_SECONDS),
            # Enqueued by the comment webhook when a rule of the post or a
            # flow answers it, and every minute below. One try: the tick
            # takes what Instagram didn't.
            func(send_comment_answer_task, keep_result=0, max_tries=1),
            send_due_comment_answers_task,
            # Enqueued from Campañas → Sorteos: reads every comment of the
            # post and draws. One try: a person starts it again.
            func(draw_raffle_task, timeout=RAFFLE_TIMEOUT, max_tries=1),
            # Enqueued when the AI registers a complaint: the AI's view of
            # whether it falls within the business's rules. One try: the
            # 5-minute tick takes the ones still pending.
            func(assess_complaint_task, timeout=COMPLAINT_TIMEOUT, max_tries=1, keep_result=0),
            # Enqueued on resolve: hands a WhatsApp conversation the team
            # owned back to Meta Business Agent.
            release_to_ai_task,
            # Enqueued on each customer message on an inbox with
            # AloStudio's AI: it answers, or proposes the answer.
            func(ai_reply_task, max_tries=1),
            # «Pasar a la AI todo»: one call to Meta per conversation. One
            # try: whoever asked sees what's left and presses it again.
            func(all_to_ai_task, keep_result=0, timeout=ALL_TO_AI_TIMEOUT, max_tries=1),
            # Enqueued by a WhatsApp call the inbox's voice AI answers
            # (F7 paso 3), right away or after the no-answer wait.
            voice_answer_call_task,
            # Enqueued when a reply on an email inbox commits; retries a
            # server that failed it.
            func(send_email_reply_task, max_tries=EMAIL_REPLY_MAX_TRIES),
            # Enqueued on-demand by the NotificationListener when an in-app
            # notification is created and the recipient wants it by email,
            # push or Telegram.
            send_notification_email_task,
            send_notification_push_task,
            send_notification_telegram_task,
            # Enqueued only for bot handoffs, when the recipient opted into
            # the WhatsApp notice.
            send_notification_whatsapp_task,
            # Enqueued on-demand when a Help-Center article is created/edited
            # and OpenAI embedding search is enabled.
            reindex_article_task,
            # Enqueued by scripts/embeddings_gemma.py during the F9
            # migration; fills in local-model vectors in batches. Long
            # timeout: a large library takes minutes at ~12 texts/s.
            func(backfill_gemma_embeddings_task, timeout=3600, max_tries=1),
            # Pin ARQ's ``max_tries`` to the webhook delivery's own cap so
            # the final attempt (which writes the dead-letter row) is never
            # preempted by ARQ's default give-up. Keeps the quarantine
            # record guaranteed even if MAX_ATTEMPTS is bumped later.
            func(deliver_webhook_task, max_tries=WEBHOOK_MAX_ATTEMPTS),
            # Cron, below. Registered here because ARQ resolves a cron job
            # against the function list.
            fetch_imap_inboxes_task,
            send_scheduled_messages_task,
            # Enqueued a few seconds after a new Instagram or Messenger
            # contact writes; the daily refresh below is a cron.
            refresh_contact_avatar_task,
            refresh_stale_avatars_task,
            # Enqueued a few seconds after a product changes, for accounts
            # linked to a Meta catalogue (F11). Keeps no result: ARQ refuses a
            # job id while its result lives (an hour by default), so every
            # change in the hour after a sync was dropped.
            func(sync_meta_catalog_task, keep_result=0),
            # Enqueued right after an Instagram account connects: its past
            # DMs. Keeps no result, so a reconnect within the hour runs again.
            func(import_instagram_history_task, keep_result=0, timeout=1800),
            # Enqueued when a customer writes, for accounts deciding their
            # conversations in shadow mode (F10). Keeps no result, same reason:
            # the next message after a decision must schedule another.
            # Retries itself while the local model decides another one.
            func(decide_conversation_task, keep_result=0, max_tries=DECIDE_MAX_TRIES),
            # Enqueued after a knowledge base upload (F19), and every two
            # minutes below for whatever is still pending. Keeps no result:
            # reading a document again must not hit the old job id.
            func(process_knowledge_task, keep_result=0, timeout=KNOWLEDGE_TIMEOUT, max_tries=2),
            # Enqueued when an administrator asks for the account's data
            # (F19), and every ten minutes below. Hours at most; never
            # retried half way: a stopped one fails and is asked again.
            func(export_account_task, keep_result=0, timeout=EXPORT_TIMEOUT, max_tries=1),
            # An action the owner confirmed to the Guardian on Telegram:
            # once, never retried (a restart or a cleared queue twice is worse).
            func(guardian_action_task, keep_result=0, timeout=1200, max_tries=1),
            # Enqueued when a customer starts a flow (F25) or answers it, and
            # every minute below. One try: the tick takes what was left.
            func(run_flow_task, keep_result=0, max_tries=1),
            run_due_flows_task,
        ]

    # ARQ reads these off the class, so they're class-level by contract, not
    # accidental shared state — ClassVar says so and satisfies RUF012.
    functions: ClassVar[list[Any]] = []  # populated via configure()
    cron_jobs: ClassVar[list[Any]] = []  # populated below via late import
    # Populated by configure(); without it arq's CLI defaults to
    # ``RedisSettings()`` = localhost:6379, ignoring ``ARQ_REDIS_URL``.
    redis_settings: Any = None

    @classmethod
    def configure(cls) -> None:
        """Late-init: building the cron list + function list at
        class-body time would pull in arq before we know the
        deployment wants the worker. Call :meth:`configure` from the
        worker entry point."""
        from arq.connections import RedisSettings
        from arq.cron import cron

        from app.domains.notifications.telegram import connect_telegram_task
        from app.workers.contact_avatars import refresh_stale_avatars_task
        from app.workers.data_export import JOB_TIMEOUT_SECONDS as EXPORT_TIMEOUT
        from app.workers.data_export import export_account_task
        from app.workers.email_poll import fetch_imap_inboxes_task
        from app.workers.extra_users import lower_extra_users_task
        from app.workers.flows import run_due_flows_task
        from app.workers.forecasts import (
            FORECASTS_JOB_TIMEOUT_SECONDS,
            compute_forecasts_task,
        )
        from app.workers.gmail_mcp import check_gmail_links_task
        from app.workers.guardian import guardian_report_task, guardian_telegram_task
        from app.workers.help_assistant import warm_help_assistant_task
        from app.workers.instagram_autoreply import send_due_comment_answers_task
        from app.workers.instagram_tokens import refresh_instagram_tokens_task
        from app.workers.knowledge import JOB_TIMEOUT_SECONDS as KNOWLEDGE_TIMEOUT
        from app.workers.knowledge import forget_old_queries_task, process_knowledge_task
        from app.workers.message_embeddings import embed_messages_task
        from app.workers.publishing import (
            METRICS_JOB_TIMEOUT_SECONDS,
            snapshot_publishing_channels_task,
            sync_autoposts_task,
            sync_publishing_metrics_task,
        )
        from app.workers.scheduled_messages import JOB_TIMEOUT_SECONDS as SCHEDULED_TIMEOUT
        from app.workers.scheduled_messages import send_scheduled_messages_task

        cls.redis_settings = RedisSettings.from_dsn(
            get_settings().arq_redis_url
        )
        cls.functions = cls._functions()
        cls.cron_jobs = [
            cron(
                tick_5min,
                minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55},
            ),
            # Ad spend hourly, not on the 5-minute tick: Meta rate-limits
            # insights per ad account, and figures move slowly enough that
            # more often would burn quota for nothing. Offset off the hour
            # so it never contends with the :00 tick.
            cron(sync_ad_insights_task, minute={17}),
            # Post figures hourly for the same rate-limit reason, offset
            # from the ads sync; channel tokens and snapshots once a day,
            # early UTC, when the previous day is complete.
            cron(
                sync_publishing_metrics_task,
                minute={37},
                timeout=METRICS_JOB_TIMEOUT_SECONDS,
            ),
            # New entries of the auto post feeds, every 15 minutes, off the
            # 5-minute tick.
            cron(
                sync_autoposts_task,
                minute={4, 19, 34, 49},
                timeout=METRICS_JOB_TIMEOUT_SECONDS,
            ),
            cron(
                snapshot_publishing_channels_task,
                hour={3},
                minute={47},
                timeout=METRICS_JOB_TIMEOUT_SECONDS,
            ),
            # Inbound mail, every two minutes. Faster than the 5-minute
            # tick because this is someone waiting for an answer, not a
            # background reconciliation — and offset off the tick so a
            # slow IMAP server never delays campaigns and snoozes.
            cron(
                fetch_imap_inboxes_task,
                minute=set(range(1, 60, 2)),
            ),
            # Messages scheduled in a conversation (F5), every minute: someone
            # picked the time, so it goes out within the minute.
            cron(send_scheduled_messages_task, minute=set(range(60)), timeout=SCHEDULED_TIMEOUT),
            # Flows (F25) whose wait is over, every minute.
            cron(run_due_flows_task, minute=set(range(60))),
            # Automatic answers to Instagram comments that wait for their
            # turn or for another try, every minute.
            cron(send_due_comment_answers_task, minute=set(range(60))),
            # Message vectors for meaning-based search (F8): every three
            # minutes, off the 5-minute tick and the mail poll. A no-op
            # until the local embedding service is configured.
            cron(embed_messages_task, minute=set(range(2, 60, 3))),
            # Knowledge base documents still pending (F19), every two minutes.
            cron(process_knowledge_task, minute=set(range(1, 60, 2)), timeout=KNOWLEDGE_TIMEOUT),
            # Its searches older than twelve months, once a day, early UTC.
            cron(forget_old_queries_task, hour={5}, minute={29}),
            # Data exports nobody picked up, half done or past their days.
            cron(export_account_task, minute=set(range(3, 60, 10)), timeout=EXPORT_TIMEOUT),
            # The help assistant's fixed beginning stays read in the local
            # model (after a restart it takes minutes). A no-op until
            # LOCAL_LLM_URL is set.
            cron(warm_help_assistant_task, minute=set(range(4, 60, 5)), timeout=600),
            # Contact profile pictures, once a day: Meta's links expire and
            # people change their picture. Early UTC, off the other jobs.
            cron(
                refresh_stale_avatars_task,
                hour={4},
                minute={23},
                timeout=METRICS_JOB_TIMEOUT_SECONDS,
            ),
            # The WhatsApp numbers' quality, daily limit and health (F5),
            # hourly, off the other hourly jobs.
            cron(
                check_whatsapp_numbers_task,
                minute={52},
                timeout=METRICS_JOB_TIMEOUT_SECONDS,
            ),
            # WhatsApp spend from Meta (F6), every six hours, off the hour.
            cron(
                sync_whatsapp_costs_task,
                hour={1, 7, 13, 19},
                minute={41},
                timeout=METRICS_JOB_TIMEOUT_SECONDS,
            ),
            # Forecasts (F18), once a night when the previous day is
            # complete in the Americas (06:13 UTC, 03:13 in Uruguay) and
            # before the 03:30 backup. A no-op until FORECAST_PYTHON is set.
            cron(
                compute_forecasts_task,
                hour={6},
                minute={13},
                timeout=FORECASTS_JOB_TIMEOUT_SECONDS,
            ),
            # The Guardian's daily report (PLAN.vigilante.md), 08:07 in
            # Uruguay: after the night's backup, before the day starts. A
            # no-op until GUARDIAN_ENABLED is on.
            cron(guardian_report_task, hour={11}, minute={7}, timeout=300),
            # The owner's questions to the Guardian on Telegram, every 15 s.
            cron(guardian_telegram_task, second={0, 15, 30, 45}, timeout=120),
            # Who is connecting their Telegram for the notices, every 15 s. One
            # at a time (``job_id``): two would answer the same message twice.
            cron(
                connect_telegram_task,
                second={5, 20, 35, 50},
                timeout=120,
                job_id="connect_telegram",
            ),
            # Instagram Login tokens last 60 days; renew the ones close to expiring.
            cron(refresh_instagram_tokens_task, hour={6}, minute={23}, timeout=300),
            # The Agent's Gmail connections (F24), once a day, early UTC: who
            # took the access away in Google, and what to forget for it.
            cron(check_gmail_links_task, hour={6}, minute={33}, timeout=300),
            # The people each paid plan is charged for (F2), once a day: who
            # left while Polar couldn't be told.
            cron(lower_extra_users_task, hour={6}, minute={43}, timeout=300),
        ]


__all__ = [
    "WorkerSettings",
    "check_whatsapp_numbers_task",
    "fire_due_oneoff_campaigns",
    "reopen_snoozed_conversations",
    "sync_ad_insights_task",
    "sync_whatsapp_costs_task",
    "tick_5min",
]
