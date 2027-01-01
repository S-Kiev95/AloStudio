"""The local speech service and its client (:mod:`app.core.speech`).

With a stand-in for the model: what matters here is what goes from one to the
other and who waits for whom. The model was measured on the VPS
(docs/operacion/transcripcion.md).
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import numpy as np
import pytest
import respx
from asgi_lifespan import LifespanManager

from app.core import speech
from app.core.config import get_settings
from app.speech_service.main import Cut, Write, create_app

pytestmark = pytest.mark.unit

URL = "http://speech.test"


@pytest.fixture(autouse=True)
def service_url(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "speech_service_url", URL)


@asynccontextmanager
async def _serving(monkeypatch, cut: Cut, write: Write) -> AsyncIterator[None]:
    """The client reaches a service whose model is ``cut`` and ``write``."""
    app = create_app(lambda: (cut, write))
    real = httpx.AsyncClient
    monkeypatch.setattr(
        speech.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.ASGITransport(app=app), **kw),
    )
    async with LifespanManager(app):
        yield


def _audio(seconds: float) -> np.ndarray:
    return np.linspace(-1, 1, int(seconds * speech.SAMPLE_RATE), dtype=np.float32)


async def test_the_audio_goes_whole_and_its_words_come_back(monkeypatch):
    got: list[np.ndarray] = []
    said = iter([" ¿Cuánto sale el curso? ", "  ", "Dale, me anoto."])

    def cut(audio: np.ndarray) -> list[tuple[float, np.ndarray]]:
        got.append(audio)
        return [(0.0, audio), (12.5, audio), (31.2, audio)]

    async with _serving(monkeypatch, cut, lambda stretch: next(said)):
        heard = await speech.hear(_audio(40))
    # In the middle stretch the model heard nothing.
    assert heard == [(0.0, "¿Cuánto sale el curso?"), (31.2, "Dale, me anoto.")]
    assert np.array_equal(got[0], _audio(40))


async def test_nobody_speaks(monkeypatch):
    async with _serving(monkeypatch, lambda audio: [], lambda stretch: "Okay."):
        assert await speech.hear(_audio(3)) == []


async def test_a_question_does_not_wait_for_a_recording_to_end(monkeypatch):
    started, answered = threading.Event(), threading.Event()

    def write(stretch: np.ndarray) -> str:
        if len(stretch) > 10 * speech.SAMPLE_RATE:
            started.set()
            assert answered.wait(10), "the question waited"
        return "listo"

    async with _serving(monkeypatch, lambda audio: [(0.0, audio)], write):
        recording = asyncio.create_task(speech.hear(_audio(30)))
        assert await asyncio.to_thread(started.wait, 10)
        assert await speech.hear(_audio(2)) == [(0.0, "listo")]
        answered.set()
        assert await recording == [(0.0, "listo")]


async def test_a_stopped_service_is_told_apart_from_an_audio_it_cannot_hear():
    """The first is tried again for free, the second counts as a try."""

    class _Cut(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b'[0.0, "Hola"]\n'
            raise httpx.RemoteProtocolError("peer closed connection")

    with respx.mock() as mock:
        route = mock.post(f"{URL}/transcribe")
        route.mock(side_effect=httpx.ConnectError("refused"))
        with pytest.raises(httpx.ConnectError):
            await speech.hear(_audio(1))
        for answer in (
            httpx.ReadTimeout(""),
            httpx.Response(500),
            httpx.Response(200, text="<html>"),
            httpx.Response(200, stream=_Cut()),  # half of what was said is not an answer
        ):
            route.mock(side_effect=[answer])
            with pytest.raises(speech.SpeechFailed):
                await speech.hear(_audio(1))


async def test_what_is_not_samples_is_refused(monkeypatch):
    async with (
        _serving(monkeypatch, lambda audio: [], lambda stretch: ""),
        speech.httpx.AsyncClient() as client,
    ):
        assert (await client.post(f"{URL}/transcribe", content=b"abc")).status_code == 422
