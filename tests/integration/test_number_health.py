"""F5 — the WhatsApp numbers' health on Meta, read every hour (Graph mocked
with respx): what is kept, what the administrators hear, and mass sends
paced by the daily limit Meta gives the business."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlmodel import col, select

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.campaigns.models import (
    CAMPAIGN_STATUS_ACTIVE,
    CAMPAIGN_STATUS_COMPLETED,
    CAMPAIGN_TYPE_ONE_OFF,
    Campaign,
)
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder
from app.domains.conversations.models import Message
from app.domains.inboxes.models import WHATSAPP_PROVIDER_CLOUD, WhatsappChannel
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.notifications.mailer import build_notification_email
from app.domains.notifications.models import (
    NOTIFICATION_TYPE_WHATSAPP_NUMBER_HEALTH,
    Notification,
)
from app.domains.notifications.push import _push_payload
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.domains.whatsapp import number_health
from app.domains.whatsapp.business import phone_status
from app.domains.whatsapp.number_health import refresh_all
from app.main import app
from app.workers import scheduler
from app.workers.scheduler import (
    WorkerSettings,
    _deliver_oneoff_campaign,
    fire_due_oneoff_campaigns,
)

pytestmark = pytest.mark.integration

GRAPH = "https://graph.facebook.com/v23.0"
BLOCKED = {
    "error_code": 141006,
    "error_description": "Payment method missing.",
    "possible_solution": "Add a payment method.",
}


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def outbound(monkeypatch) -> list[str]:
    """What went to WhatsApp, instead of Meta."""
    sent: list[str] = []

    async def _record(session, *, message, conversation) -> None:
        sent.append(message.content)

    monkeypatch.setattr("app.domains.conversations.service._maybe_send_outbound_whatsapp", _record)
    return sent


async def _owner(db_session, suffix: str):
    return await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@salud.example.com",
            account_name=f"Salud{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()


async def _number(db_session, owner, *, pnid: str, name: str = "WA", health: dict | None = None):
    config: dict[str, Any] = {
        "api_key": "tok",
        "phone_number_id": pnid,
        "business_account_id": f"WABA{pnid}",
    }
    if health is not None:
        config["number_health"] = health
    return await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name=name,
            channel_type="whatsapp",
            channel_params={
                "phone_number": f"+5986{abs(hash(pnid)) % 10**7:07d}",
                "provider": WHATSAPP_PROVIDER_CLOUD,
                "provider_config": config,
            },
        ),
    ).perform()


def _meta(
    mock,
    pnid: str,
    *,
    quality: str = "GREEN",
    limit: str = "TIER_2K",
    can_send: str = "AVAILABLE",
    business: str = "BIZ-1",
    errors: list[dict[str, Any]] | None = None,
    health_fails: bool = False,
) -> None:
    """The number as Meta describes it, one field per request like
    ``phone_status`` asks."""

    def answer(request: httpx.Request) -> httpx.Response:
        fields = request.url.params["fields"]
        if fields == "health_status":
            if health_fails:
                return httpx.Response(500, json={"error": {"message": "try later"}})
            return httpx.Response(
                200,
                json={
                    "health_status": {
                        "can_send_message": can_send,
                        "entities": [
                            {
                                "entity_type": "PHONE_NUMBER",
                                "id": pnid,
                                "can_send_message": can_send,
                                "errors": errors or [],
                            },
                            {
                                "entity_type": "BUSINESS",
                                "id": business,
                                "can_send_message": "AVAILABLE",
                            },
                        ],
                    }
                },
            )
        if fields == "whatsapp_business_manager_messaging_limit":
            return httpx.Response(200, json={fields: limit})
        if fields == "messaging_limit_tier":
            return httpx.Response(400, json={"error": {"message": "deprecated"}})
        return httpx.Response(
            200,
            json={"display_phone_number": "+598 99 000 000", "quality_rating": quality, "status": "CONNECTED"},
        )

    mock.get(f"{GRAPH}/{pnid}").mock(side_effect=answer)


async def _notes(db_session, owner) -> list[Notification]:
    return list(
        (
            await db_session.exec(
                select(Notification)
                .where(Notification.account_id == owner.account.id)
                .order_by(Notification.id)  # type: ignore[arg-type]
            )
        ).all()
    )


# ---------------------------------------------------------------------------
# The hourly reading
# ---------------------------------------------------------------------------
async def test_each_hour_keeps_the_reading_and_tells_the_admins_what_changed(db_session):
    owner = await _owner(db_session, "-hour")
    one = await _number(db_session, owner, pnid="PNh1", name="Ventas")
    two = await _number(db_session, owner, pnid="PNh2", name="Soporte")

    # The first reading is kept and tells nothing: there's nothing before it.
    with respx.mock(assert_all_called=False) as mock:
        _meta(mock, "PNh1")
        _meta(mock, "PNh2")
        await refresh_all(db_session)
    assert await _notes(db_session, owner) == []
    await db_session.refresh(one.channel)
    stored = one.channel.provider_config["number_health"]
    assert (stored["quality"], stored["limit"], stored["can_send"], stored["business_id"]) == (
        "GREEN",
        "TIER_2K",
        "AVAILABLE",
        "BIZ-1",
    )

    # Number one blocked with low quality; the business's limit went down.
    with respx.mock(assert_all_called=False) as mock:
        _meta(mock, "PNh1", quality="RED", limit="TIER_250", can_send="BLOCKED", errors=[BLOCKED])
        _meta(mock, "PNh2", limit="TIER_250")
        created = await refresh_all(db_session)
    notes = await _notes(db_session, owner)
    assert {n.id for n in notes} <= set(created)
    told = [(n.primary_actor_id, n.meta["kind"]) for n in notes]
    assert (one.inbox.id, "send_blocked") in told
    assert (one.inbox.id, "quality_down") in told
    # The limit belongs to the business: its numbers don't repeat it.
    assert [kind for _, kind in told].count("limit_down") == 1
    assert len(told) == 3
    [blocked] = [n for n in notes if n.meta["kind"] == "send_blocked"]
    assert blocked.meta == {
        "title": "Ventas",
        "kind": "send_blocked",
        "before": "AVAILABLE",
        "after": "BLOCKED",
    }
    assert (blocked.primary_actor_type, blocked.user_id) == ("Inbox", owner.user.id)
    await db_session.refresh(one.channel)
    assert one.channel.provider_config["number_health"]["problems"] == [
        {"description": "Payment method missing.", "solution": "Add a payment method."}
    ]

    # Meta doesn't answer about sending this time: no recovery is announced.
    with respx.mock(assert_all_called=False) as mock:
        _meta(mock, "PNh1", quality="RED", limit="TIER_250", health_fails=True)
        _meta(mock, "PNh2", limit="TIER_250")
        await refresh_all(db_session)
    assert len(await _notes(db_session, owner)) == 3
    await db_session.refresh(one.channel)
    assert one.channel.provider_config["number_health"]["can_send"] == "BLOCKED"

    # It recovers.
    with respx.mock(assert_all_called=False) as mock:
        _meta(mock, "PNh1", limit="TIER_250")
        _meta(mock, "PNh2", limit="TIER_250")
        await refresh_all(db_session)
    recovered = (await _notes(db_session, owner))[3:]
    assert [(n.primary_actor_id, n.meta["kind"]) for n in recovered] == [
        (one.inbox.id, "send_ok"),
        (one.inbox.id, "quality_up"),
    ]
    assert two.inbox.id not in {n.primary_actor_id for n in recovered}


async def test_a_number_meta_does_not_answer_for_keeps_its_last_reading(db_session):
    owner = await _owner(db_session, "-down")
    health = {"quality": "GREEN", "limit": "TIER_2K", "can_send": "AVAILABLE", "problems": []}
    built = await _number(db_session, owner, pnid="PNd1", health=health)
    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{GRAPH}/PNd1").mock(return_value=httpx.Response(401, json={"error": {"message": "token"}}))
        await refresh_all(db_session)
    await db_session.refresh(built.channel)
    assert built.channel.provider_config["number_health"] == health
    assert await _notes(db_session, owner) == []


async def test_the_hourly_reading_keeps_a_token_saved_meanwhile(db_session):
    owner = await _owner(db_session, "-token")
    built = await _number(db_session, owner, pnid="PNk1")
    # Someone reconnects the number while the check waits on Meta: this
    # session still holds the old config.
    await db_session.exec(
        update(WhatsappChannel)
        .where(col(WhatsappChannel.id) == built.channel.id)
        .values(provider_config={**built.channel.provider_config, "api_key": "nuevo"})
        .execution_options(synchronize_session=False)
    )
    assert built.channel.provider_config["api_key"] == "tok"
    with respx.mock(assert_all_called=False) as mock:
        _meta(mock, "PNk1", quality="YELLOW")
        await refresh_all(db_session)
    await db_session.refresh(built.channel)
    assert built.channel.provider_config["api_key"] == "nuevo"
    assert built.channel.provider_config["number_health"]["quality"] == "YELLOW"


async def test_the_number_tab_says_whether_it_can_send(db_session):
    owner = await _owner(db_session, "-tab")
    built = await _number(db_session, owner, pnid="PNt1")
    with respx.mock(assert_all_called=False) as mock:
        _meta(mock, "PNt1", can_send="BLOCKED", errors=[BLOCKED], business="BIZ-t")
        status = await phone_status(built.channel)
    assert status["health"] == {
        "can_send": "BLOCKED",
        "problems": [{"description": "Payment method missing.", "solution": "Add a payment method."}],
        "business_id": "BIZ-t",
    }


async def test_the_notice_says_what_changed_and_leads_to_the_number(db_session):
    owner = await _owner(db_session, "-mail")
    notification = Notification(
        account_id=owner.account.id,
        user_id=owner.user.id,
        notification_type=NOTIFICATION_TYPE_WHATSAPP_NUMBER_HEALTH,
        primary_actor_type="Inbox",
        primary_actor_id=77,
        meta={"title": "Ventas", "kind": "limit_down", "before": "TIER_2K", "after": "TIER_250"},
    )
    where = f"/accounts/{owner.account.id}/whatsapp?inbox=77&tab=numero"
    mail = build_notification_email(notification=notification, user=owner.user, conversation=None)
    assert mail["Subject"] == "Meta bajó tu límite diario de mensajes de WhatsApp"
    assert "Nuevo límite: 250 contactos nuevos por día." in mail.get_body(("plain",)).get_content()
    assert where in mail.get_body(("plain",)).get_content()
    push = json.loads(_push_payload(notification, None))
    assert (push["title"], push["body"]) == ("Bajó el límite diario de WhatsApp", "Ventas")
    assert push["url"].endswith(where)

    notification.meta = {"title": "Ventas", "kind": "quality_down", "before": "GREEN", "after": "RED"}
    mail = build_notification_email(notification=notification, user=owner.user, conversation=None)
    assert mail["Subject"] == "Bajó la calidad de tu número de WhatsApp Ventas"
    assert "Ventas ahora es baja." in mail.get_body(("plain",)).get_content()

    notification.meta = {"title": "Ventas", "kind": "limit_up", "before": "TIER_2K", "after": "TIER_10K"}
    owner.user.ui_settings = {"locale": "en"}
    mail = build_notification_email(notification=notification, user=owner.user, conversation=None)
    assert mail["Subject"] == "Meta raised your daily WhatsApp messaging limit"
    assert "New limit: 10,000 new contacts per day." in mail.get_body(("plain",)).get_content()
    push = json.loads(_push_payload(notification, None, "en"))
    assert push["title"] == "Daily WhatsApp limit raised"


def test_the_worker_checks_the_numbers_every_hour():
    WorkerSettings.configure()
    [cron] = [
        c for c in WorkerSettings.cron_jobs if c.coroutine is scheduler.check_whatsapp_numbers_task
    ]
    assert cron.minute == {52}


# ---------------------------------------------------------------------------
# Mass sends within the daily limit
# ---------------------------------------------------------------------------
async def _audience(db_session, owner, inbox, how_many: int, suffix: str) -> list[Contact]:
    contacts = []
    for i in range(how_many):
        digits = f"5989{abs(hash(suffix)) % 10**5:05d}{i:02d}"
        contact = Contact(account_id=owner.account.id, name=f"Ana {i}", phone_number=f"+{digits}")
        db_session.add(contact)
        await db_session.flush()
        await ContactInboxBuilder(
            session=db_session, contact=contact, inbox=inbox, source_id=digits
        ).perform()
        contacts.append(contact)
    return contacts


def _campaign(owner, inbox, contacts, *, scheduled_at: datetime, progress=None) -> Campaign:
    return Campaign(
        display_id=1,
        account_id=owner.account.id,
        inbox_id=inbox.id,
        title="Promo",
        message="Hola {primer_nombre}",
        campaign_type=CAMPAIGN_TYPE_ONE_OFF,
        campaign_status=CAMPAIGN_STATUS_ACTIVE,
        scheduled_at=scheduled_at,
        audience=[{"type": "Contact", "id": c.id} for c in contacts],
        template_params={"name": "promo", "language": "es", "processed_params": {"body": {"1": "{nombre}"}}},
        progress=progress,
    )


async def test_a_big_send_stops_at_the_daily_limit_and_goes_on_when_it_frees(
    db_session, outbound, monkeypatch
):
    monkeypatch.setitem(number_health.TIER_LIMITS, "TIER_250", 2)
    owner = await _owner(db_session, "-pace")
    built = await _number(
        db_session, owner, pnid="PNp1", health={"limit": "TIER_250", "business_id": "BIZ-p"}
    )
    contacts = await _audience(db_session, owner, built.inbox, 3, "-pace")
    campaign = _campaign(owner, built.inbox, contacts, scheduled_at=datetime.now(UTC) - timedelta(hours=1))
    db_session.add(campaign)
    await db_session.flush()

    assert await fire_due_oneoff_campaigns(db_session) == 0
    assert len(outbound) == 2
    await db_session.refresh(campaign)
    assert campaign.campaign_status == CAMPAIGN_STATUS_ACTIVE
    progress = campaign.progress or {}
    assert (progress["state"], progress["sent"], progress["total"], progress["limit"]) == (
        "waiting_limit",
        2,
        3,
        2,
    )
    assert progress["resumes_at"]

    # The limit is still full: nothing more goes out.
    assert await fire_due_oneoff_campaigns(db_session) == 0
    assert len(outbound) == 2

    # A day later the room frees and the rest goes out.
    sent = (
        await db_session.exec(select(Message).where(Message.inbox_id == built.inbox.id))
    ).all()
    for message in sent:
        message.created_at = datetime.now(UTC) - timedelta(hours=25)
        db_session.add(message)
    await db_session.flush()
    assert await fire_due_oneoff_campaigns(db_session) == 1
    assert len(outbound) == 3
    await db_session.refresh(campaign)
    assert campaign.campaign_status == CAMPAIGN_STATUS_COMPLETED
    assert (campaign.progress or {})["state"] == "done"
    assert (campaign.progress or {})["sent"] == 3


async def test_the_limit_counts_every_number_of_the_business(db_session, outbound, monkeypatch):
    """Another number of the same business already used today's room."""
    monkeypatch.setitem(number_health.TIER_LIMITS, "TIER_250", 1)
    owner = await _owner(db_session, "-shared")
    health = {"limit": "TIER_250", "business_id": "BIZ-shared"}
    first = await _number(db_session, owner, pnid="PNs1", health=health)
    second = await _number(db_session, owner, pnid="PNs2", health=health)
    [early] = await _audience(db_session, owner, first.inbox, 1, "-shared-1")
    first_send = _campaign(owner, first.inbox, [early], scheduled_at=datetime.now(UTC) - timedelta(hours=2))
    db_session.add(first_send)
    await db_session.flush()
    assert await fire_due_oneoff_campaigns(db_session) == 1

    [late] = await _audience(db_session, owner, second.inbox, 1, "-shared-2")
    second_send = _campaign(owner, second.inbox, [late], scheduled_at=datetime.now(UTC) - timedelta(hours=1))
    second_send.display_id = 2
    db_session.add(second_send)
    await db_session.flush()
    assert await fire_due_oneoff_campaigns(db_session) == 0
    assert len(outbound) == 1
    await db_session.refresh(second_send)
    assert (second_send.progress or {})["state"] == "waiting_limit"


