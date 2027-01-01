"""A recording from the browser, in the format its channel takes.

Each browser records in its own way (Chrome WebM, Firefox Ogg, Safari MP4) and
no channel takes them all. WhatsApp shows a voice note only from Ogg/Opus;
Instagram, websites and mails get M4A/AAC, which plays everywhere.

Over 512 KB, WhatsApp shows a file to download instead of the play button: at
16 kbps, what it uses for its own notes, that is over four minutes.
"""

from __future__ import annotations

import io
from fractions import Fraction

MAX_BYTES = 16 * 1024 * 1024
MAX_SECONDS = 10 * 60
_RATE = 48_000
# extension: (container, codec, bits per second, content type)
FORMATS = {
    "ogg": ("ogg", "libopus", 16_000, "audio/ogg; codecs=opus"),
    "m4a": ("ipod", "aac", 64_000, "audio/mp4"),
}


class VoiceNoteError(ValueError):
    """Not a recording we can read, or one too long."""


def to_voice_note(data: bytes, extension: str) -> bytes:
    """``data`` as mono audio of :data:`FORMATS`."""
    import av

    container, codec, bit_rate, _ = FORMATS[extension]
    out = io.BytesIO()
    samples = 0
    try:
        with (
            # Only these bytes, as in ``app.core.speech.decode_audio``.
            av.open(
                io.BytesIO(data), mode="r", options={"protocol_whitelist": "none"}
            ) as source,
            av.open(out, mode="w", format=container) as target,
        ):
            if not source.streams.audio:
                raise VoiceNoteError("no_audio")
            stream = target.add_stream(codec, rate=_RATE, layout="mono")
            stream.bit_rate = bit_rate
            resampler = av.AudioResampler(
                format=stream.codec_context.format, layout="mono", rate=_RATE
            )

            def encode(frame: av.AudioFrame | None) -> None:
                nonlocal samples
                for piece in resampler.resample(frame):
                    # Counted anew: a recording's own times have gaps.
                    piece.pts = samples
                    piece.time_base = Fraction(1, _RATE)
                    samples += piece.samples
                    if samples > MAX_SECONDS * _RATE:
                        raise VoiceNoteError("too_long")
                    target.mux(stream.encode(piece))

            for frame in source.decode(audio=0):
                frame.pts = None
                encode(frame)
            encode(None)
            target.mux(stream.encode(None))
    except av.error.FFmpegError as exc:
        raise VoiceNoteError("unreadable") from exc
    if not samples:
        raise VoiceNoteError("empty")
    return out.getvalue()


__all__ = ["FORMATS", "MAX_BYTES", "MAX_SECONDS", "VoiceNoteError", "to_voice_note"]
