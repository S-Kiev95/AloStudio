"""Telegram delivery for notifications — the Telegram counterpart of ``push``.

They leave from a bot of the installation's (``NOTICES_TELEGRAM_BOT_TOKEN``,
Ajustes → Instalación) that does nothing else. A bot can only write to
whoever wrote to it first, so each person opens a link with a code for one
use, and Telegram hands that code back as ``/start <code>``. The worker asks
for those messages every few seconds (no webhook: nothing new to expose on
the server).
"""

from __future__ import annotations

import json
import secrets
from typing import Any

import httpx
from arq import Retry
from redis import asyncio as redis_asyncio
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.i18n import normalize_locale, t, user_locale
from app.core.logging import get_logger
from app.domains.conversations.models import Conversation
from app.domains.notifications.models import NotificationSetting, notification_type_to_str
from app.domains.notifications.push import _push_payload
from app.domains.notifications.service import get_deliverable
from app.domains.users.models import User
from app.workers.due import enqueue, sessions

log = get_logger("app.notifications.telegram")

# The bot's answer and Ajustes → Notificaciones say these fifteen minutes too.
CODE_SECONDS = 15 * 60


def _redis() -> redis_asyncio.Redis:
    return redis_asyncio.from_url(get_settings().redis_url, decode_responses=True)


def _code_key(code: str) -> str:
    return f"notifications:telegram:{code}"


async def _call(method: str, payload: dict[str, Any]) -> Any:
    token = get_settings().notices_telegram_bot_token
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(f"https://api.telegram.org/bot{token}/{method}", json=payload)
        resp.raise_for_status()
        return resp.json()["result"]


async def _send(chat_id: str, text: str) -> None:
    await _call(
        "sendMessage",
        {"chat_id": chat_id, "text": text, "link_preview_options": {"is_disabled": True}},
    )


# ---------------------------------------------------------------------------
# Connecting
# ---------------------------------------------------------------------------
async def connect_url(setting: NotificationSetting) -> str:
    """The link that connects the Telegram of ``setting``'s person."""
    bot = await _call("getMe", {})
    code = secrets.token_urlsafe(24)
    async with _redis() as r:
        await r.set(_code_key(code), str(setting.id), ex=CODE_SECONDS)
    return f"https://t.me/{bot['username']}?start={code}"


async def _connect(session: AsyncSession, code: str, chat_id: str) -> str | None:
    """The language of whoever ``code`` was for, now with their chat saved;
    None if it expired, was used, or they left the account."""
    async with _redis() as r:
        stored = await r.getdel(_code_key(code))
    setting = await session.get(NotificationSetting, int(stored)) if stored else None
    if setting is None:
        return None
    setting.telegram_chat_id = chat_id
    if not setting.telegram_subscriptions:
        # The first time, the ones they already picked for the app.
        setting.telegram_subscriptions = list(setting.push_subscriptions or [])
    session.add(setting)
    user = await session.get(User, setting.user_id)
    await session.commit()
    return user_locale(user)


async def _answer(session: AsyncSession, message: dict[str, Any]) -> None:
    """What the bot says to a ``/start``, connecting whoever it was."""
    command, _, code = str(message.get("text") or "").partition(" ")
    chat = message.get("chat") or {}
    # In a group, everybody would read the person's notices.
    if command != "/start" or chat.get("type") != "private":
        return
    chat_id = str(chat["id"])
    locale = await _connect(session, code.strip(), chat_id)
    if locale is not None:
        await _send(chat_id, t(locale, "notif.telegram.connected"))
    else:
        theirs = (message.get("from") or {}).get("language_code")
        await _send(chat_id, t(normalize_locale(theirs), "notif.telegram.how"))


async def read_messages(session: AsyncSession) -> int:
    """Answer what people wrote to the bot since the last time; how many."""
    if not get_settings().notices_telegram_bot_token:
        return 0
    try:
        updates = await _call("getUpdates", {"allowed_updates": ["message"]})
        if updates:
            # Past them first: one that breaks is not tried forever. Nothing
            # to remember here, so another bot can take this one's place.
            await _call("getUpdates", {"offset": updates[-1]["update_id"] + 1, "limit": 1})
    except httpx.HTTPError as exc:
        # The class only: the URL carries the key.
        log.warning("notifications.telegram.poll_failed err=%s", type(exc).__name__)
        return 0
    for update in updates:
        try:
            await _answer(session, update.get("message") or {})
        except httpx.HTTPError as exc:
            log.warning("notifications.telegram.answer_failed err=%s", type(exc).__name__)
    return len(updates)


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------
async def send_notification_telegram(session: AsyncSession, *, notification_id: int) -> bool:
    """Send ``notification_id`` to its person's Telegram → whether it went out."""
    notification = await get_deliverable(session, notification_id)
    if notification is None:
        return False
    setting = (
        await session.exec(
            select(NotificationSetting).where(
                NotificationSetting.account_id == notification.account_id,
                NotificationSetting.user_id == notification.user_id,
            )
        )
    ).first()
    if setting is None or not setting.telegram_chat_id:
        return False
    if notification_type_to_str(notification.notification_type) not in (
        setting.telegram_subscriptions or []
    ):
        return False

    conversation: Conversation | None = None
    if notification.primary_actor_type == "Conversation":
        conversation = await session.get(Conversation, notification.primary_actor_id)
    user = await session.get(User, notification.user_id)
    # The same words as in the browser's notice: title, what it's about, link.
    notice = json.loads(_push_payload(notification, conversation, user_locale(user)))
    try:
        await _send(
            setting.telegram_chat_id,
            "\n".join(filter(None, (notice["title"], notice["body"], notice["url"]))),
        )
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            # Many at once for one person: Telegram says when to go on.
            raise Retry(defer=exc.response.json()["parameters"]["retry_after"]) from exc
        gone = exc.response.status_code == 403 or "chat not found" in exc.response.text
        if gone:
            # They blocked the bot, or it is another bot now: Ajustes shows
            # it as not connected, to connect it again.
            setting.telegram_chat_id = None
            session.add(setting)
            await session.flush()
        log.warning(
            "notifications.telegram.refused notification_id=%s status=%s disconnected=%s",
            notification_id,
            exc.response.status_code,
            gone,
        )
        return False
    except httpx.HTTPError as exc:
        log.warning(
            "notifications.telegram.send_failed notification_id=%s err=%s",
            notification_id,
            type(exc).__name__,
        )
        return False
    log.info("notifications.telegram.sent notification_id=%s", notification_id)
    return True


async def enqueue_notification_telegram(notification_id: int) -> None:
    """Best-effort enqueue of the Telegram task — never raises."""
    if get_settings().notices_telegram_bot_token:
        await enqueue("send_notification_telegram_task", [notification_id])


# ---------------------------------------------------------------------------
# ARQ tasks
# ---------------------------------------------------------------------------
async def send_notification_telegram_task(
    ctx: dict[str, Any], notification_id: int
) -> dict[str, Any]:
    async with sessions(ctx)() as session:
        sent = await send_notification_telegram(session, notification_id=notification_id)
        await session.commit()
    return {"notification_id": notification_id, "sent": sent}


async def connect_telegram_task(ctx: dict[str, Any]) -> dict[str, Any]:
    async with sessions(ctx)() as session:
        return {"messages": await read_messages(session)}


__all__ = [
    "connect_telegram_task",
    "connect_url",
    "enqueue_notification_telegram",
    "read_messages",
    "send_notification_telegram",
    "send_notification_telegram_task",
]
