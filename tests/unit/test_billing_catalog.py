"""Unit tests for the single-source billing catalog, public endpoint, and Polar helpers."""

from __future__ import annotations

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.domains.billing import polar
from app.domains.billing.catalog import (
    INCLUDED_USERS_PER_PLAN,
    PLAN_CATALOG,
    get_public_plans_catalog,
)
from app.domains.billing.service import CREDIT_MINIMUM_CENTS, KNOWLEDGE_LIMIT_KEYS
from app.main import app


def test_plan_catalog_matches_owner_decisions_and_f19_limits() -> None:
    by_slug = {plan.slug: plan for plan in PLAN_CATALOG}
    assert list(by_slug) == ["basic", "pro", "max"]

    basic = by_slug["basic"]
    assert basic.price_usd_cents == 3000
    assert basic.trial_days == 30
    assert basic.included_users == INCLUDED_USERS_PER_PLAN == 5
    assert basic.channels_scope == "meta"
    assert basic.whatsapp_calls is False
    assert basic.forecasts is False
    assert basic.gmail_mcp is False
    assert basic.writing_assist is False
    assert basic.ai_usage_cap_usd_cents == 200
    assert (basic.knowledge.documents, basic.knowledge.mb, basic.knowledge.minutes) == (50, 200, 60)

    pro = by_slug["pro"]
    assert pro.price_usd_cents == 6000
    assert pro.trial_days == 30
    assert pro.included_users == 5
    assert pro.channels_scope == "all"
    assert pro.whatsapp_calls is False
    assert pro.forecasts is True
    assert pro.gmail_mcp is True
    assert pro.writing_assist is False
    assert pro.ai_usage_cap_usd_cents == 600
    assert (pro.knowledge.documents, pro.knowledge.mb, pro.knowledge.minutes) == (300, 1024, 300)

    max_plan = by_slug["max"]
    assert max_plan.price_usd_cents == 12000
    assert max_plan.trial_days is None
    assert max_plan.included_users == 5
    assert max_plan.channels_scope == "all"
    assert max_plan.whatsapp_calls is True
    assert max_plan.forecasts is True
    assert max_plan.gmail_mcp is True
    assert max_plan.writing_assist is True
    assert max_plan.ai_usage_cap_usd_cents == 1500
    assert (max_plan.knowledge.documents, max_plan.knowledge.mb, max_plan.knowledge.minutes) == (
        1000,
        3072,
        600,
    )


def test_polar_metadata_contains_every_key_read_by_billing_service() -> None:
    for plan in PLAN_CATALOG:
        meta = plan.to_polar_metadata()
        assert meta["kind"] == "plan"
        assert meta["plan"] == plan.slug
        assert meta["channels"] == plan.channels_scope
        assert meta["whatsapp_calls"] is plan.whatsapp_calls
        assert meta["forecasts"] is plan.forecasts
        assert meta["gmail_mcp"] is plan.gmail_mcp
        assert meta["writing_assist"] is plan.writing_assist
        assert meta["usage_cap_usd_cents"] == plan.ai_usage_cap_usd_cents
        assert meta["included_users"] == plan.included_users
        for key in KNOWLEDGE_LIMIT_KEYS:
            assert key in meta
            assert isinstance(meta[key], int) and meta[key] > 0


def test_extra_user_price_can_be_configured_in_one_place(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ALOSTUDIO_EXTRA_USER_PRICE_USD_CENTS", raising=False)
    assert get_public_plans_catalog().extra_user.price_usd_cents is None

    monkeypatch.setenv("ALOSTUDIO_EXTRA_USER_PRICE_USD_CENTS", "400")
    assert get_public_plans_catalog().extra_user.price_usd_cents == 400


@pytest.mark.asyncio
async def test_public_plans_endpoint_is_anonymous_and_returns_catalog() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/api/v1/billing/plans/public")
    assert resp.status_code == 200
    body = resp.json()
    assert [p["slug"] for p in body["plans"]] == ["basic", "pro", "max"]
    assert body["ai_credits"]["minimum_usd"] == CREDIT_MINIMUM_CENTS / 100
    credits = body["ai_credits"]
    assert (credits["per_usd_paid"], credits["per_ai_usd"], credits["trial"]) == (1000, 2000, 2000)
    # The descriptions Polar shows say the same credits as the caps.
    for plan in body["plans"]:
        included = plan["ai_usage_cap_usd_cents"] * credits["per_ai_usd"] // 100
        assert f"{included:,} créditos".replace(",", ".") in plan["description"]
    # The AI help while writing comes with Max, so it isn't among what all have.
    assert [p["writing_assist"] for p in body["plans"]] == [False, False, True]
    assert not any("al escribir" in feature for feature in body["common_features"])
    assert body["extra_user"]["currency"] == "USD"


def test_polar_api_base_supports_production_and_sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "polar_server", "production")
    assert polar.api_base() == "https://api.polar.sh/v1"

    monkeypatch.setattr(settings, "polar_server", "prod")
    assert polar.api_base() == "https://api.polar.sh/v1"

    monkeypatch.setattr(settings, "polar_server", "sandbox")
    assert polar.api_base() == "https://sandbox-api.polar.sh/v1"


@pytest.mark.asyncio
async def test_polar_list_plans_filters_non_plan_addons_and_prefers_fixed_price(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "polar_server", "production")
    monkeypatch.setattr(settings, "polar_access_token", "polar_oat_live_test")

    with respx.mock(assert_all_called=True) as mock:
        mock.get("https://api.polar.sh/v1/products/").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "prod_extra_user",
                            "name": "Usuario extra",
                            "recurring_interval": "month",
                            "metadata": {"kind": "extra_user"},
                            "prices": [
                                {"amount_type": "unit_based", "unit_amount": 400, "price_currency": "usd"}
                            ],
                        },
                        {
                            "id": "prod_pro",
                            "name": "Pro",
                            "recurring_interval": "month",
                            "trial_interval": "day",
                            "trial_interval_count": 30,
                            "metadata": {"kind": "plan", "plan": "pro"},
                            "prices": [
                                {"amount_type": "unit_based", "unit_amount": 400, "price_currency": "usd"},
                                {"amount_type": "fixed", "price_amount": 2500, "price_currency": "usd"},
                            ],
                        },
                        {
                            "id": "prod_basic",
                            "name": "Basic",
                            "recurring_interval": "month",
                            "metadata": {"plan": "basic"},
                            "prices": [{"amount_type": "fixed", "price_amount": 1000, "price_currency": "usd"}],
                        },
                    ]
                },
            )
        )
        plans = await polar.list_plans()

    assert [p["id"] for p in plans] == ["prod_basic", "prod_pro"]
    assert plans[1]["amount"] == 25.0
    assert plans[1]["currency"] == "USD"
