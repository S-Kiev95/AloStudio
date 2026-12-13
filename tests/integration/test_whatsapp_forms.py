"""F20 — WhatsApp forms (WhatsApp Flows): checking one, turning it into
Meta's Flow JSON, keeping it as a Flow of the inbox's WhatsApp account
(created once, published before a customer sees it), sending it in a chat or
from a template's button, the finished form coming back as the contact's
submission, the report and its export. Graph mocked with respx."""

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
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder, ContactMergeAction
from app.domains.conversations.models import MESSAGE_TYPE_INCOMING, Message
from app.domains.conversations.service import ConversationBuilderParams, create_conversation
from app.domains.forms.models import WhatsappForm, WhatsappFormResponse
from app.domains.forms.service import _clean_answers, flow_json, template_buttons
from app.domains.inboxes.models import WHATSAPP_PROVIDER_CLOUD, WhatsappChannel
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.domains.whatsapp.incoming_cloud import process_cloud_webhook
from app.main import app

pytestmark = pytest.mark.integration

GRAPH = "https://graph.facebook.com/v23.0"
SEND_URL = "https://graph.facebook.com/v13.0/PNFORM/messages"

QUESTIONS = [
    {"type": "text", "label": "Nombre", "required": True},
    {
        "type": "choice",
        "label": "¿Qué curso te interesa más de todos los que damos este año?",
        "options": ["Excel", "Inglés", "Programación"],
        "contact_attribute": "curso",
    },
    {
        "type": "multi",
        "label": "Horarios",
        "options": ["Mañana", "Tarde", "Noche"],
        "new_page": True,
    },
    {"type": "email", "label": "Correo", "contact_attribute": "email_inscripcion"},
]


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
async def strict_client(db_session) -> AsyncIterator[AsyncClient]:
    """Like ``client``, but a request that fails rolls back what it didn't
    commit, as :func:`app.core.db.get_session` does."""

    async def _override() -> AsyncIterator:
        try:
            yield db_session
        except Exception:
            await db_session.rollback()
            raise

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
            email=f"admin{suffix}@forms.example.com",
            account_name=f"FORMS{suffix}",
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
                "phone_number": f"+5986{abs(hash(suffix)) % 10**7:07d}",
                "provider": WHATSAPP_PROVIDER_CLOUD,
                "provider_config": {
                    "api_key": "tok",
                    "phone_number_id": "PNFORM",
                    "business_account_id": "WABA-FORM",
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


async def _create(client, owner, headers, **body):
    payload = {
        "title": "Inscripción 2027",
        "message": "Completá tus datos para inscribirte.",
        "cta": "Inscribirme",
        "questions": QUESTIONS,
        **body,
    }
    return await client.post(
        f"/api/v1/accounts/{owner.account.id}/forms", json=payload, headers=headers
    )


def _finished(wamid: str, answers: dict) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "WABA-FORM",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": "PNFORM"},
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
                                        "type": "nfm_reply",
                                        "nfm_reply": {
                                            "name": "flow",
                                            "body": "Sent",
                                            "response_json": json.dumps(answers),
                                        },
                                    },
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


def _publishing(mock: respx.MockRouter, flow_id: str = "FLOW1") -> tuple[respx.Route, ...]:
    create = mock.post(f"{GRAPH}/WABA-FORM/flows").mock(
        return_value=httpx.Response(
            200, json={"id": flow_id, "success": True, "validation_errors": []}
        )
    )
    publish = mock.post(f"{GRAPH}/{flow_id}/publish").mock(
        return_value=httpx.Response(200, json={"success": True})
    )
    sent_ids = iter(f"wamid.form{i}" for i in range(1, 10))
    send = mock.post(SEND_URL).mock(
        side_effect=lambda _r: httpx.Response(200, json={"messages": [{"id": next(sent_ids)}]})
    )
    return create, publish, send


