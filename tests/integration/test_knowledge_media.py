"""The knowledge base's images, scans, audio and video (F19, paso 4).

Which worker reads each file, what the media worker saves, and that a file
that stops it is not tried again on its own. Tesseract and Whisper are
stand-ins here: what is under test is the routing and what is written.
The real ones were checked apart (Tesseract with the Spanish model in a
container, Whisper on the VPS).
"""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import numpy as np
import pytest
from sqlmodel import select

from app.core import speech
from app.core.config import get_settings
from app.domains.knowledge import extract
from app.domains.knowledge import service as knowledge
from app.domains.knowledge.models import (
    READER_MEDIA,
    READER_TEXT,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_PROCESSING,
    STATUS_READY,
    KnowledgeChunk,
    KnowledgeDocument,
)
from app.domains.knowledge.service import Viewer
from app.domains.usage.models import UsageRecord
from app.workers import knowledge as main_worker
from app.workers import transcription as media_worker
from tests.integration import test_knowledge as knowledge_tests
from tests.integration.test_ai_agent import _seed_user
from tests.unit.test_knowledge_extract import _join_pdfs, _pdf, _picture_pdf

pytestmark = pytest.mark.integration

client = knowledge_tests.client
store = knowledge_tests.store
_upload = knowledge_tests._upload

SAID_IN_THE_PICTURE = "Lista de precios 2027: Excel 1500, Python 2500."


def _jpeg() -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (640, 480), "white").save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def queued(store, monkeypatch) -> list[tuple[int, bool]]:
    """What was enqueued, ``(document, for the media worker)``."""
    calls: list[tuple[int, bool]] = []

    async def _enqueue(document_id: int, *, media: bool = False) -> None:
        calls.append((document_id, media))

    monkeypatch.setattr(main_worker, "enqueue_processing", _enqueue)
    return calls


@pytest.fixture
def tesseract(monkeypatch) -> None:
    monkeypatch.setattr(extract, "ocr_ready", lambda: True)
    monkeypatch.setattr(extract, "_tesseract", lambda png: SAID_IN_THE_PICTURE)


class _Whisper:
    """Hears the start of a class at 0:05 and the exam date at 2:10."""

    def __init__(self) -> None:
        self.calls = 0

    def transcribe(self, audio: Any, **kwargs: Any) -> tuple[Any, Any]:
        self.calls += 1
        assert kwargs["beam_size"] == 1 and kwargs["vad_filter"] is True
        heard = [
            SimpleNamespace(start=5.0, text=" La clase empieza a las 8. "),
            SimpleNamespace(start=130.0, text="El examen final es el 12 de julio."),
        ]
        return iter(heard), SimpleNamespace(language="es")


@pytest.fixture
def whisper(monkeypatch) -> _Whisper:
    model = _Whisper()
    monkeypatch.setattr(media_worker, "_load_model", lambda: (model, "large-v3-turbo"))
    monkeypatch.setattr(
        media_worker,
        "decode_audio",
        lambda data, max_seconds=None: np.zeros(150 * media_worker.SAMPLE_RATE, dtype=np.float32),
    )
    return model


@pytest.fixture
async def account(client, db_session, store):
    owner, headers = await _seed_user(db_session, "kb-media")
    return {"owner": owner, "h": headers, "base": f"/api/v1/accounts/{owner.account.id}/knowledge"}


async def _send(client, account, filename: str, data: bytes) -> int:
    r = await _upload(client, account["base"], account["h"], filename, data, customers="all", team="all")
    assert r.status_code == 200, r.text
    return r.json()["id"]


async def _fresh(db_session, document_id: int) -> KnowledgeDocument:
    """The row as the workers left it (they write through their own session)."""
    return (
        await db_session.exec(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.id == document_id)
            .execution_options(populate_existing=True)
        )
    ).one()


async def _pieces(db_session, document_id: int) -> list[KnowledgeChunk]:
    return list(
        (
            await db_session.exec(
                select(KnowledgeChunk)
                .where(KnowledgeChunk.document_id == document_id)
                .order_by(KnowledgeChunk.position)  # type: ignore[arg-type]
            )
        ).all()
    )


async def _run(task: Any, db_session, document_id: int | None) -> dict[str, Any]:
    """A worker's task on the test's connection, inside a savepoint: the
    task's own session then joins with a savepoint too, so a rollback in
    it undoes only its own work, not the whole test."""
    connection = db_session.bind
    async with connection.begin_nested():
        return await task({"engine": connection}, document_id)


async def _media_run(db_session, document_id: int | None = None) -> dict[str, Any]:
    return await _run(media_worker.process_knowledge_media_task, db_session, document_id)


async def _main_run(db_session, document_id: int | None = None) -> dict[str, Any]:
    return await _run(main_worker.process_knowledge_task, db_session, document_id)


