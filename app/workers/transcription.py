"""The voice-note transcription worker (F8): its own process, its own queue.

    arq app.workers.transcription.WorkerSettings

Whisper (faster-whisper, ``large-v3-turbo``, int8 on CPU) holds ~1.7 GB and
takes seconds of CPU per note, so it runs apart from the main worker: one
job at a time, on its own ARQ queue, under a systemd unit with low CPU
priority (``ops/transcription/``). A cron every two minutes transcribes what
is pending, newest first, for up to :data:`RUN_SECONDS` — new notes and,
run after run, the old ones. The model loads when there is work and is
released when a run finds none, so the memory is only taken while
transcribing. Needs the ``transcription`` dependency group.

Measured on the VPS (docs/operacion/transcripcion.md): ~0.7x real time on
4 threads with greedy decoding, which loses almost nothing on rioplatense
Spanish against a beam of 5 and is 35 % faster.
"""

from __future__ import annotations

import asyncio
import gc
import io
import logging
import time
from typing import TYPE_CHECKING, Any, ClassVar

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.error_tracking import init_error_tracking
from app.core.logging import install_secret_redaction
from app.core.models_registry import import_all_models
from app.domains.conversations.transcription import (
    MAX_BYTES,
    MAX_SECONDS,
    mark_failed,
    mark_skipped,
    pending_audio,
    save_transcript,
)
from app.workers.scheduler import WorkerSettings as _MainWorkerSettings

if TYPE_CHECKING:  # pragma: no cover
    import numpy as np

log = logging.getLogger(__name__)

QUEUE = "arq:transcription"
SAMPLE_RATE = 16000
# Each cron run stops starting notes after this, so runs never pile up; a
# note already started finishes (the job timeout covers the longest one).
RUN_SECONDS = 100
JOB_TIMEOUT_SECONDS = 20 * 60
BATCH = 5

_model: Any = None
_model_name: str | None = None


def _load_model() -> tuple[Any, str]:
    """The Whisper model, loaded once while there is work."""
    global _model, _model_name
    settings = get_settings()
    if _model is None or _model_name != settings.transcription_model:
        from faster_whisper import WhisperModel

        _model = WhisperModel(
            settings.transcription_model,
            device="cpu",
            compute_type="int8",
            cpu_threads=settings.transcription_threads,
        )
        _model_name = settings.transcription_model
        log.info("transcription.model_loaded model=%s", _model_name)
    return _model, _model_name or settings.transcription_model


def release_model() -> None:
    """Give the ~1.7 GB back once there is nothing left to transcribe."""
    global _model, _model_name
    if _model is not None:
        _model = None
        _model_name = None
        gc.collect()
        log.info("transcription.model_released")


def decode_audio(data: bytes) -> np.ndarray:
    """Any audio PyAV reads (WhatsApp's ogg/opus, mp3, m4a, wav) to 16 kHz
    mono float32, the input Whisper takes.

    faster-whisper's own ``decode_audio`` passes ``metadata_errors`` to
    ``av.open``, which PyAV 15+ no longer accepts; the voice process needs a
    newer PyAV, so the decoding lives here."""
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    chunks: list[np.ndarray] = []
    with av.open(io.BytesIO(data), mode="r") as container:
        try:
            for frame in container.decode(audio=0):
                frame.pts = None
                for out in resampler.resample(frame):
                    chunks.append(out.to_ndarray().reshape(-1))
        except av.error.InvalidDataError:
            # A truncated tail: keep what decoded, as faster-whisper does.
            pass
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def _transcribe(model: Any, audio: np.ndarray) -> tuple[str, str | None]:
    # ``segments`` is a generator: the work happens while it is read, so it
    # is read here, in the worker thread.
    segments, info = model.transcribe(audio, beam_size=1, vad_filter=True)
    text = " ".join(s.text.strip() for s in segments if s.text.strip()).strip()
    return text, getattr(info, "language", None)


