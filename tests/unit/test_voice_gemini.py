"""A whole call with Gemini through the sessions Google drops.

The customer is a real WebRTC peer, as in ``test_voice_muse``; Gemini's client
is one that plays what each test scripts, one script per session.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import numpy as np
import pytest

pytest.importorskip("pipecat.services.google.gemini_live.llm")

from aiortc import RTCSessionDescription
from google.genai.errors import APIError
from google.genai.types import (
    Blob,
    Content,
    LiveServerContent,
    LiveServerMessage,
    LiveServerSessionResumptionUpdate,
    MediaModality,
    ModalityTokenCount,
    Part,
    Transcription,
    UsageMetadata,
)
from websockets.exceptions import ConnectionClosedError

from app.voice import bot
from tests.unit.test_voice_bridge import Tone, _connected, _peer
from tests.unit.test_voice_muse import Backend

pytestmark = pytest.mark.unit


class Gemini:
    """One session."""

    def __init__(self, handle: str | None) -> None:
        self.handle = handle
        self.told: list[str] = []
        self._out: asyncio.Queue[LiveServerMessage | Exception] = asyncio.Queue()
        self._dropped = False

    async def _put(self, usage: UsageMetadata | None = None, **content: Any) -> None:
        await self._out.put(
            LiveServerMessage(server_content=LiveServerContent(**content), usage_metadata=usage)
        )

    async def says(self, text: str, *, finish: bool = True, audio_tokens: int = 0) -> None:
        tone = np.sin(2 * np.pi * 500 * np.arange(12000) / 24000) * 8000
        audio = Blob(data=tone.astype(np.int16).tobytes(), mime_type="audio/pcm;rate=24000")
        await self._put(model_turn=Content(role="model", parts=[Part(inline_data=audio)]))
        await self._put(output_transcription=Transcription(text=text))
        if finish:
            heard = [ModalityTokenCount(modality=MediaModality.AUDIO, token_count=audio_tokens)]
            usage = UsageMetadata(response_token_count=audio_tokens, response_tokens_details=heard)
            await self._put(usage, turn_complete=True)
        await asyncio.sleep(1.1)

    async def resumable(self, handle: str) -> None:
        update = LiveServerSessionResumptionUpdate(new_handle=handle, resumable=True)
        await self._out.put(LiveServerMessage(session_resumption_update=update))

    async def drop(self) -> None:
        """The customer's audio finds it closed before the receiving side."""
        self._dropped = True
        await asyncio.sleep(0.2)
        await self._out.put(APIError(1006, {"message": "abnormal closure [internal]"}))

    async def receive(self) -> AsyncIterator[LiveServerMessage]:
        while True:
            message = await self._out.get()
            if isinstance(message, Exception):
                raise message
            yield message

    async def send_realtime_input(self, *, text: str | None = None, **_: Any) -> None:
        if self._dropped:
            raise ConnectionClosedError(None, None)
        if text:
            self.told.append(text)

    async def send_client_content(self, **_: Any) -> None:
        return None

    async def close(self) -> None:
        return None


Script = Callable[[Gemini], Awaitable[None]] | Exception


class Line:
    def __init__(self) -> None:
        self.sessions: list[Gemini] = []
        self.backend = Backend()
        self.over = asyncio.Event()
        self.failure: BaseException | None = None

    async def ring(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *scripts: Script,
        model: str = "gemini-4-live",
        **spec: Any,
    ) -> None:
        line = self
        todo = list(scripts)

        class Live:
            @contextlib.asynccontextmanager
            async def connect(self, *, model: str, config: Any) -> AsyncIterator[Gemini]:
                resumption = config.session_resumption
                session = Gemini(resumption.handle if resumption else None)
                line.sessions.append(session)
                script = todo.pop(0)
                if isinstance(script, Exception):
                    raise script

                async def play() -> None:
                    try:
                        await script(session)
                    except AssertionError as exc:
                        line.failure = exc

                task = asyncio.create_task(play())
                try:
                    yield session
                finally:
                    task.cancel()

        class Client:
            class aio:  # noqa: N801
                live = Live()

        def create_client(llm: Any) -> None:
            llm._client = Client()

        monkeypatch.setattr(bot.GeminiModel, "create_client", create_client)
        customer = _peer()
        customer.addTrack(Tone(300))
        await customer.setLocalDescription(await customer.createOffer())
        call = await bot.start_call(
            provider_call_id="web.1",
            sdp_offer=customer.localDescription.sdp,
            instructions="Sos el asistente.",
            opening="Hola, soy el asistente.",
            voice="Kore",
            model=model,
            on_done=self.over.set,
            web=True,
            **spec,
        )
        try:
            await customer.setRemoteDescription(
                RTCSessionDescription(sdp=call.sdp_answer, type="answer")
            )
            await _connected(customer)
            await asyncio.wait_for(self.over.wait(), 25)
            assert call.runner_task is not None
            await asyncio.wait_for(call.runner_task, 10)
        finally:
            await call.stop()
            await customer.close()
        if self.failure is not None:
            raise self.failure