# ---------------------------------------------------------------------------
# Who reads what
# ---------------------------------------------------------------------------
async def test_each_file_goes_to_its_reader(client, db_session, account, queued):
    prices = await _send(client, account, "precios.csv", b"Curso;Precio\nExcel;1500\n")
    photo = await _send(client, account, "lista.jpg", _jpeg())
    lesson = await _send(client, account, "clase.mp3", b"ID3...")

    assert queued == [(prices, False), (photo, True), (lesson, True)]
    assert (await _fresh(db_session, prices)).reader == READER_TEXT
    assert (await _fresh(db_session, photo)).reader == READER_MEDIA
    assert await knowledge.pending_ids(db_session, limit=50) == [prices]
    assert await knowledge.pending_ids(db_session, limit=50, reader=READER_MEDIA) == [photo, lesson]

    # Each worker leaves the other's documents alone.
    assert await knowledge.process_document(db_session, photo) == STATUS_PENDING
    assert await knowledge.process_document(db_session, prices, hear=media_worker.hear) == STATUS_PENDING
    assert (await _fresh(db_session, photo)).status == STATUS_PENDING


def test_the_media_queue_is_the_media_workers():
    assert main_worker.MEDIA_QUEUE == media_worker.QUEUE
    settings = media_worker.WorkerSettings
    assert [f.name for f in settings.functions] == ["process_knowledge_media_task"]
    assert [f.max_tries for f in settings.functions] == [1]
    assert media_worker.process_knowledge_media_task in [c.coroutine for c in settings.cron_jobs]


def test_audio_and_video_may_be_bigger():
    assert knowledge.max_bytes("clase.mp4") == knowledge.MAX_HEARD_BYTES == 100 * 1024 * 1024
    assert knowledge.max_bytes("nota.M4A") == knowledge.MAX_HEARD_BYTES
    assert knowledge.max_bytes("lista.jpg") == knowledge.max_bytes("precios.pdf") == 20 * 1024 * 1024


# ---------------------------------------------------------------------------
# What the media worker reads
# ---------------------------------------------------------------------------
async def test_a_picture_is_read_with_ocr_and_found(client, db_session, account, queued, tesseract):
    photo = await _send(client, account, "lista.jpg", _jpeg())

    assert await _media_run(db_session, photo) == {"documents": {str(photo): STATUS_READY}}

    doc = await _fresh(db_session, photo)
    assert doc.status == STATUS_READY and doc.error is None and doc.chunks_count == 1
    [piece] = await _pieces(db_session, photo)
    assert piece.content == SAID_IN_THE_PICTURE and piece.source is None
    owner = account["owner"]
    found = await knowledge.search(db_session, Viewer.for_customer(owner.account.id, None), "precio de Python")
    assert [r["document_id"] for r in found] == [photo]


async def test_a_recording_is_heard_minute_by_minute(client, db_session, account, queued, whisper):
    lesson = await _send(client, account, "clase.mp3", b"ID3...")

    assert await _media_run(db_session, lesson) == {"documents": {str(lesson): STATUS_READY}}

    doc = await _fresh(db_session, lesson)
    assert doc.status == STATUS_READY and doc.duration_seconds == 150
    [piece] = await _pieces(db_session, lesson)
    assert piece.source == "minutos 0 a 2"
    assert "La clase empieza a las 8." in piece.content and "12 de julio" in piece.content
    assert whisper.calls == 1

    owner = account["owner"]
    viewer = Viewer.for_customer(owner.account.id, None)
    answer = await knowledge.search_for_model(db_session, viewer, "¿cuándo es el examen final?", via="chat")
    assert answer["results"][0]["where"] == "minutos 0 a 2"

    listed = (await client.get(account["base"], headers=account["h"])).json()["documents"]
    assert [d["duration_seconds"] for d in listed if d["id"] == lesson] == [150]


async def test_the_speech_service_hears_it_when_this_server_has_one(
    client, db_session, account, queued, whisper, monkeypatch
):
    answers: list[Any] = [httpx.ConnectError("refused"), [(5.0, "Empieza a las 8."), (130.0, "Es el 12.")]]

    async def _hear(audio: Any) -> Any:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(get_settings(), "speech_service_url", "http://speech.test")
    monkeypatch.setattr(speech, "hear", _hear)
    lesson = await _send(client, account, "clase.mp3", b"ID3...")

    # Stopped or loading its model: the next run tries again.
    assert await _media_run(db_session, lesson) == {"documents": {str(lesson): STATUS_PENDING}}
    assert await _media_run(db_session) == {"documents": {str(lesson): STATUS_READY}}
    [piece] = await _pieces(db_session, lesson)
    assert piece.source == "minutos 0 a 2" and "Es el 12." in piece.content
    [row] = (await db_session.exec(select(UsageRecord))).all()
    assert (row.model, row.audio_seconds) == (speech.MODEL, 150)
    assert whisper.calls == 0


