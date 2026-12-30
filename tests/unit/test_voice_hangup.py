"""The AI hangs up only once its goodbye has been said."""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("pipecat")

from app.voice import bot


@pytest.fixture(autouse=True)
def _fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bot, "HANGUP_QUIET_SECONDS", 0.05)
    monkeypatch.setattr(bot, "HANGUP_MAX_WAIT_SECONDS", 1.0)


async def test_waits_while_the_ai_is_still_talking() -> None:
    notes = SimpleNamespace(speaking=True)

    async def stop_talking() -> None:
        await asyncio.sleep(0.2)
        notes.speaking = False

    started = time.monotonic()
    asyncio.get_running_loop().create_task(stop_talking())
    await bot.goodbye_said(notes, started, step=0.01)
    assert 0.2 <= time.monotonic() - started < 0.6


async def test_returns_soon_when_it_already_finished() -> None:
    started = time.monotonic()
    await bot.goodbye_said(SimpleNamespace(speaking=False), started, step=0.01)
    assert time.monotonic() - started < 0.2


async def test_gives_up_after_the_longest_wait() -> None:
    started = time.monotonic()
    await bot.goodbye_said(SimpleNamespace(speaking=True), started, step=0.01)
    assert 1.0 <= time.monotonic() - started < 1.3


@pytest.mark.parametrize(
    "turn",
    [
        "El correo ya quedó guardado. Un placer ayudarte. Que tengas un buen día.",
        "Perfecto, chau.",
        "Gracias por llamar, hasta luego.",
        "¡Chau, que estés bien!",
        "¿Algo más? Bueno, que te vaya muy bien.",
        "Fue un placer ayudarte.",
        "Te esperamos el lunes. ¡Buenas noches!",
        "Gracias por llamar y buen fin de semana.",
    ],
)
def test_a_goodbye_ends_the_turn(turn: str) -> None:
    assert bot.said_goodbye(turn)


@pytest.mark.parametrize(
    "turn",
    [
        "Buen día, ¿en qué puedo ayudarte?",
        "Un placer. ¿Necesitás algo más?",
        "Tenemos el curso de Excel y el de inglés.",
        "",
        # Halfway through the talk: these cut the call 4 seconds later.
        "Para anotarte hace falta que tengas la cédula y el comprobante de domicilio.",
        "Conviene que tengas una buena conexión.",
        "Es importante que estés al día con la cuota.",
        "Te lo digo para que estés bien informado.",
        "Buen día, gracias por llamar. Contame qué necesitás.",
        "Sí, el martes es un buen día.",
        "Es un placer ayudarte.",
        "Podés pagar hasta la próxima clase.",
        "¡Hola, buenas tardes!",
    ],
)
def test_a_question_or_an_answer_is_not_a_goodbye(turn: str) -> None:
    assert not bot.said_goodbye(turn)
