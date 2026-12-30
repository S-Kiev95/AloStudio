"""Complaints (reclamos): the chat and voice AIs take one only once the
customer said who they are, the team is told after the commit, the AI's
view comes in the background, and a person reviews it in CRM → Reclamos."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from sqlmodel import select

from app.core import llm
from app.core.config import get_settings
from app.domains.ai_agent import service as ai
from app.domains.calls import voice
from app.domains.complaints import assessment, service
from app.domains.complaints.models import Complaint
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactMergeAction
from app.domains.conversations.models import MESSAGE_TYPE_ACTIVITY, Conversation, Message
from app.domains.notifications.models import NOTIFICATION_TYPE_COMPLAINT_CREATED, Notification
from tests.integration import test_knowledge_agents as knowledge_agent_tests
from tests.integration import test_voice_tools as voice_tool_tests
from tests.integration.test_ai_agent import (
    _ai_bot,
    _call,
    _conversation,
    _inbox,
    _incoming,
    _member,
    _seed_user,
    _web_inbox,
)
from tests.integration.test_voice_tools import _allow, _answered
from tests.integration.test_whatsapp_calls import _headers, _ring

pytestmark = pytest.mark.integration

recorder = knowledge_agent_tests.recorder
broadcasts = voice_tool_tests.broadcasts
client = voice_tool_tests.client
seeded = voice_tool_tests.seeded
voice_ready = voice_tool_tests.voice_ready
queued = voice_tool_tests.queued

COMPLAINT = {
    "full_name": "Ana Rodríguez",
    "id_value": "ANA@example.com",
    "subject": "Cobro doble",
    "detail": "Me cobraron dos veces la cuota de noviembre, el 3 y el 5.",
    "request": "Que me devuelvan una cuota.",
}


@pytest.fixture
def announced(monkeypatch) -> list[dict[str, Any]]:
    """What would reach the team's mail, push and bell after the commit."""
    items: list[dict[str, Any]] = []

    async def record(batch: list[dict[str, Any]]) -> None:
        items.extend(batch)

    monkeypatch.setattr(service._announcements, "_run", record)
    return items


async def _settle() -> None:
    for _ in range(3):
        await asyncio.sleep(0)


async def _complaints(db_session, account_id: int) -> list[Complaint]:
    return list(
        (
            await db_session.exec(
                select(Complaint).where(Complaint.account_id == account_id).order_by(Complaint.id)
            )
        ).all()
    )


async def _taking(db_session, account_id: int, **settings: Any) -> None:
    await service.save_settings(db_session, account_id, {"enabled": True, **settings})


async def _ana(db_session, suffix: str, *, web: bool = False, bot: dict[str, Any] | None = None):
    """An account where Ana writes, who has an email on her card; ``bot``:
    its AI answers her (attached before the conversation, as in real life)."""
    owner, _ = await _seed_user(db_session, suffix)
    inbox = await (
        _web_inbox(db_session, owner) if web else _inbox(db_session, owner, auto_assign=False)
    )
    if bot is not None:
        await _ai_bot(db_session, owner, inbox, **bot)
    conv = await _conversation(db_session, owner, inbox)
    ana = await db_session.get(Contact, conv.contact_id)
    ana.name = "Ana Rodríguez"
    ana.email = "ana@example.com"
    db_session.add(ana)
    await db_session.flush()
    return owner, inbox, conv


# ---------------------------------------------------------------------------
# The chat AI
# ---------------------------------------------------------------------------
async def test_without_complaints_the_chat_ai_has_no_such_tool(db_session, recorder, monkeypatch):
    monkeypatch.setattr("app.workers.ai_agent.enqueue_after_commit", lambda *a, **k: None)
    owner, _inbox_row, conv = await _ana(db_session, "cmp-off", bot={})
    message = await _incoming(db_session, conv, "Quiero hacer un reclamo")

    recorder.replies = [
        _call("register_complaint", COMPLAINT),
        {"content": "Te paso con una persona."},
    ]
    await ai.answer(db_session, conversation_id=conv.id, message_id=message.id)

    assert "register_complaint" not in recorder.tools[0]
    assert "register_complaint" not in recorder.calls[0][0]["content"]
    assert await _complaints(db_session, owner.account.id) == []


