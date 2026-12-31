"""Webhook CRUD service.

Ported from:
  reference/chatwoot/app/controllers/api/v1/accounts/webhooks_controller.rb
  reference/chatwoot/app/models/webhook.rb (validate_webhook_subscriptions)
"""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.domains.webhooks.models import (
    ALLOWED_WEBHOOK_EVENTS,
    WEBHOOK_TYPE_ACCOUNT,
    WEBHOOK_TYPE_INBOX,
    Webhook,
)

_URL_RE = re.compile(r"^https?://", re.IGNORECASE)


def _new_secret() -> str:
    return secrets.token_hex(12)


def _validate_url(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Url can't be blank"},
        )
    url = raw.strip()
    if not _URL_RE.match(url):
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Url is invalid"},
        )
    return url


def _validate_subscriptions(raw: Any) -> list[str]:
    """Mirror ``validate_webhook_subscriptions`` — non-empty array, no
    unknown event names, deduped."""
    if not isinstance(raw, list) or not raw:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Subscriptions are invalid"},
        )
    allowed = set(ALLOWED_WEBHOOK_EVENTS)
    seen: set[str] = set()
    cleaned: list[str] = []
    for entry in raw:
        if not isinstance(entry, str) or entry in seen:
            continue
        seen.add(entry)
        cleaned.append(entry)
    if not cleaned:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Subscriptions are invalid"},
        )
    if set(cleaned) - allowed:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Subscriptions are invalid"},
        )
    return cleaned


async def list_webhooks(
    session: AsyncSession, *, account_id: int
) -> list[Webhook]:
    return list(
        (
            await session.exec(
                select(Webhook)
                .where(Webhook.account_id == account_id)
                .order_by(Webhook.id.asc())
            )
        ).all()
    )


async def fetch_webhook(
    session: AsyncSession, *, account_id: int, webhook_id: int
) -> Webhook | None:
    return (
        await session.exec(
            select(Webhook).where(
                Webhook.id == webhook_id,
                Webhook.account_id == account_id,
            )
        )
    ).first()


async def _require_inbox_in_account(
    session: AsyncSession, *, account_id: int, inbox_id: Any
) -> None:
    """422 unless ``inbox_id`` is an inbox of ``account_id``: a webhook
    tied to another account's inbox would show its name, and get its
    events."""
    if inbox_id is None:
        return
    from app.domains.inboxes.models import Inbox

    found = (
        await session.exec(
            select(Inbox.id).where(
                Inbox.id == inbox_id, Inbox.account_id == account_id
            )
        )
    ).first()
    if found is None:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "La bandeja no pertenece a la cuenta."},
        )


async def create_webhook(
    session: AsyncSession,
    *,
    account_id: int,
    payload: dict[str, Any],
) -> Webhook:
    url = _validate_url(payload.get("url"))
    subscriptions = _validate_subscriptions(payload.get("subscriptions"))
    inbox_id = payload.get("inbox_id")
    await _require_inbox_in_account(
        session, account_id=account_id, inbox_id=inbox_id
    )
    webhook_type = (
        WEBHOOK_TYPE_INBOX if inbox_id is not None else WEBHOOK_TYPE_ACCOUNT
    )
    webhook = Webhook(
        account_id=account_id,
        inbox_id=inbox_id,
        url=url,
        name=payload.get("name"),
        subscriptions=subscriptions,
        webhook_type=webhook_type,
        secret=_new_secret(),
    )
    session.add(webhook)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Url has already been taken"},
        ) from exc
    await session.refresh(webhook)
    return webhook


async def update_webhook(
    session: AsyncSession,
    *,
    webhook: Webhook,
    payload: dict[str, Any],
) -> Webhook:
    if "url" in payload:
        webhook.url = _validate_url(payload.get("url"))
    if "name" in payload:
        webhook.name = payload.get("name")
    if "subscriptions" in payload:
        webhook.subscriptions = _validate_subscriptions(
            payload.get("subscriptions")
        )
    if "inbox_id" in payload:
        inbox_id = payload.get("inbox_id")
        await _require_inbox_in_account(
            session, account_id=webhook.account_id, inbox_id=inbox_id
        )
        webhook.inbox_id = inbox_id
        webhook.webhook_type = (
            WEBHOOK_TYPE_INBOX if inbox_id is not None else WEBHOOK_TYPE_ACCOUNT
        )
    session.add(webhook)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Url has already been taken"},
        ) from exc
    await session.refresh(webhook)
    return webhook


async def destroy_webhook(session: AsyncSession, *, webhook: Webhook) -> None:
    await session.delete(webhook)
    await session.flush()


async def webhooks_subscribed_to(
    session: AsyncSession, *, account_id: int, event_name: str, inbox_id: int | None
) -> list[Webhook]:
    """The account's webhooks whose ``subscriptions`` include the event. One
    tied to an inbox leaves out what happens in the others; what belongs to
    no inbox (a contact, an appointment, a post) reaches it too."""
    stmt = select(Webhook).where(
        Webhook.account_id == account_id,
        # Postgres JSONB ? operator — element existence check.
        Webhook.subscriptions.op("?")(event_name),
    )
    if inbox_id is not None:
        stmt = stmt.where(
            or_(col(Webhook.inbox_id).is_(None), col(Webhook.inbox_id) == inbox_id)
        )
    return list((await session.exec(stmt)).all())


async def tell_admins_it_fails(
    session: AsyncSession, *, webhook_id: int, status_code: int | None
) -> None:
    """The webhook didn't take an event after every retry: the account's
    administrators hear it, once a day at most."""
    from app.domains.notifications.listener import _account_admin_ids, _broadcast_created
    from app.domains.notifications.models import (
        NOTIFICATION_TYPE_WEBHOOK_FAILED,
        Notification,
    )
    from app.domains.notifications.service import create_notification

    # Locked: many deliveries that fail at once tell it once.
    webhook = await session.get(Webhook, webhook_id, with_for_update=True)
    if webhook is None:  # deleted while it was being retried
        return
    yesterday = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
    told = await session.exec(
        select(Notification.id).where(
            Notification.notification_type == NOTIFICATION_TYPE_WEBHOOK_FAILED,
            Notification.primary_actor_id == webhook_id,
            col(Notification.last_activity_at) > yesterday,
        )
    )
    if told.first() is not None:
        return
    # Never the whole address: it can carry a key.
    title = webhook.name or urlsplit(webhook.url).hostname or ""
    if status_code:
        title = f"{title} (HTTP {status_code})"
    for user_id in await _account_admin_ids(session, webhook.account_id):
        notification = await create_notification(
            session,
            account_id=webhook.account_id,
            user_id=user_id,
            notification_type=NOTIFICATION_TYPE_WEBHOOK_FAILED,
            primary_actor_type="Webhook",
            primary_actor_id=webhook_id,
            meta={"title": title},
        )
        await _broadcast_created(session, notification)


__all__ = [
    "create_webhook",
    "destroy_webhook",
    "fetch_webhook",
    "list_webhooks",
    "tell_admins_it_fails",
    "update_webhook",
    "webhooks_subscribed_to",
]
