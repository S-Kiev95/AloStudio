"""Buttons inside an Instagram message (F21, step 2).

Unlike quick replies, which vanish once tapped, these stay in the message:
Meta's *button template*, a text of up to 640 characters with up to 3
buttons. A button with a link opens it; one without sends its title back
as the contact's message (a ``postback`` event). A flow's (F25) carry a
``payload`` of their own, that names the message they were in.

An outgoing message carries them as ``content_attributes["instagram_buttons"]``:
``[{"title": "Ver carreras", "url": "https://..."}, {"title": "Hablar"}]``.
The tap comes back with ``content_attributes["postback"] = {"payload": ...}``.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from app.core.errors import ChatwootHTTPException
from app.domains.flows.graph import read_payload

KEY = "instagram_buttons"
ANSWER_KEY = "postback"
MAX_BUTTONS = 3
TITLE_MAX = 20
TEXT_MAX = 640
PAYLOAD_MAX = 1000


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def _is_link(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def normalize(buttons: Any, *, content: str | None) -> list[dict[str, str]]:
    """The buttons as they will be sent, or 422 if Meta would refuse them."""
    if not isinstance(buttons, list):
        raise _unprocessable("Los botones tienen que ser una lista.")
    clean: list[dict[str, str]] = []
    for button in buttons:
        if not isinstance(button, dict):
            continue
        title = str(button.get("title") or "").strip()
        url = str(button.get("url") or "").strip()
        if not title:
            continue
        if len(title) > TITLE_MAX:
            raise _unprocessable(
                f"«{title}» es muy largo: Instagram acepta hasta {TITLE_MAX} caracteres."
            )
        if url and not _is_link(url):
            raise _unprocessable(f"El link de «{title}» tiene que empezar con https://.")
        if any(b["title"].casefold() == title.casefold() for b in clean):
            continue
        if url:
            clean.append({"title": title, "url": url})
        elif read_payload(button.get("payload")):
            clean.append({"title": title, "payload": button["payload"]})
        else:
            clean.append({"title": title})
    if not clean:
        raise _unprocessable("Agregá al menos un botón.")
    if len(clean) > MAX_BUTTONS:
        raise _unprocessable(f"Instagram acepta hasta {MAX_BUTTONS} botones en un mensaje.")
    text = (content or "").strip()
    if not text:
        raise _unprocessable("Los botones van dentro de un texto.")
    if len(text) > TEXT_MAX:
        raise _unprocessable(f"Con botones, el texto puede tener hasta {TEXT_MAX} caracteres.")
    return clean


def for_meta(text: str, buttons: list[dict[str, Any]]) -> dict[str, Any]:
    """Meta's ``message`` for a button template."""
    out: list[dict[str, str]] = []
    for button in buttons[:MAX_BUTTONS]:
        title = str(button.get("title") or "")[:TITLE_MAX]
        url = str(button.get("url") or "")
        if url:
            out.append({"type": "web_url", "title": title, "url": url})
        else:
            payload = str(button.get("payload") or title)[:PAYLOAD_MAX]
            out.append({"type": "postback", "title": title, "payload": payload})
    return {
        "attachment": {
            "type": "template",
            "payload": {"template_type": "button", "text": text[:TEXT_MAX], "buttons": out},
        }
    }


def message_from_postback(event: dict[str, Any]) -> dict[str, Any] | None:
    """A ``postback`` event as the message block the inbound path reads:
    the button's title as the text and its payload kept aside."""
    postback = event.get("postback")
    if not isinstance(postback, dict):
        return None
    title = str(postback.get("title") or "").strip()
    payload = str(postback.get("payload") or "")
    if not title and not payload:
        return None
    mid = (
        postback.get("mid")
        or f"postback:{(event.get('sender') or {}).get('id')}:{event.get('timestamp')}"
    )
    return {
        "mid": str(mid),
        "text": title or payload,
        ANSWER_KEY: {"payload": payload[:PAYLOAD_MAX]},
    }


def offered(content_attributes: Any, payload: str) -> bool:
    """Whether one of our messages offered a reply button with ``payload``:
    inside the message, or on one of its cards."""
    attrs = content_attributes if isinstance(content_attributes, dict) else {}
    found: list[Any] = list(attrs.get(KEY) or [])
    for card in attrs.get("instagram_cards") or []:
        if isinstance(card, dict):
            found.extend(card.get("buttons") or [])
    return any(
        isinstance(b, dict)
        and not b.get("url")
        and str(b.get("title") or "")[:PAYLOAD_MAX] == payload
        for b in found
    )


__all__ = [
    "ANSWER_KEY",
    "KEY",
    "MAX_BUTTONS",
    "TEXT_MAX",
    "TITLE_MAX",
    "for_meta",
    "message_from_postback",
    "normalize",
    "offered",
]