async def test_a_pdf_with_scans_goes_over_to_the_media_worker(
    client, db_session, account, queued, tesseract
):
    contract = await _send(
        client, account, "contrato.pdf", _join_pdfs(_pdf(["Cuota mensual 3200"]), _picture_pdf("anexo"))
    )
    assert queued == [(contract, False)]  # a PDF starts as text

    assert await _main_run(db_session, contract) == {"documents": {str(contract): knowledge.TO_MEDIA}, "embedded": 0}
    doc = await _fresh(db_session, contract)
    assert (doc.reader, doc.status) == (READER_MEDIA, STATUS_PENDING)
    assert queued[-1] == (contract, True)

    assert await _media_run(db_session) == {"documents": {str(contract): STATUS_READY}}
    [piece] = await _pieces(db_session, contract)
    assert piece.source == "páginas 1 a 2"
    assert "Cuota mensual 3200" in piece.content and SAID_IN_THE_PICTURE in piece.content


async def test_without_ocr_on_the_server_it_says_what_was_left_out(
    client, db_session, account, queued, monkeypatch
):
    monkeypatch.setattr(extract, "ocr_ready", lambda: False)
    contract = await _send(
        client, account, "contrato.pdf", _join_pdfs(_pdf(["Cuota mensual 3200"]), _picture_pdf("anexo"))
    )
    photo = await _send(client, account, "lista.jpg", _jpeg())
    await _main_run(db_session, contract)
    await _media_run(db_session, contract)
    await _media_run(db_session, photo)

    # The text pages are read; the panel says the scanned one was not.
    doc = await _fresh(db_session, contract)
    assert doc.status == STATUS_READY and "La página 2 es una imagen" in (doc.error or "")
    picture = await _fresh(db_session, photo)
    assert picture.status == STATUS_FAILED and picture.error == extract.NO_OCR
    listed = {d["id"]: d for d in (await client.get(account["base"], headers=account["h"])).json()["documents"]}
    assert "Tesseract" in listed[contract]["error"]


async def test_a_recording_too_long_or_without_sound_says_why(
    client, db_session, account, queued, whisper, monkeypatch
):
    def _too_long(data, max_seconds=None):
        assert max_seconds == knowledge.MAX_HEARD_SECONDS
        raise media_worker.TooLong

    def _silent(data, max_seconds=None):
        raise IndexError("no audio stream")

    long_one = await _send(client, account, "curso-completo.mp4", b"....")
    monkeypatch.setattr(media_worker, "decode_audio", _too_long)
    await _media_run(db_session, long_one)
    doc = await _fresh(db_session, long_one)
    assert doc.status == STATUS_FAILED and "más de 60 minutos" in (doc.error or "")

    mute = await _send(client, account, "pantalla.mp4", b"....")
    monkeypatch.setattr(media_worker, "decode_audio", _silent)
    await _media_run(db_session, mute)
    doc = await _fresh(db_session, mute)
    assert doc.status == STATUS_FAILED and "no tener sonido" in (doc.error or "")
    assert whisper.calls == 0  # the model is never asked


# ---------------------------------------------------------------------------
# A file that stops the media worker
# ---------------------------------------------------------------------------
async def test_a_file_that_stops_the_media_worker_is_not_retried_on_its_own(
    client, db_session, account, queued, monkeypatch
):
    # Left «processing» by a worker that died (a restart, or out of memory).
    heavy = await _send(client, account, "enorme.mp4", b"....")
    doc = await _fresh(db_session, heavy)
    doc.status = STATUS_PROCESSING
    db_session.add(doc)
    await db_session.flush()
    assert await knowledge.pending_ids(db_session, limit=50, reader=READER_MEDIA) == []
    await _media_run(db_session)
    assert (await _fresh(db_session, heavy)).status == STATUS_PROCESSING  # not yet stale
    doc.updated_at = datetime.now(UTC) - knowledge.STALE_MEDIA - timedelta(minutes=5)
    db_session.add(doc)
    await db_session.flush()
    assert await _media_run(db_session) == {"documents": {}}
    doc = await _fresh(db_session, heavy)
    assert doc.status == STATUS_FAILED and doc.error == knowledge.CUT_SHORT

    # An unexpected error: failed, not left for the next run.
    async def _broken(data: bytes) -> Any:
        raise RuntimeError("boom")

    odd = await _send(client, account, "raro.mp3", b"....")
    monkeypatch.setattr(media_worker, "hear", _broken)
    assert await _media_run(db_session, odd) == {"documents": {str(odd): STATUS_FAILED}}
    assert "Volver a leer" in ((await _fresh(db_session, odd)).error or "")

    # «Volver a leer» sends it back to the media worker.
    r = await client.post(f"{account['base']}/{odd}/reprocess", headers=account["h"])
    assert r.status_code == 200 and r.json()["status"] == STATUS_PENDING
    assert queued[-1] == (odd, True)
