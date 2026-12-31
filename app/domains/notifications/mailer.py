"""Transactional email delivery for in-app notifications.

When the :mod:`app.domains.notifications.listener` creates a Notification
row, the recipient may also want it by email — gated by their
``NotificationSetting.email_subscriptions``. This module builds + sends
that mail via the installation SMTP config (``settings.smtp_*`` — the
same transport the agent-invite mailer uses) and exposes the ARQ task the
listener enqueues so the send never blocks the triggering request.

Ports the subset of Chatwoot's
``AgentNotifications::ConversationNotificationsMailer`` that maps to the
three notification types we currently emit (creation / assignment /
new-message on an assigned conversation).
"""

from __future__ import annotations

import logging
from email.message import EmailMessage
from typing import Any

import aiosmtplib
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.i18n import CATALOGS, DEFAULT_LOCALE, t, user_locale
from app.core.mail import action_mail
from app.domains.conversations.models import Conversation, Message
from app.domains.notifications.models import (
    Notification,
    notification_type_to_str,
)
from app.domains.notifications.service import get_deliverable, get_or_create_settings
from app.domains.users.models import User

log = logging.getLogger(__name__)

# Per-type subject + one-line lead live in ``app.core.i18n``
# (``notif.subject.<type>`` / ``notif.lead.<type>``); ``{n}`` is the
# conversation display id. Types without their own text get the default.


def build_notification_email(
    *,
    notification: Notification,
    user: User,
    conversation: Conversation | None,
) -> EmailMessage:
    """Compose the notification email."""
    settings = get_settings()
    type_str = notification_type_to_str(notification.notification_type)
    display_id = conversation.display_id if conversation is not None else 0
    locale = user_locale(user)
    subject_key = f"notif.subject.{type_str}"
    if subject_key not in CATALOGS[DEFAULT_LOCALE]:
        subject_key = "notif.subject.default"
    lead_key = f"notif.lead.{type_str}"
    if notification.primary_actor_type == "AccountSubscription":
        # F2: the plan's AI cap, the AI credit or an unusual day; each says
        # what to do about it (not "raise the cap in Gastos").
        source = str((notification.meta or {}).get("source") or "plan")
        lead_key = f"notif.lead.{type_str}_{source}"
    elif (notification.meta or {}).get("source") == "forecast":
        # F18: not reached yet, the forecast says it will be.
        lead_key = f"notif.lead.{type_str}_forecast"
        subject_key = f"notif.subject.{type_str}_forecast"
    elif notification.primary_actor_type == "Account":
        # F18: today's conversations, a spike or a drop.
        direction = str((notification.meta or {}).get("direction") or "spike")
        lead_key = f"notif.lead.{type_str}_{direction}"
        subject_key = f"notif.subject.{type_str}_{direction}"
    elif (
        notification.primary_actor_type == "DataExport"
        and (notification.meta or {}).get("status") == "failed"
    ):
        # F19: the data export could not be written.
        lead_key = f"notif.lead.{type_str}_failed"
        subject_key = f"notif.subject.{type_str}_failed"
    elif notification.primary_actor_type == "Inbox":
        # F5: the WhatsApp number's quality, daily limit or ability to send.
        kind = str((notification.meta or {}).get("kind") or "")
        if f"notif.lead.{type_str}_{kind}" in CATALOGS[DEFAULT_LOCALE]:
            lead_key = f"notif.lead.{type_str}_{kind}"
            subject_key = f"notif.subject.{type_str}_{kind}"
    if lead_key not in CATALOGS[DEFAULT_LOCALE]:
        lead_key = "notif.lead.default"
    title = str((notification.meta or {}).get("title", ""))
    subject = t(locale, subject_key, n=display_id, title=title)
    figures = {
        k: (notification.meta or {}).get(k, "") for k in ("actual", "low", "high", "until")
    }
    figures["value"] = _number_health_value(locale, notification.meta or {})
    lead = t(locale, lead_key, title=title, **figures)
    base = f"{settings.app_base_url.rstrip('/')}/accounts/{notification.account_id}"
    # A CRM task links to the task list; everything else to its conversation.
    link = (
        f"{base}/tasks"
        if notification.primary_actor_type == "CrmActivity"
        else f"{base}/costs"
        if notification.primary_actor_type == "UsageLimit"
        else f"{base}/settings/billing"
        if notification.primary_actor_type == "AccountSubscription"
        else f"{base}/reports"
        if notification.primary_actor_type == "Account"
        else f"{base}/settings/data_export"
        if notification.primary_actor_type == "DataExport"
        else f"{base}/whatsapp?inbox={notification.primary_actor_id}&tab=numero"
        if notification.primary_actor_type == "Inbox"
        else f"{base}/complaints/{notification.primary_actor_id}"
        if notification.primary_actor_type == "Complaint"
        else f"{base}/publications?publication={notification.primary_actor_id}"
        if notification.primary_actor_type == "Publication"
        else f"{base}/settings/webhooks"
        if notification.primary_actor_type == "Webhook"
        else f"{base}/conversations/{display_id}"
    )
    body = t(locale, "notif.body", lead=lead, link=link)
    return action_mail(
        locale,
        to=user.email or "",
        subject=subject,
        name=user.name or user.email or "",
        body=body,
        link=link,
        action=t(locale, "notif.action"),
        # Its button already says «See it here:».
        shown="\n\n".join((lead, link, body.rsplit("\n\n", 1)[1])),
    )