async def test_the_chat_ai_takes_a_complaint_only_with_who_they_are(
    db_session, recorder, monkeypatch, announced
):
    monkeypatch.setattr("app.workers.ai_agent.enqueue_after_commit", lambda *a, **k: None)
    owner, inbox, conv = await _ana(db_session, "cmp-chat", bot={})
    member, _ = await _member(db_session, owner, inbox, "cmp-chat-m")
    await _taking(
        db_session,
        owner.account.id,
        id_label="correo",
        id_field="email",
        ask_for="el mes del cobro",
    )

    # Only her first name: refused, nothing registered.
    message = await _incoming(db_session, conv, "Quiero reclamar, me cobraron dos veces")
    recorder.replies = [
        _call("register_complaint", {**COMPLAINT, "full_name": "Ana"}),
        {"content": "¿Me decís tu nombre completo y tu correo?"},
    ]
    await ai.answer(db_session, conversation_id=conv.id, message_id=message.id)

    assert "register_complaint" in recorder.tools[0]
    prompt = recorder.calls[0][0]["content"]
    assert "register_complaint" in prompt and "correo" in prompt and "el mes del cobro" in prompt
    assert "nombre completo" in recorder.calls[1][-1]["content"]
    assert await _complaints(db_session, owner.account.id) == []

    # With her full name and email: registered, and the model gets the number.
    message = await _incoming(db_session, conv, "Ana Rodríguez, ANA@example.com")
    recorder.replies = [
        _call("register_complaint", COMPLAINT),
        {"content": "Listo, tu reclamo es el R-0001."},
    ]
    await ai.answer(db_session, conversation_id=conv.id, message_id=message.id)

    result = json.loads(recorder.calls[-1][-1]["content"])
    assert (result["registered"], result["number"], result["already_registered"]) == (
        True,
        "R-0001",
        False,
    )
    [row] = await _complaints(db_session, owner.account.id)
    assert (row.number, row.via, row.status) == (1, "chat", "new")
    assert (row.contact_id, row.conversation_id, row.inbox_id) == (
        conv.contact_id,
        conv.id,
        inbox.id,
    )
    assert (row.claimed_name, row.claimed_id, row.id_label) == (
        "Ana Rodríguez",
        "ANA@example.com",
        "correo",
    )
    assert row.identity == "match"
    assert row.identity_detail == {"name": "match", "id": "match"}
    assert row.request == "Que me devuelvan una cuota."
    assert row.assessment_status == "pending"  # an OpenAI key: the view comes next

    activity = (
        await db_session.exec(
            select(Message).where(
                Message.conversation_id == conv.id, Message.message_type == MESSAGE_TYPE_ACTIVITY
            )
        )
    ).all()
    assert any(
        "R-0001" in (m.content or "") and "Cobro doble" in (m.content or "") for m in activity
    )

    told = (
        await db_session.exec(
            select(Notification).where(
                Notification.primary_actor_type == "Complaint",
                Notification.primary_actor_id == row.id,
            )
        )
    ).all()
    assert {n.user_id for n in told} == {owner.user.id, member.id}
    assert {n.notification_type for n in told} == {NOTIFICATION_TYPE_COMPLAINT_CREATED}
    assert {n.meta["title"] for n in told} == {"R-0001 · Cobro doble"}

    # Mail, push, bell and the AI's view: only once it is kept.
    await _settle()
    assert announced == []
    await db_session.commit()
    await _settle()
    [item] = announced
    assert sorted(item["notifications"]) == sorted(n.id for n in told)
    assert item["assess"] == row.id


async def test_in_shadow_mode_the_ai_takes_no_complaint(db_session, recorder, monkeypatch):
    monkeypatch.setattr("app.workers.ai_agent.enqueue_after_commit", lambda *a, **k: None)
    owner, _inbox_row, conv = await _ana(db_session, "cmp-shadow", bot={"mode": "shadow"})
    await _taking(db_session, owner.account.id)
    message = await _incoming(db_session, conv, "Quiero hacer un reclamo")

    recorder.replies = [{"content": "Te paso con una persona."}]
    await ai.answer(db_session, conversation_id=conv.id, message_id=message.id)

    assert "register_complaint" not in recorder.tools[0]
    assert "register_complaint" not in recorder.calls[0][0]["content"]


