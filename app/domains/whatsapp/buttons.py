"""Buttons inside a WhatsApp message (F25), like Instagram's
(:mod:`app.domains.instagram.buttons`).

An outgoing message carries them as ``content_attributes["whatsapp_buttons"]``:
``[{"title": "Precios", "payload": "..."}, ...]``, up to 3; or a single one
with a link, ``[{"title": "Ver carreras", "url": "https://..."}]``. With
``whatsapp_list_button``, the text of the button that opens it, they go as the
rows of a list, up to 10. The message's image, if it has one, goes above them.

The tap comes back with the title as the text and, like on Instagram,
``content_attributes["postback"] = {"payload": ...}``.
"""

from __future__ import annotations

from typing import Any

KEY = "whatsapp_buttons"
LIST_KEY = "whatsapp_list_button"
ANSWER_KEY = "postback"


def interactive_for(
    text: str, attributes: dict[str, Any], *, image: str | None = None
) -> dict[str, Any] | None:
    """The ``interactive`` object Meta takes; None without buttons."""
    buttons = attributes.get(KEY)
    if not isinstance(buttons, list) or not buttons:
        return None
    out: dict[str, Any] = {"body": {"text": text}}
    if image:
        out["header"] = {"type": "image", "image": {"link": image}}
    link = next((b for b in buttons if b.get("url")), None)
    if link is not None:
        parameters = {"display_text": link["title"], "url": link["url"]}
        return {**out, "type": "cta_url", "action": {"name": "cta_url", "parameters": parameters}}
    replies = [{"id": b["payload"], "title": b["title"]} for b in buttons]
    if attributes.get(LIST_KEY):
        action = {"button": attributes[LIST_KEY], "sections": [{"rows": replies}]}
        return {**out, "type": "list", "action": action}
    return {
        **out,
        "type": "button",
        "action": {"buttons": [{"type": "reply", "reply": r} for r in replies]},
    }


def tap_from_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """The ``content_attributes`` of a contact's tap on a button or on a row
    of a list; None for any other message."""
    interactive = msg.get("interactive")
    if not isinstance(interactive, dict):
        return None
    for key in ("button_reply", "list_reply"):
        reply = interactive.get(key)
        if isinstance(reply, dict) and reply.get("id"):
            return {ANSWER_KEY: {"payload": str(reply["id"])}}
    return None


__all__ = ["ANSWER_KEY", "KEY", "LIST_KEY", "interactive_for", "tap_from_message"]
