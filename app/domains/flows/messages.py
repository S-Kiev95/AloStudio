"""A message block as WhatsApp and Instagram take it (F25)."""

from __future__ import annotations

from typing import Any

from app.core.i18n import t
from app.domains.conversations.service import MessageBuilderParams, _AttachmentSpec
from app.domains.flows import graph as g
from app.domains.instagram import buttons as instagram_buttons
from app.domains.instagram import quick_replies
from app.domains.whatsapp import buttons as whatsapp_buttons


def text_of(node: dict[str, Any], locale: str, *, notice: bool) -> str:
    """``notice``: the line that says nobody is writing this."""
    text = str(node["data"]["text"])
    return "\n\n".join(filter(None, [text, t(locale, "flows.notice")])) if notice else text


def attributes(node: dict[str, Any], network: str, *, step_id: int, locale: str) -> dict[str, Any]:
    """The message's buttons or options, as its ``content_attributes``."""
    buttons, options = node["data"]["buttons"], node["data"]["options"]
    if network == g.INSTAGRAM:
        # Its options come back as what they say: ``graph.typed`` knows them.
        if options:
            return {quick_replies.KEY: [o["title"] for o in options]}
        return {instagram_buttons.KEY: _carrying(buttons, step_id)} if buttons else {}
    if options:
        return {
            whatsapp_buttons.KEY: _carrying(options, step_id),
            whatsapp_buttons.LIST_KEY: t(locale, "polls.list_button"),
        }
    return {whatsapp_buttons.KEY: _carrying(buttons, step_id)} if buttons else {}


def _carrying(items: list[dict[str, str]], step_id: int) -> list[dict[str, str]]:
    return [
        {"title": i["title"], "url": i["url"]}
        if i.get("url")
        else {"title": i["title"], "payload": g.payload(step_id, i["id"])}
        for i in items
    ]


def params(
    node: dict[str, Any],
    network: str,
    *,
    step_id: int,
    locale: str,
    notice: bool,
    more: dict[str, Any],
) -> MessageBuilderParams:
    """What to create the message with; ``more`` goes in its attributes."""
    image = node["data"]["image"]
    return MessageBuilderParams(
        content=text_of(node, locale, notice=notice) or None,
        message_type="outgoing",
        attachments=[_AttachmentSpec(file_type="image", external_url=image)] if image else None,
        content_attributes={**attributes(node, network, step_id=step_id, locale=locale), **more},
    )


def for_comment(text: str, attrs: dict[str, Any]) -> dict[str, Any]:
    """Meta's ``message`` for the one a comment gets, with its buttons."""
    if attrs.get(instagram_buttons.KEY):
        return instagram_buttons.for_meta(text, attrs[instagram_buttons.KEY])
    options = attrs.get(quick_replies.KEY)
    return {"text": text, **({"quick_replies": quick_replies.for_meta(options)} if options else {})}


def without_buttons(node: dict[str, Any], text: str, locale: str) -> str:
    """The same message when Instagram refuses its buttons: the links in the
    text, and the words to answer with."""
    links = [f"{b['title']}: {b['url']}" for b in node["data"]["buttons"] if b.get("url")]
    words = " / ".join(f"«{a['title']}»" for a in g.answers(node))
    answer = [t(locale, "flows.answer_with", words=words)] if words else []
    return "\n\n".join([text, *links, *answer])


__all__ = ["attributes", "for_comment", "params", "text_of", "without_buttons"]
