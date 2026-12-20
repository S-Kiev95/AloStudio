"""The voice AI's Agenda and CRM tools (agente-ia, paso 3): the chat AI's
own tools, bound to the call's conversation, each one only when the
inbox allows it. The voice process and Meta are mocked with respx."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import respx
from sqlmodel import select

from app.domains.appointments.models import Appointment
from app.domains.calls import voice
from app.domains.calls.models import AI_MODE_ALWAYS, CallInboxSettings
from app.domains.contacts.models import Contact
from app.domains.conversations.models import MESSAGE_TYPE_ACTIVITY, Message
from app.domains.working_hours.models import WorkingHour
from tests.integration import test_voice_calls as voice_tests
from tests.integration.test_ai_agent import _open_every_day
from tests.integration.test_voice_calls import _mock_voice
from tests.integration.test_whatsapp_calls import (
    _headers,
    _meta_settings_mocks,
    _mock_meta_calls,
    _ring,
)

pytestmark = pytest.mark.integration

broadcasts = voice_tests.broadcasts
client = voice_tests.client
seeded = voice_tests.seeded
voice_ready = voice_tests.voice_ready
queued = voice_tests.queued

ZONE = ZoneInfo("America/Montevideo")


async def _allow(db_session, seeded, **flags) -> CallInboxSettings:
    row = await db_session.get(CallInboxSettings, seeded["inbox"].id)
    row.ai_mode = AI_MODE_ALWAYS
    for key, value in flags.items():
        setattr(row, key, value)
    db_session.add(row)
    inbox = seeded["inbox"]
    inbox.timezone = "America/Montevideo"
    inbox.working_hours_enabled = True
    db_session.add(inbox)
    rows = (
        await db_session.exec(select(WorkingHour).where(WorkingHour.inbox_id == inbox.id))
    ).all()
    _open_every_day(rows)
    for r in rows:
        db_session.add(r)
    await db_session.flush()
    return row


async def _answered(db_session, seeded) -> tuple[dict, object]:
    call = await _ring(db_session, seeded)
    with respx.mock:
        service = _mock_voice()
        _mock_meta_calls()
        assert await voice.answer_with_ai(db_session, call_id=call.id) == "answered"
    return json.loads(service.calls.last.request.content), call


async def test_without_permission_the_voice_ai_only_talks(db_session, seeded, voice_ready, queued):
    await _allow(db_session, seeded)
    sent, _call = await _answered(db_session, seeded)

    assert sent["tools"] == []
    # It hands bookings to a person and isn't told about tools it lacks.
    assert "inscribirse, reservar, comprar" in sent["instructions"]
    assert "book_appointment" not in sent["instructions"]
    result = await voice.run_tool(
        db_session, provider_call_id="wacid.ABC", name="book_appointment", arguments={}
    )
    assert "no existe" in result["error"]


async def test_the_voice_ai_books_for_the_caller(db_session, seeded, voice_ready, queued):
    await _allow(db_session, seeded, ai_can_book=True, ai_slot_minutes=30)
    sent, call = await _answered(db_session, seeded)

    assert [tool["name"] for tool in sent["tools"]] == ["list_free_times", "book_appointment"]
    assert sent["tools"][1]["parameters"]["required"] == ["starts_at"]
    instructions = sent["instructions"]
    assert "book_appointment" in instructions and "list_free_times" in instructions
    assert "inscribirse, comprar" in instructions  # booking isn't handed off
    assert "Ahora es " in instructions and "(America/Montevideo)" in instructions

    free = await voice.run_tool(
        db_session, provider_call_id="wacid.ABC", name="list_free_times", arguments={}
    )
    assert free["minutes"] == 30 and free["free_times"]
    starts = free["free_times"][0]
    booked = await voice.run_tool(
        db_session,
        provider_call_id="wacid.ABC",
        name="book_appointment",
        arguments={"starts_at": starts},
    )
    assert "error" not in booked, booked
    appointment = (
        await db_session.exec(select(Appointment).where(Appointment.contact_id == call.contact_id))
    ).one()
    assert appointment.starts_at == datetime.fromisoformat(starts)
    assert appointment.ends_at == appointment.starts_at + timedelta(minutes=30)
    activities = (
        await db_session.exec(
            select(Message.content).where(
                Message.conversation_id == call.conversation_id,
                Message.message_type == MESSAGE_TYPE_ACTIVITY,
            )
        )
    ).all()
    assert any((text or "").startswith("La IA hizo: Cita") for text in activities)

    # The CRM stays closed: the inbox didn't allow it.
    refused = await voice.run_tool(
        db_session,
        provider_call_id="wacid.ABC",
        name="save_contact_details",
        arguments={"email": "lucia@example.com"},
    )
    assert "no existe" in refused["error"]


async def test_the_voice_ai_fills_in_the_callers_data(db_session, seeded, voice_ready, queued):
    await _allow(db_session, seeded, ai_can_update_crm=True)
    sent, call = await _answered(db_session, seeded)

    assert {tool["name"] for tool in sent["tools"]} == {
        "save_contact_details",
        "set_contact_stage",
        "add_label",
        "create_opportunity",
    }
    assert "save_contact_details" in sent["instructions"]
    # A corrected email is repeated whole and saved; V and B are spelled apart.
    assert "repetí el email entero ya corregido" in sent["instructions"]
    assert "«ve corta» o «be larga»" in sent["instructions"]
    assert "si save_contact_details respondió bien" in sent["instructions"]
    # The caller had no email yet: nothing to warn about.
    assert "Ya hay un email guardado" not in sent["instructions"]
    saved = await voice.run_tool(
        db_session,
        provider_call_id="wacid.ABC",
        name="save_contact_details",
        arguments={"email": "lucia@example.com"},
    )
    assert "error" not in saved, saved
    contact = await db_session.get(Contact, call.contact_id)
    await db_session.refresh(contact)
    assert contact.email == "lucia@example.com"

    # Over: nothing more is done on that call.
    call.status = "completed"
    db_session.add(call)
    await db_session.flush()
    late = await voice.run_tool(
        db_session,
        provider_call_id="wacid.ABC",
        name="save_contact_details",
        arguments={"name": "Otra"},
    )
    assert late == {"error": "La llamada ya terminó."}


@respx.mock
async def test_an_admin_lets_the_voice_ai_book_and_write_the_crm(
    client, db_session, seeded, voice_ready
):
    respx.route(host="test").pass_through()
    _meta_settings_mocks()
    admin_h = await _headers(db_session, seeded["admin"])
    url = f"{seeded['base']}/settings/{seeded['inbox'].id}"

    resp = await client.put(
        url,
        json={
            "enabled": True,
            "ai_mode": "always",
            "ai_can_book": True,
            "ai_slot_minutes": 45,
            "ai_can_update_crm": True,
        },
        headers=admin_h,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["ai_can_book"], body["ai_slot_minutes"], body["ai_can_update_crm"]) == (
        True,
        45,
        True,
    )
    bad = await client.put(url, json={"enabled": True, "ai_slot_minutes": 50}, headers=admin_h)
    assert bad.status_code == 422
    assert bad.json()["code"] == "calls.ai_slot_minutes"


def test_the_voice_tools_are_the_chat_ais():
    """Every name the voice offers is one the chat AI runs."""
    from app.domains.ai_agent import tools as ai_tools
    from app.domains.ai_agent.gate import AiConfig

    everything = AiConfig(
        instructions="", mode="live", respond_when="always", can_book=True, can_update_crm=True
    )
    names = {
        spec["function"]["name"]
        for spec in ai_tools.specs_for(everything, knowledge=True, complaints=True)
    }
    assert names >= voice.VOICE_TOOLS


async def test_the_voice_ai_knows_a_saved_email_may_be_wrong(
    db_session, seeded, voice_ready, queued
):
    await _allow(db_session, seeded, ai_can_update_crm=True)
    call = await _ring(db_session, seeded)
    contact = await db_session.get(Contact, call.contact_id)
    contact.email = "viejo@example.com"
    db_session.add(contact)
    await db_session.flush()
    with respx.mock:
        service = _mock_voice()
        _mock_meta_calls()
        assert await voice.answer_with_ai(db_session, call_id=call.id) == "answered"
    instructions = json.loads(service.calls.last.request.content)["instructions"]

    assert "Ya hay un email guardado para este cliente y puede estar mal" in instructions
    # The address itself stays out of what goes to the model.
    assert "viejo@example.com" not in instructions
    assert f"El cliente se llama {contact.name}" in instructions


async def test_with_a_free_gemini_key_the_voice_ai_gets_no_personal_data(
    db_session, seeded, voice_ready, queued, monkeypatch
):
    """On Gemini's free tier Google may keep and read what it gets and asks
    for no personal data: the AI isn't told who calls, asks for none and has
    no tool that takes it. The rest of the CRM stays."""
    monkeypatch.setattr(voice_ready, "voice_ai_no_personal_data", True)
    await _allow(db_session, seeded, ai_can_update_crm=True)
    call = await _ring(db_session, seeded)
    contact = await db_session.get(Contact, call.contact_id)
    contact.email = "viejo@example.com"
    db_session.add(contact)
    await db_session.flush()
    with respx.mock:
        service = _mock_voice()
        _mock_meta_calls()
        assert await voice.answer_with_ai(db_session, call_id=call.id) == "answered"
    sent = json.loads(service.calls.last.request.content)

    assert {tool["name"] for tool in sent["tools"]} == {
        "set_contact_stage",
        "add_label",
        "create_opportunity",
    }
    instructions = sent["instructions"]
    assert contact.name and contact.name not in instructions
    assert "El cliente se llama" not in instructions
    assert "email guardado" not in instructions and "save_contact_details" not in instructions
    assert "No pidas datos personales" in instructions
    assert "usá derivar_a_persona: lo atiende una persona" in instructions
    assert "create_opportunity" in instructions
    refused = await voice.run_tool(
        db_session,
        provider_call_id="wacid.ABC",
        name="save_contact_details",
        arguments={"name": "Ana"},
    )
    assert "no existe" in refused["error"]


# ---------------------------------------------------------------------------
# After the call: the email the customer confirmed and the AI never saved
# (call 26, the third time).
# ---------------------------------------------------------------------------
async def _notes_and_activity(db_session, conversation_id):
    rows = (
        await db_session.exec(select(Message).where(Message.conversation_id == conversation_id))
    ).all()
    notes = [m.content for m in rows if m.private]
    activity = [m.content for m in rows if m.message_type == MESSAGE_TYPE_ACTIVITY]
    return notes, activity


async def test_a_confirmed_email_is_saved_after_the_call(db_session, seeded, voice_ready, queued):
    await _allow(db_session, seeded, ai_can_update_crm=True)
    _sent, call = await _answered(db_session, seeded)
    call.status = "completed"  # it runs once the call is over
    db_session.add(call)
    await db_session.flush()

    assert await voice.save_confirmed_email(
        db_session, provider_call_id="wacid.ABC", email="vezequiel58@gmail.com"
    )
    contact = await db_session.get(Contact, call.contact_id)
    await db_session.refresh(contact)
    assert contact.email == "vezequiel58@gmail.com"
    # Same mark as when the AI saves it: given to the AI, not verified.
    assert contact.additional_attributes.get("email_from_ai") is True
    _notes, activity = await _notes_and_activity(db_session, call.conversation_id)
    assert any("vezequiel58@gmail.com" in a for a in activity)


async def test_another_email_on_file_is_kept_and_the_team_is_told(
    db_session, seeded, voice_ready, queued
):
    await _allow(db_session, seeded, ai_can_update_crm=True)
    _sent, call = await _answered(db_session, seeded)
    contact = await db_session.get(Contact, call.contact_id)
    contact.email = "besequiel58@gmail.com"  # the wrong one from before
    db_session.add(contact)
    await db_session.flush()

    assert not await voice.save_confirmed_email(
        db_session, provider_call_id="wacid.ABC", email="vezequiel58@gmail.com"
    )
    await db_session.refresh(contact)
    assert contact.email == "besequiel58@gmail.com"  # never overwritten by the AI
    notes, _activity = await _notes_and_activity(db_session, call.conversation_id)
    assert any("vezequiel58@gmail.com" in n for n in notes)


async def test_without_crm_permission_it_only_leaves_a_note(db_session, seeded, voice_ready, queued):
    await _allow(db_session, seeded, ai_can_update_crm=False)
    _sent, call = await _answered(db_session, seeded)

    assert not await voice.save_confirmed_email(
        db_session, provider_call_id="wacid.ABC", email="vezequiel58@gmail.com"
    )
    contact = await db_session.get(Contact, call.contact_id)
    await db_session.refresh(contact)
    assert not contact.email
    notes, _activity = await _notes_and_activity(db_session, call.conversation_id)
    assert any("no deja que la IA guarde" in n for n in notes)
