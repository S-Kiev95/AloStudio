"""Voice notes and images to text (F8): the worker's loop, where the text
goes, and the search finding it.

Whisper itself is replaced by a stand-in that "hears" a fixed sentence, and
OCR by one that "reads" a fixed receipt:
what is under test is what the worker does around the model — which notes
it picks, retries and skips, what it writes and who it tells — and that the
search and the meaning vectors read the result. The model was measured on
the VPS separately (docs/operacion/transcripcion.md).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient, ConnectError
from sqlmodel import select

from app.core import speech
from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.core.embeddings import GEMMA_DIM, MODEL_GEMMA
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.conversations import events as ev
from app.domains.conversations import listeners as listeners_mod
from app.domains.conversations import message_embeddings as writer
from app.domains.conversations import transcription as tr
from app.domains.conversations.listeners import wait_for_pending_broadcasts
from app.domains.conversations.message_embeddings import MessageEmbedding, embed_pending
from app.domains.conversations.models import (
    FILE_TYPE_AUDIO,
    FILE_TYPE_IMAGE,
    MESSAGE_TYPE_INCOMING,
    Attachment,
    Conversation,
    Message,
)
from app.domains.conversations.service import soft_delete_message
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.knowledge import extract
from app.domains.knowledge.extract import Unreadable
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.domains.usage.models import UsageRecord
from app.main import app
from app.workers import transcription as worker

pytestmark = pytest.mark.integration

HEARD = "hola, quería saber el presupuesto para el curso de inglés"


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.fixture
async def world(db_session):
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="admin@notas.example.com",
            account_name="Notas",
            user_full_name="Admin",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    account = owner.account
    inbox = (
        await InboxBuilder(
            db_session,
            InboxBuilderParams(
                account=account,
                name="WhatsApp",
                channel_type="api",
                channel_params={"webhook_url": ""},
            ),
        ).perform()
    ).inbox
    contact = Contact(account_id=account.id, name="Ana")
    db_session.add(contact)
    await db_session.flush()
    ci = ContactInbox(contact_id=contact.id, inbox_id=inbox.id, source_id="notas-1")
    db_session.add(ci)
    await db_session.flush()
    conv = Conversation(
        account_id=account.id,
        inbox_id=inbox.id,
        contact_id=contact.id,
        contact_inbox_id=ci.id,
        display_id=1,
    )
    db_session.add(conv)
    await db_session.flush()

    async def message(content: str | None, file_type: int | None = None) -> Message:
        msg = Message(
            account_id=account.id,
            inbox_id=inbox.id,
            conversation_id=conv.id,
            message_type=MESSAGE_TYPE_INCOMING,
            content=content,
        )
        db_session.add(msg)
        await db_session.flush()
        if file_type is not None:
            db_session.add(
                Attachment(
                    account_id=account.id,
                    message_id=msg.id,
                    file_type=file_type,
                    extension="oga",
                    external_url=f"http://minio.test/bucket/{msg.id}.oga",
                )
            )
            await db_session.flush()
            await db_session.refresh(msg)
        return msg

    headers, tokens = create_new_auth_token(
        user_tokens=owner.user.tokens, uid=owner.user.uid
    )
    owner.user.tokens = tokens
    db_session.add(owner.user)
    await db_session.flush()
    return {
        "account": account,
        "conv": conv,
        "message": message,
        "headers": headers.as_response_headers(),
    }


def _audio(msg: Message) -> Attachment:
    return next(a for a in msg.attachments if a.file_type == FILE_TYPE_AUDIO)


class _Model:
    """Hears :data:`HEARD` in any audio."""

    def __init__(self) -> None:
        self.calls = 0

    def transcribe(self, audio: Any, **kwargs: Any) -> tuple[Any, Any]:
        self.calls += 1
        assert kwargs["beam_size"] == 1 and kwargs["vad_filter"] is True
        return iter([SimpleNamespace(text=f" {HEARD} ")]), SimpleNamespace(language="es")


@pytest.fixture
def fake_whisper(monkeypatch):
    model = _Model()

    async def _download(url: str, *, account_id: int) -> bytes:
        return b"ogg"

    monkeypatch.setattr(worker, "_load_model", lambda: (model, "large-v3-turbo"))
    monkeypatch.setattr(worker, "download", _download)
    monkeypatch.setattr(
        worker, "decode_audio", lambda data: np.zeros(20 * worker.SAMPLE_RATE, dtype=np.float32)
    )
    return model


# ---------------------------------------------------------------------------
# Which notes are pending
# ---------------------------------------------------------------------------
async def test_only_audio_without_text_is_pending_newest_first(db_session, world):
    old = await world["message"](None, FILE_TYPE_AUDIO)
    await world["message"]("una foto", FILE_TYPE_IMAGE)
    await world["message"]("solo texto")
    new = await world["message"](None, FILE_TYPE_AUDIO)

    pending = await tr.pending_audio(db_session, limit=10)
    assert [a.id for a in pending] == [_audio(new).id, _audio(old).id]

    assert [a.id for a in await tr.pending_audio(db_session, limit=10, exclude={_audio(new).id})] == [
        _audio(old).id
    ]


async def test_done_skipped_given_up_and_deleted_notes_are_not_pending(db_session, world):
    done = await world["message"](None, FILE_TYPE_AUDIO)
    await tr.save_transcript(
        db_session, _audio(done), text=HEARD, language="es", seconds=20, model="m"
    )
    long = await world["message"](None, FILE_TYPE_AUDIO)
    await tr.mark_skipped(db_session, _audio(long), reason="too_long")
    broken = await world["message"](None, FILE_TYPE_AUDIO)
    for _ in range(tr.MAX_ATTEMPTS):
        await tr.mark_failed(db_session, _audio(broken), reason="InvalidDataError")
    retry = await world["message"](None, FILE_TYPE_AUDIO)
    await tr.mark_failed(db_session, _audio(retry), reason="ConnectError")
    deleted = await world["message"](None, FILE_TYPE_AUDIO)
    deleted.content_attributes = {"deleted": True}
    db_session.add(deleted)
    await db_session.flush()

    pending = await tr.pending_audio(db_session, limit=10)
    assert [a.id for a in pending] == [_audio(retry).id]
    assert _audio(broken).meta[tr.STATE_KEY]["attempts"] == tr.MAX_ATTEMPTS


# ---------------------------------------------------------------------------
# Where the text goes
# ---------------------------------------------------------------------------
async def test_the_text_goes_to_the_attachment_and_the_message_and_the_api(
    client, db_session, world
):
    msg = await world["message"](None, FILE_TYPE_AUDIO)
    db_session.add(
        MessageEmbedding(
            message_id=msg.id,
            account_id=world["account"].id,
            model=MODEL_GEMMA,
            embedding=[0.0] * GEMMA_DIM,
        )
    )
    await db_session.flush()

    await tr.save_transcript(
        db_session, _audio(msg), text=HEARD, language="es", seconds=20.04, model="large-v3-turbo"
    )

    audio = _audio(msg)
    assert audio.meta[tr.TEXT_KEY] == HEARD
    assert audio.meta[tr.STATE_KEY] == {
        "status": "done",
        "model": "large-v3-turbo",
        "language": "es",
        "seconds": 20.0,
    }
    assert msg.transcript == HEARD
    # Rebuilt by the embeddings cron with the note's words.
    assert await db_session.get(MessageEmbedding, msg.id) is None

    resp = await client.get(
        f"/api/v1/accounts/{world['account'].id}/conversations/1/messages",
        headers=world["headers"],
    )
    assert resp.status_code == 200, resp.text
    sent = next(m for m in resp.json()["payload"] if m["id"] == msg.id)
    assert sent["attachments"][0]["transcribed_text"] == HEARD


async def test_the_panel_is_told_the_message_changed(
    db_session, world, fake_whisper, monkeypatch
):
    """Through the worker's own path, with everything loaded from the
    database as the worker has it: the transcript goes out as
    ``message.updated`` once committed."""
    sent: list[tuple[str, dict[str, Any]]] = []

    class _Recorder:
        async def publish(self, channels: list[str], event: str, data: dict[str, Any]) -> int:
            sent.append((event, data))
            return len(channels)

    async def _broadcaster() -> _Recorder:
        return _Recorder()

    monkeypatch.setattr(listeners_mod, "get_broadcaster", _broadcaster)
    msg_id = (await world["message"](None, FILE_TYPE_AUDIO)).id
    db_session.expunge_all()

    assert await worker.transcribe_pending(db_session, seconds=60) == 1
    await wait_for_pending_broadcasts()
    updates = [data for event, data in sent if event == ev.MESSAGE_UPDATED]
    assert [u["id"] for u in updates] == [msg_id]
    assert updates[0]["attachments"][0]["transcribed_text"] == HEARD


# ---------------------------------------------------------------------------
# The worker's loop
# ---------------------------------------------------------------------------
async def test_the_worker_transcribes_what_is_pending(db_session, world, fake_whisper):
    first = await world["message"](None, FILE_TYPE_AUDIO)
    second = await world["message"]("escuchá esto", FILE_TYPE_AUDIO)

    assert await worker.transcribe_pending(db_session, seconds=60) == 2
    assert fake_whisper.calls == 2
    assert first.transcript == HEARD and second.transcript == HEARD
    assert await tr.pending_audio(db_session, limit=10) == []
    # Nothing left: the next run does nothing (and the task frees the model).
    assert await worker.transcribe_pending(db_session, seconds=60) == 0


async def test_a_file_that_fails_is_retried_then_given_up(
    db_session, world, fake_whisper, monkeypatch
):
    msg = await world["message"](None, FILE_TYPE_AUDIO)

    async def _broken(url: str, *, account_id: int) -> bytes:
        raise ValueError("too_big")

    monkeypatch.setattr(worker, "download", _broken)
    for attempt in range(1, tr.MAX_ATTEMPTS + 1):
        # Tried once per run, not again in the same run.
        assert await worker.transcribe_pending(db_session, seconds=60) == 0
        assert _audio(msg).meta[tr.STATE_KEY]["attempts"] == attempt
    assert _audio(msg).meta[tr.STATE_KEY]["status"] == "failed"
    assert await tr.pending_audio(db_session, limit=10) == []
    assert fake_whisper.calls == 0


async def test_with_the_speech_service_whisper_is_never_loaded(
    db_session, world, fake_whisper, monkeypatch
):
    note = await world["message"](None, FILE_TYPE_AUDIO)
    answers: list[Any] = [
        ConnectError("refused"),
        speech.SpeechFailed("cut"),
        [(0.0, "hola,"), (28.0, "¿cuánto sale?")],
    ]

    async def _hear(audio: Any) -> Any:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def _load_whisper() -> Any:
        raise AssertionError("Whisper was loaded")

    monkeypatch.setattr(get_settings(), "speech_service_url", "http://speech.test")
    monkeypatch.setattr(speech, "hear", _hear)
    monkeypatch.setattr(worker, "_load_model", _load_whisper)

    # Stopped or loading its model: the note waits and spends none of its tries.
    assert await worker.transcribe_pending(db_session, seconds=60) == 0
    assert [a.id for a in await tr.pending_audio(db_session, limit=10)] == [_audio(note).id]
    assert tr.STATE_KEY not in (_audio(note).meta or {})
    # It is there and could not: a try, like any other failure.
    assert await worker.transcribe_pending(db_session, seconds=60) == 0
    assert _audio(note).meta[tr.STATE_KEY]["attempts"] == 1

    assert await worker.transcribe_pending(db_session, seconds=60) == 1
    assert note.transcript == "hola, ¿cuánto sale?"
    assert _audio(note).meta[tr.STATE_KEY]["model"] == speech.MODEL


async def test_a_note_too_long_is_never_started(db_session, world, fake_whisper, monkeypatch):
    msg = await world["message"](None, FILE_TYPE_AUDIO)
    monkeypatch.setattr(
        worker,
        "decode_audio",
        lambda data: np.zeros((tr.MAX_SECONDS + 1) * worker.SAMPLE_RATE, dtype=np.float32),
    )
    assert await worker.transcribe_pending(db_session, seconds=60) == 0
    assert _audio(msg).meta[tr.STATE_KEY]["status"] == "skipped"
    assert fake_whisper.calls == 0


# ---------------------------------------------------------------------------
# The search reads it
# ---------------------------------------------------------------------------
async def test_the_search_finds_a_voice_note_by_what_it_says(client, db_session, world):
    msg = await world["message"](None, FILE_TYPE_AUDIO)
    await world["message"]("¿tienen cursos de verano?")
    await tr.save_transcript(
        db_session, _audio(msg), text=HEARD, language="es", seconds=20, model="m"
    )

    resp = await client.get(
        f"/api/v1/accounts/{world['account'].id}/search/messages",
        params={"q": "presupuesto ingles"},
        headers=world["headers"],
    )
    assert resp.status_code == 200, resp.text
    hits = resp.json()["payload"]
    assert [h["message_id"] for h in hits] == [msg.id]
    hit = hits[0]
    assert hit["in_audio"] is True
    assert "presupuesto" in hit["snippet"]
    start, end = hit["highlights"][0]
    assert hit["snippet"][start:end] == "presupuesto"


async def test_a_text_hit_is_not_marked_as_a_voice_note(client, db_session, world):
    msg = await world["message"]("el presupuesto lo mando mañana", FILE_TYPE_AUDIO)
    await tr.save_transcript(
        db_session, _audio(msg), text="otra cosa", language="es", seconds=5, model="m"
    )
    resp = await client.get(
        f"/api/v1/accounts/{world['account'].id}/search/messages",
        params={"q": "presupuesto"},
        headers=world["headers"],
    )
    hit = resp.json()["payload"][0]
    assert hit["message_id"] == msg.id
    assert hit["in_audio"] is False


async def test_the_meaning_vector_is_made_from_the_note(db_session, world, monkeypatch):
    msg = await world["message"](None, FILE_TYPE_AUDIO)
    seen: list[str] = []

    async def _embed(texts: list[str], *, task: str) -> list[list[float]]:
        seen.extend(texts)
        return [[0.0] * GEMMA_DIM for _ in texts]

    monkeypatch.setattr(writer, "embed_gemma", _embed)
    # No text yet: nothing worth a vector.
    assert await embed_pending(db_session, account_id=world["account"].id) == 0

    await tr.save_transcript(
        db_session, _audio(msg), text=HEARD, language="es", seconds=20, model="m"
    )
    assert await embed_pending(db_session, account_id=world["account"].id) == 1
    assert seen == [HEARD]


# ---------------------------------------------------------------------------
# The text in images (F8)
# ---------------------------------------------------------------------------
READ = "Transferencia realizada\nBanco República\nMonto $ 1500"


def _image(msg: Message) -> Attachment:
    return next(a for a in msg.attachments if a.file_type == FILE_TYPE_IMAGE)


@pytest.fixture
def fake_ocr(monkeypatch):
    """Reads :data:`READ` in any image."""
    calls: list[bytes] = []

    async def _download(url: str, *, account_id: int) -> bytes:
        return b"png"

    def _read(data: bytes) -> str:
        calls.append(data)
        return READ

    monkeypatch.setattr(worker, "download", _download)
    monkeypatch.setattr(extract, "photo_text", _read)
    return calls


async def test_only_images_without_text_are_pending_newest_first(db_session, world):
    old = await world["message"](None, FILE_TYPE_IMAGE)
    await world["message"](None, FILE_TYPE_AUDIO)
    done = await world["message"](None, FILE_TYPE_IMAGE)
    await tr.save_image_text(db_session, _image(done), text="", seconds=1)
    new = await world["message"]("mirá", FILE_TYPE_IMAGE)

    pending = await tr.pending_images(db_session, limit=10)
    assert [a.id for a in pending] == [_image(new).id, _image(old).id]
    # And the voice notes never get the images.
    assert all(a.file_type == FILE_TYPE_AUDIO for a in await tr.pending_audio(db_session, limit=10))


async def test_the_text_goes_to_the_message_not_to_the_api(client, db_session, world):
    msg = await world["message"](None, FILE_TYPE_IMAGE)
    db_session.add(
        MessageEmbedding(
            message_id=msg.id,
            account_id=world["account"].id,
            model=MODEL_GEMMA,
            embedding=[0.0] * GEMMA_DIM,
        )
    )
    await db_session.flush()

    await tr.save_image_text(db_session, _image(msg), text=READ, seconds=1.23)

    image = _image(msg)
    assert image.meta[tr.TEXT_KEY] == READ
    assert image.meta[tr.STATE_KEY] == {"status": "done", "model": "tesseract", "seconds": 1.2}
    assert msg.image_text == READ
    assert msg.transcript is None
    assert await db_session.get(MessageEmbedding, msg.id) is None
    used = (
        await db_session.exec(
            select(UsageRecord).where(UsageRecord.source_id == f"attachment:{image.id}")
        )
    ).one()
    assert (used.category, used.model, used.cost) == ("image_ocr", "tesseract", 0)

    resp = await client.get(
        f"/api/v1/accounts/{world['account'].id}/conversations/1/messages",
        headers=world["headers"],
    )
    assert resp.status_code == 200, resp.text
    sent = next(m for m in resp.json()["payload"] if m["id"] == msg.id)
    assert "transcribed_text" not in sent["attachments"][0]
    assert READ not in resp.text


async def test_an_image_without_text_is_done_and_changes_nothing(db_session, world):
    msg = await world["message"]("una foto del auto", FILE_TYPE_IMAGE)
    db_session.add(
        MessageEmbedding(
            message_id=msg.id,
            account_id=world["account"].id,
            model=MODEL_GEMMA,
            embedding=[0.0] * GEMMA_DIM,
        )
    )
    await db_session.flush()

    await tr.save_image_text(db_session, _image(msg), text="", seconds=0.8)

    assert _image(msg).meta[tr.TEXT_KEY] == ""
    assert msg.image_text is None
    # Nothing new to read: the vector stays.
    assert await db_session.get(MessageEmbedding, msg.id) is not None
    assert await tr.pending_images(db_session, limit=10) == []


async def test_an_album_keeps_the_text_of_each_image(db_session, world):
    msg = await world["message"](None, FILE_TYPE_IMAGE)
    db_session.add(
        Attachment(
            account_id=world["account"].id,
            message_id=msg.id,
            file_type=FILE_TYPE_IMAGE,
            extension="jpg",
            external_url=f"http://minio.test/bucket/{msg.id}-2.jpg",
        )
    )
    await db_session.flush()
    await db_session.refresh(msg)
    first, second = sorted(msg.attachments, key=lambda a: a.id)

    await tr.save_image_text(db_session, second, text="segunda", seconds=1)
    await tr.save_image_text(db_session, first, text="primera", seconds=1)
    assert msg.image_text == "primera\nsegunda"


async def test_the_worker_reads_what_is_pending(db_session, world, fake_ocr):
    first = await world["message"](None, FILE_TYPE_IMAGE)
    second = await world["message"]("el comprobante", FILE_TYPE_IMAGE)
    await world["message"](None, FILE_TYPE_AUDIO)

    assert await worker.read_pending_images(db_session, seconds=60) == 2
    assert len(fake_ocr) == 2
    assert first.image_text == READ and second.image_text == READ
    assert await tr.pending_images(db_session, limit=10) == []
    assert await worker.read_pending_images(db_session, seconds=60) == 0


async def test_an_image_that_fails_is_retried_then_given_up(
    db_session, world, fake_ocr, monkeypatch
):
    msg = await world["message"](None, FILE_TYPE_IMAGE)

    def _broken(data: bytes) -> str:
        raise Unreadable("No se pudo abrir la imagen: puede estar dañada.")

    monkeypatch.setattr(extract, "photo_text", _broken)
    for attempt in range(1, tr.MAX_ATTEMPTS + 1):
        assert await worker.read_pending_images(db_session, seconds=60) == 0
        assert _image(msg).meta[tr.STATE_KEY]["attempts"] == attempt
    assert _image(msg).meta[tr.STATE_KEY]["status"] == "failed"
    assert await tr.pending_images(db_session, limit=10) == []


async def test_without_tesseract_the_task_touches_nothing(db_session, world, monkeypatch):
    msg = await world["message"](None, FILE_TYPE_IMAGE)
    monkeypatch.setattr(extract, "ocr_ready", lambda: False)

    assert await worker.read_images_task({}) == {"skipped": "tesseract is not installed"}
    assert [a.id for a in await tr.pending_images(db_session, limit=10)] == [_image(msg).id]


async def test_the_search_finds_an_image_by_its_text(client, db_session, world):
    msg = await world["message"](None, FILE_TYPE_IMAGE)
    await world["message"]("¿me pasás el número de cuenta?")
    await tr.save_image_text(db_session, _image(msg), text=READ, seconds=1)

    resp = await client.get(
        f"/api/v1/accounts/{world['account'].id}/search/messages",
        params={"q": "transferencia"},
        headers=world["headers"],
    )
    assert resp.status_code == 200, resp.text
    hits = resp.json()["payload"]
    assert [h["message_id"] for h in hits] == [msg.id]
    hit = hits[0]
    assert hit["in_image"] is True and hit["in_audio"] is False
    start, end = hit["highlights"][0]
    assert hit["snippet"][start:end] == "Transferencia"


async def test_the_words_win_where_they_are(client, db_session, world):
    """Text first; then whichever of the note and the image has the words."""
    msg = await world["message"](None, FILE_TYPE_AUDIO)
    db_session.add(
        Attachment(
            account_id=world["account"].id,
            message_id=msg.id,
            file_type=FILE_TYPE_IMAGE,
            extension="jpg",
            external_url=f"http://minio.test/bucket/{msg.id}.jpg",
        )
    )
    await db_session.flush()
    await db_session.refresh(msg)
    await tr.save_transcript(
        db_session, _audio(msg), text="te mando la foto", language="es", seconds=3, model="m"
    )
    await tr.save_image_text(db_session, _image(msg), text=READ, seconds=1)

    async def search(q: str) -> dict[str, Any]:
        resp = await client.get(
            f"/api/v1/accounts/{world['account'].id}/search/messages",
            params={"q": q},
            headers=world["headers"],
        )
        return resp.json()["payload"][0]

    assert (await search("transferencia"))["in_image"] is True
    hit = await search("foto")
    assert hit["in_audio"] is True and hit["in_image"] is False


async def test_the_meaning_vector_reads_the_image(db_session, world, monkeypatch):
    msg = await world["message"](None, FILE_TYPE_IMAGE)
    seen: list[str] = []

    async def _embed(texts: list[str], *, task: str) -> list[list[float]]:
        seen.extend(texts)
        return [[0.0] * GEMMA_DIM for _ in texts]

    monkeypatch.setattr(writer, "embed_gemma", _embed)
    assert await embed_pending(db_session, account_id=world["account"].id) == 0

    await tr.save_image_text(db_session, _image(msg), text=READ, seconds=1)
    assert await embed_pending(db_session, account_id=world["account"].id) == 1
    assert seen == [READ]


# ---------------------------------------------------------------------------
# A deleted message takes what was read with it
# ---------------------------------------------------------------------------
async def test_deleting_a_message_forgets_its_note_and_its_vector(client, db_session, world):
    msg = await world["message"](None, FILE_TYPE_AUDIO)
    await tr.save_transcript(
        db_session, _audio(msg), text=HEARD, language="es", seconds=20, model="m"
    )
    db_session.add(
        MessageEmbedding(
            message_id=msg.id,
            account_id=world["account"].id,
            model=MODEL_GEMMA,
            embedding=[0.0] * GEMMA_DIM,
        )
    )
    await db_session.flush()

    resp = await client.delete(
        f"/api/v1/accounts/{world['account'].id}/conversations/1/messages/{msg.id}",
        headers=world["headers"],
    )
    assert resp.status_code == 200, resp.text
    await db_session.refresh(msg)
    assert msg.transcript is None and msg.image_text is None
    assert await db_session.get(MessageEmbedding, msg.id) is None

    resp = await client.get(
        f"/api/v1/accounts/{world['account'].id}/search/messages",
        params={"q": "presupuesto"},
        headers=world["headers"],
    )
    assert resp.json()["payload"] == []


async def test_a_message_unsent_on_instagram_forgets_its_image(db_session, world):
    msg = await world["message"](None, FILE_TYPE_IMAGE)
    await tr.save_image_text(db_session, _image(msg), text=READ, seconds=1)

    await soft_delete_message(db_session, message=msg, deleted_content="Mensaje eliminado")
    assert msg.image_text is None
