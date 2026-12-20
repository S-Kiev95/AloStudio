"""The dates of the business's notices, as the voice AI reads them (F7)."""

from __future__ import annotations

from datetime import date

import pytest

from app.domains.calls.notices import mark_past, no_handoff, settle

CLOSED = (
    "Licencia: Permaneceremos cerrados del 19 de diciembre de 2026 al 17 de enero de 2027. "
    "No derives a personas. Invitá a escribir a partir del 18 de enero de 2027."
)
NOTICES = f"- {CLOSED}\n- Pagos: en cuotas."


def test_a_closing_rules_from_its_first_day_to_its_last():
    assert settle(NOTICES, date(2026, 12, 18)) == (NOTICES, [])
    for day in (date(2026, 12, 19), date(2027, 1, 5), date(2027, 1, 17)):
        _, closings = settle(NOTICES, day)
        assert closings == [CLOSED]
        assert no_handoff(closings)


def test_the_day_it_reopens_the_closing_is_over():
    for day in (18, 19):
        assert settle(NOTICES, date(2027, 1, day)) == (
            "- Licencia: Terminó el 17 de enero de 2027.\n- Pagos: en cuotas.",
            [],
        )


@pytest.mark.parametrize(
    ("closing", "before", "first", "last"),
    [
        ("Cerramos del 24 al 26 de diciembre.", (12, 23), (12, 24), (12, 26)),
        ("Receso: del lunes 28 al viernes 8 de enero.", (12, 27), (12, 28), (1, 8)),
        ("No atendemos hasta el 4/1/2027.", None, (12, 20), (1, 4)),
    ],
)
def test_the_ways_a_closing_is_written(closing, before, first, last):
    def on(day: tuple[int, int]) -> list[str]:
        return settle(closing, date(2027 if day[0] == 1 else 2026, *day))[1]

    assert before is None or on(before) == []
    assert on(first) == on(last) == [closing]
    # It doesn't say not to pass calls to people.
    assert not no_handoff([closing])


def test_only_what_is_over_goes_away():
    course = (
        "- Curso: dura 8 meses. Inscripciones hasta el viernes 5 de marzo de 2027. Empieza el {}."
    )
    still = course.format("8 de marzo de 2027")
    assert settle(still, date(2027, 3, 6))[0] == still.replace(
        "5 de marzo de 2027", "5 de marzo de 2027 (ya pasó)"
    )
    assert (
        settle(still, date(2027, 3, 9))[0]
        == "- Curso: dura 8 meses. Terminó el 5 de marzo de 2027."
    )
    # A period that isn't a closing holds nobody back.
    assert settle(still, date(2027, 2, 1)) == (still, [])


@pytest.mark.parametrize(
    ("text", "over_on", "not_yet_on"),
    [
        # Without the year, the nearest one.
        ("Empezó el 17 de enero", date(2027, 1, 18), date(2026, 12, 21)),
        # A month is over when it ends.
        ("Beneficio Octubre 2026", date(2026, 11, 1), date(2026, 10, 31)),
        ("En diciembre del 2026", date(2027, 1, 1), date(2026, 12, 31)),
        # As it is written in Uruguay.
        ("Desde el 1º de setiembre de 2026", date(2026, 9, 2), date(2026, 9, 1)),
        ("El 17/01/2027", date(2027, 1, 18), date(2027, 1, 17)),
    ],
)
def test_past_dates_say_so(text, over_on, not_yet_on):
    assert mark_past(text, over_on) == f"{text} (ya pasó)"
    assert mark_past(text, not_yet_on) == text


@pytest.mark.parametrize(
    "text",
    [
        "Empieza en marzo, de 8 a 12 y de 16 a 20.",
        "Atendemos 24/7. Plan 2027: 5 semestres, Office 365.",
        "El 30 de febrero de 2026 no existe.",
    ],
)
def test_what_is_not_a_date_stays_as_it_is(text):
    assert mark_past(text, date(2027, 12, 31)) == text
