"""Our own audio reader (F8): faster-whisper's needs a PyAV older than the
one the voice process uses, so this one is tested on its own."""

from __future__ import annotations

import io
import math
import struct
import wave

import pytest

pytest.importorskip("av")

from app.core.speech import SAMPLE_RATE, decode_audio

pytestmark = pytest.mark.unit


def _wav(seconds: float, rate: int = 44100) -> bytes:
    """A stereo 440 Hz tone, as a phone would not send it: other rate, two
    channels, so the reader has to resample and mix down."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(int(seconds * rate)):
            v = int(12000 * math.sin(2 * math.pi * 440 * i / rate))
            frames += struct.pack("<hh", v, v)
        w.writeframes(bytes(frames))
    return buf.getvalue()


def test_any_audio_becomes_16khz_mono_float():
    audio = decode_audio(_wav(1.5))
    assert audio.dtype.name == "float32"
    assert audio.ndim == 1
    assert abs(len(audio) / SAMPLE_RATE - 1.5) < 0.05
    peak = float(abs(audio).max())
    assert 0.3 < peak <= 1.0


def test_a_file_that_is_not_audio_raises():
    import av

    with pytest.raises(av.error.FFmpegError):
        decode_audio(b"no es audio")
    # A description of a stream somewhere else: refused, not waited for.
    with pytest.raises(av.error.InvalidDataError):
        decode_audio(b"v=0\ns=x\nc=IN IP4 127.0.0.1\nt=0 0\nm=audio 40000 RTP/AVP 0\n")
