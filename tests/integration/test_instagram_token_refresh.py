"""Instagram Login tokens get renewed before their 60 days run out."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from app.domains.instagram import connect_service as csvc
from app.domains.instagram.token_refresh import refresh_expiring_tokens
from tests.integration.test_instagram_connect import _ig_channel, _seed

pytestmark = pytest.mark.integration

REFRESH = "https://graph.instagram.com/refresh_access_token"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


async def _channel(db_session, owner, suffix, *, login_type, expires_in_days):
    _inbox, channel = await _ig_channel(db_session, owner, suffix)
    channel.access_token = f"OLD-{suffix}"
    channel.expires_at = NOW + timedelta(days=expires_in_days)
    db_session.add(channel)
    await csvc.record_connection(
        db_session, channel_instagram_id=channel.id, login_type=login_type, connect_method="oauth"
    )
    await db_session.flush()
    return channel


@respx.mock
async def test_renews_only_instagram_login_tokens_close_to_expiring(db_session) -> None:
    owner, _ = await _seed(db_session, "-tokref1")
    due = await _channel(db_session, owner, "due", login_type="instagram", expires_in_days=5)
    fresh = await _channel(db_session, owner, "fresh", login_type="instagram", expires_in_days=50)
    expired = await _channel(db_session, owner, "gone", login_type="instagram", expires_in_days=-3)
    page = await _channel(db_session, owner, "page", login_type="facebook", expires_in_days=5)
    route = respx.get(REFRESH).mock(
        return_value=httpx.Response(200, json={"access_token": "NEW-due", "expires_in": 5184000})
    )

    result = await refresh_expiring_tokens(db_session, now=NOW)

    assert result.renewed == [due.id]
    assert route.call_count == 1
    assert route.calls[0].request.url.params["access_token"] == "OLD-due"
    await db_session.refresh(due)
    assert due.access_token == "NEW-due"
    assert due.expires_at == NOW + timedelta(days=60)
    for untouched in (fresh, expired, page):
        await db_session.refresh(untouched)
        assert untouched.access_token.startswith("OLD-")


@respx.mock
async def test_a_failed_renewal_keeps_the_token_and_tries_again_tomorrow(db_session) -> None:
    owner, _ = await _seed(db_session, "-tokref2")
    due = await _channel(db_session, owner, "fail", login_type="instagram", expires_in_days=2)
    respx.get(REFRESH).mock(
        return_value=httpx.Response(
            400, json={"error": {"message": "Error validating access token", "code": 190}}
        )
    )

    result = await refresh_expiring_tokens(db_session, now=NOW)

    assert result.renewed == []
    assert due.id in result.failed
    await db_session.refresh(due)
    assert due.access_token == "OLD-fail"
    assert due.expires_at == NOW + timedelta(days=2)