@pytest.fixture
def line(monkeypatch: pytest.MonkeyPatch) -> Line:
    line = Line()
    monkeypatch.setattr(bot.calls_voice, "api_key", lambda _model: "test")
    monkeypatch.setattr(bot, "_in_session", line.backend)
    monkeypatch.setattr(bot, "GOODBYE_SILENCE_SECONDS", 0.5)
    monkeypatch.setattr(bot, "ANSWER_MAX_SECONDS", 1.0)
    return line


async def test_the_call_goes_on_through_two_drops_in_a_row(line: Line, monkeypatch):
    # The owner's call of 2026-12-22: the greeting cut, again in five seconds,
    # and the third session refused because Google still held the second.
    monkeypatch.setattr(bot, "SESSION_WORKED_SECONDS", 0.5)

    async def first(gemini: Gemini) -> None:
        await gemini.resumable("h1")
        await asyncio.sleep(1.5)
        await gemini.says("Hola, soy el", finish=False)
        await gemini.drop()

    async def second(gemini: Gemini) -> None:
        await gemini.resumable("h2")
        await asyncio.sleep(0.3)
        assert "«Hola, soy el»" in gemini.told[-1]
        await gemini.says("asistente. Contame", finish=False)
        await gemini.drop()

    async def fourth(gemini: Gemini) -> None:
        await asyncio.sleep(0.3)
        assert "Contame" in gemini.told[-1]
        await gemini.says("Gracias, hasta luego.")

    held = APIError(1008, {"message": "session is already connected to an existing client"})
    await line.ring(monkeypatch, first, second, held, fourth)
    assert [s.handle for s in line.sessions] == [None, "h1", "h2", None]
    assert "transfer_unanswered" not in line.backend.names()
    assert "ai_hangup" in line.backend.names()


async def test_a_drop_while_nobody_waits_says_nothing(line: Line, monkeypatch):
    async def first(gemini: Gemini) -> None:
        await gemini.resumable("h1")
        await asyncio.sleep(1.5)
        await gemini.says("Hola, soy el asistente.")
        await gemini.drop()

    async def second(gemini: Gemini) -> None:
        await asyncio.sleep(0.5)
        assert gemini.told == []
        await gemini.says("Hasta luego.")

    await line.ring(monkeypatch, first, second)
    assert "transfer_unanswered" not in line.backend.names()


async def test_a_web_call_the_ai_cannot_take_stays_with_the_ai(line: Line, monkeypatch):
    async def first(gemini: Gemini) -> None:
        await asyncio.sleep(1.5)
        await gemini.drop()

    down = APIError(1011, {"message": "internal error"})
    began = time.monotonic()
    await line.ring(monkeypatch, first, down, down)
    names = line.backend.names()
    assert "transfer_unanswered" in names
    # In writing the same AI still answers: nobody has to take the chat.
    assert "ai_handoff" not in names
    assert time.monotonic() - began < 15


async def test_a_model_without_a_price_ends_with_the_accounts_ai_money(line: Line, monkeypatch):
    monkeypatch.setattr(bot, "WRAP_UP_SECONDS", 1.0)

    async def first(gemini: Gemini) -> None:
        await asyncio.sleep(1.5)
        # USD 0.12, with 0.13 left.
        await gemini.says("Hola, soy el asistente.", audio_tokens=10_000)

    # Nothing else hangs up this call.
    await line.ring(monkeypatch, first, model="gemini-9-live", max_usd=0.13)
    assert "ai_hangup" in line.backend.names()


async def test_a_forgotten_request_reaches_the_team_and_the_crm(line: Line, monkeypatch):
    async def first(gemini: Gemini) -> None:
        await asyncio.sleep(1.5)
        await gemini.says("Hola.")
        await gemini._put(input_transcription=Transcription(text="¿Podés anotarme al de Excel?"))
        await gemini.says("Ya registré tu interés. Un integrante del equipo te contactará. ¡Chau!")

    await line.ring(monkeypatch, first)
    assert "ai_handoff" in line.backend.names()
    assert line.backend.got("keep_request")["title"] == "Podés anotarme al de Excel"