async def test_on_a_website_who_they_say_they_are_is_not_proved(db_session, recorder, monkeypatch):
    """The team may have joined a stranger to Ana's card: her card is not
    compared until the website proves the email."""
    monkeypatch.setattr("app.workers.ai_agent.enqueue_after_commit", lambda *a, **k: None)
    owner, _inbox_row, conv = await _ana(db_session, "cmp-web", web=True, bot={})
    await _taking(db_session, owner.account.id, id_field="email")
    message = await _incoming(db_session, conv, "Quiero reclamar")

    recorder.replies = [_call("register_complaint", COMPLAINT), {"content": "Listo."}]
    await ai.answer(db_session, conversation_id=conv.id, message_id=message.id)

    [row] = await _complaints(db_session, owner.account.id)
    assert row.identity == "unknown"
    assert row.identity_detail == {"name": "unknown", "id": "unknown", "unproved": True}


# ---------------------------------------------------------------------------
# Registering
# ---------------------------------------------------------------------------
async def test_said_again_it_is_the_same_complaint_and_numbers_go_up(db_session, announced):
    owner, _inbox_row, conv = await _ana(db_session, "cmp-twice")
    await _taking(db_session, owner.account.id)

    async def register(subject: str) -> tuple[Complaint, bool]:
        return await service.register(
            db_session,
            conversation=conv,
            via="chat",
            proved_contact_id=conv.contact_id,
            claimed_name="Ana Rodríguez",
            claimed_id="4.123.456-7",
            subject=subject,
            detail="Me cobraron dos veces.",
        )

    first, new = await register("Cobro doble")
    again, new_again = await register("  cobro DOBLE ")
    other, _ = await register("Demora en la entrega")
    assert (new, new_again, again.id) == (True, False, first.id)
    assert [first.number, other.number] == [1, 2]
    # No field for the datum: only the name is compared.
    assert first.identity_detail == {"name": "match"}

    with pytest.raises(service.ComplaintError, match="documento de identidad o número"):
        await service.register(
            db_session,
            conversation=conv,
            via="chat",
            proved_contact_id=conv.contact_id,
            claimed_name="Ana Rodríguez",
            claimed_id="-",
            subject="Otro",
            detail="Algo.",
        )


async def test_a_building_knows_its_people_by_the_apartment(db_session, announced):
    """The datum is each business's own, however short, and so is the field
    of the card it is compared with."""
    from app.domains.custom_attributes.models import (
        CUSTOM_ATTR_MODEL_CONTACT,
        CustomAttributeDefinition,
    )

    owner, _inbox_row, conv = await _ana(db_session, "cmp-building")
    db_session.add(
        CustomAttributeDefinition(
            account_id=owner.account.id,
            attribute_display_name="Apartamento",
            attribute_key="apartamento",
            attribute_model=CUSTOM_ATTR_MODEL_CONTACT,
        )
    )
    ana = await db_session.get(Contact, conv.contact_id)
    ana.custom_attributes = {"apartamento": "4"}
    db_session.add(ana)
    await db_session.flush()
    await _taking(
        db_session,
        owner.account.id,
        id_label="número de apartamento",
        id_field="attr:apartamento",
    )

    async def register(said: str) -> Complaint:
        complaint, _ = await service.register(
            db_session,
            conversation=conv,
            via="chat",
            proved_contact_id=conv.contact_id,
            claimed_name="Ana Rodríguez",
            claimed_id=said,
            subject=f"Ascensor roto ({said})",
            detail="Hace un mes que no anda.",
        )
        return complaint

    assert (await register("4")).identity_detail == {"name": "match", "id": "match"}
    assert (await register("5")).identity_detail == {"name": "match", "id": "mismatch"}
    with pytest.raises(service.ComplaintError, match="Falta su número de apartamento"):
        await register("no lo sabe")


async def test_an_account_that_takes_no_complaints_refuses_them(db_session):
    owner, _inbox_row, conv = await _ana(db_session, "cmp-refuse")
    await service.save_settings(
        db_session, owner.account.id, {"enabled": False, "rules": "Solo cobros."}
    )
    with pytest.raises(service.ComplaintError, match="no toma reclamos"):
        await service.register(
            db_session,
            conversation=conv,
            via="chat",
            proved_contact_id=conv.contact_id,
            claimed_name="Ana Rodríguez",
            claimed_id="1234567",
            subject="Cobro",
            detail="Algo.",
        )


