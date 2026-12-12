"""Quick replies on Instagram (F21, step 1).

An outgoing text can carry ``content_attributes["quick_replies"]``: a list
of short options that Instagram shows as buttons under the message. The
contact's tap comes back as an ordinary message whose text is the option,
with ``message.quick_reply.payload``; it is kept in
``content_attributes["quick_reply"]``.

Meta's limits: up to 13 options of up to 20 characters, and only under a
text (not under a photo or a file).
"""

from __future__ import annotations

from typing import Any

from app.core.errors import ChatwootHTTPException

KEY = "quick_replies"
ANSWER_KEY = "quick_reply"
MAX_OPTIONS = 13
TITLE_MAX = 20
PAYLOAD_MAX = 1000


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def normalize(options: Any, *, content: str | None) -> list[str]:
    """The options as they will be sent, or 422 if Meta would refuse them."""
    if not isinstance(options, list):
        raise _unprocessable("Las respuestas rápidas tienen que ser una lista.")
    clean: list[str] = []
    for option in options:
        text = str(option or "").strip()
        if not text:
            continue
        if len(text) > TITLE_MAX:
            raise _unprocessable(
                f"«{text}» es muy larga: Instagram acepta hasta {TITLE_MAX} caracteres."
            )
        if text.casefold() not in (c.casefold() for c in clean):
            clean.append(text)
    if not clean:
        raise _unprocessable("Agregá al menos una respuesta rápida.")
    if len(clean) > MAX_OPTIONS:
        raise _unprocessable(f"Instagram acepta hasta {MAX_OPTIONS} respuestas rápidas.")
    if not (content or "").strip():
        raise _unprocessable("Las respuestas rápidas van debajo de un texto.")
    return clean


def for_meta(options: list[str]) -> list[dict[str, str]]:
    """Meta's ``quick_replies``: the payload is the option itself."""
    return [
        {"content_type": "text", "title": o[:TITLE_MAX], "payload": o[:PAYLOAD_MAX]}
        for o in options[:MAX_OPTIONS]
    ]


def answer_from_event(message: dict[str, Any]) -> dict[str, str] | None:
    """``{"payload": ...}`` when the contact tapped a quick reply."""
    reply = message.get("quick_reply")
    if not isinstance(reply, dict):
        return None
    payload = reply.get("payload")
    if not payload:
        return None
    return {"payload": str(payload)[:PAYLOAD_MAX]}


__all__ = [
    "ANSWER_KEY",
    "KEY",
    "MAX_OPTIONS",
    "TITLE_MAX",
    "answer_from_event",
    "for_meta",
    "normalize",
]