async def test_checks_the_form_before_saving_it(client, db_session):
    owner, *_, headers = await _seed(db_session, "-check")
    bad = [
        {"title": " "},
        {"title": "Un título que pasa los treinta caracteres"},
        {"cta": ""},
        {"questions": []},
        {"questions": [{"type": "color", "label": "¿Color?"}]},
        {"questions": [{"type": "choice", "label": "¿Sí?", "options": ["Sí"]}]},
        {"questions": [{"type": "choice", "label": "¿Sí?", "options": ["Sí", "sí"]}]},
        {
            "questions": [
                {
                    "type": "multi",
                    "label": "¿Cuál?",
                    "options": ["Una opción de más de treinta letras", "B"],
                }
            ]
        },
        {
            "questions": [
                {"type": "text", "label": "Nombre", "contact_attribute": "Nombre Completo"}
            ]
        },
        {
            "questions": [
                {"type": "text", "label": "Nombre", "contact_attribute": "dato"},
                {"type": "email", "label": "Correo", "contact_attribute": "dato"},
            ]
        },
        {"questions": [{"type": "text", "label": f"P{i}"} for i in range(31)]},
        # 21 questions on one page.
        {"questions": [{"type": "text", "label": f"P{i}"} for i in range(21)]},
    ]
    for body in bad:
        resp = await _create(client, owner, headers, **body)
        assert resp.status_code == 422, body
    ok = await _create(client, owner, headers)
    assert ok.status_code == 200, ok.text
    form = ok.json()
    assert [q["key"] for q in form["questions"]] == ["field_a", "field_b", "field_c", "field_d"]
    assert [q["new_page"] for q in form["questions"]] == [False, False, True, False]
    assert form["responses"] == 0
    listed = await client.get(f"/api/v1/accounts/{owner.account.id}/forms", headers=headers)
    assert [f["id"] for f in listed.json()["payload"]] == [form["id"]]


async def test_each_page_is_a_screen_and_the_last_one_sends_everything(client, db_session):
    owner, *_, headers = await _seed(db_session, "-json")
    created = (await _create(client, owner, headers, intro="Tarda un minuto.")).json()
    form = await db_session.get(WhatsappForm, created["id"])
    assert form is not None
    flow = flow_json(form, "es")
    assert flow["version"] == "7.3"
    first, last = flow["screens"]
    assert first["id"] == "PAGE_A" and last["id"] == "PAGE_B"
    assert first["title"] == "Inscripción 2027"
    assert "terminal" not in first
    assert last["terminal"] is True and last["success"] is True

    children = first["layout"]["children"]
    assert children[0] == {"type": "TextBody", "text": "Tarda un minuto."}
    assert children[1]["type"] == "TextInput" and children[1]["label"] == "Nombre"
    assert children[1]["required"] is True
    # A question longer than the field's label goes above it as text.
    assert children[2] == {
        "type": "TextBody",
        "text": "¿Qué curso te interesa más de todos los que damos este año?",
    }
    assert children[3]["type"] == "RadioButtonsGroup"
    assert children[3]["label"] == "Elegí una opción"
    assert children[3]["data-source"][1] == {"id": "1", "title": "Inglés"}
    assert children[-1]["on-click-action"] == {
        "name": "navigate",
        "next": {"type": "screen", "name": "PAGE_B"},
        "payload": {},
    }
    footer = last["layout"]["children"][-1]
    assert footer["label"] == "Enviar"
    assert footer["on-click-action"] == {
        "name": "complete",
        "payload": {
            "alostudio_form": form.key,
            "field_a": "${screen.PAGE_A.form.field_a}",
            "field_b": "${screen.PAGE_A.form.field_b}",
            "field_c": "${form.field_c}",
            "field_d": "${form.field_d}",
        },
    }
    email = last["layout"]["children"][1]
    assert email["type"] == "TextInput" and email["input-type"] == "email"
    # It speaks the language it is given.
    english = flow_json(form, "en")
    assert english["screens"][0]["layout"]["children"][-1]["label"] == "Next"