async def download(stored_url: str) -> bytes:
    from app.core.storage import signed_read_url

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.get(signed_read_url(stored_url))
        resp.raise_for_status()
    if len(resp.content) > MAX_BYTES:
        raise ValueError("too_big")
    return resp.content


async def transcribe_pending(session: AsyncSession, *, seconds: float = RUN_SECONDS) -> int:
    """Transcribe pending notes until none is left or ``seconds`` pass.
    Returns how many got their text; each is committed on its own."""
    deadline = time.monotonic() + seconds
    tried: set[int] = set()
    done = 0
    while time.monotonic() < deadline:
        batch = await pending_audio(session, limit=BATCH, exclude=tried)
        if not batch:
            break
        model, model_name = await asyncio.to_thread(_load_model)
        for attachment in batch:
            if time.monotonic() >= deadline:
                break
            assert attachment.id is not None
            tried.add(attachment.id)
            try:
                data = await download(attachment.external_url or "")
                audio = await asyncio.to_thread(decode_audio, data)
            except Exception as exc:  # noqa: BLE001 - one bad file never stops the rest
                await mark_failed(session, attachment, reason=str(exc) or type(exc).__name__)
                await session.commit()
                continue
            length = len(audio) / SAMPLE_RATE
            if length > MAX_SECONDS:
                await mark_skipped(session, attachment, reason="too_long")
                await session.commit()
                continue
            started = time.monotonic()
            try:
                text, language = await asyncio.to_thread(_transcribe, model, audio)
            except Exception as exc:  # noqa: BLE001
                await mark_failed(session, attachment, reason=type(exc).__name__)
                await session.commit()
                continue
            await save_transcript(
                session,
                attachment,
                text=text,
                language=language,
                seconds=length,
                model=model_name,
            )
            await session.commit()
            done += 1
            log.info(
                "transcription.done attachment_id=%s audio_s=%.1f took_s=%.1f",
                attachment.id,
                length,
                time.monotonic() - started,
            )
    return done


async def transcribe_audio_task(ctx: dict[str, Any]) -> dict[str, Any]:
    """Cron body: one run of :func:`transcribe_pending`."""
    engine = ctx.get("engine") or create_async_engine(
        get_settings().database_url, pool_pre_ping=True
    )
    sessionmaker = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    async with sessionmaker() as session:
        done = await transcribe_pending(session)
    if done == 0:
        release_model()
    return {"transcribed": done}


class WorkerSettings:
    """``arq app.workers.transcription.WorkerSettings``. One job at a time
    on its own queue, so the main worker never runs these and these never
    wait behind its jobs."""

    queue_name = QUEUE
    max_jobs = 1
    job_timeout = JOB_TIMEOUT_SECONDS
    # Same start-up as the main worker: settings saved in the dashboard
    # (storage, database) and the shared engine on ``ctx``.
    on_startup = _MainWorkerSettings.on_startup
    on_job_start = _MainWorkerSettings.on_job_start
    on_shutdown = _MainWorkerSettings.on_shutdown
    functions: ClassVar[list[Any]] = []
    cron_jobs: ClassVar[list[Any]] = []
    redis_settings: Any = None

    @classmethod
    def configure(cls) -> None:
        from arq.connections import RedisSettings
        from arq.cron import cron

        cls.redis_settings = RedisSettings.from_dsn(get_settings().arq_redis_url)
        # Odd minutes, off the embeddings cron and the 5-minute tick.
        cls.cron_jobs = [
            cron(
                transcribe_audio_task,
                minute=set(range(1, 60, 2)),
                timeout=JOB_TIMEOUT_SECONDS,
            )
        ]


# Importing this module is starting the worker: only the arq CLI and the
# tests import it, never the web app.
import_all_models()
WorkerSettings.configure()
install_secret_redaction()
init_error_tracking("transcription")

__all__ = [
    "QUEUE",
    "WorkerSettings",
    "decode_audio",
    "release_model",
    "transcribe_audio_task",
    "transcribe_pending",
]
