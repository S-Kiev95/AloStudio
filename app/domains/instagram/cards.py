"""Cards and carousels on Instagram (F21, step 3).

Meta's *generic template*: up to 10 cards the contact swipes through, each
with a title, an optional subtitle and picture, an optional link opened by
tapping the card, and up to 3 buttons (a link, or a reply that comes back
as a ``postback``, read by :mod:`app.domains.instagram.buttons`).

An outgoing message carries them as ``content_attributes["instagram_cards"]``:
``[{"title", "subtitle", "image_url", "url", "buttons": [{"title", "url"}]}]``.
The message's text, if any, goes first as its own message: a template has
no text of its own.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from app.core.errors import ChatwootHTTPException
from app.domains.instagram import buttons as buttons_mod

KEY = "instagram_cards"
MAX_CARDS = 10
TITLE_MAX = 80
SUBTITLE_MAX = 80
MAX_BUTTONS = 3


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def _is_link(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _card(raw: dict[str, Any], n: int) -> dict[str, Any] | None:
    title = str(raw.get("title") or "").strip()
    subtitle = str(raw.get("subtitle") or "").strip()
    image_url = str(raw.get("image_url") or "").strip()
    url = str(raw.get("url") or "").strip()
    raw_buttons = raw.get("buttons") or []
    if not (title or subtitle or image_url or url or raw_buttons):
        return None  # an empty card the agent left behind
    if not title:
        raise _unprocessable(f"La tarjeta {n} necesita un título.")
    if len(title) > TITLE_MAX:
        raise _unprocessable(f"El título de la tarjeta {n} pasa de {TITLE_MAX} caracteres.")
    if len(subtitle) > SUBTITLE_MAX:
        raise _unprocessable(f"El texto de la tarjeta {n} pasa de {SUBTITLE_MAX} caracteres.")
    for label, link in (("La foto", image_url), ("El link", url)):
        if link and not _is_link(link):
            raise _unprocessable(f"{label} de la tarjeta {n} tiene que empezar con https://.")
    card_buttons: list[dict[str, str]] = []
    if raw_buttons:
        try:
            # Same rules as the buttons inside a message; the text check
            # is about the message, so a placeholder satisfies it.
            card_buttons = buttons_mod.normalize(raw_buttons, content="-")
        except ChatwootHTTPException as exc:
            if "al menos un botón" not in str(exc.detail):
                raise
    if not (subtitle or image_url or card_buttons):
        raise _unprocessable(
            f"La tarjeta {n} necesita un texto, una foto o un botón además del título."
        )
    card: dict[str, Any] = {"title": title}
    if subtitle:
        card["subtitle"] = subtitle
    if image_url:
        card["image_url"] = image_url
    if url:
        card["url"] = url
    if card_buttons:
        card["buttons"] = card_buttons
    return card


def normalize(cards: Any) -> list[dict[str, Any]]:
    """The cards as they will be sent, or 422 if Meta would refuse them."""
    if not isinstance(cards, list):
        raise _unprocessable("Las tarjetas tienen que ser una lista.")
    clean = [
        c
        for i, raw in enumerate(cards, start=1)
        if isinstance(raw, dict) and (c := _card(raw, i)) is not None
    ]
    if not clean:
        raise _unprocessable("Agregá al menos una tarjeta.")
    if len(clean) > MAX_CARDS:
        raise _unprocessable(f"Instagram acepta hasta {MAX_CARDS} tarjetas por mensaje.")
    return clean


def for_meta(cards: list[dict[str, Any]]) -> dict[str, Any]:
    """Meta's ``message`` for a generic template."""
    elements: list[dict[str, Any]] = []
    for card in cards[:MAX_CARDS]:
        element: dict[str, Any] = {"title": str(card.get("title") or "")[:TITLE_MAX]}
        if card.get("subtitle"):
            element["subtitle"] = str(card["subtitle"])[:SUBTITLE_MAX]
        if card.get("image_url"):
            element["image_url"] = str(card["image_url"])
        if card.get("url"):
            element["default_action"] = {"type": "web_url", "url": str(card["url"])}
        if card.get("buttons"):
            template = buttons_mod.for_meta("-", card["buttons"])
            element["buttons"] = template["attachment"]["payload"]["buttons"]
        elements.append(element)
    return {
        "attachment": {
            "type": "template",
            "payload": {"template_type": "generic", "elements": elements},
        }
    }


__all__ = ["KEY", "MAX_CARDS", "SUBTITLE_MAX", "TITLE_MAX", "for_meta", "normalize"]
