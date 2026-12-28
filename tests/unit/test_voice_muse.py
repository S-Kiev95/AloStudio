"""A whole call with Meta's Muse, against a server that speaks its protocol.

The customer is a real WebRTC peer on this machine, as in
``test_voice_bridge``; Muse is a WebSocket server that plays what each test
scripts, and the backend (``calls.voice``) is a list of what it was asked.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import time
from collections.abc import Awaitable, Callable
from typing import Any

import numpy as np
import pytest

pytest.importorskip("pipecat.services.meta.realtime.llm")

import websockets
from aiortc import RTCSessionDescription
from aiortc.mediastreams import MediaStreamError, MediaStreamTrack

from app.core.config import get_settings
from app.domains.calls import voice as calls_voice
from app.voice import bot
from tests.unit.test_voice_bridge import Tone, _connected, _peer

pytestmark = pytest.mark.unit

OPENING = "Hola, CTC Salto."
TOOL = {
    "name": "save_contact_details",
    "description": "Guarda los datos.",
    "parameters": {"type": "object", "properties": {"email": {"type": "string"}}},
}


class Muse:
    """One session of the fake server."""

    def __init__(self, ws: Any, handshake: dict[str, Any]) -> None:
        self.ws = ws
        self.handshake = handshake
        self.sent_by_client: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.audio_events = 0
        self._replies = 0

    async def read(self) -> None:
        with contextlib.suppress(websockets.ConnectionClosed):
            async for raw in self.ws:
                event = json.loads(raw)
                if event["type"] == "input_audio_buffer.append":
                    self.audio_events += 1
                else:
                    await self.sent_by_client.put(event)

    async def next(self, kind: str) -> dict[str, Any]:
        while True:
            event = await asyncio.wait_for(self.sent_by_client.get(), 5)
            if event["type"] == kind:
                return event["message"]

    async def send(self, kind: str, **message: Any) -> None:
        await self.ws.send(json.dumps({"type": kind, "event_id": "e1", "message": message}))

    async def says(self, text: str, *, seconds: float = 0.4, late: float = 0) -> None:
        """A reply, with its transcript cut anywhere, and the time it plays.
        ``late``: how long after its words the voice starts."""
        self._replies += 1
        rid = f"r{self._replies}"
        await self.send("response.created", response={"id": rid, "status": "in_progress"})
        for i in range(0, len(text), 5):
            await self.send(
                "response.output_audio_transcript.delta", response_id=rid, delta=text[i : i + 5]
            )
        await asyncio.sleep(late)
        tone = np.sin(2 * np.pi * 500 * np.arange(int(24000 * seconds)) / 24000) * 8000
        await self.send(
            "response.output_audio.delta",
            response_id=rid,
            delta=base64.b64encode(tone.astype(np.int16).tobytes()).decode(),
        )
        await self.send(
            "response.done",
            response={
                "id": rid,
                "status": "completed",
                "usage": {"total_tokens": 900, "input_tokens": 800, "output_tokens": 100},
            },
        )
        await asyncio.sleep(seconds + 0.6)

    async def customer_talks(self) -> None:
        await self.send("input_audio_buffer.speech_started", item_id="i1")
        await asyncio.sleep(0.1)
        await self.send("input_audio_buffer.speech_stopped", item_id="i1")

    async def heard(self, text: str) -> None:
        await self.send(
            "conversation.item.input_audio_transcription.completed",
            item_id="i1",
            transcript=f" {text} ",
        )

    async def helper_uses(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """The helper calls a tool; returns what our side answered."""
        await self.send("conversation.delegation.created", delegation_id="d1")
        await self.send(
            "delegation.tool_call",
            delegation_id="d1",
            call_id="c1",
            name=name,
            arguments=json.dumps(arguments),
        )
        usage = {"total_tokens": 1100, "input_tokens": 1000, "output_tokens": 100}
        await self.send(
            "delegation.response.done", delegation_id="d1", status="completed", usage=usage
        )
        item = (await self.next("delegation.item.create"))["item"]
        assert item["call_id"] == "c1"
        await self.next("delegation.response.create")
        await self.send(
            "delegation.response.done",
            delegation_id="d1",
            status="completed",
            output_text="Listo.",
            usage=usage,
        )
        return json.loads(item["output"]["value"])


class Backend:
    """``calls.voice`` without a database: what the call asked it to do, and
    when. A list of answers gives one each time; ``takes``, how long."""

    def __init__(self) -> None:
        self.did: list[tuple[str, dict[str, Any]]] = []
        self.at: dict[str, float] = {}
        self.answers: dict[str, Any] = {}
        self.takes: dict[str, float] = {}

    async def __call__(self, action: Callable[..., Any], **kwargs: Any) -> Any:
        self.did.append((action.__name__, kwargs))
        self.at[action.__name__] = time.monotonic()
        await asyncio.sleep(self.takes.get(action.__name__, 0))
        answer = self.answers.get(action.__name__, True)
        return answer.pop(0) if isinstance(answer, list) else answer

    def names(self) -> list[str]:
        return [name for name, _ in self.did]

    def got(self, name: str) -> dict[str, Any]:
        return next(kwargs for n, kwargs in self.did if n == name)


class Phone:
    """A call to the AI, with Muse playing ``script``."""

    def __init__(self) -> None:
        self.sessions: list[Muse] = []
        self.backend = Backend()
        self.call: bot.VoiceCall | None = None
        self.failure: BaseException | None = None
        self.over = asyncio.Event()
        # What the customer hears: when, and how loud.
        self.heard: list[tuple[float, float]] = []

    async def _listen(self, track: MediaStreamTrack) -> None:
        with contextlib.suppress(MediaStreamError):
            while True:
                samples = (await track.recv()).to_ndarray().astype(np.float64)
                self.heard.append((time.monotonic(), float(np.sqrt((samples**2).mean()))))

    async def ring(
        self,
        script: Callable[[Muse], Awaitable[None]],
        *,
        refuse: dict[str, Any] | None = None,
        **spec: Any,
    ) -> None:
        async def serve(ws: Any) -> None:
            muse = Muse(ws, json.loads(await ws.recv()))
            self.sessions.append(muse)
            if refuse is not None:
                await muse.send("error", error=refuse)
                return
            await muse.send("session.created", session={})
            reader = asyncio.create_task(muse.read())
            try:
                await script(muse)
                await ws.wait_closed()
            except websockets.ConnectionClosed:
                pass
            except BaseException as exc:
                self.failure = exc
                raise
            finally:
                reader.cancel()

        async with websockets.serve(serve, "127.0.0.1", 0) as server:
            bot.META_URL = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            customer = _peer()
            customer.addTrack(Tone(300))
            listening: list[asyncio.Task[None]] = []
            customer.on(
                "track",
                lambda track: listening.append(asyncio.create_task(self._listen(track))),
            )
            await customer.setLocalDescription(await customer.createOffer())
            self.call = await bot.start_call(
                provider_call_id="wacid.1",
                sdp_offer=customer.localDescription.sdp,
                instructions="Sos el asistente.",
                opening=OPENING,
                voice="dove",
                model="muse-realtime-voice-1.0",
                on_done=self.over.set,
                **{"helper": "Sos el ayudante.", "tools": [TOOL], **spec},
            )
            try:
                await customer.setRemoteDescription(
                    RTCSessionDescription(sdp=self.call.sdp_answer, type="answer")
                )
                await _connected(customer)
                await asyncio.wait_for(self.over.wait(), 20)
                assert self.call.runner_task is not None
                await asyncio.wait_for(self.call.runner_task, 10)
            finally:
                await self.call.stop()
                await customer.close()
                for task in listening:
                    task.cancel()
            if self.failure is not None:
                raise self.failure


@pytest.fixture
def phone(monkeypatch: pytest.MonkeyPatch) -> Phone:
    phone = Phone()
    monkeypatch.setattr(get_settings(), "meta_ai_api_key", "LLM|1|test")
    monkeypatch.setattr(bot, "META_URL", "")
    monkeypatch.setattr(bot, "_in_session", phone.backend)
    monkeypatch.setattr(bot, "GOODBYE_SILENCE_SECONDS", 0.5)
    monkeypatch.setattr(bot, "ANSWER_MAX_SECONDS", 0.6)
    monkeypatch.setattr(bot, "FILLER_QUIET_SECONDS", 1.5)
    monkeypatch.setattr(calls_voice, "TRANSFER_WAIT_SECONDS", 0.3)
    return phone


async def test_a_call_from_the_greeting_to_the_goodbye(phone: Phone):
    answered: list[dict[str, Any]] = []
    phone.backend.answers["run_tool"] = {"saved": True, "email": "ana@gmail.com"}

    async def script(muse: Muse) -> None:
        await muse.next("response.create")  # it is told to speak first
        await muse.says("Hola, CTC Salto. ¿En qué te ayudo?")
        await muse.customer_talks()
        # Muse starts answering before it finishes writing what it heard.
        await muse.says("Dejame que lo guardo.")
        await muse.heard("Mi correo es ana arroba gmail punto com.")
        answered.append(
            await muse.helper_uses("save_contact_details", {"email": "ana@gmail.com"})
        )
        await muse.says("Listo, quedó guardado.")
        await muse.customer_talks()
        await muse.says("¡Chau, que estés bien!")
        await muse.heard("Gracias, chau.")

    await phone.ring(script)

    handshake = phone.sessions[0].handshake
    session = handshake["session"]
    assert handshake["model"] == "muse-realtime-voice-1.0"
    assert handshake["authorization"] == {"access_token": "LLM|1|test"}
    assert session["instructions"] == "Sos el asistente."
    assert session["audio"]["output"]["voice"] == "dove"
    assert OPENING in json.dumps(session["preseeded_history"], ensure_ascii=False)
    helper = session["delegation"]["responses"]
    assert (helper["model"], helper["instructions"]) == ("muse-ember-1.1", "Sos el ayudante.")
    assert helper["reasoning"] == {"effort": "low"}
    # It can't hang up by itself: the goodbye does.
    assert [tool["name"] for tool in helper["tools"]] == [
        "derivar_a_persona",
        "save_contact_details",
    ]
    assert phone.sessions[0].audio_events > 0

    assert answered == [{"saved": True, "email": "ana@gmail.com"}]
    assert phone.backend.got("run_tool")["arguments"] == {"email": "ana@gmail.com"}
    assert phone.backend.names() == ["run_tool", "ai_hangup", "ai_call_over"]
    over = phone.backend.got("ai_call_over")
    assert [(s["speaker"], s["text"]) for s in over["segments"]] == [
        ("business", "Hola, CTC Salto. ¿En qué te ayudo?"),
        ("customer", "Mi correo es ana arroba gmail punto com."),
        ("business", "Dejame que lo guardo. Listo, quedó guardado."),
        ("customer", "Gracias, chau."),
        ("business", "¡Chau, que estés bien!"),
    ]
    # Only the helper's tokens: the voice is billed by the minute.
    assert (over["usage"]["input_tokens"], over["usage"]["output_tokens"]) == (2000, 200)
    assert over["usage"]["audio_seconds"] >= 3


async def test_talking_over_it_stops_its_words_but_not_its_tools(phone: Phone):
    phone.backend.takes["run_tool"] = 0.5
    phone.backend.answers["run_tool"] = {"saved": True}
    talked_at = 0.0
    told: dict[str, Any] = {}

    async def script(muse: Muse) -> None:
        nonlocal talked_at, told
        long = asyncio.create_task(
            muse.says("Te cuento todo sobre los cursos de Excel.", seconds=5)
        )
        while not any(loud > 1000 for _, loud in phone.heard):
            await asyncio.sleep(0.05)
        talked_at = time.monotonic()
        await muse.customer_talks()
        long.cancel()
        await muse.heard("Pará, anotá mi correo.")
        told, _ = await asyncio.gather(
            muse.helper_uses("save_contact_details", {"email": "ana@gmail.com"}),
            muse.customer_talks(),
        )
        await muse.says("¡Chau, que estés bien!")

    await phone.ring(script)
    # It had some five seconds of talk left.
    quiet_at = next(at for at, loud in phone.heard if at > talked_at and loud < 50)
    assert quiet_at - talked_at < 2
    assert told == {"saved": True}


async def test_it_passes_the_call_once_it_said_so_not_after_the_filler(phone: Phone):
    announced_at = 0.0

    async def script(muse: Muse) -> None:
        nonlocal announced_at
        await muse.says("Hola, CTC Salto.")
        await muse.customer_talks()
        await muse.heard("Quiero hablar con una persona.")
        told = await muse.helper_uses("derivar_a_persona", {"motivo": "x", "resumen": "y"})
        assert told["pase_en_vivo"] is True
        await muse.says("Un segundito.")
        announced_at = time.monotonic()
        await muse.says("Te paso ahora con una persona del equipo.", seconds=1.0, late=0.3)

    await phone.ring(script)

    names = phone.backend.names()
    assert names[:2] == ["ai_handoff", "transfer_plan"]
    # What was said and the ring for the team go out at the same time.
    assert sorted(names[2:4]) == ["ai_call_over", "transfer_waiting"]
    assert names[4:] == ["transfer_unanswered"]
    assert "m=audio" in phone.backend.got("transfer_waiting")["offer"]
    # It heard the whole sentence before going on hold.
    assert phone.backend.at["transfer_waiting"] - announced_at >= 1.3
    said = phone.backend.got("ai_call_over")["segments"][-1]
    assert said == {
        "speaker": "business",
        "text": "Un segundito. Te paso ahora con una persona del equipo.",
    }


async def test_an_agent_who_cannot_connect_starts_the_wait_over(
    phone: Phone, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(calls_voice, "TRANSFER_WAIT_SECONDS", 1.0)

    async def script(muse: Muse) -> None:
        await muse.says("Hola, CTC Salto.")
        await muse.customer_talks()
        await muse.heard("Quiero hablar con una persona.")
        await muse.helper_uses("derivar_a_persona", {"motivo": "x", "resumen": "y"})
        await muse.says("Te paso ahora con una persona del equipo.")

    async def takes_it() -> float:
        while "transfer_waiting" not in phone.backend.names():
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.7)
        assert phone.call is not None and phone.call.bridge is not None
        assert "m=audio" in (await phone.call.bridge.answer("this is not an answer") or "")
        return time.monotonic()

    agent = asyncio.create_task(takes_it())
    await phone.ring(script)
    assert phone.backend.at["transfer_unanswered"] - await agent >= 0.9


async def test_a_refused_key_gives_the_call_to_the_team(phone: Phone):
    # Meta can still be confirming our answer when Muse refuses the key.
    phone.backend.answers["answered"] = [False, True]

    async def script(_muse: Muse) -> None:
        raise AssertionError("the session never opens")

    await phone.ring(
        script,
        refuse={
            "type": "invalid_request_error",
            "message": "Invalid access token",
            "param": "authorization.access_token",
        },
    )
    names = phone.backend.names()
    assert names[:4] == ["answered", "answered", "ai_handoff", "transfer_plan"]
    assert phone.backend.got("transfer_plan")["ai_down"] is True
    assert phone.backend.got("ai_handoff")["reason"] == bot.AI_DOWN
    assert "transfer_waiting" in names
    assert names[-1] == "transfer_unanswered"
    assert len(phone.sessions) == 1  # a refused key isn't tried again


async def test_out_of_hours_a_broken_ai_leaves_a_missed_call(phone: Phone):
    phone.backend.answers["transfer_plan"] = False

    async def script(muse: Muse) -> None:
        await muse.says("Hola, CTC Salto.")
        await muse.customer_talks()
        await muse.heard("¿Cuánto sale Excel?")
        # No balance left: the reply fails and nothing else comes.
        await muse.send("response.created", response={"id": "r9", "status": "in_progress"})
        await muse.send(
            "response.done",
            response={
                "id": "r9",
                "status": "failed",
                "status_details": {"error": {"message": "billing"}},
            },
        )

    await phone.ring(script)
    names = phone.backend.names()
    assert "transfer_waiting" not in names
    assert names.index("ai_handoff") < names.index("transfer_unanswered")
    assert "Cliente: ¿Cuánto sale Excel?" in phone.backend.got("ai_handoff")["summary"]


async def test_a_session_that_drops_goes_on_in_another(phone: Phone):
    async def script(muse: Muse) -> None:
        if len(phone.sessions) == 1:
            await muse.says("Hola, CTC Salto.")
            await muse.customer_talks()
            await muse.heard("¿Cuánto sale Excel?")
            await muse.says("Sale cuatro mil novecientos noventa pesos.")
            await muse.ws.close(1011)
        else:
            await muse.customer_talks()
            await muse.heard("Gracias, chau.")
            await muse.says("¡Chau, que estés bien!")

    await phone.ring(script)
    assert len(phone.sessions) == 2
    # The new one knows what was said, and nobody was passed the call.
    again = json.dumps(phone.sessions[1].handshake["session"], ensure_ascii=False)
    assert "¿Cuánto sale Excel?" in again and "Sos el asistente." in again
    assert phone.sessions[1].sent_by_client.empty()  # nothing was left to answer
    assert phone.backend.names() == ["ai_hangup", "ai_call_over"]


@pytest.mark.parametrize("began", [False, True])
async def test_the_new_session_answers_what_the_dropped_one_did_not(
    phone: Phone, monkeypatch: pytest.MonkeyPatch, began: bool
):
    # The new one opens a second later: this one was too short.
    monkeypatch.setattr(bot, "ANSWER_MAX_SECONDS", 5.0)

    async def script(muse: Muse) -> None:
        if len(phone.sessions) == 1:
            await muse.says("Hola, CTC Salto.")
            await muse.customer_talks()
            await muse.heard("¿Cuánto sale Excel?")
            if began:  # it drops halfway through its answer
                await muse.send("response.created", response={"id": "r9"})
            await asyncio.sleep(0.2)
            await muse.ws.close(1011)
        else:
            history = json.dumps(muse.handshake["session"], ensure_ascii=False)
            assert "¿Cuánto sale Excel?" in history
            await muse.next("response.create")
            await muse.says("Sale cuatro mil novecientos noventa pesos.")
            await muse.customer_talks()
            await muse.heard("Gracias, chau.")
            await muse.says("¡Chau, que estés bien!")

    await phone.ring(script)
    assert phone.backend.names() == ["ai_hangup", "ai_call_over"]


@pytest.mark.parametrize("finished", [True, False])
async def test_a_session_that_drops_and_comes_back_mute_goes_to_the_team(
    phone: Phone, finished: bool
):
    async def script(muse: Muse) -> None:
        if len(phone.sessions) == 1:
            await muse.says("Hola, CTC Salto.")
            if finished:
                await muse.customer_talks()
                await muse.heard("¿Cuánto sale Excel?")
            else:  # it drops while the customer talks
                await muse.send("input_audio_buffer.speech_started", item_id="i1")
            await asyncio.sleep(0.2)
            await muse.ws.close(1013)

    await phone.ring(script)
    assert "transfer_waiting" in phone.backend.names()
    if finished:
        assert "¿Cuánto sale Excel?" in phone.backend.got("ai_handoff")["summary"]


async def test_an_ai_that_never_speaks_gives_the_call_to_the_team(
    phone: Phone, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(bot, "FIRST_WORD_MAX_SECONDS", 1.0)

    async def script(_muse: Muse) -> None:
        return None

    await phone.ring(script)
    assert "transfer_waiting" in phone.backend.names()


async def test_an_error_while_the_customer_thinks_changes_nothing(phone: Phone):
    async def script(muse: Muse) -> None:
        await muse.says("Hola, CTC Salto. ¿En qué te ayudo?")
        await muse.send("error", error={"type": "server_error", "message": "x"})
        await asyncio.sleep(1.2)
        await muse.customer_talks()
        await muse.heard("Nada, gracias.")
        await muse.says("¡Chau, que estés bien!")

    await phone.ring(script)
    assert phone.backend.names() == ["ai_hangup", "ai_call_over"]


async def test_without_tools_it_has_no_helper(phone: Phone):
    async def script(muse: Muse) -> None:
        await muse.says("¡Chau, que estés bien!")

    await phone.ring(script, tools=[], can_hand_off=False)
    assert "delegation" not in {
        key for key, value in phone.sessions[0].handshake["session"].items() if value
    }


async def test_what_sounds_like_a_goodbye_halfway_does_not_cut_the_call(phone: Phone):
    async def script(muse: Muse) -> None:
        await muse.says("Para anotarte hace falta que tengas la cédula.")
        await asyncio.sleep(1.2)
        await muse.customer_talks()
        await muse.heard("Bueno, gracias.")
        await muse.says("¡Chau, que estés bien!")

    await phone.ring(script)
    said = [line["text"] for line in phone.backend.got("ai_call_over")["segments"]]
    assert said[-1] == "¡Chau, que estés bien!"


async def test_a_call_with_a_time_limit_says_goodbye_and_ends(
    phone: Phone, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(bot, "WRAP_UP_SECONDS", 2.0)
    told: list[str] = []

    async def script(muse: Muse) -> None:
        await muse.says("Hola, CTC Salto.")
        while True:
            event = json.dumps(await muse.next("conversation.item.create"), ensure_ascii=False)
            if "Se termina el tiempo" in event:
                told.append(event)
                return  # It goes quiet: the clock ends the call anyway.

    started = time.monotonic()
    await phone.ring(script, web=True, max_seconds=6)
    assert told
    assert time.monotonic() - started < 12
    assert "ai_hangup" in phone.backend.names()
    assert 5 <= phone.backend.got("ai_call_over")["usage"]["audio_seconds"] <= 8


async def test_a_call_ends_before_using_up_the_accounts_ai_money(
    phone: Phone, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(bot, "WRAP_UP_SECONDS", 2.0)
    monkeypatch.setattr(bot, "WRAP_UP_USD", 0.0005)
    told: list[str] = []

    async def script(muse: Muse) -> None:
        await muse.says("Hola, CTC Salto.")
        while True:
            event = json.dumps(await muse.next("conversation.item.create"), ensure_ascii=False)
            if "Se termina el tiempo" in event:
                told.append(event)
                return

    started = time.monotonic()
    # USD 0.02 a minute: about four seconds, and the goodbye.
    await phone.ring(script, web=True, max_seconds=60, max_usd=0.0018)
    assert len(told) == 1
    assert time.monotonic() - started < 15
    assert "ai_hangup" in phone.backend.names()