_THOUSANDS = {"es": ".", "pt": ".", "de": ".", "fr": "\u202f"}
_QUALITY_WORDS = {"GREEN": "high", "YELLOW": "medium", "RED": "low"}


def _number_health_value(locale: str, meta: dict[str, Any]) -> str:
    """F5: the number's new quality or the portfolio's new daily limit, in
    words (``{value}`` in the mail)."""
    kind = str(meta.get("kind") or "")
    after = str(meta.get("after") or "")
    if kind.startswith("quality_"):
        word = _QUALITY_WORDS.get(after)
        return t(locale, f"notif.health.quality.{word}") if word else after
    if kind.startswith("limit_"):
        from app.domains.whatsapp.number_health import tier_limit

        limit = tier_limit(after)
        if limit is None:
            return t(locale, "notif.health.unlimited")
        count = f"{limit:,}".replace(",", _THOUSANDS.get(locale, ","))
        return t(locale, "notif.health.limit", count=count)
    return ""


async def send_notification_email(
    session: AsyncSession, *, notification_id: int
) -> bool:
    """Deliver the email for ``notification_id`` when the recipient is
    subscribed to its type.

    Returns ``True`` when a mail was sent, ``False`` otherwise
    (notification gone, not subscribed, no email address, or a transport
    error — all logged, never raised).
    """
    notification = await get_deliverable(session, notification_id)
    if notification is None:
        return False

    type_str = notification_type_to_str(notification.notification_type)
    # Someone who never opened Ajustes → Notificaciones has no row yet; the
    # defaults that screen shows (every type on) apply to them too.
    setting = await get_or_create_settings(
        session, account_id=notification.account_id, user_id=notification.user_id
    )
    subscriptions = setting.email_subscriptions or []
    if type_str not in subscriptions:
        return False

    user = await session.get(User, notification.user_id)
    if user is None or not user.email:
        return False

    conversation: Conversation | None = None
    if notification.primary_actor_type == "Conversation":
        conversation = await session.get(
            Conversation, notification.primary_actor_id
        )
        # Our mails can come back as one of these. Telling of it by mail would
        # bring back another, and never stop; the bell and the push do tell.
        if notification.secondary_actor_type == "Message":
            message = await session.get(Message, notification.secondary_actor_id)
            auto_reply = message is not None and message.auto_reply_email
        else:
            auto_reply = conversation is not None and conversation.opened_by_auto_reply
        if auto_reply:
            return False

    settings = get_settings()
    mail = build_notification_email(
        notification=notification, user=user, conversation=conversation
    )
    try:
        await aiosmtplib.send(
            mail,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user or None,
            password=settings.smtp_password or None,
            use_tls=settings.smtp_tls,
            start_tls=False,
            timeout=10.0,
        )
    except (aiosmtplib.SMTPException, OSError, TimeoutError) as exc:
        log.warning(
            "notifications.email.send_failed notification_id=%s user_id=%s "
            "error=%s",
            notification_id,
            notification.user_id,
            exc,
        )
        return False

    log.info(
        "notifications.email.sent notification_id=%s user_id=%s type=%s",
        notification_id,
        notification.user_id,
        type_str,
    )
    return True


async def enqueue_notification_email(notification_id: int) -> None:
    """Best-effort enqueue of the send task on the ARQ queue.

    Never raises — with no reachable ARQ/Redis (dev without a worker) the
    email is simply skipped so the triggering request is never affected.
    """
    from arq import create_pool
    from arq.connections import RedisSettings

    settings = get_settings()
    try:
        pool = await create_pool(RedisSettings.from_dsn(settings.arq_redis_url))
        try:
            await pool.enqueue_job(
                "send_notification_email_task", notification_id
            )
        finally:
            await pool.aclose()
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "notifications.email.enqueue_failed notification_id=%s err=%s",
            notification_id,
            exc,
        )


async def send_notification_email_task(
    ctx: dict[str, Any], notification_id: int
) -> dict[str, Any]:
    """ARQ task body — opens a session (reusing the worker engine when the
    scheduler set one on ``ctx``) and delivers the email."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    engine = ctx.get("engine")
    if engine is None:
        engine = create_async_engine(
            get_settings().database_url, pool_pre_ping=True
        )
    sessionmaker = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with sessionmaker() as session:
        sent = await send_notification_email(
            session, notification_id=notification_id
        )
        await session.commit()
    return {"notification_id": notification_id, "sent": sent}


__all__ = [
    "build_notification_email",
    "enqueue_notification_email",
    "send_notification_email",
    "send_notification_email_task",
]