async def test_sends_the_form_publishing_it_once(client, db_session):
    owner, _, _, conv, _, headers = await _seed(db_session, "-send")
    created = (await _create(client, owner, headers)).json()
    url = f"/api/v1/accounts/{owner.account.id}/conversations/{conv.display_id}/whatsapp/form"
    with respx.mock(assert_all_called=False) as mock:
        create, publish, send = _publishing(mock)
        one = await client.post(url, json={"form_id": created["id"]}, headers=headers)
        assert one.status_code == 200, one.text
        two = await client.post(url, json={"form_id": created["id"]}, headers=headers)
        assert two.status_code == 200, two.text
    # Created and published once; both sends reuse it.
    assert create.call_count == 1 and publish.call_count == 1 and send.call_count == 2
    sent_flow = json.loads(create.calls.last.request.content)
    assert sent_flow["categories"] == ["SURVEY"]
    assert sent_flow["name"].startswith("Inscripción 2027 · AloStudio")
    uploaded = json.loads(sent_flow["flow_json"])
    assert uploaded["version"] == "7.3"
    # In Spanish, like everything else the business sends.
    assert uploaded["screens"][-1]["layout"]["children"][-1]["label"] == "Enviar"

    form = await db_session.get(WhatsappForm, created["id"])
    assert form is not None
    assert form.meta_flows == {"WABA-FORM": {"id": "FLOW1", "status": "PUBLISHED"}}
    interactive = json.loads(send.calls.last.request.content)["interactive"]
    assert interactive["type"] == "flow"
    assert interactive["header"] == {"type": "text", "text": "Inscripción 2027"}
    assert interactive["body"] == {"text": "Completá tus datos para inscribirte."}
    assert interactive["action"]["parameters"] == {
        "flow_message_version": "3",
        "flow_id": "FLOW1",
        "flow_cta": "Inscribirme",
        "flow_token": form.key,
        "flow_action": "navigate",
        "flow_action_payload": {"screen": "PAGE_A"},
    }
    msg = await db_session.get(Message, one.json()["id"])
    assert msg is not None
    assert msg.source_id == "wamid.form1"
    assert msg.content == "Completá tus datos para inscribirte."
    assert msg.content_attributes["whatsapp_form"]["form_id"] == created["id"]


async def test_a_refused_publish_keeps_the_draft_for_next_time(client, db_session):
    owner, _, _, conv, _, headers = await _seed(db_session, "-refused")
    created = (await _create(client, owner, headers)).json()
    url = f"/api/v1/accounts/{owner.account.id}/conversations/{conv.display_id}/whatsapp/form"
    with respx.mock(assert_all_called=False) as mock:
        create, publish, send = _publishing(mock, "FLOW2")
        publish.mock(
            return_value=httpx.Response(
                400, json={"error": {"message": "Business verification required."}}
            )
        )
        refused = await client.post(url, json={"form_id": created["id"]}, headers=headers)
        assert refused.status_code == 422
        assert "Business verification required" in refused.json()["message"]
        assert send.call_count == 0
        form = await db_session.get(WhatsappForm, created["id"])
        assert form is not None
        await db_session.refresh(form)
        assert form.meta_flows == {"WABA-FORM": {"id": "FLOW2", "status": "DRAFT"}}

        publish.mock(return_value=httpx.Response(200, json={"success": True}))
        again = await client.post(url, json={"form_id": created["id"]}, headers=headers)
        assert again.status_code == 200, again.text
    assert create.call_count == 1 and publish.call_count == 2 and send.call_count == 1


async def test_a_form_meta_rejects_is_not_kept(client, db_session):
    owner, _, _, conv, _, headers = await _seed(db_session, "-invalid")
    created = (await _create(client, owner, headers)).json()
    url = f"/api/v1/accounts/{owner.account.id}/conversations/{conv.display_id}/whatsapp/form"
    with respx.mock(assert_all_called=False) as mock:
        mock.post(f"{GRAPH}/WABA-FORM/flows").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "FLOW3",
                    "success": True,
                    "validation_errors": [{"error": "INVALID_PROPERTY", "message": "Bad label."}],
                },
            )
        )
        delete = mock.delete(f"{GRAPH}/FLOW3").mock(
            return_value=httpx.Response(200, json={"success": True})
        )
        resp = await client.post(url, json={"form_id": created["id"]}, headers=headers)
    assert resp.status_code == 422
    assert resp.json()["message"] == "Meta no aceptó el formulario: Bad label."
    assert delete.call_count == 1
    form = await db_session.get(WhatsappForm, created["id"])
    assert form is not None
    await db_session.refresh(form)
    assert form.meta_flows == {}


