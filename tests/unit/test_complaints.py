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


@pytest.mark.parametrize("name", ["Ana", "  ana  ", "A. B.", "Ana 123", ""])
def test_a_full_name_has_a_first_and_a_last_name(name):
    with pytest.raises(ComplaintError, match="nombre completo"):
        _full_name(name)


def test_full_names_and_data_that_are_enough():
    assert _full_name("  María   José Pérez ") == "María José Pérez"
    assert _claimed_id("4.123.456-7", "cédula") == "4.123.456-7"
    with pytest.raises(ComplaintError, match="Falta su cédula"):
        _claimed_id("1-2", "cédula")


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
    assert "nombre completo y su número de socio, aunque ya sepas cómo se llama" in chat
    assert "Antes de registrarlo, preguntale también: la fecha del cobro." in chat
    assert "si no lo sabe, poné que no lo sabe" in chat
    assert "No prometas una solución" in chat
    assert "número por número" not in chat
    spoken = complaint_rule(settings, spoken=True)
    assert "número por número" in spoken and "derivar_a_persona" in spoken
    # A call that can't go to a person now isn't told to hand it over.
    assert "derivar_a_persona" not in complaint_rule(settings, spoken=True, handoff=False)
    assert "R-0007 es «el reclamo número siete»" in spoken
    default = complaint_rule(ComplaintSettings(account_id=1, enabled=True), spoken=False)
    assert "cédula o número de cliente" in default and "preguntale también" not in default


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (
            json.dumps({"verdict": "likely", "reason": " Lo cubre la regla. "}),
            ("likely", "Lo cubre la regla."),
        ),
        (json.dumps({"verdict": "maybe", "reason": "x"}), None),
        (json.dumps({"verdict": "unclear", "reason": "  "}), None),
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
