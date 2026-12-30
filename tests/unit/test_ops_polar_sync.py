"""Unit tests for ``ops/polar/sync_polar_products.py`` (idempotency, dry-run, metadata)."""

from __future__ import annotations

import json

import httpx
import respx

from app.domains.billing.service import KNOWLEDGE_LIMIT_KEYS
from ops.polar import sync_polar_products as sync_mod

PROD_BASE = "https://api.polar.sh/v1"


def test_dry_run_offline_emits_all_expected_metadata_keys_without_http() -> None:
    results = sync_mod.sync_products(
        server="production",
        token=None,
        dry_run=True,
    )
    by_key = {r.key: r for r in results}
    assert set(by_key) == {
        "plan:basic",
        "plan:pro",
        "plan:max",
        "addon:ai_credits",
    }

    for slug, expected_kb in (
        ("basic", (50, 200, 60)),
        ("pro", (300, 1024, 300)),
        ("max", (1000, 3072, 600)),
    ):
        item = by_key[f"plan:{slug}"]
        assert item.action == "CREATE"
        assert item.payload is not None
        meta = item.payload["metadata"]
        for key, value in zip(KNOWLEDGE_LIMIT_KEYS, expected_kb, strict=True):
            assert meta[key] == value
        assert meta["included_users"] == 5
        # The people it includes cost nothing and each one more, USD 10.
        assert [price["amount_type"] for price in item.payload["prices"]] == ["fixed", "unit_based"]
        assert item.payload["prices"][1]["tiers"] == {
            "type": "graduated",
            "tiers": [{"bound": 5, "unit_amount": 0}, {"bound": None, "unit_amount": 1000}],
        }

    credits_payload = by_key["addon:ai_credits"].payload
    assert credits_payload is not None
    assert credits_payload["metadata"] == {"kind": "ai_credits"}
    assert credits_payload["prices"][0]["amount_type"] == "custom"
    assert credits_payload["prices"][0]["minimum_amount"] == 500


def test_sync_is_idempotent_creates_then_noops_and_updates_metadata() -> None:
    store: list[dict] = []
    counter = {"n": 0}

    def save_prices(prices: list[dict], before: list[dict]) -> list[dict]:
        """As Polar: the ones that come by id stay, a new one gets its id and
        the amounts of its tiers come back as text."""
        saved = []
        for price in prices:
            if "id" in price:
                saved.append(next(p for p in before if p["id"] == price["id"]))
                continue
            counter["n"] += 1
            for tier in price.get("tiers", {}).get("tiers", []):
                tier["unit_amount"] = str(tier["unit_amount"])
            saved.append({**price, "id": f"price_{counter['n']}", "is_archived": False})
        return saved

    def handle_get(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": list(store), "pagination": {"max_page": 1}})

    def handle_post(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        created = {
            "id": f"prod_{len(store) + 1}",
            "name": body["name"],
            "description": body["description"],
            "recurring_interval": body.get("recurring_interval"),
            "trial_interval": body.get("trial_interval"),
            "trial_interval_count": body.get("trial_interval_count"),
            "metadata": body["metadata"],
            "prices": save_prices(body["prices"], []),
        }
        store.append(created)
        return httpx.Response(201, json=created)

    def handle_patch(request: httpx.Request) -> httpx.Response:
        prod_id = request.url.path.rstrip("/").split("/")[-1]
        body = json.loads(request.content)
        target = next(p for p in store if p["id"] == prod_id)
        target["name"] = body.get("name", target["name"])
        target["description"] = body.get("description", target["description"])
        target["metadata"] = body.get("metadata", target["metadata"])
        target["prices"] = save_prices(body.get("prices", []), target["prices"])
        if "trial_interval" in body:
            target["trial_interval"] = body["trial_interval"]
            target["trial_interval_count"] = body["trial_interval_count"]
        return httpx.Response(200, json=target)

    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{PROD_BASE}/products/").mock(side_effect=handle_get)
        mock.post(f"{PROD_BASE}/products/").mock(side_effect=handle_post)
        mock.patch(url__regex=rf"^{PROD_BASE}/products/prod_\d+$").mock(side_effect=handle_patch)

        with httpx.Client(base_url=PROD_BASE) as client:
            # 1) First run creates Basic, Pro, Max and AI Credits
            first = sync_mod.sync_products(
                server="production",
                token="polar_oat_test",
                dry_run=False,
                client=client,
            )
            assert [r.action for r in first] == ["CREATE"] * 4
            assert len(store) == 4

            # 2) Second run is a clean no-op (no duplicates!)
            second = sync_mod.sync_products(
                server="production",
                token="polar_oat_test",
                dry_run=False,
                client=client,
            )
            assert [r.action for r in second] == ["UNCHANGED"] * 4
            assert len(store) == 4

            # 3) If metadata drifts on Basic, dry-run reports UPDATE without patching
            store[0]["metadata"]["knowledge_documents"] = 10
            dry = sync_mod.sync_products(
                server="production",
                token="polar_oat_test",
                dry_run=True,
                client=client,
            )
            assert dry[0].action == "UPDATE"
            assert store[0]["metadata"]["knowledge_documents"] == 10

            # 4) Real run patches metadata while preserving existing price ID
            third = sync_mod.sync_products(
                server="production",
                token="polar_oat_test",
                dry_run=False,
                client=client,
            )
            assert third[0].action == "UPDATE"
            assert store[0]["metadata"]["knowledge_documents"] == 50
            assert store[0]["prices"][0]["id"] == "price_1"

            # 5) A plan that only had its fixed price gets the one per user,
            # and the fixed one stays: people are already paying it
            fixed = store[1]["prices"].pop(0)
            store[1]["prices"] = [fixed]
            fourth = sync_mod.sync_products(
                server="production",
                token="polar_oat_test",
                dry_run=False,
                client=client,
            )
            assert [r.action for r in fourth] == ["UNCHANGED", "UPDATE", "UNCHANGED", "UNCHANGED"]
            assert [p["amount_type"] for p in store[1]["prices"]] == ["fixed", "unit_based"]
            assert store[1]["prices"][0]["id"] == fixed["id"]
