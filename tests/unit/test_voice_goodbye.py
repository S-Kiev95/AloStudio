"""Safety nets for when the voice AI forgets a tool (test call 25,
2026-12-04): it said goodbye without hanging up, and promised that a
person would call without handing over."""

from __future__ import annotations

import pytest

from app.domains.calls.voice import last_lines, promised_a_person


def _ai(text: str) -> dict[str, str]:
    return {"speaker": "business", "text": text}


@pytest.mark.parametrize(
    "text",
    [
        "Te anoto que una persona del equipo te contactará para confirmar tu inscripción.",
        "Listo, alguien del equipo te va a escribir por WhatsApp.",
        "Una persona te llama mañana.",
    ],
)
def test_a_promise_counts(text: str) -> None:
    assert promised_a_person([_ai(text)])


@pytest.mark.parametrize(
    "text",
    [
        "¿Querés que una persona te contacte?",
        "Soy un asistente de inteligencia artificial. ¿En qué puedo ayudarte?",
        "Tenemos el curso de inglés. ¿Te interesa?",
    ],
)
def test_an_offer_or_small_talk_does_not(text: str) -> None:
    assert not promised_a_person([_ai(text)])


def test_only_the_ai_promises() -> None:
    customer = {"speaker": "customer", "text": "Que una persona me contacte, por favor."}
    assert not promised_a_person([customer])


def test_the_summary_is_the_end_of_the_call() -> None:
    segments = [_ai(f"frase {n}") for n in range(10)]
    segments.append({"speaker": "customer", "text": "Chau"})
    summary = last_lines(segments, count=2)
    assert summary == "IA: frase 9\nCliente: Chau"
