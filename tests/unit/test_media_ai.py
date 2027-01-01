"""Images and audio to text: this server's model first for the audio, then
NVIDIA, Groq when it cannot, and "down" when none can."""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx
import pytest
import respx

from app.core import media_ai, speech
from app.core.config import get_settings

NVIDIA = "https://integrate.api.nvidia.com/v1/chat/completions"
GROQ_CHAT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_AUDIO = "https://api.groq.com/openai/v1/audio/transcriptions"


def _said(text: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


@pytest.fixture
def keys(monkeypatch) -> Iterator[None]:
    s = get_settings()
    monkeypatch.setattr(s, "local_llm_url", "https://api.groq.com/openai")
    monkeypatch.setattr(s, "local_llm_api_key", "gsk-test")
    monkeypatch.setattr(s, "local_llm_model", "openai/gpt-oss-20b")
    monkeypatch.setattr(s, "local_llm_fallback_url", "https://integrate.api.nvidia.com")
    monkeypatch.setattr(s, "local_llm_fallback_api_key", "nvapi-test")
    monkeypatch.setattr(s, "local_llm_fallback_model", "minimaxai/minimax-m3.1-flash")
    yield


async def test_an_image_goes_to_nvidia_first(keys):
    with respx.mock() as mock:
        nvidia = mock.post(NVIDIA).mock(return_value=_said("La pantalla de Ajustes de AloStudio."))
        text = await media_ai.describe(b"\x89PNG", "image/png")
    assert text == "La pantalla de Ajustes de AloStudio."
    sent = json.loads(nvidia.calls[0].request.content)
    assert sent["model"] == media_ai.NVIDIA_MODEL
    image = sent["messages"][0]["content"][1]["image_url"]["url"]
    assert image.startswith("data:image/png;base64,")


async def test_without_nvidia_credits_groq_reads_it(keys):
    with respx.mock() as mock:
        mock.post(NVIDIA).mock(return_value=httpx.Response(429))
        groq = mock.post(GROQ_CHAT).mock(return_value=_said("Ajustes de AloStudio."))
        text = await media_ai.describe(b"\x89PNG", "image/png")
    assert text == "Ajustes de AloStudio."
    assert json.loads(groq.calls[0].request.content)["model"] == media_ai.GROQ_IMAGE_MODEL


async def test_an_empty_answer_counts_as_a_failure(keys):
    with respx.mock() as mock:
        mock.post(NVIDIA).mock(return_value=_said(""))
        whisper = mock.post(GROQ_AUDIO).mock(
            return_value=httpx.Response(200, json={"text": " ¿Cómo cambio mi contraseña?"})
        )
        text = await media_ai.transcribe(b"OggS", "audio/ogg;codecs=opus")
    assert text == "¿Cómo cambio mi contraseña?"
    body = whisper.calls[0].request.content
    assert b"whisper-large-v3-turbo" in body and b"AloStudio" in body


async def test_when_neither_can_it_is_down(keys):
    with respx.mock() as mock:
        mock.post(NVIDIA).mock(return_value=httpx.Response(503))
        mock.post(GROQ_AUDIO).mock(return_value=httpx.Response(429))
        mock.post(GROQ_CHAT).mock(side_effect=httpx.ReadTimeout("x"))
        with pytest.raises(media_ai.MediaAiDown):
            await media_ai.transcribe(b"OggS", "audio/webm")
        with pytest.raises(media_ai.MediaAiDown):
            await media_ai.describe(b"\x89PNG", "image/jpeg")


@pytest.fixture
def heard_here(keys, monkeypatch) -> list:
    """This server has the speech service; it answers what the test leaves in
    the list, or fails with it."""
    answer: list = []

    async def hear(audio: bytes) -> list[tuple[float, str]]:
        if isinstance(answer[0], Exception):
            raise answer[0]
        return answer[0]

    monkeypatch.setattr(get_settings(), "speech_service_url", "http://speech.test")
    monkeypatch.setattr(speech, "decode_audio", lambda data, *, max_seconds: data)
    monkeypatch.setattr(speech, "hear", hear)
    return answer


async def test_this_servers_model_hears_a_question_first(heard_here):
    heard_here.append([(0.0, "Hola, ¿cómo conecto un número"), (28.4, "en Halo Studio?")])
    with respx.mock():  # NVIDIA and Groq are not asked
        text = await media_ai.transcribe(b"OggS", "audio/webm")
    assert text == "Hola, ¿cómo conecto un número en AloStudio?"


@pytest.mark.parametrize(
    "answer", [httpx.ConnectError("refused"), speech.SpeechFailed("cut"), speech.TooLong()]
)
async def test_when_this_server_cannot_the_hosted_models_hear_it(heard_here, answer):
    heard_here.append(answer)
    with respx.mock() as mock:
        mock.post(NVIDIA).mock(return_value=_said("¿Cómo cambio mi contraseña?"))
        text = await media_ai.transcribe(b"OggS", "audio/webm")
    assert text == "¿Cómo cambio mi contraseña?"


async def test_a_recording_where_nobody_speaks_is_said_so(heard_here):
    heard_here.append([])
    with respx.mock(), pytest.raises(media_ai.MediaRejected, match="silence"):
        await media_ai.transcribe(b"OggS", "audio/webm")


@pytest.mark.parametrize(
    ("said", "text"),
    [
        ("Halo Studio no me deja", "AloStudio no me deja"),
        ("¿qué hace a lo estudio?", "¿qué hace AloStudio?"),
        ("en Alostudio", "en AloStudio"),
        ("voy a los estudios de la tele", "voy a los estudios de la tele"),
        ("me refiero al estudio de mercado", "me refiero al estudio de mercado"),
        ("se lo estudió todo", "se lo estudió todo"),
    ],
)
async def test_the_products_name_is_written_right(heard_here, said, text):
    heard_here.append([(0.0, said)])
    assert await media_ai.transcribe(b"OggS", "audio/webm") == text


def test_only_groq_or_nvidia_keys_count(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "local_llm_url", "http://127.0.0.1:8092")
    monkeypatch.setattr(s, "local_llm_api_key", "")
    monkeypatch.setattr(s, "local_llm_fallback_url", "")
    assert media_ai.available() is False and media_ai.hears() is False
    # The speech service hears without them; a screenshot still needs one.
    monkeypatch.setattr(s, "speech_service_url", "http://speech.test")
    assert media_ai.available() is False and media_ai.hears() is True


@pytest.mark.parametrize(
    ("kind", "mime", "size", "code"),
    [
        ("image", "image/gif", 10, "type"),
        ("image", "image/png", media_ai.IMAGE_MAX_BYTES + 1, "size"),
        ("audio", "video/mp4", 10, "type"),
        ("audio", "audio/webm", media_ai.AUDIO_MAX_BYTES + 1, "size"),
    ],
)
def test_what_is_not_taken(kind, mime, size, code):
    with pytest.raises(media_ai.MediaRejected) as caught:
        media_ai.check(kind, mime, b"x" * size)
    assert caught.value.code == code
