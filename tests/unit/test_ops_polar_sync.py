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
        extra_user_price_cents=None,
    )
    by_key = {r.key: r for r in results}
    assert set(by_key) == {
        "plan:basic",
        "plan:pro",
        "plan:max",
        "addon:ai_credits",
        "addon:extra_user",
    }
    assert by_key["addon:extra_user"].action == "SKIPPED"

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

    credits_payload = by_key["addon:ai_credits"].payload
    assert credits_payload is not None
    assert credits_payload["metadata"] == {"kind": "ai_credits"}
    assert credits_payload["prices"][0]["amount_type"] == "custom"
    assert credits_payload["prices"][0]["minimum_amount"] == 500


def test_sync_is_idempotent_creates_then_noops_and_updates_metadata() -> None:
    store: list[dict] = []
    counter = {"n": 0}

    def handle_get(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": list(store), "pagination": {"max_page": 1}})

    def handle_post(request: httpx.Request) -> httpx.Response:
        counter["n"] += 1
        body = json.loads(request.content)
        created = {
            "id": f"prod_{counter['n']}",
            "name": body["name"],
            "description": body["description"],
            "recurring_interval": body.get("recurring_interval"),
            "trial_interval": body.get("trial_interval"),
            "trial_interval_count": body.get("trial_interval_count"),
            "metadata": body["metadata"],
            "prices": [
                {**p, "id": f"price_{counter['n']}", "is_archived": False}
                for p in body["prices"]
            ],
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
        if "trial_interval" in body:
            target["trial_interval"] = body["trial_interval"]
            target["trial_interval_count"] = body["trial_interval_count"]
        return httpx.Response(200, json=target)

    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{PROD_BASE}/products/").mock(side_effect=handle_get)
        mock.post(f"{PROD_BASE}/products/").mock(side_effect=handle_post)
        mock.patch(url__regex=rf"^{PROD_BASE}/products/prod_\d+$").mock(side_effect=handle_patch)

        with httpx.Client(base_url=PROD_BASE) as client:
            # 1) First run creates Basic, Pro, Max, AI Credits, and Extra User (USD 4)
            first = sync_mod.sync_products(
                server="production",
                token="polar_oat_test",
                dry_run=False,
                extra_user_price_cents=400,
                client=client,
            )
            assert [r.action for r in first] == ["CREATE"] * 5
            assert len(store) == 5

            # 2) Second run is a clean no-op (no duplicates!)
            second = sync_mod.sync_products(
                server="production",
                token="polar_oat_test",
                dry_run=False,
                extra_user_price_cents=400,
                client=client,
            )
            assert [r.action for r in second] == ["UNCHANGED"] * 5
            assert len(store) == 5

            # 3) If metadata drifts on Basic, dry-run reports UPDATE without patching
            store[0]["metadata"]["knowledge_documents"] = 10
            dry = sync_mod.sync_products(
                server="production",
                token="polar_oat_test",
                dry_run=True,
                extra_user_price_cents=400,
                client=client,
            )
            assert dry[0].action == "UPDATE"
            assert store[0]["metadata"]["knowledge_documents"] == 10

            # 4) Real run patches metadata while preserving existing price ID
            third = sync_mod.sync_products(
                server="production",
                token="polar_oat_test",
                dry_run=False,
                extra_user_price_cents=400,
                client=client,
            )
            assert third[0].action == "UPDATE"
            assert store[0]["metadata"]["knowledge_documents"] == 50
            assert store[0]["prices"][0]["id"] == "price_1"
