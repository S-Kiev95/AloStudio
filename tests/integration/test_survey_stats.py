"""F20 — the statistics of a poll and of a form through the API: which
messages count as their sends (a chat, a campaign, a template whose button
opens the form, Instagram), the funnel, each source, each question, two
questions crossed, and the breakdown table as a spreadsheet."""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.campaigns.models import CAMPAIGN_TYPE_ONE_OFF, Campaign
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder
from app.domains.conversations.models import (
    MESSAGE_STATUS_DELIVERED,
    MESSAGE_STATUS_FAILED,
    MESSAGE_STATUS_READ,
    MESSAGE_STATUS_SENT,
    MESSAGE_TYPE_OUTGOING,
    Message,
)
from app.domains.conversations.service import ConversationBuilderParams, create_conversation
from app.domains.forms.models import WhatsappForm, WhatsappFormResponse
from app.domains.inboxes.models import WHATSAPP_PROVIDER_CLOUD, WhatsappChannel
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.polls.models import Poll, PollAnswer
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.domains.users.models import ACCOUNT_USER_ROLE_AGENT, AccountUser
from app.main import app

pytestmark = pytest.mark.integration

NOW = datetime.now(UTC)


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


async def _auth(db_session, user) -> dict[str, str]:
    headers, new_tokens = create_new_auth_token(user_tokens=user.tokens, uid=user.uid)
    user.tokens = new_tokens
    db_session.add(user)
    await db_session.flush()
    return headers.as_response_headers()


async def _conversation(db_session, account_id: int, inbox, phone: str):
    contact = Contact(account_id=account_id, name=f"Contacto {phone}", phone_number=phone)
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id=phone
    ).perform()
    return await create_conversation(
        db_session, contact_inbox=ci, params=ConversationBuilderParams()
    )


async def _seed(db_session, suffix: str):
    """An account with a WhatsApp Cloud inbox and four contacts, each with a
    conversation."""
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@stats.example.com",
            account_name=f"STATS{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    result = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="WA",
            channel_type="whatsapp",
            channel_params={
                "phone_number": f"+5985{abs(hash(suffix)) % 10**7:07d}",
                "provider": WHATSAPP_PROVIDER_CLOUD,
                "provider_config": {
                    "api_key": "tok",
                    "phone_number_id": "PNSTATS",
                    "business_account_id": "WABA-STATS",
                },
            },
        ),
    ).perform()
    convs = [
        await _conversation(db_session, owner.account.id, result.inbox, f"+5989911{i:04d}")
        for i in range(4)
    ]
    campaign = Campaign(
        account_id=owner.account.id,
        inbox_id=result.inbox.id,
        display_id=1,
        title="Promo diciembre",
        message="¡Inscribite!",
        campaign_type=CAMPAIGN_TYPE_ONE_OFF,
        enabled=True,
    )
    db_session.add(campaign)
    await db_session.flush()
    headers = await _auth(db_session, owner.user)
    channel = result.channel
    assert isinstance(channel, WhatsappChannel)
    return owner, result.inbox, channel, convs, campaign, headers


def _out(conv, *, status: int, hours_ago: float, content=None, additional=None) -> Message:
    return Message(
        account_id=conv.account_id,
        inbox_id=conv.inbox_id,
        conversation_id=conv.id,
        message_type=MESSAGE_TYPE_OUTGOING,
        content="…",
        status=status,
        content_attributes=content or {},
        additional_attributes=additional or {},
        created_at=NOW - timedelta(hours=hours_ago),
    )