async def test_the_team_hears_of_it_only_if_it_is_kept(db_session, announced, monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "")
    owner, _inbox_row, conv = await _ana(db_session, "cmp-kept")
    await _taking(db_session, owner.account.id)

    async def register(subject: str) -> Complaint:
        complaint, _ = await service.register(
            db_session,
            conversation=conv,
            via="chat",
            proved_contact_id=conv.contact_id,
            claimed_name="Ana Rodríguez",
            claimed_id="1234567",
            subject=subject,
            detail="Algo pasó.",
        )
        return complaint

    async with db_session.begin_nested():  # as the AI's tools run
        kept = await register("Cobro doble")
    await _settle()
    assert announced == []  # the outer transaction may still roll back

    with pytest.raises(RuntimeError):
        async with db_session.begin_nested():
            await register("Demora")
            raise RuntimeError("the tool failed")

    await db_session.commit()
    await _settle()
    assert len(announced) == 1
    assert announced[0]["assess"] is None  # no OpenAI key here: no view
    told = (
        await db_session.exec(
            select(Notification).where(Notification.primary_actor_type == "Complaint")
        )
    ).all()
    assert {n.primary_actor_id for n in told} == {kept.id}
    assert set(announced[0]["notifications"]) == {n.id for n in told}


async def test_a_merged_contact_keeps_its_complaints(db_session):
    owner, _inbox_row, conv = await _ana(db_session, "cmp-merge")
    await _taking(db_session, owner.account.id)
    complaint, _ = await service.register(
        db_session,
        conversation=conv,
        via="chat",
        proved_contact_id=conv.contact_id,
        claimed_name="Ana Rodríguez",
        claimed_id="1234567",
        subject="Cobro",
        detail="Algo pasó.",
    )
    base = Contact(account_id=owner.account.id, name="Ana R.")
    db_session.add(base)
    await db_session.flush()
    mergee = await db_session.get(Contact, conv.contact_id)

    await ContactMergeAction(
        session=db_session, account_id=owner.account.id, base=base, mergee=mergee
    ).perform()

    await db_session.refresh(complaint)
    assert complaint.contact_id == base.id


# ---------------------------------------------------------------------------
# The voice AI
# ---------------------------------------------------------------------------
async def test_the_voice_ai_takes_a_complaint_for_the_caller(
    db_session, seeded, voice_ready, queued, announced
):
    await _allow(db_session, seeded)
    await _taking(db_session, seeded["account"].id, id_label="número de celular", id_field="phone")

    sent, call = await _answered(db_session, seeded)

    assert "register_complaint" in [tool["name"] for tool in sent["tools"]]
    assert "register_complaint" in sent["instructions"]
    assert "número de celular" in sent["instructions"]
    assert "un reclamo, " not in sent["instructions"]  # not handed to a person first
    result = await voice.run_tool(
        db_session,
        provider_call_id="wacid.ABC",
        name="register_complaint",
        arguments={
            "full_name": "Lucía Pereira",
            "id_value": "091 234 567",
            "subject": "No me llegó el certificado",
            "detail": "Terminé el curso en octubre y no me llegó el certificado.",
        },
    )
    assert (result["registered"], result["number"]) == (True, "R-0001")
    [row] = await _complaints(db_session, seeded["account"].id)
    assert (row.via, row.contact_id, row.identity) == ("call", call.contact_id, "match")


async def test_without_complaints_the_voice_ai_hands_them_to_a_person(
    db_session, seeded, voice_ready, queued
):
    await _allow(db_session, seeded)
    sent, _call_row = await _answered(db_session, seeded)
    assert "register_complaint" not in [tool["name"] for tool in sent["tools"]]
    assert "un reclamo" in sent["instructions"]
    assert "register_complaint" not in sent["instructions"]


# ---------------------------------------------------------------------------
# The AI's view (assessment)
# ---------------------------------------------------------------------------
class _Model:
    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.calls: list[list[dict[str, Any]]] = []

    async def __call__(self, *, messages, response_format=None, **_: Any) -> dict[str, Any]:
        self.calls.append(messages)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return {"content": answer}


async def _one(db_session, suffix: str, monkeypatch) -> Complaint:
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test")
    owner, _inbox_row, conv = await _ana(db_session, suffix)
    await _taking(
        db_session, owner.account.id, rules="Se devuelve un cobro doble dentro de los 30 días."
    )
    complaint, _ = await service.register(
        db_session,
        conversation=conv,
        via="chat",
        proved_contact_id=conv.contact_id,
        claimed_name="Ana Rodríguez",
        claimed_id="1234567",
        subject="Cobro doble",
        detail="Me cobraron dos veces la cuota.",
        request="Que me devuelvan una.",
    )
    return complaint


