"""Keep Instagram Login tokens alive.

A channel connected with the Instagram Login (no Facebook Page) holds a
long-lived token that lasts 60 days. Meta renews it for another 60 while
it is still valid, so a daily pass over the ones close to expiring keeps
them connected for good. Facebook Login channels hold a Page token, which
does not expire, and are left alone.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.inboxes.models import InstagramChannel
from app.domains.instagram import oauth
from app.domains.instagram.models import InstagramChannelSetting

log = logging.getLogger(__name__)

# Renewed when it has less than this left: fifteen daily tries before it
# lapses, in case Meta is down or the token is younger than 24 hours.
RENEW_WITHIN = timedelta(days=15)
DEFAULT_LIFETIME = timedelta(days=60)


@dataclass
class RefreshResult:
    renewed: list[int] = field(default_factory=list)
    failed: dict[int, str] = field(default_factory=dict)


async def refresh_expiring_tokens(
    session: AsyncSession, *, now: datetime | None = None
) -> RefreshResult:
    now = now or datetime.now(UTC)
    channels = (
        await session.exec(
            select(InstagramChannel)
            .join(
                InstagramChannelSetting,
                col(InstagramChannelSetting.channel_instagram_id) == col(InstagramChannel.id),
            )
            .where(
                InstagramChannelSetting.login_type == "instagram",
                col(InstagramChannel.expires_at) > now,
                col(InstagramChannel.expires_at) <= now + RENEW_WITHIN,
            )
        )
    ).all()
    result = RefreshResult()
    for channel in channels:
        assert channel.id is not None
        renewed = await oauth.refresh_instagram_token(access_token=channel.access_token)
        if not renewed.ok or not renewed.access_token:
            # Only the code: Meta's message can echo the token back.
            result.failed[channel.id] = renewed.error_code or "unknown"
            log.warning(
                "instagram.token_refresh_failed channel_id=%s code=%s",
                channel.id,
                renewed.error_code,
            )
            continue
        lifetime = (
            timedelta(seconds=int(renewed.expires_in)) if renewed.expires_in else DEFAULT_LIFETIME
        )
        channel.access_token = renewed.access_token
        channel.expires_at = now + lifetime
        session.add(channel)
        result.renewed.append(channel.id)
    await session.commit()
    log.info(
        "instagram.token_refresh renewed=%s failed=%s",
        len(result.renewed),
        len(result.failed),
    )
    return result


__all__ = ["RENEW_WITHIN", "RefreshResult", "refresh_expiring_tokens"]
