"""F18 — the nightly forecasts and what the panel gets.

The model itself runs in another environment; here a fake runner stands in
for it, so these tests check what is sent, how it is tested against the
baseline (the same week before) and what the API shows.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder
from app.domains.conversations.models import Conversation
from app.domains.conversations.service import ConversationBuilderParams, create_conversation
from app.domains.forecasts.models import (
    METRIC_CONVERSATIONS_DAILY,
    METRIC_CONVERSATIONS_HOURLY,
    STATUS_LOW_VOLUME,
    STATUS_NOT_ENOUGH_HISTORY,
    STATUS_READY,
    Forecast,
)
from app.domains.forecasts.runner import ForecastUnavailable
from app.domains.forecasts.service import compute_all
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.publishing.models import ChannelMetricSnapshot, PublishingChannel
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.main import app

pytestmark = pytest.mark.integration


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
def model_installed(monkeypatch):
    monkeypatch.setattr(get_settings(), "forecast_python", "/opt/forecast/bin/python")


async def _seed(db_session, suffix: str):
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@forecast.example.com",
            account_name=f"FC{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    headers, new_tokens = create_new_auth_token(user_tokens=owner.user.tokens, uid=owner.user.uid)
    owner.user.tokens = new_tokens
    db_session.add(owner.user)
    await db_session.flush()
    inbox = (
        await InboxBuilder(
            db_session,
            InboxBuilderParams(
                account=owner.account,
                name="API",
                channel_type="api",
                channel_params={"webhook_url": "https://x.example.com"},
            ),
        ).perform()
    ).inbox
    contact = Contact(account_id=owner.account.id, name="X")
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id=f"src-{suffix}"
    ).perform()
    await db_session.refresh(ci, ["inbox"])
    return owner, headers.as_response_headers(), ci


async def _customer_writes(db_session, conv, at: datetime) -> None:
    """What the forecasts count: a message from the customer."""
    from app.domains.conversations.models import MESSAGE_TYPE_INCOMING, Message

    message = Message(
        account_id=conv.account_id,
        inbox_id=conv.inbox_id,
        conversation_id=conv.id,
        message_type=MESSAGE_TYPE_INCOMING,
        content="hola",
    )
    message.created_at = at
    db_session.add(message)


async def _conversations(db_session, ci, today: datetime, per_day: dict[int, int]) -> None:
    """``per_day[k]`` conversations ``k`` days before ``today`` (at noon UTC),
    each with the customer's first message."""
    for days_ago, count in per_day.items():
        for i in range(count):
            conv = await create_conversation(
                db_session, contact_inbox=ci, params=ConversationBuilderParams()
            )
            conv.created_at = today - timedelta(days=days_ago) + timedelta(minutes=i)
            db_session.add(conv)
            await _customer_writes(db_session, conv, conv.created_at)
    await db_session.flush()


def _today_noon() -> datetime:
    now = datetime.now(UTC)
    return now.replace(hour=12, minute=0, second=0, microsecond=0)


class _FakeModel:
    """Predicts 2 a day for everything and remembers what it was asked."""

    def __init__(self, level: float = 2.0) -> None:
        self.level = level
        self.asked: list[dict[str, Any]] = []

    async def __call__(self, series: list[dict[str, Any]]) -> dict[str, dict[str, list[float]]]:
        self.asked.extend(series)
        return {
            s["id"]: {
                "p10": [self.level - 1] * s["horizon"],
                "p50": [self.level] * s["horizon"],
                "p90": [self.level + 1] * s["horizon"],
            }
            for s in series
        }


async def _rows(db_session, account_id: int) -> dict[str, Forecast]:
    rows = (await db_session.exec(select(Forecast).where(Forecast.account_id == account_id))).all()
    return {r.metric: r for r in rows}


