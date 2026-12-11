"""Quotes (presupuestos, F11): lines, totals, numbering and acceptance."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlmodel import select

from app.domains.contacts.models import Contact
from app.domains.products.models import Product
from tests.integration.test_crm_pipeline import _base, _seed, _stages, client  # noqa: F401

pytestmark = pytest.mark.integration


async def test_a_quote_with_lines_and_tax(client, db_session):  # noqa: F811
    owner, h = await _seed(db_session, "-q1")
    contact = Contact(account_id=owner.account.id, name="Lucía", email="lucia@example.com")
    product = Product(
        account_id=owner.account.id, name="Curso de Excel", price=Decimal("1200"), currency="UYU"
    )
    db_session.add_all([contact, product])
    await db_session.flush()

    opp = (
        await client.post(
            f"{_base(owner)}/opportunities",
            json={"title": "Excel para Lucía", "contact_id": contact.id, "currency": "UYU"},
            headers=h,
        )
    ).json()

    r = await client.post(
        f"{_base(owner)}/quotes",
        json={
            "title": "Excel avanzado",
            "opportunity_id": opp["id"],
            "tax_percent": 22,
            "valid_until": "2026-12-31",
            "items": [
                # From the catalogue: name and price come from the product.
                {"product_id": product.id, "quantity": 2, "discount_percent": 10},
                {"description": "Material impreso", "quantity": 1, "unit_price": "150.50"},
            ],
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    q = r.json()
    assert q["number"] == 1
    assert q["status"] == "draft"
    # The opportunity's contact and currency come along.
    assert q["contact"]["name"] == "Lucía"
    assert q["currency"] == "UYU"
    assert q["opportunity"] == {"id": opp["id"], "title": "Excel para Lucía"}
    assert [i["description"] for i in q["items"]] == ["Curso de Excel", "Material impreso"]
    assert [i["total"] for i in q["items"]] == [2160.0, 150.5]
    assert (q["subtotal"], q["tax"], q["total"]) == (2310.5, 508.31, 2818.81)

    # The next one gets the next number; the list is newest first.
    second = await client.post(
        f"{_base(owner)}/quotes",
        json={"title": "Otra", "items": [{"description": "Hora", "unit_price": 10}]},
        headers=h,
    )
    assert second.json()["number"] == 2
    listed = await client.get(
        f"{_base(owner)}/quotes", params={"opportunity_id": opp["id"]}, headers=h
    )
    assert [x["number"] for x in listed.json()] == [1]

    # Editing the lines replaces them all.
    edited = await client.patch(
        f"{_base(owner)}/quotes/{q['id']}",
        json={"items": [{"description": "Una sola", "quantity": 3, "unit_price": 100}]},
        headers=h,
    )
    assert edited.json()["subtotal"] == 300.0
    assert edited.json()["total"] == 366.0


async def test_accepting_prices_the_open_opportunity(client, db_session):  # noqa: F811
    owner, h = await _seed(db_session, "-q2")
    stages = await _stages(client, owner, h)
    opp = (
        await client.post(f"{_base(owner)}/opportunities", json={"title": "Venta"}, headers=h)
    ).json()
    q = (
        await client.post(
            f"{_base(owner)}/quotes",
            json={
                "title": "Propuesta",
                "opportunity_id": opp["id"],
                "currency": "usd",
                "items": [{"description": "Servicio", "unit_price": 500}],
            },
            headers=h,
        )
    ).json()
    assert q["currency"] == "USD"

    sent = await client.patch(
        f"{_base(owner)}/quotes/{q['id']}", json={"status": "sent"}, headers=h
    )
    assert sent.json()["status"] == "sent"
    assert sent.json()["status_changed_at"] is not None

    await client.patch(f"{_base(owner)}/quotes/{q['id']}", json={"status": "accepted"}, headers=h)
    after = (await client.get(f"{_base(owner)}/opportunities/{opp['id']}", headers=h)).json()
    assert (after["value"], after["currency"]) == (500.0, "USD")

    # A closed opportunity keeps its value.
    await client.patch(
        f"{_base(owner)}/opportunities/{opp['id']}", json={"stage_id": stages["won"]}, headers=h
    )
    other = (
        await client.post(
            f"{_base(owner)}/quotes",
            json={
                "title": "Ampliación",
                "opportunity_id": opp["id"],
                "items": [{"description": "Más", "unit_price": 900}],
            },
            headers=h,
        )
    ).json()
    await client.patch(
        f"{_base(owner)}/quotes/{other['id']}", json={"status": "accepted"}, headers=h
    )
    after = (await client.get(f"{_base(owner)}/opportunities/{opp['id']}", headers=h)).json()
    assert after["value"] == 500.0


async def test_quotes_validate_and_stay_in_their_account(client, db_session):  # noqa: F811
    owner, h = await _seed(db_session, "-q3")
    other, oh = await _seed(db_session, "-q4")
    foreign = Product(account_id=other.account.id, name="Ajeno", price=Decimal("1"))
    db_session.add(foreign)
    await db_session.flush()

    def post(body):
        return client.post(f"{_base(owner)}/quotes", json=body, headers=h)

    assert (await post({"items": []})).status_code == 422  # no title
    assert (await post({"title": "X", "status": "maybe"})).status_code == 422
    assert (await post({"title": "X", "items": [{"quantity": 1}]})).status_code == 422
    assert (
        await post({"title": "X", "items": [{"description": "a", "unit_price": -1}]})
    ).status_code == 422
    assert (
        await post(
            {
                "title": "X",
                "items": [{"description": "a", "unit_price": 1, "discount_percent": 150}],
            }
        )
    ).status_code == 422
    assert (
        await post({"title": "X", "items": [{"product_id": foreign.id, "unit_price": 1}]})
    ).status_code == 422

    mine = (await post({"title": "Mío"})).json()
    assert mine["total"] == 0.0
    # Each account numbers its own quotes, and can't see the other's.
    assert (await client.post(f"{_base(other)}/quotes", json={"title": "Suyo"}, headers=oh)).json()[
        "number"
    ] == 1
    assert (await client.get(f"{_base(other)}/quotes/{mine['id']}", headers=oh)).status_code == 404

    assert (
        await client.delete(f"{_base(owner)}/quotes/{mine['id']}", headers=h)
    ).status_code == 200
    assert (await client.get(f"{_base(owner)}/quotes/{mine['id']}", headers=h)).status_code == 404


async def test_a_quote_goes_as_a_pdf_in_the_conversation(client, db_session, monkeypatch):  # noqa: F811
    from app.domains.conversations.models import Attachment, Conversation, Message
    from app.domains.inboxes.models import CHANNEL_TYPE_WHATSAPP, Inbox

    stored: dict[str, bytes] = {}

    async def fake_store(account_id, *, filename, content_type, data):
        stored[filename] = data
        assert content_type == "application/pdf"
        return {"key": f"k/{filename}", "file_url": f"http://minio.test/{filename}"}

    monkeypatch.setattr("app.domains.uploads.service.store_upload_blob", fake_store)

    owner, h = await _seed(db_session, "-q5")
    contact = Contact(account_id=owner.account.id, name="Lucía Pérez")
    inbox = Inbox(
        account_id=owner.account.id,
        name="WhatsApp",
        channel_type=CHANNEL_TYPE_WHATSAPP,
        channel_id=1,
    )
    db_session.add_all([contact, inbox])
    await db_session.flush()
    conversation = Conversation(
        account_id=owner.account.id, inbox_id=inbox.id, contact_id=contact.id, status=0
    )
    db_session.add(conversation)
    await db_session.flush()
    await db_session.refresh(conversation)

    quote = (
        await client.post(
            f"{_base(owner)}/quotes",
            json={
                "title": "Curso de Excel",
                "tax_percent": 22,
                "items": [{"description": "Curso", "quantity": 2, "unit_price": 1000}],
            },
            headers=h,
        )
    ).json()
    url = f"{_base(owner)}/quotes/{quote['id']}/send"

    r = await client.post(
        url, json={"conversation_display_id": conversation.display_id, "locale": "es"}, headers=h
    )
    assert r.status_code == 200, r.text
    # It counts as sent, and is for the conversation's contact.
    assert r.json()["quote"]["status"] == "sent"
    assert r.json()["quote"]["contact"]["name"] == "Lucía Pérez"

    # The contact's conversation is where "send in the chat" goes.
    listed = await client.get(f"{_base(owner)}/quotes", headers=h)
    assert listed.json()[0]["conversation_display_id"] == conversation.display_id

    pdf = stored["presupuesto-1.pdf"]
    assert pdf.startswith(b"%PDF-")
    message = await db_session.get(Message, r.json()["message_id"])
    assert message.content == "Presupuesto N.º 1: Curso de Excel"
    assert message.content_attributes["crm_quote_id"] == quote["id"]
    attachment = (
        await db_session.exec(select(Attachment).where(Attachment.message_id == message.id))
    ).one()
    assert attachment.external_url == "http://minio.test/presupuesto-1.pdf"
    assert attachment.fallback_title == "presupuesto-1.pdf"

    # Another account's conversation number doesn't reach this one.
    assert (
        await client.post(url, json={"conversation_display_id": 99999}, headers=h)
    ).status_code == 404


async def test_an_empty_quote_is_not_sent(client, db_session):  # noqa: F811
    owner, h = await _seed(db_session, "-q6")
    quote = (await client.post(f"{_base(owner)}/quotes", json={"title": "Vacío"}, headers=h)).json()
    from app.domains.conversations.models import Conversation
    from app.domains.inboxes.models import CHANNEL_TYPE_WHATSAPP, Inbox

    inbox = Inbox(
        account_id=owner.account.id, name="W", channel_type=CHANNEL_TYPE_WHATSAPP, channel_id=1
    )
    contact = Contact(account_id=owner.account.id, name="Ana")
    db_session.add_all([inbox, contact])
    await db_session.flush()
    conversation = Conversation(
        account_id=owner.account.id, inbox_id=inbox.id, contact_id=contact.id, status=0
    )
    db_session.add(conversation)
    await db_session.flush()
    await db_session.refresh(conversation)
    r = await client.post(
        f"{_base(owner)}/quotes/{quote['id']}/send",
        json={"conversation_display_id": conversation.display_id},
        headers=h,
    )
    assert r.status_code == 422


async def test_the_pdf_date_is_the_accounts_today(db_session, monkeypatch):
    """At 01:00 in Europe it is still yesterday in Montevideo."""
    from datetime import UTC, date, datetime

    from app.domains.crm import quotes

    class _Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 9, 0, 30, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(quotes, "datetime", _Clock)
    owner, _ = await _seed(db_session, "-q6")
    owner.account.custom_attributes = {"timezone": "America/Montevideo"}

    assert await quotes._account_today(db_session, owner.account) == date(2026, 12, 8)
