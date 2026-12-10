"""Publishing channel tokens are encrypted in the database (F3)."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from app.core.encrypted import MARKER
from tests.integration.test_publishing_telegram_discord import _channel, _seed

pytestmark = pytest.mark.integration


async def _raw(db_session, channel_id: int):
    query = text("SELECT credentials FROM publishing_channels WHERE id = :id")
    result = await db_session.exec(query.bindparams(id=channel_id))
    return result.scalar_one()


async def test_tokens_are_stored_encrypted_and_read_back(db_session) -> None:
    owner, _ = await _seed(db_session, "enc1")
    channel = await _channel(
        db_session,
        owner.account,
        "youtube",
        {"access_token": "ACCESS-123", "refresh_token": "REFRESH-456"},
    )

    raw = await _raw(db_session, channel.id)
    assert set(raw) == {MARKER}
    assert "REFRESH-456" not in str(raw)

    await db_session.refresh(channel)
    assert channel.credentials == {"access_token": "ACCESS-123", "refresh_token": "REFRESH-456"}


async def test_a_plain_row_still_reads_and_is_encrypted_when_saved(db_session) -> None:
    owner, _ = await _seed(db_session, "enc2")
    channel = await _channel(db_session, owner.account, "telegram", {})
    plain = text(
        "UPDATE publishing_channels SET credentials = CAST(:value AS jsonb) WHERE id = :id"
    )
    await db_session.exec(plain.bindparams(value='{"bot_token": "1:abc"}', id=channel.id))
    await db_session.refresh(channel)
    assert channel.credentials == {"bot_token": "1:abc"}

    channel.credentials = {**channel.credentials, "chat_id": "-100"}
    db_session.add(channel)
    await db_session.flush()
    assert set(await _raw(db_session, channel.id)) == {MARKER}