async def test_a_started_send_goes_on_past_the_three_day_window(db_session, outbound):
    owner = await _owner(db_session, "-old")
    built = await _number(db_session, owner, pnid="PNo1", health={"limit": "TIER_UNLIMITED"})
    contacts = await _audience(db_session, owner, built.inbox, 1, "-old")
    campaign = _campaign(
        owner,
        built.inbox,
        contacts,
        scheduled_at=datetime.now(UTC) - timedelta(days=5),
        progress={"total": 1, "sent": 0, "state": "waiting_limit"},
    )
    db_session.add(campaign)
    await db_session.flush()
    assert await fire_due_oneoff_campaigns(db_session) == 1
    assert len(outbound) == 1


async def test_a_send_waits_while_meta_blocks_the_number(db_session, outbound):
    """With the payment method failing, every template would fail: the
    send waits, past the three-day window too, until the hourly reading
    finds the block lifted."""
    owner = await _owner(db_session, "-blocked")
    built = await _number(
        db_session,
        owner,
        pnid="PNb1",
        health={"limit": "TIER_UNLIMITED", "can_send": "BLOCKED"},
    )
    contacts = await _audience(db_session, owner, built.inbox, 2, "-blocked")
    campaign = _campaign(owner, built.inbox, contacts, scheduled_at=datetime.now(UTC) - timedelta(hours=1))
    db_session.add(campaign)
    await db_session.flush()

    assert await fire_due_oneoff_campaigns(db_session) == 0
    assert outbound == []
    await db_session.refresh(campaign)
    assert campaign.campaign_status == CAMPAIGN_STATUS_ACTIVE
    progress = campaign.progress or {}
    assert (progress["state"], progress["sent"], progress["total"]) == ("blocked", 0, 2)

    campaign.scheduled_at = datetime.now(UTC) - timedelta(days=5)
    db_session.add(campaign)
    await db_session.flush()
    assert await fire_due_oneoff_campaigns(db_session) == 0
    assert outbound == []
    await db_session.refresh(campaign)
    assert (campaign.progress or {})["state"] == "blocked"
    assert (campaign.progress or {})["updated_at"] != progress["updated_at"]

    with respx.mock(assert_all_called=False) as mock:
        _meta(mock, "PNb1", limit="TIER_UNLIMITED")
        await refresh_all(db_session)
    assert await fire_due_oneoff_campaigns(db_session) == 1
    assert len(outbound) == 2


