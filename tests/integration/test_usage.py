"""F6 — spend per account: AI calls priced from their tokens, WhatsApp
pricing kept per message from the status webhook, Meta's own cost pulled
from pricing_analytics, and the month's summary (also per campaign)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core import llm
from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.campaigns.models import CAMPAIGN_TYPE_ONE_OFF, Campaign
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder
from app.domains.conversations.models import MESSAGE_TYPE_OUTGOING, Message
from app.domains.conversations.service import ConversationBuilderParams, create_conversation
from app.domains.inboxes.models import WHATSAPP_PROVIDER_CLOUD, WhatsappChannel
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.domains.usage.ai import PRICES_USD_PER_MILLION, ai_usage, cost_of
from app.domains.usage.models import KIND_AI, KIND_WHATSAPP, UsageRecord
from app.domains.whatsapp.incoming_cloud import process_cloud_webhook
from app.main import app

pytestmark = pytest.mark.integration

GRAPH = "https://graph.facebook.com/v23.0"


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


async def _seed(db_session, suffix: str):
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@usage.example.com",
            account_name=f"USAGE{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    result = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="WA Ventas",
            channel_type="whatsapp",
            channel_params={
                "phone_number": "+59899000111",
                "provider": WHATSAPP_PROVIDER_CLOUD,
                "provider_config": {
                    "api_key": "tok",
                    "phone_number_id": "PNUSE",
                    "business_account_id": "WABA-USE",
                },
            },
        ),
    ).perform()
    headers, new_tokens = create_new_auth_token(user_tokens=owner.user.tokens, uid=owner.user.uid)
    owner.user.tokens = new_tokens
    db_session.add(owner.user)
    await db_session.flush()
    channel = result.channel
    assert isinstance(channel, WhatsappChannel)
    return owner, result.inbox, channel, headers.as_response_headers()


def test_ai_cost_from_tokens(caplog):
    # 800 fresh + 200 cached input, 500 output on gpt-5.4-mini.
    assert cost_of("gpt-5.4-mini", input_tokens=1000, cached_tokens=200, output_tokens=500) == (
        Decimal("0.002865")
    )
    assert cost_of("gpt-4o-2024-08-06", input_tokens=1_000_000, cached_tokens=0, output_tokens=0) == (
        Decimal("2.500000")
    )
    # A million fresh, a million cached and a million written.
    assert cost_of(
        "gpt-5.5-2026-04-23", input_tokens=2_000_000, cached_tokens=1_000_000, output_tokens=1_000_000
    ) == Decimal("35.5")
    assert not caplog.records


@pytest.mark.parametrize("model", ["modelo-raro", "gpt-5.5-pro", "gpt-4o-mini", ""])
def test_a_model_without_a_price_costs_the_highest(caplog, model):
    """Not free, nor at the price of the one its name starts with."""
    usage = {"input_tokens": 2_000_000, "cached_tokens": 1_000_000, "output_tokens": 1_000_000}
    cost = cost_of(model, **usage)
    assert "usage.ai.no_price" in caplog.text and f"model={model} " in caplog.text
    assert cost >= max(cost_of(known, **usage) for known in PRICES_USD_PER_MILLION)


async def test_ai_calls_are_recorded_inside_a_scope_only(db_session):
    owner, _, _, _ = await _seed(db_session, "-ai")
    body = {
        "model": "gpt-5.4-mini",
        "choices": [{"message": {"role": "assistant", "content": "hola"}}],
        "usage": {
            "prompt_tokens": 1000,
            "completion_tokens": 500,
            "prompt_tokens_details": {"cached_tokens": 200},
        },
    }
    with respx.mock(assert_all_called=False) as mock:
        mock.post("https://api.openai.com/v1/chat/completions").mock(
            return_value=httpx.Response(200, json=body)
        )
        await llm.chat_completion(messages=[{"role": "user", "content": "x"}])
        with ai_usage(db_session, owner.account.id, "agent"):
            await llm.chat_completion(messages=[{"role": "user", "content": "x"}])
    await db_session.flush()
    rows = (
        await db_session.exec(
            select(UsageRecord).where(
                UsageRecord.account_id == owner.account.id, UsageRecord.kind == KIND_AI
            )
        )
    ).all()
    assert len(rows) == 1
    assert rows[0].category == "agent"
    assert rows[0].cost == Decimal("0.002865")


# A million fresh, a million cached, a million it writes to the cache and a
# million of answer, as each API says it.
# The agent almost always has tools, and with them it goes by the second one.
@pytest.mark.parametrize(
    ("path", "tools", "answer"),
    [
        (
            "chat/completions",
            None,
            {
                "choices": [{"message": {"role": "assistant", "content": "hola"}}],
                "usage": {
                    "prompt_tokens": 3_000_000,
                    "prompt_tokens_details": {
                        "cached_tokens": 1_000_000,
                        "cache_write_tokens": 1_000_000,
                    },
                    "completion_tokens": 1_000_000,
                },
            },
        ),
        (
            "responses",
            [{"type": "function", "function": {"name": "x", "parameters": {"type": "object"}}}],
            {
                "output": [
                    {"type": "message", "content": [{"type": "output_text", "text": "hola"}]}
                ],
                "usage": {
                    "input_tokens": 3_000_000,
                    "input_tokens_details": {
                        "cached_tokens": 1_000_000,
                        "cache_write_tokens": 1_000_000,
                    },
                    "output_tokens": 1_000_000,
                },
            },
        ),
    ],
    ids=["plain", "tools"],
)
@pytest.mark.parametrize(
    ("configured", "reported", "recorded", "cost"),
    [
        # Neither has a price: the highest one, instead of a use for free.
        ("gpt-9", "gpt-9-2027-01-01", "gpt-9", "41.25"),
        # OpenAI answers with a name we don't know: what we asked for has a price.
        ("gpt-6-luna", "gpt-6-luna-next", "gpt-6-luna", "0.735"),
    ],
)
async def test_every_model_spends_and_stops_at_the_cap(
    db_session, monkeypatch, configured, reported, recorded, cost, path, tools, answer
):
    from app.domains.usage.limits import ai_month_spend, set_limit

    owner, _, _, _ = await _seed(db_session, "-noprice")
    monkeypatch.setattr(get_settings(), "openai_agent_model", configured)
    ask = {"messages": [{"role": "user", "content": "x"}], "tools": tools}
    with (
        respx.mock(assert_all_called=False) as mock,
        ai_usage(db_session, owner.account.id, "agent"),
    ):
        route = mock.post(f"https://api.openai.com/v1/{path}").mock(
            return_value=httpx.Response(200, json={"model": reported, **answer})
        )
        await llm.chat_completion(**ask)
        await db_session.flush()
        assert await ai_month_spend(db_session, owner.account.id) == Decimal(cost)
        await set_limit(db_session, owner.account.id, "ai", 0.1)
        with pytest.raises(llm.LlmError, match="cap reached"):
            await llm.chat_completion(**ask)
    assert route.call_count == 1
    row = (
        await db_session.exec(select(UsageRecord).where(UsageRecord.account_id == owner.account.id))
    ).one()
    assert (row.model, row.pricing_type) == (recorded, "openai")


async def test_status_pricing_is_kept_once_per_message(db_session):
    owner, inbox, channel, _ = await _seed(db_session, "-status")
    contact = Contact(account_id=owner.account.id, name="Ana", phone_number="+59899123000")
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id="+59899123000"
    ).perform()
    conv = await create_conversation(db_session, contact_inbox=ci, params=ConversationBuilderParams())
    campaign = Campaign(
        display_id=1,
        account_id=owner.account.id,
        inbox_id=inbox.id,
        title="Marzo",
        message="Hola",
        campaign_type=CAMPAIGN_TYPE_ONE_OFF,
    )
    db_session.add(campaign)
    await db_session.flush()
    db_session.add(
        Message(
            account_id=owner.account.id,
            inbox_id=inbox.id,
            conversation_id=conv.id,
            message_type=MESSAGE_TYPE_OUTGOING,
            content="Hola",
            source_id="wamid.cost1",
            additional_attributes={"campaign_id": campaign.id},
        )
    )
    await db_session.flush()

    def payload(status: str) -> dict:
        return {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "WABA-USE",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {"phone_number_id": "PNUSE"},
                                "statuses": [
                                    {
                                        "id": "wamid.cost1",
                                        "status": status,
                                        "timestamp": "1763100000",
                                        "recipient_id": "59899123000",
                                        "pricing": {
                                            "billable": True,
                                            "pricing_model": "PMP",
                                            "category": "marketing",
                                            "type": "regular",
                                        },
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        }

    await process_cloud_webhook(db_session, channel=channel, inbox=inbox, payload=payload("sent"))
    await process_cloud_webhook(db_session, channel=channel, inbox=inbox, payload=payload("delivered"))
    rows = (
        await db_session.exec(
            select(UsageRecord).where(
                UsageRecord.account_id == owner.account.id, UsageRecord.kind == KIND_WHATSAPP
            )
        )
    ).all()
    assert len(rows) == 1
    assert rows[0].category == "marketing"
    assert rows[0].billable is True
    assert rows[0].campaign_id == campaign.id
    assert rows[0].inbox_id == inbox.id


async def test_month_summary_with_meta_costs_and_campaigns(client, db_session):
    owner, inbox, _, headers = await _seed(db_session, "-summary")
    campaign = Campaign(
        display_id=7,
        account_id=owner.account.id,
        inbox_id=inbox.id,
        title="Inscripciones",
        message="Hola",
        campaign_type=CAMPAIGN_TYPE_ONE_OFF,
    )
    db_session.add(campaign)
    await db_session.flush()
    from datetime import UTC, datetime

    for i in range(3):
        db_session.add(
            UsageRecord(
                account_id=owner.account.id,
                kind=KIND_WHATSAPP,
                occurred_at=datetime(2026, 11, 5, tzinfo=UTC),
                inbox_id=inbox.id,
                campaign_id=campaign.id,
                category="marketing",
                pricing_type="regular",
                billable=True,
                source_id=f"wamid.sum{i}",
            )
        )
    with ai_usage(db_session, owner.account.id, "help_center"):
        from app.domains.usage.ai import record_ai_call

        record_ai_call("text-embedding-3-small", {"prompt_tokens": 1_000_000})
    await db_session.flush()
    ai_row = (
        await db_session.exec(
            select(UsageRecord).where(
                UsageRecord.account_id == owner.account.id, UsageRecord.kind == KIND_AI
            )
        )
    ).one()
    ai_row.occurred_at = datetime(2026, 11, 5, tzinfo=UTC)
    db_session.add(ai_row)
    await db_session.flush()

    analytics = {
        "currency": "USD",
        "pricing_analytics": {
            "data": [
                {
                    "data_points": [
                        {
                            "start": 1793836800,  # 2026-11-05 UTC
                            "end": 1793923200,
                            "country": "UY",
                            "pricing_type": "REGULAR",
                            "pricing_category": "MARKETING",
                            "volume": 10,
                            "cost": 0.8,
                        },
                        {
                            "start": 1793836800,
                            "end": 1793923200,
                            "country": "UY",
                            "pricing_type": "FREE_CUSTOMER_SERVICE",
                            "pricing_category": "SERVICE",
                            "volume": 40,
                            "cost": 0,
                        },
                    ]
                }
            ]
        },
    }
    base = f"/api/v1/accounts/{owner.account.id}/usage"
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(f"{GRAPH}/WABA-USE").mock(return_value=httpx.Response(200, json=analytics))
        resp = await client.post(f"{base}/whatsapp/sync", params={"month": "2026-11"}, headers=headers)
        assert resp.status_code == 200, resp.text
        fields = route.calls.last.request.url.params["fields"]
        assert "pricing_analytics" in fields and "59899000111" in fields
        # Syncing again doesn't double the figures.
        await client.post(f"{base}/whatsapp/sync", params={"month": "2026-11"}, headers=headers)

    body = (await client.get(base, params={"month": "2026-11"}, headers=headers)).json()
    wa = body["whatsapp"]
    assert wa["currency"] == "USD"
    assert wa["total_cost"] == 0.8
    assert wa["messages"] == 50
    assert wa["billable_messages"] == 10
    assert wa["by_inbox"][0]["name"] == "WA Ventas"
    assert wa["by_category"][0] == {"category": "MARKETING", "volume": 10, "cost": 0.8}
    # 3 marketing messages at 0.08 each (Meta's average for the month).
    assert body["campaigns"] == [
        {
            "campaign_id": 7,
            "title": "Inscripciones",
            "inbox_id": inbox.id,
            "messages": 3,
            "billable_messages": 3,
            "estimated_cost": 0.24,
            "complete": True,
        }
    ]
    assert body["ai"]["total_cost"] == 0.02
    assert body["ai"]["items"][0]["purpose"] == "help_center"

    bad = await client.get(base, params={"month": "noviembre"}, headers=headers)
    assert bad.status_code == 422


async def _spend_whatsapp(db_session, owner, inbox, cost: str) -> None:
    from datetime import UTC, datetime

    from app.domains.usage.models import WhatsappCostDay

    db_session.add(
        WhatsappCostDay(
            account_id=owner.account.id,
            inbox_id=inbox.id,
            day=datetime.now(UTC).date(),
            pricing_category="MARKETING",
            pricing_type="REGULAR",
            country="UY",
            volume=100,
            cost=Decimal(cost),
            currency="USD",
            synced_at=datetime.now(UTC),
        )
    )
    await db_session.flush()


async def test_limits_endpoint_and_template_stops_at_the_cap(client, db_session):
    owner, inbox, channel, headers = await _seed(db_session, "-cap")
    base = f"/api/v1/accounts/{owner.account.id}/usage/limits"
    await _spend_whatsapp(db_session, owner, inbox, "9.50")

    resp = await client.put(f"{base}/whatsapp", json={"monthly_limit": 10}, headers=headers)
    assert resp.status_code == 200, resp.text
    wa = next(x for x in resp.json()["limits"] if x["kind"] == "whatsapp")
    assert wa == {
        "kind": "whatsapp",
        "monthly_limit": 10.0,
        "spent": 9.5,
        "percent": 95.0,
        "reached": False,
    }
    assert (await client.put(f"{base}/sms", json={"monthly_limit": 1}, headers=headers)).status_code == 404
    assert (await client.put(f"{base}/ai", json={"monthly_limit": -1}, headers=headers)).status_code == 422

    # Lower the cap under what was spent: the next template doesn't go out.
    await client.put(f"{base}/whatsapp", json={"monthly_limit": 5}, headers=headers)
    channel.message_templates = [
        {
            "name": "promo",
            "language": "es",
            "status": "APPROVED",
            "category": "MARKETING",
            "components": [{"type": "BODY", "text": "Hola"}],
        }
    ]
    db_session.add(channel)
    contact = Contact(account_id=owner.account.id, name="Ana", phone_number="+59899555000")
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id="+59899555000"
    ).perform()
    conv = await create_conversation(db_session, contact_inbox=ci, params=ConversationBuilderParams())
    from app.domains.conversations.models import MESSAGE_STATUS_FAILED
    from app.domains.conversations.service import MessageBuilderParams, create_message

    with respx.mock(assert_all_called=False) as mock:
        send = mock.post(url__regex=r"https://graph\.facebook\.com/.*/messages").mock(
            return_value=httpx.Response(200, json={"messages": [{"id": "wamid.x"}]})
        )
        msg = await create_message(
            db_session,
            conversation=conv,
            params=MessageBuilderParams(
                content="Hola",
                message_type="outgoing",
                template_params={"name": "promo", "language": "es", "processed_params": {}},
            ),
            user_id=owner.user.id,
        )
    assert not send.called
    assert msg.status == MESSAGE_STATUS_FAILED
    assert "tope mensual" in msg.content_attributes["external_error"]


async def test_only_the_replies_meta_charges_stop_at_the_cap(db_session):
    from datetime import UTC, datetime, timedelta

    from app.domains.conversations.models import MESSAGE_STATUS_FAILED
    from app.domains.conversations.service import MessageBuilderParams, create_message
    from app.domains.usage.limits import set_limit

    owner, inbox, _, _ = await _seed(db_session, "-capreply")
    await _spend_whatsapp(db_session, owner, inbox, "9.50")
    await set_limit(db_session, owner.account.id, "whatsapp", 5)
    contact = Contact(account_id=owner.account.id, name="Ana", phone_number="+59899555001")
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id="+59899555001"
    ).perform()
    conv = await create_conversation(db_session, contact_inbox=ci, params=ConversationBuilderParams())
    now = datetime.now(UTC)

    async def _reply(wamid: str) -> Message:
        with respx.mock(assert_all_called=False) as mock:
            mock.post(url__regex=r"https://graph\.facebook\.com/.*/messages").mock(
                return_value=httpx.Response(200, json={"messages": [{"id": wamid}]})
            )
            return await create_message(
                db_session,
                conversation=conv,
                params=MessageBuilderParams(content="Hola", message_type="outgoing"),
                user_id=owner.user.id,
            )

    async def _priced(wamid: str, category: str, pricing_type: str, when: datetime) -> None:
        db_session.add(
            UsageRecord(
                account_id=owner.account.id,
                kind=KIND_WHATSAPP,
                occurred_at=when,
                inbox_id=inbox.id,
                category=category,
                pricing_type=pricing_type,
                source_id=wamid,
            )
        )
        await db_session.flush()

    # One of the number's free replies of the month.
    free = await _reply("wamid.free")
    assert free.source_id == "wamid.free"
    await _priced("wamid.free", "service", "free_customer_service", now - timedelta(seconds=3))
    assert (await _reply("wamid.free2")).source_id == "wamid.free2"

    # They ran out: Meta charges from here on.
    await _priced("wamid.other", "service", "regular", now - timedelta(seconds=2))
    stopped = await _reply("wamid.no")
    assert (stopped.status, stopped.source_id) == (MESSAGE_STATUS_FAILED, None)
    assert "tope mensual" in stopped.content_attributes["external_error"]

    # Not with somebody who has just come from an ad, nor in the free
    # days that reply opens.
    conv.ad_source, conv.ad_captured_at = "ad", now
    await db_session.flush()
    assert (await _reply("wamid.ad")).source_id == "wamid.ad"
    conv.ad_captured_at = now - timedelta(days=3)
    await db_session.flush()
    assert (await _reply("wamid.no2")).status == MESSAGE_STATUS_FAILED
    await _priced("wamid.ad", "referral_conversion", "free_entry_point", now)
    assert (await _reply("wamid.ad2")).source_id == "wamid.ad2"

    # Without a cap everything goes out.
    await _priced("wamid.ad2", "service", "regular", now + timedelta(seconds=1))
    assert (await _reply("wamid.no3")).status == MESSAGE_STATUS_FAILED
    await set_limit(db_session, owner.account.id, "whatsapp", None)
    assert (await _reply("wamid.paid")).source_id == "wamid.paid"


async def test_ai_stops_at_the_cap(db_session):
    from app.domains.usage.ai import record_ai_call
    from app.domains.usage.limits import set_limit

    owner, _, _, _ = await _seed(db_session, "-aicap")
    with ai_usage(db_session, owner.account.id, "agent"):
        record_ai_call("gpt-4o", {"prompt_tokens": 1_000_000})  # USD 2.50
    await db_session.flush()
    await set_limit(db_session, owner.account.id, "ai", 2)
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post("https://api.openai.com/v1/chat/completions")
        with ai_usage(db_session, owner.account.id, "agent"), pytest.raises(llm.LlmError):
            await llm.chat_completion(messages=[{"role": "user", "content": "x"}])
        assert not route.called


async def test_admins_are_told_once_per_level(db_session):
    from app.domains.notifications.models import NOTIFICATION_TYPE_USAGE_LIMIT, Notification
    from app.domains.usage.limits import notify_limits, set_limit

    owner, inbox, _, _ = await _seed(db_session, "-alert")
    await set_limit(db_session, owner.account.id, "whatsapp", 10)
    await _spend_whatsapp(db_session, owner, inbox, "8.20")
    first = await notify_limits(db_session)
    again = await notify_limits(db_session)
    rows = (
        await db_session.exec(
            select(Notification).where(
                Notification.account_id == owner.account.id,
                Notification.notification_type == NOTIFICATION_TYPE_USAGE_LIMIT,
            )
        )
    ).all()
    assert len(first) == 1
    assert again == []
    assert rows[0].meta["level"] == 80


async def test_deep_breakdown_whatsapp_templates_service_and_previous_month(client, db_session):
    from datetime import UTC, date, datetime

    from app.domains.decisions.models import DecisionSettings
    from app.domains.usage.models import WhatsappCostDay

    owner, inbox, channel, headers = await _seed(db_session, "-deep")
    contact = Contact(account_id=owner.account.id, name="Sol", phone_number="+59899111222")
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id="+59899111222"
    ).perform()
    conv = await create_conversation(db_session, contact_inbox=ci, params=ConversationBuilderParams())

    # 1) Template recorded via status webhook (stores template_name on UsageRecord)
    db_session.add(
        Message(
            account_id=owner.account.id,
            inbox_id=inbox.id,
            conversation_id=conv.id,
            message_type=MESSAGE_TYPE_OUTGOING,
            content="Promo cursos",
            source_id="wamid.tpl.new",
            additional_attributes={"template_params": {"name": "promo_verano", "language": "es"}},
        )
    )
    # 2) Historical UsageRecord without template_name, resolved via Message fallback
    db_session.add(
        Message(
            account_id=owner.account.id,
            inbox_id=inbox.id,
            conversation_id=conv.id,
            message_type=MESSAGE_TYPE_OUTGOING,
            content="Recordatorio",
            source_id="wamid.tpl.old",
            additional_attributes={"template_params": {"name": "aviso_cita", "language": "es"}},
        )
    )
    await db_session.flush()

    webhook_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "WABA-USE",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": "PNUSE"},
                            "statuses": [
                                {
                                    "id": "wamid.tpl.new",
                                    "status": "delivered",
                                    "timestamp": str(
                                        int(datetime(2026, 11, 10, 12, tzinfo=UTC).timestamp())
                                    ),
                                    "recipient_id": "59899111222",
                                    "pricing": {
                                        "billable": True,
                                        "pricing_model": "PMP",
                                        "category": "marketing",
                                        "type": "regular",
                                    },
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    await process_cloud_webhook(db_session, channel=channel, inbox=inbox, payload=webhook_payload)
    db_session.add(
        UsageRecord(
            account_id=owner.account.id,
            kind=KIND_WHATSAPP,
            occurred_at=datetime(2026, 11, 12, tzinfo=UTC),
            inbox_id=inbox.id,
            category="utility",
            pricing_type="regular",
            billable=True,
            source_id="wamid.tpl.old",
        )
    )

    # Meta daily figures for November 2026 + October 2026 (previous month)
    now = datetime.now(UTC)
    for row in (
        WhatsappCostDay(
            account_id=owner.account.id,
            inbox_id=inbox.id,
            day=date(2026, 10, 15),
            pricing_category="MARKETING",
            pricing_type="REGULAR",
            country="UY",
            volume=5,
            cost=Decimal("0.40"),
            currency="USD",
            synced_at=now,
        ),
        WhatsappCostDay(
            account_id=owner.account.id,
            inbox_id=inbox.id,
            day=date(2026, 11, 10),
            pricing_category="MARKETING",
            pricing_type="REGULAR",
            country="UY",
            volume=10,
            cost=Decimal("0.80"),
            currency="USD",
            synced_at=now,
        ),
        WhatsappCostDay(
            account_id=owner.account.id,
            inbox_id=inbox.id,
            day=date(2026, 11, 12),
            pricing_category="UTILITY",
            pricing_type="REGULAR",
            country="UY",
            volume=4,
            cost=Decimal("0.12"),
            currency="USD",
            synced_at=now,
        ),
        WhatsappCostDay(
            account_id=owner.account.id,
            inbox_id=inbox.id,
            day=date(2026, 11, 12),
            pricing_category="SERVICE",
            pricing_type="FREE_CUSTOMER_SERVICE",
            country="UY",
            volume=35,
            cost=Decimal("0"),
            currency="USD",
            synced_at=now,
        ),
    ):
        db_session.add(row)

    # Previous-month AI spend + enabled F10 classification with 0 calls in November
    db_session.add(
        UsageRecord(
            account_id=owner.account.id,
            kind=KIND_AI,
            occurred_at=datetime(2026, 10, 20, tzinfo=UTC),
            category="agent",
            pricing_type="openai",
            model="gpt-5.4-mini",
            input_tokens=100_000,
            output_tokens=10_000,
            cost=Decimal("0.12"),
            currency="USD",
        )
    )
    db_session.add(DecisionSettings(account_id=owner.account.id, enabled=True, provider="local"))
    await db_session.flush()

    resp = await client.get(
        f"/api/v1/accounts/{owner.account.id}/usage",
        params={"month": "2026-11"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    wa = body["whatsapp"]
    assert wa["by_inbox"][0]["phone_number"] == "+59899000111"
    assert wa["service_messages"] == {
        "volume": 35,
        "billable_volume": 0,
        "free_volume": 35,
        "cost": 0.0,
    }
    assert {r["pricing_type"]: r["volume"] for r in wa["by_pricing_type"]} == {
        "REGULAR": 14,
        "FREE_CUSTOMER_SERVICE": 35,
    }
    assert wa["by_template"] == [
        {
            "template_name": "promo_verano",
            "category": "MARKETING",
            "messages": 1,
            "billable_messages": 1,
            "estimated_cost": 0.08,
            "complete": True,
        },
        {
            "template_name": "aviso_cita",
            "category": "UTILITY",
            "messages": 1,
            "billable_messages": 1,
            "estimated_cost": 0.03,
            "complete": True,
        },
    ]

    # Previous month totals (2026-10)
    prev = body["previous_month"]
    assert prev["month"] == "2026-10"
    assert prev["whatsapp"]["total_cost"] == 0.4
    assert prev["ai"]["total_cost"] == 0.12

    # F10 classification surfaces in by_purpose even with 0 calls in the month
    assert any(p["purpose"] == "decisions" and p["requests"] == 0 for p in body["ai"]["by_purpose"])


async def test_new_ai_usages_free_llm_media_voice_and_transcription_are_counted(
    client, db_session, monkeypatch
):
    from app.core import local_llm, media_ai
    from app.core.config import get_settings
    from app.domains.calls import voice as calls_voice
    from app.domains.calls.models import Call
    from app.domains.conversations import transcription as conv_tr
    from app.domains.conversations.models import FILE_TYPE_AUDIO, Attachment

    owner, inbox, _, headers = await _seed(db_session, "-allai")
    settings = get_settings()
    monkeypatch.setattr(settings, "local_llm_url", "https://api.groq.com/openai")
    monkeypatch.setattr(settings, "local_llm_api_key", "groq-key")
    monkeypatch.setattr(settings, "local_llm_model", "openai/gpt-oss-20b")

    # 1) Free hosted LLM (Groq) + media_ai audio transcription inside ai_usage
    with respx.mock(assert_all_called=False) as mock:
        mock.post("https://api.groq.com/openai/v1/chat/completions").mock(
            return_value=httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": '{"sabe": false}'}}],
                    "usage": {"prompt_tokens": 640, "completion_tokens": 18},
                },
            )
        )
        mock.post("https://api.groq.com/openai/v1/audio/transcriptions").mock(
            return_value=httpx.Response(200, json={"text": "cómo cargo un contacto"})
        )
        with ai_usage(db_session, owner.account.id, "help_assistant"):
            await media_ai.transcribe(b"OggS-audio", "audio/ogg")
            await local_llm.chat(
                [{"role": "user", "content": "hola"}],
                max_tokens=50,
            )

    # 2) Voice-note transcription F8 (faster-whisper local, $0 + audio_seconds)
    contact = Contact(account_id=owner.account.id, name="Luis", phone_number="+59899333444")
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id="+59899333444"
    ).perform()
    conv = await create_conversation(db_session, contact_inbox=ci, params=ConversationBuilderParams())
    msg = Message(
        account_id=owner.account.id,
        inbox_id=inbox.id,
        conversation_id=conv.id,
        message_type=MESSAGE_TYPE_OUTGOING,
        content="",
    )
    db_session.add(msg)
    await db_session.flush()
    att = Attachment(
        account_id=owner.account.id,
        message_id=msg.id,
        file_type=FILE_TYPE_AUDIO,
        external_url="https://files.test/nota.ogg",
    )
    db_session.add(att)
    await db_session.flush()
    await conv_tr.save_transcript(
        db_session,
        att,
        text="Hola equipo, necesito presupuesto",
        language="es",
        seconds=42.4,
        model="large-v3-turbo",
    )
    # Re-saving is idempotent on uniq_usage_records_source
    await conv_tr.save_transcript(
        db_session,
        att,
        text="Hola equipo, necesito presupuesto",
        language="es",
        seconds=42.4,
        model="large-v3-turbo",
    )

    # 3) Gemini Live voice call (priced + audio_seconds)
    call = Call(
        account_id=owner.account.id,
        inbox_id=inbox.id,
        conversation_id=conv.id,
        contact_id=contact.id,
        provider_call_id="wacid.gemini.1",
        from_number="59899333444",
        to_number="59899000111",
    )
    db_session.add(call)
    await db_session.flush()
    await calls_voice.ai_call_over(
        db_session,
        provider_call_id=call.provider_call_id,
        model="models/gemini-3.8-live",
        usage={
            "input_tokens": 2_000,
            "output_tokens": 1_000,
            "cached_tokens": 0,
            "input_audio_tokens": 1_800,
            "output_audio_tokens": 900,
            "audio_seconds": 75,
        },
        segments=[{"speaker": "business", "text": "Hola"}],
    )
    await db_session.flush()

    resp = await client.get(
        f"/api/v1/accounts/{owner.account.id}/usage",
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    ai = resp.json()["ai"]
    assert ai["requests"] == 4
    assert ai["audio_seconds"] == 42 + 75
    assert len(ai["by_day"]) == 1 and ai["by_day"][0]["requests"] == 4

    by_purpose = {r["purpose"]: r for r in ai["by_purpose"]}
    assert by_purpose["help_assistant"]["requests"] == 2
    assert by_purpose["help_assistant"]["input_tokens"] == 640
    assert by_purpose["help_assistant"]["cost"] == 0.0
    assert by_purpose["voice_transcription"]["requests"] == 1
    assert by_purpose["voice_transcription"]["audio_seconds"] == 42
    assert by_purpose["voice_transcription"]["cost"] == 0.0
    assert by_purpose["voice_call"]["requests"] == 1
    assert by_purpose["voice_call"]["audio_seconds"] == 75
    assert by_purpose["voice_call"]["cost"] > 0

    by_provider = {r["provider"]: r for r in ai["by_provider"]}
    assert set(by_provider) == {"gemini", "groq_nvidia", "local"}
    assert "openai/gpt-oss-20b" in by_provider["groq_nvidia"]["models"]
    assert "whisper-large-v3-turbo" in by_provider["groq_nvidia"]["models"]
    assert by_provider["groq_nvidia"]["cost"] == 0.0
    assert by_provider["local"]["models"] == ["large-v3-turbo"]
    assert by_provider["gemini"]["models"] == ["gemini-3.8-live"]


async def test_usage_limit_mail_and_push_point_to_new_costs_route(db_session):
    import json

    from app.domains.notifications.mailer import build_notification_email
    from app.domains.notifications.models import Notification
    from app.domains.notifications.push import _push_payload
    from app.domains.usage.limits import notify_limits, set_limit

    owner, inbox, _, _ = await _seed(db_session, "-route")
    await set_limit(db_session, owner.account.id, "whatsapp", 10)
    await _spend_whatsapp(db_session, owner, inbox, "8.50")
    ids = await notify_limits(db_session)
    assert len(ids) == 1
    notif = await db_session.get(Notification, ids[0])
    assert notif is not None

    mail = build_notification_email(notification=notif, user=owner.user, conversation=None)
    assert f"/accounts/{owner.account.id}/costs" in mail.get_body(("plain",)).get_content()
    assert "/publications/analytics/costs" not in mail.get_body(("plain",)).get_content()

    push = json.loads(_push_payload(notification=notif, conversation=None))
    assert push["url"].endswith(f"/accounts/{owner.account.id}/costs")