async def test_the_preview_is_metas_link_without_publishing(client, db_session):
    owner, inbox, _, _, _, headers = await _seed(db_session, "-preview")
    created = (await _create(client, owner, headers)).json()
    with respx.mock(assert_all_called=False) as mock:
        create, publish, _ = _publishing(mock, "FLOW4")
        preview = mock.get(f"{GRAPH}/FLOW4").mock(
            return_value=httpx.Response(
                200,
                json={
                    "preview": {
                        "preview_url": "https://business.facebook.com/wa/manage/flows/FLOW4/preview/?token=x",
                        "expires_at": "2027-01-11T00:00:00+0000",
                    },
                    "id": "FLOW4",
                },
            )
        )
        resp = await client.post(
            f"/api/v1/accounts/{owner.account.id}/forms/{created['id']}/preview",
            json={"inbox_id": inbox.id},
            headers=headers,
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["preview_url"].endswith("/FLOW4/preview/?token=x")
    assert preview.calls.last.request.url.params["fields"] == "preview.invalidate(false)"
    assert create.call_count == 1 and publish.call_count == 0
    form = await db_session.get(WhatsappForm, created["id"])
    assert form is not None
    await db_session.refresh(form)
    assert form.meta_flows == {"WABA-FORM": {"id": "FLOW4", "status": "DRAFT"}}


async def test_refuses_a_closed_window_and_another_accounts_form(client, db_session):
    owner, _, _, conv, _, headers = await _seed(db_session, "-closed", last_incoming_hours=30)
    other, *_, other_headers = await _seed(db_session, "-closed-other")
    mine = (await _create(client, owner, headers)).json()
    theirs = (await _create(client, other, other_headers)).json()
    url = f"/api/v1/accounts/{owner.account.id}/conversations/{conv.display_id}/whatsapp/form"
    closed = await client.post(url, json={"form_id": mine["id"]}, headers=headers)
    assert closed.status_code == 422
    assert "24 h" in closed.json()["message"]
    foreign = await client.get(
        f"/api/v1/accounts/{owner.account.id}/forms/{theirs['id']}", headers=headers
    )
    assert foreign.status_code == 404


async def test_a_finished_form_is_the_contacts_submission(client, db_session):
    owner, inbox, channel, conv, contact, headers = await _seed(db_session, "-finished")
    created = (await _create(client, owner, headers)).json()
    form = await db_session.get(WhatsappForm, created["id"])
    assert form is not None
    answers = {
        "flow_token": form.key,
        "alostudio_form": form.key,
        "field_a": "Ana",
        "field_b": "1",
        "field_c": ["0", "2"],
        "field_d": "ana@example.com",
    }
    await process_cloud_webhook(
        db_session, channel=channel, inbox=inbox, payload=_finished("wamid.done1", answers)
    )
    msg = (await db_session.exec(select(Message).where(Message.source_id == "wamid.done1"))).first()
    assert msg is not None
    assert msg.content == (
        "Inscripción 2027\n"
        "Nombre: Ana\n"
        "¿Qué curso te interesa más de todos los que damos este año?: Inglés\n"
        "Horarios: Mañana, Noche\n"
        "Correo: ana@example.com"
    )
    assert msg.content_attributes["form_response"]["answers"] == {
        "field_a": "Ana",
        "field_b": "Inglés",
        "field_c": ["Mañana", "Noche"],
        "field_d": "ana@example.com",
    }
    await db_session.refresh(contact)
    assert contact.custom_attributes["curso"] == "Inglés"
    assert contact.custom_attributes["email_inscripcion"] == "ana@example.com"

    # A second submission is kept too.
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_finished("wamid.done2", {**answers, "field_b": "0", "field_c": ["1"]}),
    )
    rows = (
        await db_session.exec(
            select(WhatsappFormResponse).where(WhatsappFormResponse.form_id == form.id)
        )
    ).all()
    assert len(rows) == 2
    assert {r.conversation_id for r in rows} == {conv.id}

    report = await client.get(
        f"/api/v1/accounts/{owner.account.id}/forms/{form.id}", headers=headers
    )
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["responses"] == 2
    curso, horarios = body["summary"]
    assert [r["count"] for r in curso["results"]] == [1, 1, 0]
    assert [r["count"] for r in horarios["results"]] == [1, 1, 1]
    assert body["submissions"][0]["contact_name"] == "Ana Pérez"

    listed = await client.get(f"/api/v1/accounts/{owner.account.id}/forms", headers=headers)
    assert listed.json()["payload"][0]["responses"] == 2

    export = await client.get(
        f"/api/v1/accounts/{owner.account.id}/forms/{form.id}/export?format=csv",
        headers=headers,
    )
    assert export.status_code == 200
    lines = export.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("Contacto,Teléfono,Fecha,Nombre,")
    assert any(line.endswith('Inglés,"Mañana, Noche",ana@example.com') for line in lines)
    xlsx = await client.get(
        f"/api/v1/accounts/{owner.account.id}/forms/{form.id}/export?format=xlsx",
        headers=headers,
    )
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"


