"""F20 — WhatsApp polls: creating one, sending it as buttons or a list, the
contact's tap coming back as an answer (one per contact, copied to the
contact when asked), the report and its export. Graph mocked with respx."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.core.i18n import t
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder, ContactMergeAction
from app.domains.conversations.models import MESSAGE_TYPE_INCOMING, Message
from app.domains.conversations.service import ConversationBuilderParams, create_conversation
from app.domains.inboxes.models import WHATSAPP_PROVIDER_CLOUD, WhatsappChannel
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.polls.models import Poll, PollAnswer
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.domains.whatsapp.incoming_cloud import process_cloud_webhook
from app.main import app

pytestmark = pytest.mark.integration

SEND_URL = "https://graph.facebook.com/v13.0/PNPOLL/messages"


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


async def _seed(db_session, suffix: str, *, last_incoming_hours: float = 1):
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@polls.example.com",
            account_name=f"POLLS{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    account_id = owner.account.id
    result = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="WA",
            channel_type="whatsapp",
            channel_params={
                "phone_number": f"+5987{abs(hash(suffix)) % 10**7:07d}",
                "provider": WHATSAPP_PROVIDER_CLOUD,
                "provider_config": {
                    "api_key": "tok",
                    "phone_number_id": "PNPOLL",
                    "business_account_id": "WABA-POLL",
                },
            },
        ),
    ).perform()
    contact = Contact(account_id=account_id, name="Ana Pérez", phone_number="+59899111222")
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=result.inbox, source_id="+59899111222"
    ).perform()
    conv = await create_conversation(
        db_session, contact_inbox=ci, params=ConversationBuilderParams()
    )
    db_session.add(
        Message(
            account_id=account_id,
            inbox_id=result.inbox.id,
            conversation_id=conv.id,
            message_type=MESSAGE_TYPE_INCOMING,
            content="hola",
            created_at=datetime.now(UTC) - timedelta(hours=last_incoming_hours),
        )
    )
    await db_session.flush()
    headers, new_tokens = create_new_auth_token(user_tokens=owner.user.tokens, uid=owner.user.uid)
    owner.user.tokens = new_tokens
    db_session.add(owner.user)
    await db_session.flush()
    channel = result.channel
    assert isinstance(channel, WhatsappChannel)
    return owner, result.inbox, channel, conv, contact, headers.as_response_headers()


def _tap(wamid: str, reply_type: str, reply_id: str, title: str) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "WABA-POLL",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": "PNPOLL"},
                            "contacts": [
                                {"profile": {"name": "Ana Pérez"}, "wa_id": "59899111222"}
                            ],
                            "messages": [
                                {
                                    "from": "59899111222",
                                    "id": wamid,
                                    "timestamp": "1763050000",
                                    "type": "interactive",
                                    "interactive": {
                                        "type": reply_type,
                                        reply_type: {"id": reply_id, "title": title},
                                    },
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


async def _create(client, owner, headers, **body):
    resp = await client.post(
        f"/api/v1/accounts/{owner.account.id}/polls", json=body, headers=headers
    )
    return resp


async def test_checks_the_poll_before_saving_it(client, db_session):
    owner, *_, headers = await _seed(db_session, "-check")
    bad = [
        {"question": " ", "options": ["Sí", "No"]},
        {"question": "¿Venís?", "options": ["Sí"]},
        {"question": "¿Venís?", "options": ["Sí", "sí"]},
        # Three options go as buttons: 20 characters at most.
        {"question": "¿Cuál?", "options": ["Una opción bastante larga", "B", "C"]},
        {"question": "¿Venís?", "options": ["Sí", "No"], "contact_attribute": "Interés curso"},
    ]
    for body in bad:
        resp = await _create(client, owner, headers, **body)
        assert resp.status_code == 422, body
    # A list takes 24 characters.
    ok = await _create(
        client,
        owner,
        headers,
        question="¿Qué curso te interesa?",
        options=["Excel avanzado de noche", "Inglés", "Programación", "Diseño"],
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["options"][0] == "Excel avanzado de noche"


async def test_sends_buttons_or_a_list(client, db_session):
    owner, _, _, conv, _, headers = await _seed(db_session, "-send")
    buttons = (
        await _create(client, owner, headers, question="¿Venís el sábado?", options=["Sí", "No"])
    ).json()
    listed = (
        await _create(
            client,
            owner,
            headers,
            question="¿Qué curso?",
            options=["Excel", "Inglés", "Programación", "Diseño"],
        )
    ).json()
    url = f"/api/v1/accounts/{owner.account.id}/conversations/{conv.display_id}/whatsapp/poll"
    with respx.mock(assert_all_called=False) as mock:
        sent_ids = iter(["wamid.poll1", "wamid.poll2"])
        route = mock.post(SEND_URL).mock(
            side_effect=lambda _r: httpx.Response(200, json={"messages": [{"id": next(sent_ids)}]})
        )
        one = await client.post(url, json={"poll_id": buttons["id"]}, headers=headers)
        assert one.status_code == 200, one.text
        sent = json.loads(route.calls.last.request.content)["interactive"]
        assert sent["type"] == "button"
        assert sent["body"] == {"text": "¿Venís el sábado?"}
        assert [b["reply"] for b in sent["action"]["buttons"]] == [
            {"id": f"poll:{buttons['id']}:0", "title": "Sí"},
            {"id": f"poll:{buttons['id']}:1", "title": "No"},
        ]
        two = await client.post(url, json={"poll_id": listed["id"]}, headers=headers)
        assert two.status_code == 200, two.text
        sent = json.loads(route.calls.last.request.content)["interactive"]
        assert sent["type"] == "list"
        rows = sent["action"]["sections"][0]["rows"]
        # The contact reads the list's button in the account's language.
        assert sent["action"]["button"] == t(owner.account.locale_code, "polls.list_button")
        assert [r["id"] for r in rows] == [f"poll:{listed['id']}:{i}" for i in range(4)]
    msg = await db_session.get(Message, one.json()["id"])
    assert msg is not None
    assert msg.source_id == "wamid.poll1"
    assert msg.content == "¿Venís el sábado?\n• Sí\n• No"


async def test_refuses_a_closed_window_and_another_accounts_poll(client, db_session):
    owner, _, _, conv, _, headers = await _seed(db_session, "-closed", last_incoming_hours=30)
    other, *_, other_headers = await _seed(db_session, "-other")
    mine = (await _create(client, owner, headers, question="¿Sí?", options=["Sí", "No"])).json()
    theirs = (
        await _create(client, other, other_headers, question="¿Sí?", options=["Sí", "No"])
    ).json()
    url = f"/api/v1/accounts/{owner.account.id}/conversations/{conv.display_id}/whatsapp/poll"
    closed = await client.post(url, json={"poll_id": mine["id"]}, headers=headers)
    assert closed.status_code == 422
    assert "24 h" in closed.json()["message"]
    foreign = await client.get(
        f"/api/v1/accounts/{owner.account.id}/polls/{theirs['id']}", headers=headers
    )
    assert foreign.status_code == 404


async def test_a_tap_is_the_contacts_answer(client, db_session):
    owner, inbox, channel, conv, contact, headers = await _seed(db_session, "-tap")
    poll = (
        await _create(
            client,
            owner,
            headers,
            question="¿Qué curso?",
            options=["Excel", "Inglés", "Programación", "Diseño"],
            contact_attribute="interes_curso",
        )
    ).json()
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_tap("wamid.tap1", "list_reply", f"poll:{poll['id']}:1", "Inglés"),
    )
    msg = (await db_session.exec(select(Message).where(Message.source_id == "wamid.tap1"))).first()
    assert msg is not None
    assert msg.content == "Inglés"
    assert msg.content_attributes["poll_answer"]["poll_id"] == poll["id"]

    # Changing their mind replaces the answer.
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_tap("wamid.tap2", "list_reply", f"poll:{poll['id']}:3", "Diseño"),
    )
    answers = (
        await db_session.exec(select(PollAnswer).where(PollAnswer.poll_id == poll["id"]))
    ).all()
    assert [(a.option_index, a.option, a.conversation_id) for a in answers] == [
        (3, "Diseño", conv.id)
    ]
    await db_session.refresh(contact)
    assert contact.custom_attributes["interes_curso"] == "Diseño"

    report = await client.get(
        f"/api/v1/accounts/{owner.account.id}/polls/{poll['id']}", headers=headers
    )
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["answers"] == 1
    assert [r["count"] for r in body["results"]] == [0, 0, 0, 1]
    assert body["responses"][0]["contact_name"] == "Ana Pérez"

    listed = await client.get(f"/api/v1/accounts/{owner.account.id}/polls", headers=headers)
    assert listed.json()["payload"][0]["answers"] == 1

    export = await client.get(
        f"/api/v1/accounts/{owner.account.id}/polls/{poll['id']}/export?format=csv",
        headers=headers,
    )
    assert export.status_code == 200
    text = export.content.decode("utf-8-sig")
    assert text.splitlines()[0] == "Contacto,Teléfono,Respuesta,Fecha"
    assert "Ana Pérez,+59899111222,Diseño," in text


async def test_other_taps_and_unknown_polls_are_not_answers(client, db_session):
    owner, inbox, channel, _, _, headers = await _seed(db_session, "-other-tap")
    poll = (await _create(client, owner, headers, question="¿Sí?", options=["Sí", "No"])).json()
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_tap("wamid.other1", "button_reply", "menu:1", "Horarios"),
    )
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_tap("wamid.other2", "button_reply", f"poll:{poll['id']}:7", "Otro"),
    )
    plain = (
        await db_session.exec(select(Message).where(Message.source_id == "wamid.other1"))
    ).first()
    assert plain is not None
    assert plain.content == "Horarios"
    assert "poll_answer" not in (plain.content_attributes or {})
    stray = (
        await db_session.exec(select(Message).where(Message.source_id == "wamid.other2"))
    ).first()
    assert stray is not None
    answers = (
        await db_session.exec(select(PollAnswer).where(PollAnswer.poll_id == poll["id"]))
    ).all()
    assert answers == []


async def test_a_tap_on_another_accounts_poll_is_plain_text(client, db_session):
    _owner, inbox, channel, _, _, _headers = await _seed(db_session, "-foreign")
    other, *_, other_headers = await _seed(db_session, "-foreign-other")
    theirs = (
        await _create(client, other, other_headers, question="¿Sí?", options=["Sí", "No"])
    ).json()
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_tap("wamid.foreign1", "button_reply", f"poll:{theirs['id']}:0", "Sí"),
    )
    msg = (
        await db_session.exec(select(Message).where(Message.source_id == "wamid.foreign1"))
    ).first()
    assert msg is not None
    assert msg.content == "Sí"
    assert "poll_answer" not in (msg.content_attributes or {})
    answers = (
        await db_session.exec(select(PollAnswer).where(PollAnswer.poll_id == theirs["id"]))
    ).all()
    assert answers == []


async def test_merging_contacts_keeps_their_answers(db_session):
    owner, _, _, _conv, base, _ = await _seed(db_session, "-merge")
    account_id = owner.account.id
    dup = Contact(account_id=account_id, name="Ana P.", phone_number="+59899333444")
    db_session.add(dup)
    both = Poll(account_id=account_id, question="¿Venís?", options=["Sí", "No"])
    only_dup = Poll(account_id=account_id, question="¿Curso?", options=["Excel", "Inglés"])
    db_session.add_all([both, only_dup])
    await db_session.flush()
    now = datetime.now(UTC)
    db_session.add_all(
        [
            PollAnswer(
                account_id=account_id,
                poll_id=both.id,
                contact_id=base.id,
                option_index=0,
                option="Sí",
                answered_at=now,
            ),
            PollAnswer(
                account_id=account_id,
                poll_id=both.id,
                contact_id=dup.id,
                option_index=1,
                option="No",
                answered_at=now,
            ),
            PollAnswer(
                account_id=account_id,
                poll_id=only_dup.id,
                contact_id=dup.id,
                option_index=1,
                option="Inglés",
                answered_at=now,
            ),
        ]
    )
    await db_session.flush()
    await ContactMergeAction(
        session=db_session, account_id=account_id, base=base, mergee=dup
    ).perform()
    rows = (
        await db_session.exec(
            select(PollAnswer.poll_id, PollAnswer.contact_id, PollAnswer.option)
            .order_by(PollAnswer.poll_id)
            .where(PollAnswer.account_id == account_id)
        )
    ).all()
    assert [tuple(r) for r in rows] == [(both.id, base.id, "Sí"), (only_dup.id, base.id, "Inglés")]


_TEMPLATE = {
    "name": "encuesta_curso",
    "language": "es",
    "status": "APPROVED",
    "category": "MARKETING",
    "components": [
        {"type": "BODY", "text": "¿Qué curso te interesa?"},
        {
            "type": "BUTTONS",
            "buttons": [
                {"type": "URL", "text": "Ver cursos", "url": "https://ctc.example"},
                {"type": "QUICK_REPLY", "text": "Excel"},
                {"type": "QUICK_REPLY", "text": "Inglés"},
            ],
        },
    ],
}


async def test_a_campaign_carries_the_poll_in_its_templates_buttons(client, db_session):
    from app.domains.campaigns.models import Campaign
    from app.domains.whatsapp.template_processor import process_template_params

    owner, inbox, channel, _, _, headers = await _seed(db_session, "-campaign")
    channel.message_templates = [_TEMPLATE]
    db_session.add(channel)
    await db_session.flush()
    listed = await client.get(
        f"/api/v1/accounts/{owner.account.id}/inboxes/{inbox.id}/whatsapp/templates",
        headers=headers,
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["templates"][0]["quick_replies"] == ["Excel", "Inglés"]

    poll = (
        await _create(client, owner, headers, question="¿Curso?", options=["excel", "Inglés"])
    ).json()
    wrong = (
        await _create(client, owner, headers, question="¿Curso?", options=["Inglés", "Excel"])
    ).json()

    def body(poll_id: int) -> dict:
        return {
            "campaign": {
                "title": "Cursos",
                "message": "¿Qué curso te interesa?",
                "inbox_id": inbox.id,
                "campaign_type": "one_off",
                "scheduled_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
                "audience": [],
                "template_params": {
                    "name": "encuesta_curso",
                    "language": "es",
                    "processed_params": {"body": {}},
                    "poll_id": poll_id,
                },
            }
        }

    url = f"/api/v1/accounts/{owner.account.id}/campaigns"
    mismatch = await client.post(url, json=body(wrong["id"]), headers=headers)
    assert mismatch.status_code == 422
    assert "«Excel», «Inglés»" in mismatch.json()["message"]

    ok = await client.post(url, json=body(poll["id"]), headers=headers)
    assert ok.status_code == 200, ok.text
    campaign = (
        await db_session.exec(select(Campaign).where(Campaign.account_id == owner.account.id))
    ).one()
    # The button's position counts the URL button too, as Meta's index does.
    assert campaign.template_params["processed_params"]["buttons"] == {
        "1": f"poll:{poll['id']}:0",
        "2": f"poll:{poll['id']}:1",
    }
    info = process_template_params(campaign.template_params, channel.message_templates)
    assert info is not None
    assert info["parameters"][-2:] == [
        {
            "type": "button",
            "sub_type": "quick_reply",
            "index": "1",
            "parameters": [{"type": "payload", "payload": f"poll:{poll['id']}:0"}],
        },
        {
            "type": "button",
            "sub_type": "quick_reply",
            "index": "2",
            "parameters": [{"type": "payload", "payload": f"poll:{poll['id']}:1"}],
        },
    ]


async def test_a_tap_on_the_templates_button_is_the_answer(client, db_session):
    owner, inbox, channel, _, _, headers = await _seed(db_session, "-tpl-tap")
    poll = (
        await _create(client, owner, headers, question="¿Curso?", options=["Excel", "Inglés"])
    ).json()
    payload = _tap("wamid.tpl1", "button_reply", "x", "x")
    payload["entry"][0]["changes"][0]["value"]["messages"][0] = {
        "from": "59899111222",
        "id": "wamid.tpl1",
        "timestamp": "1763050000",
        "type": "button",
        "button": {"payload": f"poll:{poll['id']}:1", "text": "Inglés"},
    }
    await process_cloud_webhook(db_session, channel=channel, inbox=inbox, payload=payload)
    msg = (
        await db_session.exec(select(Message).where(Message.source_id == "wamid.tpl1"))
    ).first()
    assert msg is not None
    assert msg.content == "Inglés"
    answers = (
        await db_session.exec(select(PollAnswer).where(PollAnswer.poll_id == poll["id"]))
    ).all()
    assert [(a.option_index, a.option) for a in answers] == [(1, "Inglés")]
