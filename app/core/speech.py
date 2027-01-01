"""Speech to text on this server: the client of :mod:`app.speech_service`.

One model for everybody who needs it: the transcription worker (the voice
notes, and the audio and video of the knowledge base) and the questions by
voice to the Agent and the Help (:mod:`app.core.media_ai`).

Off without ``speech_service_url``: the worker then loads Whisper itself and
the questions go to the hosted models.
"""

from __future__ import annotations

import io
import json
from typing import TYPE_CHECKING

import httpx

from app.core.config import get_settings

if TYPE_CHECKING:  # pragma: no cover
    import numpy as np

MODEL = "cohere-transcribe-2.0-nano"
SAMPLE_RATE = 16000
# Per stretch of speech, not for the whole audio. One takes 20 seconds at most,
# but an hour where nobody speaks has none to send for minutes.
_TIMEOUT = httpx.Timeout(600.0, connect=5.0)


class TooLong(ValueError):
    """The audio goes on past ``max_seconds``."""


class SpeechFailed(RuntimeError):
    """The service is there, but it could not hear this audio."""


def enabled() -> bool:
    """True when this server has the speech service."""
    return bool(get_settings().speech_service_url)


def decode_audio(data: bytes, *, max_seconds: float | None = None) -> np.ndarray:
    """Any audio PyAV reads (WhatsApp's ogg/opus, mp3, m4a, wav, what a
    browser records and the sound of a video) to 16 kHz mono float32, the
    input the models take. With ``max_seconds``, stops with :class:`TooLong`
    as soon as it is longer, before a long file fills the memory.

    faster-whisper's own ``decode_audio`` passes ``metadata_errors`` to
    ``av.open``, which PyAV 15+ no longer accepts; the voice process needs a
    newer PyAV, so the decoding lives here."""
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    chunks: list[np.ndarray] = []
    limit = None if max_seconds is None else int(max_seconds * SAMPLE_RATE)
    samples = 0
    # Only these bytes: a format that points to another place is not followed.
    alone = {"protocol_whitelist": "none"}
    with av.open(io.BytesIO(data), mode="r", options=alone) as container:
        try:
            for frame in container.decode(audio=0):
                frame.pts = None
                for out in resampler.resample(frame):
                    chunks.append(out.to_ndarray().reshape(-1))
                    samples += len(chunks[-1])
                if limit is not None and samples > limit:
                    raise TooLong
        except av.error.InvalidDataError:
            # A truncated tail: keep what decoded, as faster-whisper does.
            pass
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    audio = np.concatenate(chunks).astype(np.float32)
    audio /= 32768.0
    return audio


async def hear(audio: np.ndarray) -> list[tuple[float, str]]:
    """What is said in it, ``(start second, text)``, in stretches of up to
    30 seconds; empty when nobody speaks.

    httpx's ``ConnectError`` goes out as it is: the service is stopped or
    loading its model, so it is not the audio's fault and there is no point
    in counting it as a try. Anything else is :class:`SpeechFailed`."""
    url = f"{get_settings().speech_service_url.rstrip('/')}/transcribe"
    try:
        async with (
            httpx.AsyncClient(timeout=_TIMEOUT) as client,
            client.stream("POST", url, content=audio.tobytes()) as resp,
        ):
            resp.raise_for_status()
            heard = [json.loads(line) async for line in resp.aiter_lines()]
    except httpx.ConnectError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        # A timeout has no text of its own.
        raise SpeechFailed(repr(exc)) from exc
    return [(float(start), str(text)) for start, text in heard]


__all__ = [
    "MODEL",
    "SAMPLE_RATE",
    "SpeechFailed",
    "TooLong",
    "decode_audio",
    "enabled",
    "hear",
]
