"""The Guardian's reports in the panel: only operators, generate and list."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.db import get_session
from app.domains.guardian import service
from app.main import app
from tests.integration.test_installation_configs import _seed

pytestmark = pytest.mark.integration

REPORTS = "/api/v1/installation/guardian/reports"
ACTIONS = "/api/v1/installation/guardian/actions"

FACTS = {
    "window_hours": 24,
    "unavailable": [],
    "prometheus": {
        "app": {"http://x/health": {"always_up": True, "uptime_pct": 100, "down_minutes": 0}},
        "postgres_always_up": True,
        "redis_always_up": True,
        "targets_down_now": [],
        "disk_pct": 91.0,
    },
    "loki": {"http_5xx": 0, "tracebacks": {}, "ssh_failed": 0, "top_errors": []},
    "backups": {"configured": False},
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


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    """No Prometheus, Loki or Gemini in tests."""

    async def fake_collect(end, hours=24):
        return FACTS

    async def no_ai(status, findings, facts):
        return None

    monkeypatch.setattr(service, "collect", fake_collect)
    monkeypatch.setattr(service, "ai_summary", no_ai)


async def test_an_operator_generates_and_lists_reports(client, db_session) -> None:
    _owner, headers = await _seed(db_session, "-guard1", super_admin=True)

    created = await client.post(REPORTS, headers=headers)
    assert created.status_code == 201, created.text
    report = created.json()
    assert report["status"] == "problem"
    assert report["trigger"] == "manual"
    assert "Disco al 91 %" in report["summary"]
    assert report["facts"]["prometheus"]["disk_pct"] == 91.0

    listed = await client.get(REPORTS, headers=headers)
    assert listed.status_code == 200
    body = listed.json()
    assert body["payload"][0]["id"] == report["id"]
    assert "facts" in body["payload"][0]


async def test_an_account_admin_cannot_see_the_server(client, db_session) -> None:
    await _seed(db_session, "-guard-op", super_admin=True)
    _owner, headers = await _seed(db_session, "-guard2")

    assert (await client.get(REPORTS, headers=headers)).status_code == 401
    assert (await client.post(REPORTS, headers=headers)).status_code == 401


async def test_the_actions_asked_on_telegram_are_listed(client, db_session) -> None:
    from app.domains.guardian import actions

    _owner, headers = await _seed(db_session, "-guard3", super_admin=True)
    action = await actions.propose(db_session, choice="restart_panel", chat_id="42")
    await actions.decide(db_session, action_id=action.id, chat_id="42", confirm=False)

    listed = await client.get(ACTIONS, headers=headers)

    assert listed.status_code == 200
    row = listed.json()["payload"][0]
    assert (row["kind"], row["target"], row["status"]) == ("restart", "panel", "cancelled")
    _other, account_admin = await _seed(db_session, "-guard4")
    assert (await client.get(ACTIONS, headers=account_admin)).status_code == 401