async def test_unknown_and_other_accounts_forms_are_not_submissions(client, db_session):
    owner, inbox, channel, *_ = await _seed(db_session, "-unknown")
    other, *_, other_headers = await _seed(db_session, "-unknown-other")
    theirs = (await _create(client, other, other_headers)).json()
    their_form = await db_session.get(WhatsappForm, theirs["id"])
    assert their_form is not None
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_finished("wamid.foreign", {"alostudio_form": their_form.key, "field_a": "X"}),
    )
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_finished("wamid.someone", {"flow_token": "unused", "name": "X"}),
    )
    for wamid in ("wamid.foreign", "wamid.someone"):
        msg = (await db_session.exec(select(Message).where(Message.source_id == wamid))).first()
        assert msg is not None
        assert "form_response" not in (msg.content_attributes or {})
    rows = (await db_session.exec(select(WhatsappFormResponse))).all()
    assert [r for r in rows if r.account_id in (owner.account.id, other.account.id)] == []


async def test_merging_contacts_keeps_their_submissions(client, db_session):
    owner, _, _, _conv, base, headers = await _seed(db_session, "-merge")
    account_id = owner.account.id
    created = (await _create(client, owner, headers)).json()
    dup = Contact(account_id=account_id, name="Ana P.", phone_number="+59899333444")
    db_session.add(dup)
    await db_session.flush()
    now = datetime.now(UTC)
    db_session.add_all(
        [
            WhatsappFormResponse(
                account_id=account_id,
                form_id=created["id"],
                contact_id=contact_id,
                answers={"field_a": name},
                submitted_at=now,
            )
            for contact_id, name in ((base.id, "Ana"), (dup.id, "Ana P."))
        ]
    )
    await db_session.flush()
    await ContactMergeAction(
        session=db_session, account_id=account_id, base=base, mergee=dup
    ).perform()
    rows = (
        await db_session.exec(
            select(WhatsappFormResponse.contact_id).where(
                WhatsappFormResponse.form_id == created["id"]
            )
        )
    ).all()
    assert list(rows) == [base.id, base.id]


