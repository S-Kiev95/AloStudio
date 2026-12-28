"""Somebody new who writes several messages at once is one contact.

Each webhook is its own transaction, so these need two real connections:
the shared, rolled-back ``db_session`` can't race against itself.
"""

from __future__ import annotations

import asyncio
import secrets

import pytest
from sqlalchemy import NullPool, delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.models_registry import import_all_models
from app.domains.accounts.models import Account
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import ContactInbox
from app.domains.email import inbound as email
from app.domains.facebook import incoming as facebook
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.instagram import incoming as instagram
from app.domains.sms_bandwidth import incoming as bandwidth
from app.domains.telegram import incoming as telegram
from app.domains.twilio import incoming as twilio
from app.domains.whatsapp import incoming_cloud as whatsapp

import_all_models()

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    ("find_or_create", "by", "more"),
    [
        (whatsapp._find_or_create_contact, "phone_number", {"name": "Ana"}),
        (twilio._find_or_create_contact, "phone_number", {}),
        (bandwidth._find_or_create_contact, "phone_number", {}),
        (facebook._find_or_create_contact, "psid", {}),
        (instagram.find_or_create_ig_contact, "igsid", {}),
        (telegram._find_or_create_contact, "user_id", {"name": "Ana"}),
        (email._find_or_create_contact, "email", {"name": "Ana"}),
    ],
    ids=["whatsapp", "twilio", "bandwidth", "facebook", "instagram", "telegram", "email"],
)
async def test_the_second_message_waits_for_the_contact_of_the_first(find_or_create, by, more):
    run = secrets.token_hex(4)
    who = f"race-{run}@example.com"
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    sessions = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
    account_id: int | None = None
    try:
        async with sessions() as setup:
            owner = await AccountBuilder(
                setup,
                AccountBuilderParams(
                    email=f"owner-{run}@contact-race.example.com",
                    account_name="Race",
                    user_full_name="Race",
                    user_password="Password123!",
                    confirmed=True,
                ),
            ).perform()
            account_id = owner.account.id
            inbox = (
                await InboxBuilder(
                    setup,
                    InboxBuilderParams(
                        account=owner.account, name="API", channel_type="api", channel_params={}
                    ),
                ).perform()
            ).inbox
            await setup.commit()

        async with sessions() as first, sessions() as second:
            contact = await find_or_create(first, account_id=account_id, **{by: who}, **more)
            waiting = asyncio.create_task(
                find_or_create(second, account_id=account_id, **{by: who}, **more)
            )
            await asyncio.sleep(0.3)
            assert not waiting.done()
            first.add(ContactInbox(contact_id=contact.id, inbox_id=inbox.id, source_id=who))
            await first.commit()
            assert (await asyncio.wait_for(waiting, 5)).id == contact.id
    finally:
        async with sessions() as cleanup:
            await cleanup.exec(delete(Account).where(Account.id == account_id))  # type: ignore[call-overload]
            await cleanup.commit()
        await engine.dispose()