async def test_a_tick_out_of_time_leaves_the_rest_for_the_next(db_session, outbound):
    owner = await _owner(db_session, "-time")
    built = await _number(db_session, owner, pnid="PNx1", health={"limit": "TIER_UNLIMITED"})
    contacts = await _audience(db_session, owner, built.inbox, 2, "-time")
    campaign = _campaign(owner, built.inbox, contacts, scheduled_at=datetime.now(UTC) - timedelta(hours=1))
    db_session.add(campaign)
    await db_session.flush()

    progress = await _deliver_oneoff_campaign(db_session, campaign, deadline=time.monotonic() - 1)
    assert (progress["state"], progress["sent"], progress["total"]) == ("sending", 0, 2)
    assert outbound == []
    assert await fire_due_oneoff_campaigns(db_session) == 1
    assert len(outbound) == 2


async def test_a_cancelled_send_stops_at_once(db_session, outbound):
    owner = await _owner(db_session, "-cancel")
    built = await _number(db_session, owner, pnid="PNc1", health={"limit": "TIER_UNLIMITED"})
    contacts = await _audience(db_session, owner, built.inbox, 2, "-cancel")
    campaign = _campaign(owner, built.inbox, contacts, scheduled_at=datetime.now(UTC) - timedelta(hours=1))
    db_session.add(campaign)
    await db_session.flush()
    # Cancelling deletes it, while a tick may be half way through it.
    await db_session.delete(campaign)
    await db_session.flush()
    progress = await _deliver_oneoff_campaign(db_session, campaign)
    assert progress["sent"] == 0
    assert outbound == []