async def test_the_ai_says_whether_it_falls_within_the_rules(db_session, monkeypatch, announced):
    complaint = await _one(db_session, "cmp-view", monkeypatch)
    model = _Model(
        json.dumps(
            {
                "basis": "Se devuelve un cobro doble dentro de los 30 días.",
                "verdict": "likely",
                "reason": "La regla de cobro doble lo cubre.",
            }
        )
    )
    monkeypatch.setattr(llm, "chat_completion", model)

    assert await assessment.assess_pending(db_session) == 1

    assert (complaint.assessment, complaint.assessment_status) == ("likely", "done")
    assert complaint.assessment_reason == "La regla de cobro doble lo cubre."
    asked = model.calls[0][1]["content"]
    assert "Se devuelve un cobro doble dentro de los 30 días." in asked
    assert "Que me devuelvan una." in asked
    # Who they are is not part of it: a person checks that.
    assert "Ana Rodríguez" not in asked and "1234567" not in asked
    assert await assessment.assess_pending(db_session) == 0  # done: not again


async def test_after_three_failures_the_view_is_given_up(db_session, monkeypatch, announced):
    complaint = await _one(db_session, "cmp-fail", monkeypatch)
    model = _Model(llm.LlmError("down"), "no es json", llm.LlmError("down"))
    monkeypatch.setattr(llm, "chat_completion", model)

    for _ in range(4):
        await assessment.assess_pending(db_session)

    assert len(model.calls) == 3
    assert (complaint.assessment, complaint.assessment_status) == (None, "failed")
    # A person asks for it again: it starts over.
    model.answers = [
        json.dumps({"basis": "", "verdict": "unclear", "reason": "Falta la fecha del cobro."})
    ]
    assert await assessment.assess(db_session, complaint, again=True) is True
    assert (complaint.assessment, complaint.assessment_attempts) == ("unclear", 1)


# ---------------------------------------------------------------------------
# CRM → Reclamos (the API)
# ---------------------------------------------------------------------------
async def _called_in(db_session, seeded) -> Complaint:
    await _taking(db_session, seeded["account"].id)
    call = await _ring(db_session, seeded)
    conversation = await db_session.get(Conversation, call.conversation_id)
    complaint, _ = await service.register(
        db_session,
        conversation=conversation,
        via="call",
        proved_contact_id=call.contact_id,
        claimed_name="Lucía Pereira",
        claimed_id="4.123.456-7",
        subject="Certificado",
        detail="No me llegó el certificado.",
    )
    return complaint


async def test_a_person_reviews_it_in_the_crm(db_session, seeded, client, broadcasts, announced):
    complaint = await _called_in(db_session, seeded)
    base = f"/api/v1/accounts/{seeded['account'].id}/complaints"
    admin = await _headers(db_session, seeded["admin"])
    agent = await _headers(db_session, seeded["agent"])  # a member of the inbox
    outsider = await _headers(db_session, seeded["outsider"])  # in the account, not the inbox

    listed = (await client.get(base, headers=agent)).json()
    assert [c["code"] for c in listed["payload"]] == ["R-0001"]
    assert listed["meta"]["count"] == 1 and listed["meta"]["by_status"] == {"new": 1}
    first = listed["payload"][0]
    assert first["contact"]["name"] == "Lucía Pereira" and first["inbox_name"] == "WhatsApp CTC"
    assert first["conversation_display_id"] is not None
    assert (await client.get(base, headers=outsider)).json()["payload"] == []
    assert (await client.get(f"{base}/{complaint.id}", headers=outsider)).status_code == 404
    assert len((await client.get(base, params={"q": "r-1"}, headers=admin)).json()["payload"]) == 1
    assert (await client.get(base, params={"q": "certif"}, headers=admin)).json()["meta"][
        "count"
    ] == 1
    assert (await client.get(base, params={"q": "otra cosa"}, headers=admin)).json()["meta"][
        "count"
    ] == 0

    reviewed = await client.patch(
        f"{base}/{complaint.id}",
        json={
            "status": "resolved",
            "identity_verified": True,
            "notes": "Se reenvió el certificado.",
        },
        headers=agent,
    )
    assert reviewed.status_code == 200, reviewed.text
    body = reviewed.json()
    assert (body["status"], body["identity_verified"], body["notes"]) == (
        "resolved",
        True,
        "Se reenvió el certificado.",
    )
    assert body["reviewed_by"] == "Sofía" and body["closed_at"] is not None
    assert (await client.get(base, params={"status": "open"}, headers=agent)).json()["meta"][
        "count"
    ] == 0
    bad = await client.patch(f"{base}/{complaint.id}", json={"status": "cerrado"}, headers=agent)
    assert bad.status_code == 422 and bad.json()["code"] == "complaints.status"

    # Reopened: no longer closed.
    reopened = await client.patch(
        f"{base}/{complaint.id}", json={"status": "in_review"}, headers=agent
    )
    assert reopened.json()["closed_at"] is None

    assert (await client.delete(f"{base}/{complaint.id}", headers=agent)).status_code in (401, 403)
    assert (await client.delete(f"{base}/{complaint.id}", headers=admin)).status_code == 200
    assert (await client.get(f"{base}/{complaint.id}", headers=admin)).status_code == 404


