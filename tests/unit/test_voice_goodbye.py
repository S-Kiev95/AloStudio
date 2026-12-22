"""Safety nets for when the voice AI forgets a tool (test call 25,
2026-12-04): it said goodbye without hanging up, and promised that a
person would call without handing over."""

from __future__ import annotations

import pytest

from app.domains.calls.voice import (
    confirmed_email,
    last_lines,
    promised_a_person,
    spelled_email,
    wanted,
)


def _ai(text: str) -> dict[str, str]:
    return {"speaker": "business", "text": text}


@pytest.mark.parametrize(
    "text",
    [
        "Te anoto que una persona del equipo te contactará para confirmar tu inscripción.",
        "Listo, alguien del equipo te va a escribir por WhatsApp.",
        "Una persona te llama mañana.",
        # The owner's call of 2026-12-22: neither handed over nor written down.
        "Un integrante del equipo te contactará pronto para confirmarlo.",
        "No puedo inscribirte directamente, pero ya registré tu interés.",
        "Nos vamos a comunicar con vos mañana.",
        "Te vamos a llamar para coordinar el pago.",
        "Te contactaremos a la brevedad.",
        "Dale, ya quedó anotado tu pedido.",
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
        "El equipo atiende de lunes a viernes.",
        "La inscripción cuesta 500 pesos.",
        "Podés seguir por escrito en este mismo chat.",
    ],
)
def test_an_offer_or_small_talk_does_not(text: str) -> None:
    assert not promised_a_person([_ai(text)])


def test_what_they_wanted_is_in_their_words() -> None:
    segments = [
        {"speaker": "customer", "text": "Hola. ¿Podés anotarme al de Excel?"},
        _ai("¿Querés comprar también el libro?"),
        {"speaker": "customer", "text": "No quiero comprar nada más. Gracias."},
    ]
    assert wanted(segments) == "Podés anotarme al de Excel"
    assert wanted(segments[1:]) is None


def test_only_the_ai_promises() -> None:
    customer = {"speaker": "customer", "text": "Que una persona me contacte, por favor."}
    assert not promised_a_person([customer])


def test_the_summary_is_the_end_of_the_call() -> None:
    segments = [_ai(f"frase {n}") for n in range(10)]
    segments.append({"speaker": "customer", "text": "Chau"})
    summary = last_lines(segments, count=2)
    assert summary == "IA: frase 9\nCliente: Chau"


# ---------------------------------------------------------------------------
# «Te paso con una persona» (call 26): passing it on is a promise too.
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        "Te paso con una persona del equipo para concretar la inscripción.",
        "Ya te comunico con alguien de ventas.",
        "Te derivo con un asesor, un momento.",
    ],
)
def test_passing_it_on_counts(text: str) -> None:
    assert promised_a_person([_ai(text)])


# ---------------------------------------------------------------------------
# The email the customer confirmed (call 26: read back, «sí, es correcto»,
# never saved — the third time).
# ---------------------------------------------------------------------------
CALL_26 = [
    {"speaker": "customer", "text": "Mi correo electrónico es Bzequiel cincuenta y ocho arroba Gmail punto com."},
    _ai(
        "Para confirmar tu correo es V larga E S E Q U I E L cinco ocho arroba Gmail punto com. "
        "Te paso con una persona del equipo para concretar la inscripción."
    ),
    {"speaker": "customer", "text": "Eh no no no eh está mal el correo es V"},
    _ai("Entendido, el correo es B larga, B corta, U, E,"),
    {"speaker": "customer", "text": "no, no, no. Es V, solo V, Ezequiel con Z, cincuenta y ocho arroba Gmail punto com."},
    _ai("Perfecto, es V, E, Z, E, Q, U, I, E, L, cinco, ocho, arroba Gmail punto com. ¿Es correcto?"),
    {"speaker": "customer", "text": "Sí, sí, es correcto. No quiero que me derives con nadie."},
]


def test_the_email_confirmed_on_call_26() -> None:
    # The first reading was wrong and the customer said so: only the one
    # he said yes to counts.
    assert confirmed_email(CALL_26) == "vezequiel58@gmail.com"


@pytest.mark.parametrize(
    ("text", "email"),
    [
        ("Perfecto, es V, E, Z, E, Q, U, I, E, L, cinco, ocho, arroba Gmail punto com. ¿Es correcto?", "vezequiel58@gmail.com"),
        ("Tu correo es be larga, ele, a, ene, ce, a, arroba hotmail punto com. ¿Está bien?", "blanca@hotmail.com"),
        ("Queda ana punto perez guion bajo dos arroba empresa punto com punto uy.", "ana.perez_2@empresa.com.uy"),
        ("Tu correo es ve corta ezequiel cincuenta y ocho arroba gmail punto com. ¿Es correcto?", "vezequiel58@gmail.com"),
        ("Es ana noventa arroba gmail punto com", "ana90@gmail.com"),
        ("Es doble ve, a, ele, te, e, erre arroba gmail punto com", "walter@gmail.com"),
    ],
)
def test_spelling_out_loud_back_into_an_address(text: str, email: str) -> None:
    assert spelled_email(text) == email


@pytest.mark.parametrize(
    "text",
    [
        "¿Me pasás tu correo?",  # no address at all
        "Es V, E, Z arroba punto com",  # no domain: not an address
    ],
)
def test_no_address_no_guess(text: str) -> None:
    assert spelled_email(text) is None


def test_a_no_is_not_a_confirmation() -> None:
    segments = [
        _ai("Es V, E, Z, E, Q, U, I, E, L, arroba gmail punto com. ¿Es correcto?"),
        {"speaker": "customer", "text": "No, está mal, es con be larga."},
    ]
    assert confirmed_email(segments) is None