async def test_a_templates_button_opens_the_form(client, db_session):
    from app.domains.whatsapp.template_processor import process_template_params

    owner, inbox, channel, _, _, headers = await _seed(db_session, "-template")
    created = (await _create(client, owner, headers)).json()
    new = {
        "name": "inscripcion",
        "category": "MARKETING",
        "language": "es",
        "components": [
            {"type": "BODY", "text": "Abrimos las inscripciones."},
            {
                "type": "BUTTONS",
                "buttons": [
                    {"type": "QUICK_REPLY", "text": "No me interesa"},
                    {"type": "FLOW", "text": "Inscribirme", "form_id": created["id"]},
                ],
            },
        ],
    }
    with respx.mock(assert_all_called=False) as mock:
        create, publish, _ = _publishing(mock, "FLOW5")
        submit = mock.post(f"{GRAPH}/WABA-FORM/message_templates").mock(
            return_value=httpx.Response(
                200, json={"id": "444", "status": "PENDING", "category": "MARKETING"}
            )
        )
        mock.get("https://graph.facebook.com/v14.0/WABA-FORM/message_templates").mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        resp = await client.post(
            f"/api/v1/accounts/{owner.account.id}/inboxes/{inbox.id}/whatsapp/templates",
            json=new,
            headers=headers,
        )
    assert resp.status_code == 200, resp.text
    # A template reaches customers: its form is published first.
    assert create.call_count == 1 and publish.call_count == 1
    buttons = json.loads(submit.calls.last.request.content)["components"][1]["buttons"]
    assert buttons == [
        {"type": "QUICK_REPLY", "text": "No me interesa"},
        {
            "type": "FLOW",
            "text": "Inscribirme",
            "flow_id": "FLOW5",
            "flow_action": "navigate",
            "navigate_screen": "PAGE_A",
        },
    ]

    # Sending it: the FLOW button always gets its component.
    approved = {
        **new,
        "status": "APPROVED",
        "components": [
            new["components"][0],
            {
                "type": "BUTTONS",
                "buttons": buttons,
            },
        ],
    }
    channel.message_templates = [approved]
    info = process_template_params(
        {"name": "inscripcion", "language": "es", "processed_params": {"body": {}}},
        channel.message_templates,
    )
    assert info is not None
    assert info["parameters"][-1] == {
        "type": "button",
        "sub_type": "flow",
        "index": "1",
        "parameters": [{"type": "action", "action": {"flow_token": "unused"}}],
    }

    # Editing it: the button goes back as Meta listed it, with the action in
    # the lower case Meta takes.
    listed = {**buttons[1], "flow_action": "NAVIGATE"}
    again = await template_buttons(
        db_session, channel=channel, components=[{"type": "BUTTONS", "buttons": [listed]}]
    )
    assert again == [{"type": "BUTTONS", "buttons": [{**listed, "flow_action": "navigate"}]}]


async def test_a_flow_meta_made_outlives_a_refused_template(strict_client, db_session):
    """Meta publishes the form, then refuses the template it goes in: the
    Flow is kept, so trying again doesn't make (and publish) another."""
    owner, inbox, _, _, _, headers = await _seed(db_session, "-outlives")
    created = (await _create(strict_client, owner, headers)).json()
    await db_session.commit()
    new = {
        "name": "inscripcion",
        "category": "MARKETING",
        "language": "es",
        "components": [
            {"type": "BODY", "text": "Abrimos las inscripciones."},
            {
                "type": "BUTTONS",
                "buttons": [{"type": "FLOW", "text": "Inscribirme", "form_id": created["id"]}],
            },
        ],
    }
    url = f"/api/v1/accounts/{owner.account.id}/inboxes/{inbox.id}/whatsapp/templates"
    with respx.mock(assert_all_called=False) as mock:
        create, publish, _ = _publishing(mock, "FLOW10")
        submit = mock.post(f"{GRAPH}/WABA-FORM/message_templates").mock(
            return_value=httpx.Response(
                400, json={"error": {"message": "Content in this language already exists."}}
            )
        )
        mock.get("https://graph.facebook.com/v14.0/WABA-FORM/message_templates").mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        refused = await strict_client.post(url, json=new, headers=headers)
        assert refused.status_code == 422, refused.text
        form = await db_session.get(WhatsappForm, created["id"])
        assert form is not None
        await db_session.refresh(form)
        assert form.meta_flows == {"WABA-FORM": {"id": "FLOW10", "status": "PUBLISHED"}}

        submit.mock(
            return_value=httpx.Response(
                200, json={"id": "445", "status": "PENDING", "category": "MARKETING"}
            )
        )
        again = await strict_client.post(url, json=new, headers=headers)
        assert again.status_code == 200, again.text
    assert create.call_count == 1 and publish.call_count == 1 and submit.call_count == 2