async def test_five_weeks_of_history_give_a_daily_forecast(db_session):
    owner, _headers, ci = await _seed(db_session, "-ok")
    today = _today_noon()
    # Two a day for five weeks, with a spike in the week the baseline
    # repeats: the model (steady 2) beats repeating that week.
    per_day = {d: 2 for d in range(1, 36)}
    per_day[17] = 8
    await _conversations(db_session, ci, today, per_day)

    model = _FakeModel()
    summary = await compute_all(db_session, account_ids=[owner.account.id], runner=model)
    assert summary["accounts"] == 1

    key = f"{owner.account.id}:{METRIC_CONVERSATIONS_DAILY}:"
    asked = {s["id"]: s for s in model.asked}
    assert set(asked) == {f"{key}:next", f"{key}:test21"}
    assert len(asked[f"{key}:next"]["values"]) == 35
    # Today and the 14 days after it; each test looks 14 days ahead.
    assert asked[f"{key}:next"]["horizon"] == 15
    assert asked[f"{key}:test21"]["horizon"] == 14
    assert asked[f"{key}:test21"]["values"] == asked[f"{key}:next"]["values"][:21]

    rows = await _rows(db_session, owner.account.id)
    daily = rows[METRIC_CONVERSATIONS_DAILY]
    assert daily.status == STATUS_READY
    assert daily.model_error == 0 and daily.baseline_error and daily.baseline_error > 0
    assert len(daily.points) == 15
    midnight = today.replace(hour=0)
    assert daily.points[0] == {"t": int(midnight.timestamp()), "p10": 1.0, "p50": 2.0, "p90": 3.0}
    # ~2 a day is too few for an hourly forecast: not asked, said why.
    assert rows[METRIC_CONVERSATIONS_HOURLY].status == STATUS_LOW_VOLUME


async def test_three_weeks_are_not_enough(db_session):
    owner, _headers, ci = await _seed(db_session, "-short")
    await _conversations(db_session, ci, _today_noon(), {d: 3 for d in range(1, 22)})
    model = _FakeModel()
    await compute_all(db_session, account_ids=[owner.account.id], runner=model)
    assert model.asked == []
    rows = await _rows(db_session, owner.account.id)
    assert rows[METRIC_CONVERSATIONS_DAILY].status == STATUS_NOT_ENOUGH_HISTORY
    assert rows[METRIC_CONVERSATIONS_DAILY].history_points == 21


async def test_busy_accounts_get_hours_too(db_session):
    owner, _headers, ci = await _seed(db_session, "-busy")
    await _conversations(db_session, ci, _today_noon(), {d: 6 for d in range(1, 30)})
    model = _FakeModel()
    await compute_all(db_session, account_ids=[owner.account.id], runner=model)
    hourly = [s for s in model.asked if METRIC_CONVERSATIONS_HOURLY in s["id"]]
    nxt = next(s for s in hourly if s["id"].endswith(":next"))
    assert len(nxt["values"]) == 29 * 24 and nxt["horizon"] == 168
    # Noon UTC: the 12th hour of each day holds the six.
    assert nxt["values"][12] == 6 and sum(nxt["values"]) == 29 * 6
    rows = await _rows(db_session, owner.account.id)
    assert len(rows[METRIC_CONVERSATIONS_HOURLY].points) == 168


async def test_a_model_failure_keeps_the_last_forecast(db_session):
    owner, _headers, ci = await _seed(db_session, "-fail")
    account_id = owner.account.id  # the rollback below expires the objects
    per_day = {d: 2 for d in range(1, 36)}
    per_day[17] = 8
    await _conversations(db_session, ci, _today_noon(), per_day)
    await compute_all(db_session, account_ids=[account_id], runner=_FakeModel())

    async def broken(_series):
        raise ForecastUnavailable("the model failed")

    summary = await compute_all(db_session, account_ids=[account_id], runner=broken)
    assert summary["error"] == "the model failed"
    rows = await _rows(db_session, account_id)
    assert rows[METRIC_CONVERSATIONS_DAILY].status == STATUS_READY


