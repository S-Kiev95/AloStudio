"""Complaints (reclamos) without the database: comparing who the customer
said they are with their card, the number, the AIs' rule and reading the
model's view."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.domains.ai_agent.gate import RESPOND_ALWAYS, AiConfig
from app.domains.ai_agent.tools import TOOL_COMPLAINT, specs_for
from app.domains.complaints import assessment, identity
from app.domains.complaints.models import Complaint, ComplaintSettings, code
from app.domains.complaints.service import ComplaintError, _claimed_id, _full_name, complaint_rule


def _card(**fields):
    base = {
        "name": "Ana Rodríguez",
        "email": "ana@example.com",
        "phone_number": "+59891234567",
        "is_unnamed": False,
        "custom_attributes": {},
    }
    return SimpleNamespace(**{**base, **fields})


@pytest.mark.parametrize(
    ("claimed", "card", "result"),
    [
        ("Ana Rodríguez", "Ana Rodriguez", "match"),  # accents don't matter
        ("ana rodríguez", "Ana", "match"),  # the card knows less
        ("Ana", "Ana María Rodríguez", "match"),
        ("Ana Pérez", "Ana Rodríguez", "mismatch"),
        ("Juan Gómez", "Ana Rodríguez", "mismatch"),
        ("Ana Rodríguez", None, "unknown"),
        ("Ana Rodríguez", "", "unknown"),
    ],
)
def test_names(claimed, card, result):
    assert identity.compare_name(claimed, card) == result


@pytest.mark.parametrize(
    ("claimed", "card", "field", "result"),
    [
        ("ANA@Example.com ", "ana@example.com", "email", "match"),
        ("otra@example.com", "ana@example.com", "email", "mismatch"),
        ("091 234 567", "+59891234567", "phone", "match"),  # the last 8 digits
        ("099 999 999", "+59891234567", "phone", "mismatch"),
        ("4.123.456-7", "41234567", "attr:cedula", "match"),
        ("4.123.456-8", "41234567", "attr:cedula", "mismatch"),
        ("41234567", None, "attr:cedula", "unknown"),
        ("41234567", "  ", "attr:cedula", "unknown"),
    ],
)
def test_the_datum(claimed, card, field, result):
    assert identity.compare_id(claimed, card, field) == result


def test_a_mismatch_beats_a_match():
    result, detail = identity.check(
        _card(), claimed_name="Ana Rodríguez", claimed_id="otra@example.com", id_field="email"
    )
    assert (result, detail) == ("mismatch", {"name": "match", "id": "mismatch"})


def test_a_datum_from_a_contact_attribute():
    card = _card(custom_attributes={"socio": "A-1234"})
    result, detail = identity.check(
        card, claimed_name="Ana", claimed_id="a1234", id_field="attr:socio"
    )
    assert (result, detail) == ("match", {"name": "match", "id": "match"})


def test_a_card_without_a_name_tells_nothing_about_the_name():
    result, detail = identity.check(
        _card(is_unnamed=True, name="Visitante 4F2A"),
        claimed_name="Ana Rodríguez",
        claimed_id="x",
        id_field=None,
    )
    assert (result, detail) == ("unknown", {"name": "unknown"})


def test_nobody_proved_who_they_are():
    assert identity.check(
        None, claimed_name="Ana Rodríguez", claimed_id="1234", id_field="email"
    ) == (
        "unknown",
        {"name": "unknown", "id": "unknown", "unproved": True},
    )


def test_the_number_the_customer_hears():
    assert [code(1), code(42), code(12345)] == ["R-0001", "R-0042", "R-12345"]


@pytest.mark.parametrize("name", ["Ana", "  ana  ", "A. B.", "Ana 123", "", "金"])
def test_a_full_name_has_a_first_and_a_last_name(name):
    with pytest.raises(ComplaintError, match="nombre completo"):
        _full_name(name)


@pytest.mark.parametrize("name", ["  María   José Pérez ", "Li Na", "田中太郎", "김철수"])
def test_full_names(name):
    """Chinese, Japanese and Korean ones go without a space."""
    assert _full_name(name) == " ".join(name.split())


@pytest.mark.parametrize(
    "said",
    [
        "4.123.456-7",  # an ID document
        "4",  # a building: the apartment
        "12 B",
        "45",  # a gym: the member
        "SBA 1234",  # a garage: the plate
        "HX7K2",  # a hotel: the booking
        "Luna",  # a vet: the pet
        "Noelia Sinclair, 3° B",  # a school: the student
        "ana@example.com",
        "No. 1234",
        "診察券12",
        "Sin Fronteras",  # a supplier: the company
        "No Limits",
        "No Secrets",
        "Nada Surf",
        "Noviembre",
    ],
)
def test_each_business_asks_for_its_own_datum(said):
    assert _claimed_id(said, "dato") == said


@pytest.mark.parametrize(
    "said",
    [
        "",
        " - ",
        "...",
        "no",
        "No lo sabe",
        "No se lo dijo",
        "No la recuerda.",
        "no tiene número de socio",
        "sin dato",
        "N/A",
        "ninguno",
        "desconocido",
        "unknown",
        "none",
        "not provided",
        "não sabe",
    ],
)
def test_not_giving_the_datum_is_not_a_datum(said):
    with pytest.raises(ComplaintError, match="Falta su número de socio"):
        _claimed_id(said, "número de socio")


def _config(mode: str) -> AiConfig:
    return AiConfig(instructions="", mode=mode, respond_when=RESPOND_ALWAYS)


def test_the_tool_is_offered_only_live_and_when_the_account_takes_complaints():
    names = lambda specs: [s["function"]["name"] for s in specs]  # noqa: E731
    assert TOOL_COMPLAINT in names(specs_for(_config("live"), complaints=True))
    assert TOOL_COMPLAINT not in names(specs_for(_config("live")))
    assert TOOL_COMPLAINT not in names(specs_for(_config("shadow"), complaints=True))
    [spec] = [
        s
        for s in specs_for(_config("live"), complaints=True)
        if s["function"]["name"] == TOOL_COMPLAINT
    ]
    assert spec["function"]["parameters"]["required"] == [
        "full_name",
        "id_value",
        "subject",
        "detail",
    ]


def test_the_rule_asks_who_they_are_first():
    settings = ComplaintSettings(
        account_id=1, enabled=True, id_label="número de socio", ask_for="la fecha\ndel cobro"
    )
    chat = complaint_rule(settings, spoken=False)
    assert "su nombre completo (full_name)" in chat
    assert "lo reconoce (id_value): número de socio. Preguntáselos aunque" in chat
    # GPT-6 Luna handed them over while still asking who they were.
    assert "esperá su respuesta. Si no los sabe" in chat and "avisale en reply" in chat
    assert "Antes de registrarlo, preguntale también: la fecha del cobro." in chat
    assert "si no lo sabe, poné que no lo sabe" in chat
    assert "No prometas una solución" in chat
    assert "Repetí el dato" not in chat
    spoken = complaint_rule(settings, spoken=True)
    assert "los números de a uno" in spoken and "letra por letra" in spoken
    assert "derivar_a_persona" in spoken
    # A call that can't go to a person now isn't told to hand it over.
    closed = complaint_rule(settings, spoken=True, handoff=False)
    assert "derivar_a_persona" not in closed and "pases a una persona" not in closed
    assert "R-0007 es «el reclamo número siete»" in spoken
    default = complaint_rule(ComplaintSettings(account_id=1, enabled=True), spoken=False)
    assert "(id_value): documento de identidad o número de cliente." in default
    assert "preguntale también" not in default


def test_an_emergency_does_not_wait_for_who_they_are():
    """A clinic or a gas company takes complaints too."""
    settings = ComplaintSettings(account_id=1, enabled=True)
    chat = complaint_rule(settings, spoken=False)
    assert "alguien corre peligro, no le pidas datos" in chat
    assert "usá ya hand_off_to_person y en su reply decile que llame a emergencias." in chat
    call = complaint_rule(settings, spoken=True)
    assert "decile que llame ya a emergencias y usá derivar_a_persona" in call
    closed = complaint_rule(settings, spoken=True, handoff=False)
    assert "decile que llame ya a emergencias." in closed


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (
            json.dumps({"basis": "Regla.", "verdict": "likely", "reason": " La cubre. "}),
            ("likely", "La cubre."),
        ),
        # No rule speaks of it: neither a yes nor a no.
        (
            json.dumps({"basis": " ", "verdict": "unlikely", "reason": "No lo nombra."}),
            ("unclear", "No lo nombra."),
        ),
        (json.dumps({"verdict": "likely", "reason": "x"}), ("unclear", "x")),
        (json.dumps({"basis": "x", "verdict": "maybe", "reason": "x"}), None),
        (json.dumps({"basis": "x", "verdict": "unclear", "reason": "  "}), None),
        ("no es json", None),
        (None, None),
        (json.dumps(["likely"]), None),
    ],
)
def test_reading_the_models_view(content, expected):
    assert assessment.parse(content) == expected


def test_the_view_reads_the_rules_and_what_happened_but_not_who_they_are():
    complaint = Complaint(
        account_id=1,
        number=3,
        via="chat",
        claimed_name="Ana Rodríguez",
        claimed_id="41234567",
        id_label="cédula",
        subject="Cobro doble",
        detail="Me cobraron dos veces.",
        request=None,
        created_at=datetime(2026, 12, 20, tzinfo=UTC),
    )
    text = assessment.prompt(
        complaint,
        rules="Se devuelve un cobro doble.",
        pieces=[
            {
                "document": "Reglamento",
                "where": "página 2",
                "text": "Los cobros dobles se devuelven.",
            }
        ],
    )
    assert "Se devuelve un cobro doble." in text
    assert "Motivo: Cobro doble" in text and "Qué pide: (no lo dijo)" in text
    assert "[Reglamento — página 2]\nLos cobros dobles se devuelven." in text
    assert "2026-12-20" in text
    assert "Ana Rodríguez" not in text and "41234567" not in text
    assert "(El negocio no escribió reglas.)" in assessment.prompt(complaint, rules=" ", pieces=[])