async def test_the_settings_are_the_administrators(db_session, seeded, client, broadcasts):
    base = f"/api/v1/accounts/{seeded['account'].id}/complaints/settings"
    admin = await _headers(db_session, seeded["admin"])
    agent = await _headers(db_session, seeded["agent"])

    shown = (await client.get(base, headers=agent)).json()
    assert (shown["enabled"], shown["id_label"]) == (False, "")
    assert (await client.put(base, json={"enabled": True}, headers=agent)).status_code in (401, 403)
    saved = await client.put(
        base,
        json={
            "enabled": True,
            "id_label": "número de socio",
            "id_field": "phone",
            "rules": "Solo cobros.",
        },
        headers=admin,
    )
    assert saved.status_code == 200, saved.text
    assert (saved.json()["enabled"], saved.json()["id_field"]) == (True, "phone")
    missing = await client.put(base, json={"id_field": "attr:socio"}, headers=admin)
    assert missing.status_code == 422 and missing.json()["code"] == "complaints.id_field"


async def test_asking_the_view_again_needs_openai(
    db_session, seeded, client, broadcasts, announced, monkeypatch
):
    monkeypatch.setattr(get_settings(), "openai_api_key", "")
    complaint = await _called_in(db_session, seeded)
    assert complaint.assessment_status == "off"
    url = f"/api/v1/accounts/{seeded['account'].id}/complaints/{complaint.id}/assess"
    admin = await _headers(db_session, seeded["admin"])

    refused = await client.post(url, headers=admin)
    assert (
        refused.status_code == 422 and refused.json()["code"] == "complaints.assessment_unavailable"
    )

    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test")
    monkeypatch.setattr(
        llm,
        "chat_completion",
        _Model(
            json.dumps(
                {"basis": "Solo certificados.", "verdict": "unlikely", "reason": "No lo cubre."}
            )
        ),
    )
    again = await client.post(url, headers=admin)
    assert again.status_code == 200, again.text
    assert (again.json()["assessment"], again.json()["assessment_status"]) == ("unlikely", "done")


# ---------------------------------------------------------------------------
# MCP
# ---------------------------------------------------------------------------
async def test_mcp_reads_them_with_the_users_permissions(db_session, seeded, announced):
    from tests.integration.test_knowledge_agents import _mcp

    complaint = await _called_in(db_session, seeded)
    account, outsider = seeded["account"], seeded["outsider"]

    mine = await _mcp(
        db_session, outsider, account, user_scoped=True, tool="list_complaints", args={}
    )
    assert mine["total"] == 0
    everything = await _mcp(
        db_session, outsider, account, user_scoped=False, tool="list_complaints", args={}
    )
    assert [c["id"] for c in everything["complaints"]] == [complaint.id]

    found = await _mcp(
        db_session,
        seeded["agent"],
        account,
        user_scoped=True,
        tool="get_complaint",
        args={"number": "R-0001"},
    )
    assert (found["code"], found["subject"]) == ("R-0001", "Certificado")
    with pytest.raises(Exception, match="not found"):
        await _mcp(
            db_session,
            outsider,
            account,
            user_scoped=True,
            tool="get_complaint",
            args={"number": "1"},
        )