def test_a_zero_is_an_answer():
    """A number Meta sends as the JSON number 0 is still an answer."""
    form = WhatsappForm(
        account_id=1,
        key="k",
        title="Datos",
        message="Completá",
        cta="Abrir",
        questions=[{"key": "field_a", "type": "number", "label": "Hijos"}],
        meta_flows={},
    )
    assert _clean_answers(form, {"field_a": 0}) == {"field_a": "0"}
    assert _clean_answers(form, {"field_a": None}) == {}


async def test_deleting_a_form_retires_its_flows(client, db_session):
    owner, _, channel, _, _, headers = await _seed(db_session, "-delete")
    published = (await _create(client, owner, headers)).json()
    draft = (await _create(client, owner, headers, title="Borrador")).json()
    stuck = (await _create(client, owner, headers, title="Trabado")).json()
    in_use = (await _create(client, owner, headers, title="En uso")).json()
    for form_id, flow_id, status in (
        (published["id"], "FLOW6", "PUBLISHED"),
        (draft["id"], "FLOW7", "DRAFT"),
        (stuck["id"], "FLOW8", "PUBLISHED"),
        (in_use["id"], "FLOW9", "PUBLISHED"),
    ):
        form = await db_session.get(WhatsappForm, form_id)
        assert form is not None
        form.meta_flows = {"WABA-FORM": {"id": flow_id, "status": status}}
        db_session.add(form)
    channel.message_templates = [
        {
            "name": "inscripcion",
            "status": "APPROVED",
            "components": [
                {"type": "BODY", "text": "Abrimos las inscripciones."},
                {
                    "type": "BUTTONS",
                    "buttons": [
                        {
                            "type": "FLOW",
                            "text": "Inscribirme",
                            "flow_id": "FLOW9",
                            "flow_action": "NAVIGATE",
                            "navigate_screen": "PAGE_A",
                        }
                    ],
                },
            ],
        }
    ]
    db_session.add(channel)
    await db_session.flush()
    base = f"/api/v1/accounts/{owner.account.id}/forms"
    with respx.mock(assert_all_called=False) as mock:
        deprecate = mock.post(f"{GRAPH}/FLOW6/deprecate").mock(
            return_value=httpx.Response(200, json={"success": True})
        )
        # Meta failing on a draft doesn't keep the form: nobody can open it.
        delete = mock.delete(f"{GRAPH}/FLOW7").mock(
            return_value=httpx.Response(500, json={"error": {"message": "boom"}})
        )
        # A published one Meta won't retire stays: it would still bring answers.
        refused = mock.post(f"{GRAPH}/FLOW8/deprecate").mock(
            return_value=httpx.Response(400, json={"error": {"message": "Try again later."}})
        )
        status = mock.get(f"{GRAPH}/FLOW8").mock(
            return_value=httpx.Response(200, json={"id": "FLOW8", "status": "PUBLISHED"})
        )
        used = mock.post(f"{GRAPH}/FLOW9/deprecate").mock(
            return_value=httpx.Response(200, json={"success": True})
        )
        for form_id in (published["id"], draft["id"]):
            resp = await client.delete(f"{base}/{form_id}", headers=headers)
            assert resp.status_code == 204
        kept = await client.delete(f"{base}/{stuck['id']}", headers=headers)
        assert kept.status_code == 422
        assert "Try again later" in kept.json()["message"]
        # Deprecated by hand in WhatsApp Manager: then it goes.
        status.mock(return_value=httpx.Response(200, json={"id": "FLOW8", "status": "DEPRECATED"}))
        resp = await client.delete(f"{base}/{stuck['id']}", headers=headers)
        assert resp.status_code == 204
        # A template's button opens it: it stays, and Meta isn't asked.
        blocked = await client.delete(f"{base}/{in_use['id']}", headers=headers)
        assert blocked.status_code == 422
        assert "«inscripcion»" in blocked.json()["message"]
    assert deprecate.call_count == 1 and delete.call_count == 1
    assert refused.call_count == 2 and used.call_count == 0
    left = (
        await db_session.exec(
            select(WhatsappForm.id).where(WhatsappForm.account_id == owner.account.id)
        )
    ).all()
    assert left == [in_use["id"]]
