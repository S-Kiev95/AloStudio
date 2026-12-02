"""The knowledge base and the plan (F19, paso 6): on a multitenant install
the Polar product's metadata caps the documents, the megabytes and the
minutes of audio and video read a month; what the media worker reads shows
in Gastos. A single-tenant install (CTC) has no caps."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlmodel import select

from app.domains.billing.models import AccountSubscription
from app.domains.knowledge.models import STATUS_FAILED, STATUS_PENDING, STATUS_READY
from app.domains.knowledge.service import HEARD_PURPOSE, OCR_PURPOSE
from app.domains.usage.models import KIND_AI, UsageRecord
from tests.integration import test_billing_polar as billing_tests
from tests.integration import test_knowledge_media as media_tests

pytestmark = pytest.mark.integration

client = media_tests.client
store = media_tests.store
account = media_tests.account
queued = media_tests.queued
whisper = media_tests.whisper
tesseract = media_tests.tesseract
multitenant = billing_tests.multitenant
_send = media_tests._send
_fresh = media_tests._fresh
_media_run = media_tests._media_run
_upload = media_tests._upload


async def _plan(db_session, account_id: int, **features: str) -> None:
    db_session.add(
        AccountSubscription(
            account_id=account_id, status="active", plan_name="Basic", plan_features=features
        )
    )
    await db_session.flush()


async def _heard(db_session, account_id: int, seconds: int) -> None:
    db_session.add(
        UsageRecord(
            account_id=account_id, kind=KIND_AI, occurred_at=datetime.now(UTC), category=HEARD_PURPOSE,
            pricing_type="local", audio_seconds=seconds, cost=Decimal("0"), currency="USD",
            source_id=f"test:{seconds}",
        )
    )
    await db_session.flush()


async def _usage(client, account) -> dict:
    r = await client.get(f"{account['base']}/usage", headers=account["h"])
    assert r.status_code == 200, r.text
    return r.json()


async def test_a_single_tenant_install_has_no_caps(client, db_session, account, queued):
    await _send(client, account, "precios.csv", b"Curso;Precio\nExcel;1500\n")
    body = await _usage(client, account)
    assert body["documents"] == 1 and body["bytes"] > 0 and body["minutes"] == 0
    assert body["limits"] == {"documents": None, "mb": None, "minutes": None}


async def test_the_plan_caps_documents_and_megabytes(multitenant, client, db_session, account, queued):
    owner = account["owner"]
    await _plan(db_session, owner.account.id, knowledge_documents="2", knowledge_mb="1")
    await _send(client, account, "a.txt", b"Horario de verano.")
    await _send(client, account, "b.txt", b"Reglamento.")

    r = await _upload(client, account["base"], account["h"], "c.txt", b"Uno de mas.", customers="all", team="all")
    assert r.status_code == 422
    assert "hasta 2 documentos" in r.text

    await _plan_update(db_session, owner.account.id, knowledge_documents="10", knowledge_mb="1")
    big = b"x" * (1024 * 1024)
    r = await _upload(client, account["base"], account["h"], "grande.txt", big, customers="all", team="all")
    assert r.status_code == 422
    assert "hasta 1 MB" in r.text
    assert (await _usage(client, account))["limits"] == {"documents": 10, "mb": 1, "minutes": None}


async def _plan_update(db_session, account_id: int, **features: str) -> None:
    sub = (
        await db_session.exec(select(AccountSubscription).where(AccountSubscription.account_id == account_id))
    ).one()
    sub.plan_features = features
    db_session.add(sub)
    await db_session.flush()


async def test_caps_typed_by_hand_in_polar_still_read(multitenant, db_session, account):
    from app.domains.billing.service import plan_knowledge_limits

    account_id = account["owner"].account.id
    await _plan(db_session, account_id, knowledge_documents=" 300 ", knowledge_mb="1024", knowledge_minutes="0")
    assert await plan_knowledge_limits(db_session, account_id) == {"documents": 300, "mb": 1024, "minutes": 0}
    for bad in ("NaN", "-1", "mucho", True, ""):
        await _plan_update(db_session, account_id, knowledge_documents=bad)
        assert (await plan_knowledge_limits(db_session, account_id))["documents"] is None, bad


async def test_a_plan_without_minutes_takes_no_audio(multitenant, client, db_session, account, queued):
    await _plan(db_session, account["owner"].account.id, knowledge_minutes="0")
    r = await _upload(client, account["base"], account["h"], "clase.mp3", b"ID3...", customers="all", team="all")
    assert r.status_code == 422
    assert "no incluye audios ni videos" in r.text
    # Documents and pictures still go in.
    await _send(client, account, "a.txt", b"Horario de verano.")


async def test_the_months_minutes_stop_uploads_rereads_and_the_worker(
    multitenant, client, db_session, account, queued, whisper
):
    owner = account["owner"]
    await _plan(db_session, owner.account.id, knowledge_minutes="5")
    lesson = await _send(client, account, "clase.mp3", b"ID3...")
    second = await _send(client, account, "otra.mp3", b"ID3...")

    # The first one is read (150 s) and counted for Gastos and the cap.
    assert await _media_run(db_session, lesson) == {"documents": {str(lesson): STATUS_READY}}
    rows = (
        await db_session.exec(select(UsageRecord).where(UsageRecord.account_id == owner.account.id))
    ).all()
    assert [(r.category, r.audio_seconds, r.model, r.cost) for r in rows] == [
        (HEARD_PURPOSE, 150, "whisper", Decimal("0"))
    ]
    assert (await _usage(client, account))["minutes"] == 3

    # Past the five minutes: the queued one fails without being heard...
    await _heard(db_session, owner.account.id, 200)
    calls = whisper.calls
    assert await _media_run(db_session, second) == {"documents": {str(second): STATUS_FAILED}}
    assert whisper.calls == calls
    doc = await _fresh(db_session, second)
    assert "ya se leyeron los 5 minutos" in (doc.error or "")

    # ...and a new upload or reading it again is refused.
    r = await _upload(client, account["base"], account["h"], "tercera.mp3", b"ID3...", customers="all", team="all")
    assert r.status_code == 422 and "5 minutos" in r.text
    r = await client.post(f"{account['base']}/{lesson}/reprocess", headers=account["h"])
    assert r.status_code == 422
    assert (await _fresh(db_session, lesson)).status == STATUS_READY
    # A text document is not about minutes.
    text = await _send(client, account, "a.txt", b"Horario de verano.")
    r = await client.post(f"{account['base']}/{text}/reprocess", headers=account["h"])
    assert r.status_code == 200 and r.json()["status"] == STATUS_PENDING


async def test_ocr_shows_in_gastos(client, db_session, account, queued, tesseract):
    photo = await _send(client, account, "lista.jpg", media_tests._jpeg())
    assert await _media_run(db_session, photo) == {"documents": {str(photo): STATUS_READY}}
    rows = (
        await db_session.exec(
            select(UsageRecord).where(UsageRecord.account_id == account["owner"].account.id)
        )
    ).all()
    assert [(r.category, r.model, r.audio_seconds) for r in rows] == [(OCR_PURPOSE, "tesseract", 0)]