async def test_the_panel_reads_them(client, db_session, model_installed):
    owner, headers, ci = await _seed(db_session, "-api")
    per_day = {d: 2 for d in range(1, 36)}
    per_day[17] = 8
    await _conversations(db_session, ci, _today_noon(), per_day)
    await compute_all(db_session, account_ids=[owner.account.id], runner=_FakeModel())

    resp = await client.get(f"/api/v1/accounts/{owner.account.id}/forecasts", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["enabled"] is True
    daily = body["forecasts"][METRIC_CONVERSATIONS_DAILY]
    assert daily["status"] == STATUS_READY and daily["step"] == "day"
    assert len(daily["points"]) == 15 and daily["points"][0]["p50"] == 2.0
    # What the band counts, for the chart under it: 92 days up to today.
    actual = {a["date"]: a["value"] for a in daily["actual"]}
    assert len(actual) == 92
    assert sorted(actual.values())[-1] == 8 and list(actual.values())[-1] == 0
    assert body["forecasts"][METRIC_CONVERSATIONS_HOURLY]["points"] == []


async def test_without_the_model_the_panel_shows_only_the_past(client, db_session):
    owner, headers, _ci = await _seed(db_session, "-off")
    resp = await client.get(f"/api/v1/accounts/{owner.account.id}/forecasts", headers=headers)
    assert resp.json() == {"enabled": False, "forecasts": {}, "channels": {}, "spend": {}}


async def test_without_a_zone_the_days_are_the_installations(db_session, monkeypatch):
    # The account set none and its inbox is on UTC (like CTC): Uruguay's days.
    monkeypatch.setattr(get_settings(), "forecast_default_timezone", "America/Montevideo")
    owner, _headers, ci = await _seed(db_session, "-zone")
    per_day = {d: 2 for d in range(1, 36)}
    per_day[17] = 8
    await _conversations(db_session, ci, _today_noon(), per_day)
    await compute_all(db_session, account_ids=[owner.account.id], runner=_FakeModel())
    daily = (await _rows(db_session, owner.account.id))[METRIC_CONVERSATIONS_DAILY]
    assert daily.timezone == "America/Montevideo"
    first = datetime.fromtimestamp(daily.points[0]["t"], ZoneInfo("America/Montevideo"))
    assert (first.hour, first.minute) == (0, 0)


# --- Social network channels and accuracy -----------------------------------


async def _channel_with_days(
    db_session, account_id: int, days: int, today: date, network: str = "instagram"
):
    channel = PublishingChannel(
        account_id=account_id,
        network=network,
        name="Mi Instagram",
        external_id="1789",
        credentials={"access_token": "LONG"},
    )
    db_session.add(channel)
    await db_session.flush()
    for d in range(2, days + 2):
        db_session.add(
            ChannelMetricSnapshot(
                account_id=account_id,
                channel_id=channel.id,
                network=network,
                date=today - timedelta(days=d),
                # Reach every day; a spike in the week the baseline repeats.
                metrics={"reach": 60 if d == 20 else 30, "views": 50, "followers": 900},
            )
        )
    await db_session.flush()
    return channel


async def test_a_channel_gets_its_reach_and_views_predicted(client, db_session, model_installed):
    owner, headers, _ci = await _seed(db_session, "-ig")
    account_id = owner.account.id
    today = datetime.now(UTC).date()
    channel = await _channel_with_days(db_session, account_id, 35, today)

    # Predicts a steady 30 a day.
    model = _FakeModel(30.0)
    await compute_all(db_session, account_ids=[account_id], runner=model)
    asked = {s["id"]: s for s in model.asked}
    reach = asked[f"{account_id}:channel_reach:{channel.id}:next"]
    # Known up to two days ago; predicted from yesterday to 14 days ahead.
    assert len(reach["values"]) == 35 and reach["horizon"] == 16
    # Followers are a level, not a daily figure: not predicted.
    assert not any("followers" in key for key in asked)

    body = (await client.get(f"/api/v1/accounts/{account_id}/forecasts", headers=headers)).json()
    figures = body["channels"][str(channel.id)]
    assert set(figures) == {"reach", "views"}
    assert figures["reach"]["status"] == STATUS_READY
    # Views were steady at 50: repeating the week before is perfect, so the
    # forecast (30 a day) is not shown.
    assert figures["views"]["status"] == "baseline_better"
    assert figures["views"]["points"] == []
    # From yesterday on: the network hasn't reported it yet.
    first = figures["reach"]["points"][0]["t"]
    yesterday = today - timedelta(days=1)
    assert first == int(datetime.combine(yesterday, datetime.min.time(), UTC).timestamp())
    # A day of conversations isn't in the way.
    assert METRIC_CONVERSATIONS_DAILY not in body["forecasts"]


async def test_nothing_is_predicted_from_youtubes_figures(db_session):
    owner, _headers, _ci = await _seed(db_session, "-yt")
    account_id = owner.account.id
    today = datetime.now(UTC).date()
    await _channel_with_days(db_session, account_id, 35, today, network="youtube")
    model = _FakeModel(30.0)
    await compute_all(db_session, account_ids=[account_id], runner=model)
    assert model.asked == []
    assert await _rows(db_session, account_id) == {}


async def test_the_forecasts_keep_score(db_session):
    owner, _headers, ci = await _seed(db_session, "-score")
    account_id = owner.account.id
    today = _today_noon()
    await _conversations(db_session, ci, today, {d: 2 for d in range(1, 40)})

    # Three nights: the first two write down their tomorrow, and by the
    # third both days are known.
    for days_before in (3, 2, 0):
        await compute_all(
            db_session,
            account_ids=[account_id],
            runner=_FakeModel(),
            now=today - timedelta(days=days_before),
        )
    daily = (await _rows(db_session, account_id))[METRIC_CONVERSATIONS_DAILY]
    two_ago = (today - timedelta(days=2)).date().isoformat()
    assert two_ago in daily.track and daily.track[two_ago]["p50"] == 2.0
    # 2 a day, predicted 2 (band 1 to 3): both known days inside, no error.
    assert daily.accuracy == {"days": 2, "in_band": 2, "model_error": 0.0, "baseline_error": 0.0}


async def test_a_channel_that_stopped_reporting_is_not_predicted(db_session):
    owner, _headers, _ci = await _seed(db_session, "-silent")
    account_id = owner.account.id
    today = datetime.now(UTC).date()
    # 35 days of figures, the last one 8 days ago: the channel was
    # disconnected, so the days since are not known.
    channel = await _channel_with_days(db_session, account_id, 35, today - timedelta(days=6))
    model = _FakeModel(30.0)
    await compute_all(db_session, account_ids=[account_id], runner=model)
    assert not any(f":{channel.id}:" in s["id"] for s in model.asked)
    rows = (
        await db_session.exec(
            select(Forecast).where(
                Forecast.account_id == account_id, Forecast.subject == str(channel.id)
            )
        )
    ).all()
    assert {r.metric: r.status for r in rows} == {
        "channel_reach": "no_recent_data",
        "channel_views": "no_recent_data",
    }
    # The history stops at its last real day.
    assert all(r.history_points == 35 for r in rows)


# --- Spend (F6) to the end of the month ---------------------------------------


async def test_ai_spend_is_projected_to_the_end_of_the_month(client, db_session, model_installed):
    from decimal import Decimal

    from app.domains.forecasts.service import month_end
    from app.domains.usage.limits import set_limit
    from app.domains.usage.models import UsageRecord, WhatsappCostDay

    owner, headers, _ci = await _seed(db_session, "-spend")
    account_id = owner.account.id
    now = datetime.now(UTC)
    today = now.date()
    # Half a dollar of AI a day for five weeks (a dollar in the week the
    # baseline repeats), and a cent spent today.
    for d in range(1, 36):
        db_session.add(
            UsageRecord(
                account_id=account_id,
                kind="ai",
                occurred_at=now - timedelta(days=d),
                cost=Decimal("1.0" if d == 17 else "0.5"),
                currency="USD",
                source_id=f"ai-{d}",
            )
        )
    db_session.add(
        UsageRecord(
            account_id=account_id,
            kind="ai",
            occurred_at=now,
            cost=Decimal("0.01"),
            currency="USD",
            source_id="ai-today",
        )
    )
    # WhatsApp as Meta reports it: up to three days ago.
    for d in range(3, 38):
        db_session.add(
            WhatsappCostDay(
                account_id=account_id,
                inbox_id=1,
                day=today - timedelta(days=d),
                pricing_category="MARKETING",
                pricing_type="REGULAR",
                country="UY",
                volume=10,
                cost=Decimal("2.0" if d == 19 else "1.2"),
                currency="USD",
                synced_at=now,
            )
        )
    await db_session.flush()
    days_left = (month_end(today) - today).days
    # What this month already spent (the Costs page's figure): today's cent
    # and the seeded days that fall in this month.
    month_start = today.replace(day=1)
    spent = 0.01 + sum(
        1.0 if d == 17 else 0.5
        for d in range(1, 36)
        if (now - timedelta(days=d)).date() >= month_start
    )
    # A cap the forecast (0.5 a day) reaches halfway through what is left.
    halfway = max(days_left // 2, 1)
    cap = round(spent + 0.5 * halfway - 0.01, 2)  # caps keep 2 decimals
    await set_limit(db_session, account_id, "ai", cap)

    model = _FakeModel(0.5)
    await compute_all(db_session, account_ids=[account_id], runner=model)
    asked = {s["id"]: s for s in model.asked}
    ai = asked[f"{account_id}:spend_ai_daily::next"]
    assert len(ai["values"]) == 35
    assert ai["horizon"] == max(15, days_left + 1)
    wa = asked[f"{account_id}:spend_whatsapp_daily::next"]
    # From the day after Meta's last report to the end of the month.
    assert len(wa["values"]) == 35
    assert wa["horizon"] == max(15, (month_end(today) - (today - timedelta(days=2))).days + 1)

    body = (await client.get(f"/api/v1/accounts/{account_id}/forecasts", headers=headers)).json()
    projection = body["spend"]["ai"]
    assert projection["status"] == STATUS_READY
    assert projection["spent"] == round(spent, 4)
    assert projection["days_left"] == days_left
    assert projection["projected"] == round(spent + 0.5 * days_left, 4)
    assert projection["low"] <= projection["projected"] <= projection["high"]
    assert projection["cap"] == cap
    if days_left >= 1:
        assert projection["cap_day"] == (today + timedelta(days=halfway)).isoformat()
    assert "spend_ai_daily" in body["forecasts"]


async def test_admins_hear_once_when_the_forecast_heads_past_a_cap(db_session, model_installed):
    """F18: before the 80 % alert, the forecast says the month will reach the
    cap; admins hear it once a month, in the bell, by mail and push."""
    import json
    from decimal import Decimal

    from app.domains.forecasts.service import month_end, notify_spend_forecasts
    from app.domains.notifications.mailer import build_notification_email
    from app.domains.notifications.models import Notification
    from app.domains.notifications.push import _push_payload
    from app.domains.usage.limits import get_limit, month_spend, set_limit
    from app.domains.usage.models import UsageRecord

    owner, _headers, _ci = await _seed(db_session, "-spend-alert")
    account_id = owner.account.id
    now = datetime.now(UTC)
    days_left = (month_end(now.date()) - now.date()).days
    if days_left < 3:
        pytest.skip("the month is almost over: nothing left to forecast")
    for d in range(1, 36):
        db_session.add(
            UsageRecord(
                account_id=account_id,
                kind="ai",
                occurred_at=now - timedelta(days=d),
                cost=Decimal("1.0" if d == 17 else "0.5"),
                currency="USD",
                source_id=f"ai-alert-{d}",
            )
        )
    await db_session.flush()
    spent = float(await month_spend(db_session, account_id, "ai"))
    # Far above what the month will reach: no alert.
    await set_limit(db_session, account_id, "ai", 1000)
    await compute_all(db_session, account_ids=[account_id], runner=_FakeModel(0.5))
    assert await notify_spend_forecasts(db_session) == []

    # Reached two days before the month ends, with today's spend far from 80 %.
    cap = round(spent + 0.5 * (days_left - 2) + 0.01, 2)
    if spent >= 0.8 * cap:
        pytest.skip("this late in the month the 80 % alert speaks first")
    await set_limit(db_session, account_id, "ai", cap)
    ids = await notify_spend_forecasts(db_session)
    assert len(ids) == 1
    notification = await db_session.get(Notification, ids[0])
    assert notification.user_id == owner.user.id
    assert notification.meta["source"] == "forecast"
    assert notification.meta["kind"] == "ai"
    assert notification.meta["cap_day"] == (now.date() + timedelta(days=days_left - 1)).isoformat()
    assert f"/ {cap:.2f}" in notification.meta["title"]
    limit = await get_limit(db_session, account_id, "ai")
    assert limit.forecast_notified_month == now.strftime("%Y-%m")
    # Once a month.
    assert await notify_spend_forecasts(db_session) == []

    mail = build_notification_email(notification=notification, user=owner.user, conversation=None)
    assert "previsión" in mail.get_body(("plain",)).get_content() or "forecast" in mail.get_body(("plain",)).get_content()
    assert mail["Subject"].startswith(("Gasto previsto", "Forecast spend"))
    push = json.loads(_push_payload(notification=notification, conversation=None))
    assert push["title"] in ("Vas camino a pasar un tope", "Heading past a spend cap")
    assert push["url"].endswith(f"/accounts/{account_id}/costs")


# --- Unusual days: today against the hourly forecast -----------------------


async def _hourly_forecast(db_session, account_id: int, zone: str, day) -> None:
    """A shown hour-by-hour forecast for ``day``: 1 to 3 an hour (2 expected)."""
    from zoneinfo import ZoneInfo

    from app.domains.forecasts.series import local_midnight

    start = local_midnight(day, ZoneInfo(zone))
    db_session.add(
        Forecast(
            account_id=account_id,
            metric=METRIC_CONVERSATIONS_HOURLY,
            status=STATUS_READY,
            step="hour",
            timezone=zone,
            points=[
                {"t": int((start + timedelta(hours=h)).timestamp()), "p10": 1, "p50": 2, "p90": 3}
                for h in range(24)
            ],
            computed_at=start.astimezone(UTC),
        )
    )
    await db_session.flush()


async def _conversations_between(db_session, ci, start: datetime, count: int) -> None:
    for i in range(count):
        conv = await create_conversation(
            db_session, contact_inbox=ci, params=ConversationBuilderParams()
        )
        conv.created_at = start + timedelta(minutes=5 * i)
        db_session.add(conv)
        await _customer_writes(db_session, conv, conv.created_at)
    await db_session.flush()


async def test_an_old_conversation_counts_the_day_its_customer_writes_again(db_session):
    """After a mass send, replies come back into old conversations (CTC,
    2026-12-01: 2 new, 25 with a customer writing): they count that day."""
    from app.domains.forecasts.series import daily_counts

    owner, _headers, ci = await _seed(db_session, "-reopened")
    account_id = owner.account.id
    today = _today_noon()
    await _conversations(db_session, ci, today, {10: 3})
    old = (
        await db_session.exec(
            select(Conversation).where(Conversation.account_id == account_id).limit(2)
        )
    ).all()
    for conv in old:
        await _customer_writes(db_session, conv, today - timedelta(days=1))
        # Twice the same day is still one conversation.
        await _customer_writes(db_session, conv, today - timedelta(days=1, minutes=-5))
    await db_session.flush()
    start = (today - timedelta(days=10)).date()
    counts = await daily_counts(
        db_session, account_id, "UTC", start, (today - timedelta(days=1)).date()
    )
    assert counts[0] == 3 and counts[-1] == 2 and sum(counts) == 5


@pytest.mark.parametrize(("count", "direction"), [(70, "spike"), (3, "drop"), (30, None)])
async def test_admins_hear_once_a_day_when_today_is_far_from_the_forecast(
    db_session, model_installed, count, direction
):
    import json
    from zoneinfo import ZoneInfo

    from app.domains.forecasts.alerts import notify_volume_alerts
    from app.domains.notifications.mailer import build_notification_email
    from app.domains.notifications.models import Notification
    from app.domains.notifications.push import _push_payload

    zone = "America/Montevideo"
    owner, _headers, ci = await _seed(db_session, f"-volume-{count}")
    account_id = owner.account.id
    day = datetime.now(UTC).astimezone(ZoneInfo(zone)).date()
    await _hourly_forecast(db_session, account_id, zone, day)
    midnight = datetime.combine(day, datetime.min.time(), tzinfo=ZoneInfo(zone))
    # Fifteen hours gone: usual is 15 to 45, 30 expected.
    now = midnight + timedelta(hours=15, minutes=30)
    await _conversations_between(db_session, ci, midnight + timedelta(hours=1), count)

    ids = await notify_volume_alerts(db_session, now)
    if direction is None:
        assert ids == []
        return
    assert len(ids) == 1
    notification = await db_session.get(Notification, ids[0])
    assert notification.user_id == owner.user.id
    assert notification.primary_actor_type == "Account"
    assert notification.meta["direction"] == direction
    assert notification.meta["actual"] == count
    assert (notification.meta["low"], notification.meta["high"]) == (15, 45)
    assert notification.meta["until"] == "15:00"
    # Once a day per direction.
    assert await notify_volume_alerts(db_session, now + timedelta(hours=2)) == []

    mail = build_notification_email(notification=notification, user=owner.user, conversation=None)
    body = mail.get_body(("plain",)).get_content()
    assert str(count) in body and "15" in body and "45" in body
    assert body.count("/reports") == 1
    push = json.loads(_push_payload(notification=notification, conversation=None))
    assert push["url"].endswith(f"/accounts/{account_id}/reports")
    assert push["title"] != ""


# --- «Resumen en palabras» -----------------------------------------------------


async def test_the_summary_says_what_stands_out_and_waits_for_two_weeks(client, db_session):
    owner, headers, ci = await _seed(db_session, "-summary")
    account_id = owner.account.id
    url = f"/api/v1/accounts/{account_id}/forecasts/summary"
    today = _today_noon()
    await _conversations(db_session, ci, today, {3: 5})
    body = (await client.get(url, headers=headers)).json()
    assert body["status"] == "not_enough_history" and body["facts"] == []

    # Three more weeks: 2 a day, 6 on one weekday, and twice as many last week.
    per_day = {d: (6 if d % 7 == 0 else 2) * (2 if d <= 7 else 1) for d in range(1, 22)}
    await _conversations(db_session, ci, today, per_day)
    body = (await client.get(url, headers=headers)).json()
    assert body["status"] == "ready"
    kinds = {f["kind"]: f for f in body["facts"]}
    assert kinds["trend"] == {"kind": "trend", "change": 128, "last": 41, "prev": 18}
    assert kinds["busiest_weekday"]["weekday"] == (today - timedelta(days=7)).weekday()
    # All at noon UTC: three hours bring the whole day.
    assert kinds["busiest_hours"]["percent"] == 100
    # Forecasts are off on this server: no next week.
    assert "next_week" not in kinds
    # Nobody answered yet: nothing about the wait.
    assert "first_reply" not in kinds

    # A person answers 25 of them an hour and a half later.
    replied = (
        await db_session.exec(
            select(Conversation).where(Conversation.account_id == account_id).limit(25)
        )
    ).all()
    for conv in replied:
        conv.first_reply_created_at = conv.created_at + timedelta(minutes=90)
        db_session.add(conv)
    await db_session.flush()
    body = (await client.get(url, headers=headers)).json()
    wait = next(f for f in body["facts"] if f["kind"] == "first_reply")
    assert (wait["minutes"], wait["count"]) == (90, 25)
