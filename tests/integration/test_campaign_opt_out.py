"""Who gets no campaigns: blocked contacts and the ones that asked for
none (the contact's switch, the customer's «BAJA», Meta's 131050)."""

from __future__ import annotations

import pytest

from app.domains.campaigns import opt_out
from app.domains.campaigns.models import Campaign
from app.domains.campaigns.service import audience_summary, resolve_audience_contact_ids
from app.domains.contacts.models import Contact
from app.domains.conversations.models import (
    MESSAGE_TYPE_ACTIVITY,
    MESSAGE_TYPE_OUTGOING,
)
from app.domains.conversations.service import MessageBuilderParams, create_message
from app.domains.whatsapp.incoming_cloud import _process_status
from tests.integration import test_ai_agent as ai_tests
from tests.integration.test_ai_agent import (
    _ai_bot,
    _conversation,
    _inbox,
    _incoming,
    _messages,
    _seed_user,
)

pytestmark = pytest.mark.integration

client = ai_tests.client
queued = ai_tests.queued


def test_the_words_are_read_loosely():
    assert opt_out.normalize("  ¡BAJA! ") == "baja"
    assert opt_out.normalize("No me manden más.") in opt_out.OPT_OUT_WORDS
    assert opt_out.normalize("Stop") in opt_out.OPT_OUT_WORDS
    assert opt_out.normalize("ALTA") in opt_out.OPT_IN_WORDS
    assert opt_out.normalize("la presión está baja") not in opt_out.OPT_OUT_WORDS


async def test_baja_marks_the_contact_confirms_once_and_the_ai_stays_quiet(db_session, queued):
    owner, _ = await _seed_user(db_session, "baja")
    inbox = await _inbox(db_session, owner, auto_assign=False)
    await _ai_bot(db_session, owner, inbox)
    conv = await _conversation(db_session, owner, inbox)
    contact = await db_session.get(Contact, conv.contact_id)

    await _incoming(db_session, conv, "Hola, ¿precios?")
    assert len(queued) == 1  # a normal message goes to the AI

    await _incoming(db_session, conv, "¡BAJA!")
    await db_session.refresh(contact)
    assert contact.campaigns_opted_out_at is not None
    assert len(queued) == 1  # «BAJA» doesn't
    rows = await _messages(db_session, conv)
    assert rows[-2].message_type == MESSAGE_TYPE_ACTIVITY
    assert rows[-2].content == "El contacto pidió no recibir más campañas."
    assert rows[-1].message_type == MESSAGE_TYPE_OUTGOING
    assert rows[-1].content.startswith("Listo, no te vamos a mandar más campañas.")

    # Again: already out, no second confirmation.
    count = len(rows)
    await _incoming(db_session, conv, "baja")
    assert len(await _messages(db_session, conv)) == count + 1

    await _incoming(db_session, conv, "Alta")
    await db_session.refresh(contact)
    assert contact.campaigns_opted_out_at is None
    assert (await _messages(db_session, conv))[-1].content.startswith("Listo, vas a volver")


async def test_campaigns_leave_out_blocked_and_opted_out_contacts(db_session):
    owner, _ = await _seed_user(db_session, "aud")
    inbox = await _inbox(db_session, owner)
    convs = [await _conversation(db_session, owner, inbox) for _ in range(3)]
    ok, blocked, out = [await db_session.get(Contact, c.contact_id) for c in convs]
    blocked.blocked = True
    opt_out.set_opt_out(out, True)
    db_session.add_all([blocked, out])
    await db_session.flush()

    campaign = Campaign(
        account_id=owner.account.id, inbox_id=inbox.id, title="Novedades", audience=[{"type": "Inbox"}]
    )
    assert await resolve_audience_contact_ids(db_session, campaign=campaign) == [ok.id]
    summary = await audience_summary(
        db_session, account_id=owner.account.id, inbox_id=inbox.id, audience=[{"type": "Inbox"}]
    )
    assert summary == {"recipients": 1, "blocked": 1, "opted_out": 1}


async def test_the_panel_marks_lists_and_counts(client, db_session):
    owner, h = await _seed_user(db_session, "panel")
    inbox = await _inbox(db_session, owner)
    conv_a = await _conversation(db_session, owner, inbox)
    await _conversation(db_session, owner, inbox)
    base = f"/api/v1/accounts/{owner.account.id}"

    r = await client.patch(
        f"{base}/contacts/{conv_a.contact_id}", json={"campaigns_opt_out": True}, headers=h
    )
    assert r.status_code == 200, r.text
    assert r.json()["payload"]["campaigns_opted_out_at"] is not None

    listed = (await client.get(f"{base}/contacts?campaigns_opted_out=true", headers=h)).json()
    assert [c["id"] for c in listed["payload"]] == [conv_a.contact_id]

    summary = await client.post(
        f"{base}/campaigns/audience_summary",
        json={"inbox_id": inbox.id, "audience": [{"type": "Inbox"}]},
        headers=h,
    )
    assert summary.status_code == 200, summary.text
    assert summary.json() == {
        "recipients": 1,
        "blocked": 0,
        "opted_out": 1,
        "replies": {"status": "not_enough", "campaigns": 0, "needed": 3},
        # Not a WhatsApp Cloud number: no daily limit to pace by.
        "daily_limit": None,
    }

    r = await client.patch(
        f"{base}/contacts/{conv_a.contact_id}", json={"campaigns_opt_out": False}, headers=h
    )
    assert r.json()["payload"]["campaigns_opted_out_at"] is None


async def test_metas_marketing_refusal_marks_the_contact(db_session):
    owner, _ = await _seed_user(db_session, "meta")
    inbox = await _inbox(db_session, owner)
    conv = await _conversation(db_session, owner, inbox)
    sent = await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(content="Novedades", message_type="outgoing"),
        user_id=None,
    )
    sent.source_id = "wamid.CAMPAIGN1"
    db_session.add(sent)
    await db_session.flush()

    await _process_status(
        db_session,
        account_id=owner.account.id,
        status={
            "id": "wamid.CAMPAIGN1",
            "status": "failed",
            "errors": [{"code": 131050, "title": "User stopped marketing messages"}],
        },
    )

    contact = await db_session.get(Contact, conv.contact_id)
    await db_session.refresh(contact)
    assert contact.campaigns_opted_out_at is not None
    assert (await _messages(db_session, conv))[-1].content.startswith("Meta avisa")
