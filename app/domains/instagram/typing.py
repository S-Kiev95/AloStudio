"""«Escribiendo…» on Instagram while the AI writes its answer (F21, step 8).

Meta shows the dots for about 20 seconds, or until the answer arrives.
Best effort: a failure never stops the answer, so nothing here raises.
"""

from __future__ import annotations

import logging

import httpx
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.conversations.models import Conversation
from app.domains.inboxes.models import Inbox, InstagramChannel

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5.0


async def _set(session: AsyncSession, conversation: Conversation, action: str) -> bool:
    try:
        inbox = await session.get(Inbox, conversation.inbox_id)
        if inbox is None or inbox.channel_type != "Channel::Instagram":
            return False
        channel = await session.get(InstagramChannel, inbox.channel_id)
        if channel is None or not channel.access_token:
            return False
        from app.domains.instagram.reactions import _contact_igsid
        from app.domains.instagram.sender import _channel_api_url

        igsid = await _contact_igsid(session, conversation)
        if not igsid:
            return False
        url = await _channel_api_url(session, channel)
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            resp = await client.post(
                url, json={"recipient": {"id": igsid}, "sender_action": action}
            )
        if resp.status_code >= 400:
            log.info("instagram.typing.refused action=%s status=%s", action, resp.status_code)
            return False
        return True
    except httpx.HTTPError:
        log.info("instagram.typing.failed action=%s", action, exc_info=True)
        return False


async def start(session: AsyncSession, conversation: Conversation) -> bool:
    """Show «escribiendo…» to the contact. True when Meta took it."""
    return await _set(session, conversation, "typing_on")


async def stop(session: AsyncSession, conversation: Conversation) -> bool:
    """Take the dots away when no answer is going out."""
    return await _set(session, conversation, "typing_off")


__all__ = ["start", "stop"]
