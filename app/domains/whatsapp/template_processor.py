"""Turn a campaign/message ``template_params`` blob into the ``template_info``
that :func:`app.domains.whatsapp.templates.send_template_message` expects.

Focused port of ``Whatsapp::TemplateProcessorService``: name + language, the
header (its ``{{1}}`` or its image / video / document) and the body
``{{1}},{{2}}`` parameters and the quick-reply buttons' payloads (what the
contact's tap sends back). Named parameters are a follow-up (they'd extend
:func:`_build_components`).

``template_params`` (stored on ``message.additional_attributes['template_params']``
by ``create_message``) is expected to look like::

    {"name": "order_update", "language": "es_AR",
     "processed_params": {"body": {"1": "Ana", "2": "#123"},
                          "header": {"media_url": "https://…/flyer.jpg",
                                     "media_type": "image"}}}

``header`` is ``{"1": "…"}`` for a text header instead; ``media_name`` is the
file name a document header shows. ``buttons`` maps a quick-reply button's
position among the template's buttons to its payload: ``{"0": "poll:5:0"}``.
A FLOW button (it opens a WhatsApp form) always gets its ``flow`` component,
with Meta's default token: the form's answers name the form by themselves.

We validate the template exists + is APPROVED in the channel's synced
``message_templates`` before sending, so a stale/unknown name doesn't fire a
doomed request (mirrors the Rails service returning nil).
"""

from __future__ import annotations

from typing import Any


def _find_template(
    message_templates: list[dict[str, Any]] | None,
    name: str,
    language: str | None,
) -> dict[str, Any] | None:
    """Approved template matching name (+ language, case-insensitive)."""
    for tpl in message_templates or []:
        if not isinstance(tpl, dict):
            continue
        if tpl.get("name") != name:
            continue
        if str(tpl.get("status", "")).upper() != "APPROVED":
            continue
        if language is not None and (
            str(tpl.get("language", "")).lower() != language.lower()
        ):
            continue
        return tpl
    return None


_MEDIA_TYPES = ("image", "video", "document")


def _order(key: str) -> tuple[int, str]:
    # Numeric positions first (1,2,3…), then any stragglers by string.
    try:
        return (int(key), "")
    except (TypeError, ValueError):
        return (10**9, str(key))


def _text_params(values: dict[str, Any]) -> list[dict[str, Any]]:
    """Keys are the ``{{1}}, {{2}}, …`` positions; emitted in numeric order."""
    return [
        {"type": "text", "text": str(values[k])}
        for k in sorted(values, key=_order)
        if str(values[k]).strip()
    ]


def _header_params(header: dict[str, Any]) -> list[dict[str, Any]]:
    """The header's file (``media_url`` + ``media_type``) or its ``{{1}}``."""
    media_url = str(header.get("media_url") or "").strip()
    media_type = str(header.get("media_type") or "").lower()
    if media_url and media_type in _MEDIA_TYPES:
        media: dict[str, Any] = {"link": media_url}
        if media_type == "document" and header.get("media_name"):
            media["filename"] = str(header["media_name"])
        return [{"type": media_type, media_type: media}]
    return _text_params(
        {k: v for k, v in header.items() if k not in ("media_url", "media_type", "media_name")}
    )


def _build_components(template_params: dict[str, Any]) -> list[dict[str, Any]]:
    """Build the WhatsApp ``components`` list from the stored params: the
    header first, then the body."""
    processed = template_params.get("processed_params")
    if not isinstance(processed, dict):
        return []
    components: list[dict[str, Any]] = []
    header = processed.get("header")
    if isinstance(header, dict) and (params := _header_params(header)):
        components.append({"type": "header", "parameters": params})
    body = processed.get("body")
    if isinstance(body, dict) and (params := _text_params(body)):
        components.append({"type": "body", "parameters": params})
    buttons = processed.get("buttons")
    if isinstance(buttons, dict):
        for index in sorted(buttons, key=_order):
            payload = str(buttons[index] or "").strip()
            if payload:
                components.append(
                    {
                        "type": "button",
                        "sub_type": "quick_reply",
                        "index": str(index),
                        "parameters": [{"type": "payload", "payload": payload}],
                    }
                )
    return components


def _buttons(template: dict[str, Any]) -> list[Any]:
    for comp in template.get("components") or []:
        if isinstance(comp, dict) and str(comp.get("type", "")).upper() == "BUTTONS":
            return list(comp.get("buttons") or [])
    return []


def flow_buttons(template: dict[str, Any]) -> list[int]:
    """Positions of the template's FLOW buttons (each opens a form)."""
    return [
        i
        for i, b in enumerate(_buttons(template))
        if isinstance(b, dict) and str(b.get("type", "")).upper() == "FLOW"
    ]


def quick_replies(template: dict[str, Any]) -> list[tuple[int, str]]:
    """The template's quick-reply buttons as ``(position, text)``; the
    position counts every button, as Meta's ``index`` does."""
    return [
        (i, str(b.get("text") or ""))
        for i, b in enumerate(_buttons(template))
        if isinstance(b, dict) and str(b.get("type", "")).upper() == "QUICK_REPLY"
    ]


def process_template_params(
    template_params: dict[str, Any] | None,
    message_templates: list[dict[str, Any]] | None,
) -> dict[str, Any] | None:
    """Return ``template_info`` (``{name, lang_code, parameters}``) or ``None``.

    ``None`` means "don't send a template" — blank input, no name, or the
    named template isn't an approved variant on this channel. Callers fall
    back to a plain-text send.
    """
    if not isinstance(template_params, dict) or not template_params:
        return None
    name = template_params.get("name")
    if not name:
        return None
    language = template_params.get("language") or template_params.get(
        "lang_code"
    )
    template = _find_template(message_templates, name, language)
    if template is None:
        return None
    components = _build_components(template_params)
    for index in flow_buttons(template):
        components.append(
            {
                "type": "button",
                "sub_type": "flow",
                "index": str(index),
                "parameters": [{"type": "action", "action": {"flow_token": "unused"}}],
            }
        )
    return {
        "name": name,
        "lang_code": language,
        "parameters": components,
    }


# Header formats that take a file at send time.
FILE_HEADERS = ("IMAGE", "VIDEO", "DOCUMENT")


def header_format(template: dict[str, Any]) -> str | None:
    """``TEXT``, ``IMAGE``, ``VIDEO``, ``DOCUMENT``… of the template's header
    (``None`` without one): a file header needs its file at send time."""
    for comp in template.get("components") or []:
        if isinstance(comp, dict) and str(comp.get("type", "")).upper() == "HEADER":
            return str(comp.get("format") or "TEXT").upper()
    return None


# Public name for callers outside this module (the MCP template tools).
find_approved_template = _find_template

__all__ = [
    "FILE_HEADERS",
    "find_approved_template",
    "flow_buttons",
    "header_format",
    "process_template_params",
    "quick_replies",
]
