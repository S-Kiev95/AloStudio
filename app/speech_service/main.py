"""Local speech service: Cohere Transcribe 2 Nano behind a tiny HTTP API.

Runs as its own process (``alostudio-speech``) so the model is loaded once,
always ready, for the transcription worker and for the questions by voice
(both through :mod:`app.core.speech`). It listens on localhost only and holds
no data: audio in, text out.

    uvicorn app.speech_service.main:app --host 127.0.0.1 --port 8101

Its library comes in the ``transcription`` dependency group. Choices, all from
the measurement in docs/operacion/transcripcion.md:

* library and model at a fixed version: both were days old when chosen;
* up to 30 seconds go to the model whole; a longer audio, in stretches cut at
  its pauses, with some air on each side so no word is cut;
* a silence never gets to the model, which hears an «Okay» in some.
"""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import AsyncIterator, Callable, Iterable, Iterator
from contextlib import asynccontextmanager
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.core.config import get_settings
from app.core.speech import MODEL, SAMPLE_RATE

REPO = "istupakov/cohere-transcribe-2.0-nano-onnx"
REVISION = "973ca64d832712b3f731cf6c3aa6e36235400fe4"
VAD_REVISION = "4eb445749f1adca3812a6a971e870c7d344d733d"
STRETCH_SECONDS = 30
# Stretches the model hears at a time. The worker sends one audio after
# another, so somebody's question never waits for a long recording to end.
AT_ONCE = 2

# An audio to the stretches where somebody speaks, ``(start second, samples)``,
# and a stretch to its text.
Cut = Callable[[np.ndarray], Iterable[tuple[float, np.ndarray]]]
Write = Callable[[np.ndarray], str]


def load_cohere() -> tuple[Cut, Write]:  # pragma: no cover - needs the model
    import onnx_asr
    import onnxruntime as rt

    def threads(number: int) -> rt.SessionOptions:
        options = rt.SessionOptions()
        options.intra_op_num_threads = number
        return options

    model = onnx_asr.load_model(
        REPO,
        revision=REVISION,
        quantization="int8",
        sess_options=threads(get_settings().transcription_threads),
    )
    # So small that with more threads it takes three times as long.
    voices = onnx_asr.load_vad("silero-vad", revision=VAD_REVISION, sess_options=threads(1))

    def cut(audio: np.ndarray) -> Iterator[tuple[float, np.ndarray]]:
        if len(audio) <= STRETCH_SECONDS * SAMPLE_RATE:
            if any(True for _ in voices.segment(audio, min_speech_duration_ms=0)):
                yield 0.0, audio
            return
        for start, end in voices.segment(
            audio,
            max_speech_duration_s=STRETCH_SECONDS,
            min_silence_duration_ms=500,
            speech_pad_ms=200,
        ):
            yield start, audio[round(start * SAMPLE_RATE) : round(end * SAMPLE_RATE)]

    return cut, model.recognize


def create_app(load: Callable[[], tuple[Cut, Write]] = load_cohere) -> FastAPI:
    state: dict[str, Any] = {}
    turns = threading.Semaphore(AT_ONCE)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        state["model"] = await asyncio.to_thread(load)
        yield
        state.clear()

    app = FastAPI(title="AloStudio speech", lifespan=lifespan)

    def _lines(audio: np.ndarray) -> Iterator[str]:
        cut, write = state["model"]
        for start, stretch in cut(audio):
            # A turn is one stretch, so a client that left does not keep it.
            with turns:
                text = write(stretch).strip()
            if text:
                yield json.dumps([start, text]) + "\n"

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {"ok": "model" in state, "model": MODEL}

    @app.post("/transcribe")
    async def transcribe(request: Request) -> StreamingResponse:
        """16 kHz mono float32 samples in; out, a line per stretch as soon as
        it is ready: ``[start second, text]``."""
        body = await request.body()
        if len(body) % np.dtype(np.float32).itemsize:
            raise HTTPException(status_code=422, detail="not float32 samples")
        audio = np.frombuffer(body, dtype=np.float32)
        return StreamingResponse(_lines(audio), media_type="application/x-ndjson")

    return app


app = create_app()