async def test_the_form_says_how_many_days_the_send_takes(client, db_session, monkeypatch):
    monkeypatch.setitem(number_health.TIER_LIMITS, "TIER_250", 2)
    owner = await _owner(db_session, "-days")
    built = await _number(
        db_session, owner, pnid="PNy1", health={"limit": "TIER_250", "business_id": "BIZ-y"}
    )
    contacts = await _audience(db_session, owner, built.inbox, 5, "-days")
    headers, new_tokens = create_new_auth_token(user_tokens=owner.user.tokens, uid=owner.user.uid)
    owner.user.tokens = new_tokens
    db_session.add(owner.user)
    await db_session.flush()
    resp = await client.post(
        f"/api/v1/accounts/{owner.account.id}/campaigns/audience_summary",
        json={"inbox_id": built.inbox.id, "audience": [{"type": "Contact", "id": c.id} for c in contacts]},
        headers=headers.as_response_headers(),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["recipients"] == 5
    # Two today, then two a day.
    assert resp.json()["daily_limit"] == {"limit": 2, "available": 2, "days": 3}

    # A number with no reading yet: the form doesn't call Meta to find out.
    fresh = await _number(db_session, owner, pnid="PNy2", name="WA nuevo")
    with respx.mock(assert_all_called=False) as mock:
        resp = await client.post(
            f"/api/v1/accounts/{owner.account.id}/campaigns/audience_summary",
            json={"inbox_id": fresh.inbox.id, "audience": [{"type": "Inbox"}]},
            headers=headers.as_response_headers(),
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["daily_limit"] is None
    assert not mock.calls
