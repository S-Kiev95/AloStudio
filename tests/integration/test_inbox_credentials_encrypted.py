"""Inbox channel tokens and passwords are encrypted in the database (F3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlmodel import select

from app.core.encrypted import STR_PREFIX
from app.domains.inboxes.models import EmailChannel, InstagramChannel, WhatsappChannel
from tests.integration.test_publishing_telegram_discord import _seed

pytestmark = pytest.mark.integration


async def _raw(db_session, table: str, column: str, row_id: int):
    query = text(f"SELECT {column} FROM {table} WHERE id = :id")
    return (await db_session.exec(query.bindparams(id=row_id))).scalar_one()


async def test_whatsapp_api_key_is_encrypted_and_lookups_still_work(db_session) -> None:
    owner, _ = await _seed(db_session, "inbenc1")
    channel = WhatsappChannel(
        account_id=owner.account.id,
        phone_number="+59899000111",
        provider="whatsapp_cloud",
        provider_config={"api_key": "EAAG-SECRET", "phone_number_id": "pn-enc-1"},
    )
    db_session.add(channel)
    await db_session.flush()

    raw = await _raw(db_session, "channel_whatsapp", "provider_config", channel.id)
    assert raw["phone_number_id"] == "pn-enc-1"
    assert raw["api_key"].startswith(STR_PREFIX)
    assert "EAAG-SECRET" not in str(raw)

    table = WhatsappChannel.__table__
    found = (
        await db_session.exec(
            select(WhatsappChannel).where(
                table.c.provider_config["phone_number_id"].astext == "pn-enc-1"
            )
        )
    ).one()
    await db_session.refresh(found)
    assert found.provider_config["api_key"] == "EAAG-SECRET"


async def test_text_columns_are_encrypted_and_plain_rows_still_read(db_session) -> None:
    owner, _ = await _seed(db_session, "inbenc2")
    ig = InstagramChannel(
        account_id=owner.account.id,
        instagram_id="ig-enc-1",
        access_token="IGAA-SECRET",
        expires_at=datetime.now(UTC) + timedelta(days=60),
    )
    mail = EmailChannel(
        account_id=owner.account.id,
        email="enc@example.com",
        forward_to_email="fwd-enc@example.com",
        smtp_password="smtp-pw",
    )
    db_session.add_all([ig, mail])
    await db_session.flush()

    raw = await _raw(db_session, "channel_instagram", "access_token", ig.id)
    assert raw.startswith(STR_PREFIX) and "IGAA-SECRET" not in raw
    assert (await _raw(db_session, "channel_email", "smtp_password", mail.id)).startswith(
        STR_PREFIX
    )
    assert await _raw(db_session, "channel_email", "imap_password", mail.id) == ""

    await db_session.refresh(ig)
    assert ig.access_token == "IGAA-SECRET"

    plain = text("UPDATE channel_instagram SET access_token = 'legacy' WHERE id = :id")
    await db_session.exec(plain.bindparams(id=ig.id))
    await db_session.refresh(ig)
    assert ig.access_token == "legacy"