async def test_a_polls_statistics_by_source_and_its_breakdown(client, db_session):
    owner, _, _, convs, campaign, headers = await _seed(db_session, f"poll{secrets.token_hex(3)}")
    poll = Poll(
        account_id=owner.account.id,
        question="¿Qué curso?",
        options=["Excel", "Inglés"],
        created_at=NOW - timedelta(days=1),
    )
    db_session.add(poll)
    await db_session.flush()
    chat = {"whatsapp_poll": {"poll_id": poll.id}}
    by_campaign = {
        "campaign_id": campaign.id,
        "template_params": {"name": "promo", "poll_id": poll.id},
    }
    db_session.add_all(
        [
            _out(convs[0], status=MESSAGE_STATUS_READ, hours_ago=2, content=chat),
            _out(convs[1], status=MESSAGE_STATUS_DELIVERED, hours_ago=2, content=chat),
            _out(convs[2], status=MESSAGE_STATUS_READ, hours_ago=1, additional=by_campaign),
            _out(convs[3], status=MESSAGE_STATUS_FAILED, hours_ago=1, additional=by_campaign),
            # Another poll's send doesn't count.
            _out(
                convs[3],
                status=MESSAGE_STATUS_READ,
                hours_ago=1,
                content={"whatsapp_poll": {"poll_id": 0}},
            ),
            # Nor one from before the poll was made (a day ago).
            _out(convs[1], status=MESSAGE_STATUS_READ, hours_ago=48, content=chat),
        ]
    )
    for conv, index, minutes_ago in ((convs[0], 0, 110), (convs[2], 1, 30)):
        db_session.add(
            PollAnswer(
                account_id=owner.account.id,
                poll_id=poll.id,
                contact_id=conv.contact_id,
                conversation_id=conv.id,
                option_index=index,
                option=poll.options[index],
                answered_at=NOW - timedelta(minutes=minutes_ago),
            )
        )
    await db_session.flush()

    base = f"/api/v1/accounts/{owner.account.id}/polls/{poll.id}"
    resp = await client.get(f"{base}/stats?timezone_offset=-3", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["poll"]["question"] == "¿Qué curso?"
    funnel = body["funnel"]
    assert (funnel["messages"], funnel["failed"], funnel["reached"]) == (4, 1, 3)
    assert (funnel["answered"], funnel["pending"], funnel["response_rate"]) == (2, 1, 66.7)
    # 10 minutes after the chat send, 30 after the campaign's.
    assert body["timing"]["median_minutes"] == 20.0
    sources = {s["key"]: s for s in body["sources"]}
    assert list(sources) == ["chat", f"campaign:{campaign.id}"]
    assert sources[f"campaign:{campaign.id}"]["label"] == "Promo diciembre"
    assert [s["answers"] for s in sources.values()] == [1, 1]
    [question] = body["questions"]
    assert [(o["option"], o["count"], o["percent"]) for o in question["options"]] == [
        ("Excel", 1, 50.0),
        ("Inglés", 1, 50.0),
    ]
    assert {"section": "Envíos", "item": "Respondieron", "value": 2, "percent": 66.7} in body[
        "breakdown"
    ]

    resp = await client.get(f"{base}/stats?source=campaign:{campaign.id}", headers=headers)
    only = resp.json()
    assert (only["funnel"]["messages"], only["funnel"]["reached"], only["funnel"]["answered"]) == (
        2,
        1,
        1,
    )
    assert [o["count"] for o in only["questions"][0]["options"]] == [0, 1]

    since = int((NOW - timedelta(minutes=45)).timestamp())
    resp = await client.get(f"{base}/stats?since={since}", headers=headers)
    recent = resp.json()
    # Only the campaign's sends are this recent; only its answer too.
    assert (recent["funnel"]["messages"], recent["answers"]["total"]) == (0, 1)

    resp = await client.get(f"{base}/stats/export?format=csv", headers=headers)
    assert resp.status_code == 200
    assert 'filename="encuesta-' in resp.headers["content-disposition"]
    text = resp.content.decode("utf-8-sig")
    assert text.splitlines()[0] == "Sección,Detalle,Valor,Porcentaje (%)"
    assert "Envíos,Respondieron,2,66.7" in text
    assert "¿Qué curso?,Excel,1,50.0" in text
    resp = await client.get(f"{base}/stats/export?format=xlsx", headers=headers)
    assert resp.status_code == 200 and resp.content[:2] == b"PK"
    resp = await client.get(f"{base}/stats/export?format=pdf", headers=headers)
    assert resp.status_code == 422


QUESTIONS = [
    {
        "key": "turno",
        "type": "choice",
        "label": "Turno",
        "options": ["Mañana", "Tarde"],
        "required": True,
    },
    {"key": "cursos", "type": "multi", "label": "Cursos", "options": ["Excel", "Inglés", "Python"]},
    {"key": "edad", "type": "number", "label": "Edad"},
    {"key": "inicio", "type": "date", "label": "Inicio"},
    {"key": "idea", "type": "long_text", "label": "Idea"},
]


async def test_a_forms_statistics_crossed_questions_and_exports(client, db_session):
    owner, _, channel, convs, campaign, headers = await _seed(
        db_session, f"form{secrets.token_hex(3)}"
    )
    form = WhatsappForm(
        account_id=owner.account.id,
        key=secrets.token_hex(8),
        title="Inscripción",
        message="Completá tus datos.",
        cta="Abrir",
        questions=QUESTIONS,
        meta_flows={"WABA-STATS": {"id": "FLOW9", "status": "PUBLISHED"}},
        created_at=NOW - timedelta(days=1),
    )
    db_session.add(form)
    # The approved template whose button opens the form's Flow.
    channel.message_templates = [
        {
            "name": "inscripcion",
            "language": "es",
            "components": [
                {
                    "type": "BUTTONS",
                    "buttons": [{"type": "FLOW", "text": "Abrir", "flow_id": "FLOW9"}],
                }
            ],
        }
    ]
    db_session.add(channel)
    other_number = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="WA 2",
            channel_type="whatsapp",
            channel_params={
                "phone_number": f"+5986{abs(hash(form.key)) % 10**7:07d}",
                "provider": WHATSAPP_PROVIDER_CLOUD,
                "provider_config": {
                    "api_key": "tok",
                    "phone_number_id": "PNSTATS2",
                    "business_account_id": "WABA-STATS",
                },
            },
        ),
    ).perform()
    second = await _conversation(db_session, owner.account.id, other_number.inbox, "+59899119999")
    await db_session.flush()
    db_session.add_all(
        [
            _out(
                convs[0],
                status=MESSAGE_STATUS_READ,
                hours_ago=3,
                content={"whatsapp_form": {"form_id": form.id}},
            ),
            _out(
                convs[1],
                status=MESSAGE_STATUS_DELIVERED,
                hours_ago=3,
                additional={"campaign_id": campaign.id, "template_params": {"name": "inscripcion"}},
            ),
            # Another template isn't the form.
            _out(
                convs[2],
                status=MESSAGE_STATUS_READ,
                hours_ago=3,
                additional={"template_params": {"name": "otra"}},
            ),
            _out(
                convs[3],
                status=MESSAGE_STATUS_SENT,
                hours_ago=3,
                content={"instagram_form": {"form_id": form.id}},
            ),
            # The template, from another number of the same WhatsApp account.
            _out(
                second,
                status=MESSAGE_STATUS_DELIVERED,
                hours_ago=3,
                additional={"template_params": {"name": "inscripcion"}},
            ),
        ]
    )
    submissions = [
        (
            convs[0],
            120,
            {
                "turno": "Mañana",
                "cursos": ["Excel", "Python"],
                "edad": "20",
                "inicio": "2027-03-01",
                "idea": "Más horarios",
            },
        ),
        (
            convs[0],
            60,
            {"turno": "Mañana", "cursos": ["Excel"], "edad": "22", "idea": "más horarios"},
        ),
        (convs[1], 150, {"turno": "Tarde", "cursos": ["Inglés"], "edad": "30"}),
        (convs[3], 60, {"turno": "Tarde", "cursos": ["Excel"]}),
    ]
    for conv, minutes_ago, answers in submissions:
        db_session.add(
            WhatsappFormResponse(
                account_id=owner.account.id,
                form_id=form.id,
                contact_id=conv.contact_id,
                conversation_id=conv.id,
                answers=answers,
                submitted_at=NOW - timedelta(minutes=minutes_ago),
            )
        )
    await db_session.flush()

    base = f"/api/v1/accounts/{owner.account.id}/forms/{form.id}"
    resp = await client.get(f"{base}/stats", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    funnel = body["funnel"]
    assert (funnel["messages"], funnel["reached"], funnel["answered"], funnel["response_rate"]) == (
        4,
        4,
        3,
        75.0,
    )
    assert body["answers"] == {"total": 4, "contacts": 3, "repeat_contacts": 1}
    sources = {s["key"]: s["answers"] for s in body["sources"]}
    assert sources == {"chat": 2, "instagram": 1, f"campaign:{campaign.id}": 1}
    questions = {q["key"]: q for q in body["questions"]}
    assert [o["percent"] for o in questions["turno"]["options"]] == [50.0, 50.0]
    cursos = questions["cursos"]
    assert [(o["count"], o["percent"]) for o in cursos["options"]] == [
        (3, 75.0),
        (1, 25.0),
        (1, 25.0),
    ]
    assert cursos["avg_picked"] == 1.25
    edad = questions["edad"]
    assert (edad["answered"], edad["skipped"], edad["avg"], edad["min"], edad["max"]) == (
        3,
        1,
        24.0,
        20,
        30,
    )
    assert (questions["inicio"]["answered"], questions["inicio"]["skipped"]) == (1, 3)
    # Written two ways: shown as the latest one.
    assert [(x["value"], x["count"]) for x in questions["idea"]["top"]] == [("más horarios", 2)]

    resp = await client.get(f"{base}/crosstab?row=turno&column=cursos", headers=headers)
    assert resp.status_code == 200, resp.text
    cross = resp.json()
    assert cross["total"] == 4
    assert [(r["option"], r["total"], [c["count"] for c in r["cells"]]) for r in cross["rows"]] == [
        ("Mañana", 2, [2, 0, 1]),
        ("Tarde", 2, [1, 1, 0]),
    ]
    assert [c["percent"] for c in cross["rows"][0]["cells"]] == [100.0, 0.0, 50.0]
    assert [c["count"] for c in cross["column_totals"]] == [3, 1, 1]
    for bad in ("row=edad&column=cursos", "row=turno&column=turno", "row=x&column=cursos"):
        resp = await client.get(f"{base}/crosstab?{bad}", headers=headers)
        assert resp.status_code == 422, bad

    resp = await client.get(
        f"{base}/crosstab/export?row=turno&column=cursos&format=csv", headers=headers
    )
    assert resp.status_code == 200
    lines = resp.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "Turno / Cursos,Excel,Inglés,Python,Total"
    assert lines[1] == "Mañana,2,0,1,2"
    assert lines[-1] == "Total,3,1,1,4"

    resp = await client.get(f"{base}/stats/export?format=csv&source=instagram", headers=headers)
    text = resp.content.decode("utf-8-sig")
    assert "Origen: Instagram,Respuestas recibidas,1," in text
    assert "Turno,Tarde,1,100.0" in text
    # Only the source picked has its rows.
    assert "Origen: Chat" not in text
    for path in ("stats/export?format=pdf", "crosstab/export?row=turno&column=cursos&format=pdf"):
        resp = await client.get(f"{base}/{path}", headers=headers)
        assert resp.status_code == 422, path


@pytest.mark.parametrize(
    "path",
    [
        "polls/{poll}/stats",
        "polls/{poll}/stats/export",
        "forms/{form}/stats",
        "forms/{form}/stats/export",
        "forms/{form}/crosstab?row=turno&column=cursos",
        "forms/{form}/crosstab/export?row=turno&column=cursos",
    ],
)
async def test_only_the_accounts_administrators_see_them(client, db_session, path):
    owner, _, _, _, _, _ = await _seed(db_session, f"own{secrets.token_hex(3)}")
    poll = Poll(account_id=owner.account.id, question="¿Qué curso?", options=["A", "B"])
    form = WhatsappForm(
        account_id=owner.account.id,
        key=secrets.token_hex(8),
        title="Inscripción",
        message="Completá tus datos.",
        cta="Abrir",
        questions=QUESTIONS,
    )
    db_session.add_all([poll, form])
    await db_session.flush()
    url = path.format(poll=poll.id, form=form.id)

    # An agent of the account: they'd see every contact's answers.
    agent = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"agent{secrets.token_hex(3)}@stats.example.com",
            account_name="Agent's own",
            user_full_name="Agent",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    db_session.add(
        AccountUser(
            account_id=owner.account.id, user_id=agent.user.id, role=ACCOUNT_USER_ROLE_AGENT
        )
    )
    await db_session.flush()
    agent_headers = await _auth(db_session, agent.user)
    resp = await client.get(f"/api/v1/accounts/{owner.account.id}/{url}", headers=agent_headers)
    assert resp.status_code == 401, resp.text

    # Another account's administrator, from their own account: not found.
    other, _, _, _, _, other_headers = await _seed(db_session, f"oth{secrets.token_hex(3)}")
    resp = await client.get(f"/api/v1/accounts/{other.account.id}/{url}", headers=other_headers)
    assert resp.status_code == 404, resp.text
