"""What a business chooses for its website chat (F22), and what the visitor's
browser is told about it.

The button and the window live on the customer's own site, so everything
:func:`visitor_settings` returns is public. Reading it writes nothing: a
contact exists only once a visitor sends their first message.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.errors import ChatwootHTTPException
from app.core.i18n import LOCALES
from app.domains.accounts.models import Account
from app.domains.inboxes.models import (
    WEB_WIDGET_DEFAULT_COLOR,
    WEB_WIDGET_DEFAULT_PRE_CHAT_FORM_OPTIONS,
    Inbox,
    WebWidget,
)

LOCALE_AUTO = "auto"
APPEARANCE_DEFAULTS: dict[str, str] = {
    "position": "right",
    # Next to the button's icon; empty, the button is just the icon.
    "launcher_text": "",
    # ``auto``: the visitor's browser's. Not the page's: many sites built
    # from a template say ``lang="en"`` whatever they are written in.
    "locale": LOCALE_AUTO,
    # ``auto``: what the visitor's device uses.
    "theme": "light",
}
_APPEARANCE_CHOICES: dict[str, tuple[str, ...]] = {
    "position": ("right", "left"),
    "locale": (LOCALE_AUTO, *LOCALES),
    "theme": ("light", "dark", "auto"),
}

TITLE_MAX = 60
TAGLINE_MAX = 160
LAUNCHER_TEXT_MAX = 30
DOMAINS_MAX = 50

# Chatwoot's name of each flag and its bit (see ``WebWidget``).
_FEATURES: dict[str, int] = {
    "attachments": 1,
    "emoji_picker": 2,
    "end_conversation": 3,
    "use_inbox_avatar_for_bot": 4,
    "allow_mobile_webview": 5,
}

# Chatwoot's name of each thing to ask before the chat, and the key it
# travels with in ``POST /widget/messages``.
_ASKABLE: dict[str, str] = {
    "fullName": "name",
    "emailAddress": "email",
    "phoneNumber": "phone_number",
}

_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_HOST = re.compile(
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
)


def appearance(widget: WebWidget) -> dict[str, str]:
    """The stored choices over the defaults."""
    stored = widget.appearance if isinstance(widget.appearance, dict) else {}
    return {key: str(stored.get(key, default)) for key, default in APPEARANCE_DEFAULTS.items()}


def features(widget: WebWidget) -> list[str]:
    return [name for name, bit in _FEATURES.items() if widget.feature_flag(bit)]


def script_tag(widget: WebWidget) -> str:
    """The line the business pastes in its site."""
    base = get_settings().app_base_url.rstrip("/")
    return f'<script src="{base}/widget/{widget.website_token}/chat.js" async></script>'


# ---------------------------------------------------------------------------
# Where the chat may appear
# ---------------------------------------------------------------------------
def _hostname(entry: str) -> str | None:
    """``https://www.miempresa.com/contacto`` → ``miempresa.com``; None when
    it isn't an address. The port stays (a site being built on one)."""
    host = re.split(r"[/?#]", entry.split("://", 1)[-1], maxsplit=1)[0]
    host, _, port = host.partition(":")
    host = host.removeprefix("*.").removeprefix("www.").rstrip(".")
    try:
        # «ñandu.com.uy» travels as «xn--…» everywhere, the browser included.
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    if not _HOST.fullmatch(host) or len(host) > 253:
        return None
    if "." not in host and host != "localhost":
        return None  # «miempresa», without its «.com»
    if not port:
        return host
    return f"{host}:{port}" if port.isdecimal() and int(port) < 65536 else None


def _entries(raw: str | None) -> list[str]:
    return [entry for entry in re.split(r"[\s,;]+", (raw or "").lower()) if entry]


def parse_domains(raw: str | None) -> list[str]:
    """The sites in a list written by hand (commas, spaces or lines), each
    once. ``ValueError`` with the first one that isn't an address."""
    found: dict[str, None] = {}
    for entry in _entries(raw):
        host = _hostname(entry)
        if host is None:
            raise ValueError(entry)
        found[host] = None
    return list(found)


def allowed_domains(widget: WebWidget) -> list[str]:
    """The sites that may show the chat (each with its subdomains); empty,
    any. Unreadable entries stored by an API client are left out."""
    hosts = (_hostname(entry) for entry in _entries(widget.allowed_domains))
    return list(dict.fromkeys(host for host in hosts if host))


# ---------------------------------------------------------------------------
# Saving (Ajustes → Bandejas de entrada → the website's inbox)
# ---------------------------------------------------------------------------
def _invalid(field: str, **extra: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=422,
        detail={"message": f"{field} is invalid", "attributes": [field], **extra},
    )


def _text(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _pre_chat_options(raw: Any) -> dict[str, Any]:
    """The known fields with what was chosen for each; nothing else."""
    if not isinstance(raw, dict):
        raise _invalid("pre_chat_form_options")
    chosen = {
        field.get("name"): field
        for field in raw.get("pre_chat_fields") or []
        if isinstance(field, dict)
    }
    default = WEB_WIDGET_DEFAULT_PRE_CHAT_FORM_OPTIONS
    return {
        "pre_chat_message": str(raw.get("pre_chat_message") or default["pre_chat_message"])[:500],
        "pre_chat_fields": [
            {
                **field,
                "enabled": bool(chosen.get(field["name"], field).get("enabled")),
                "required": bool(chosen.get(field["name"], field).get("required")),
            }
            for field in default["pre_chat_fields"]
        ],
    }


def _appearance_update(widget: WebWidget, raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise _invalid("appearance")
    chosen = appearance(widget)
    for key, choices in _APPEARANCE_CHOICES.items():
        if key in raw:
            if raw[key] not in choices:
                raise _invalid(key)
            chosen[key] = raw[key]
    if "launcher_text" in raw:
        chosen["launcher_text"] = _text(raw["launcher_text"], LAUNCHER_TEXT_MAX)
    return chosen


def clean_updates(widget: WebWidget, updates: dict[str, Any]) -> dict[str, Any]:
    """What a PATCH may store in the channel's row, checked; 422 otherwise.
    All of it ends up on a public page."""
    clean: dict[str, Any] = {}
    if "website_url" in updates:
        clean["website_url"] = str(updates["website_url"]).strip()[:500]
        if not clean["website_url"]:
            raise _invalid("website_url")
    if "widget_color" in updates:
        clean["widget_color"] = str(updates["widget_color"]).strip()
        if not _COLOR.fullmatch(clean["widget_color"]):
            raise _invalid("widget_color")
    if "welcome_title" in updates:
        clean["welcome_title"] = _text(updates["welcome_title"], TITLE_MAX)
    if "welcome_tagline" in updates:
        clean["welcome_tagline"] = _text(updates["welcome_tagline"], TAGLINE_MAX)
    if "pre_chat_form_enabled" in updates:
        clean["pre_chat_form_enabled"] = bool(updates["pre_chat_form_enabled"])
    if "pre_chat_form_options" in updates:
        clean["pre_chat_form_options"] = _pre_chat_options(updates["pre_chat_form_options"])
    if "allowed_domains" in updates:
        try:
            domains = parse_domains(updates["allowed_domains"])
        except ValueError as exc:
            raise _invalid(
                "allowed_domains", code="invalid_domain", domain=str(exc)[:80]
            ) from exc
        clean["allowed_domains"] = ",".join(domains[:DOMAINS_MAX])
    if "selected_feature_flags" in updates:
        chosen = set(updates["selected_feature_flags"])
        clean["feature_flags"] = sum(
            1 << (bit - 1) for name, bit in _FEATURES.items() if name in chosen
        )
    if "appearance" in updates:
        clean["appearance"] = _appearance_update(widget, updates["appearance"])
    return clean


def panel_settings(widget: WebWidget) -> dict[str, Any]:
    """The channel's keys of the inbox, for the panel."""
    return {
        "allowed_domains": widget.allowed_domains or "",
        "widget_color": widget.widget_color,
        "website_url": widget.website_url,
        "welcome_title": widget.welcome_title,
        "welcome_tagline": widget.welcome_tagline,
        "web_widget_script": script_tag(widget),
        "website_token": widget.website_token,
        "selected_feature_flags": features(widget),
        "reply_time": widget.reply_time,
        "pre_chat_form_enabled": widget.pre_chat_form_enabled,
        "pre_chat_form_options": widget.pre_chat_form_options,
        "appearance": appearance(widget),
    }


# ---------------------------------------------------------------------------
# What the visitor's browser gets
# ---------------------------------------------------------------------------
def _fields_to_ask(widget: WebWidget) -> list[dict[str, Any]]:
    if not widget.pre_chat_form_enabled:
        return []
    options = widget.pre_chat_form_options or {}
    chosen = {
        field.get("name"): field
        for field in options.get("pre_chat_fields") or []
        if isinstance(field, dict) and field.get("enabled")
    }
    return [
        {"name": key, "required": bool(chosen[name].get("required"))}
        for name, key in _ASKABLE.items()
        if name in chosen
    ]


def chat_color(web_widget: WebWidget) -> str:
    color = web_widget.widget_color or ""
    return color if _COLOR.fullmatch(color) else WEB_WIDGET_DEFAULT_COLOR


def chat_title(widget: WebWidget, account: Account | None) -> str:
    """Never the inbox's name, which is the team's («Web vieja (no usar)»)."""
    return (widget.welcome_title or "").strip() or (account.name if account else "")


async def visitor_settings(
    session: AsyncSession, *, web_widget: WebWidget, inbox: Inbox
) -> dict[str, Any]:
    from app.domains.ai_agent.gate import taker_for
    from app.domains.auth.google import google_enabled
    from app.domains.web_widget.voice import seconds_offered

    account = await session.get(Account, inbox.account_id)
    # The AI answers right now: the visitor is told so, and "we're closed"
    # would not be true.
    ai = await taker_for(session, inbox) is not None
    closed = False
    if inbox.working_hours_enabled and not ai:
        from app.domains.working_hours.service import list_for_inbox, open_at

        rows = await list_for_inbox(session, inbox_id=inbox.id)  # type: ignore[arg-type]
        closed = not open_at(rows=rows, timezone_name=inbox.timezone, moment=datetime.now(UTC))
    return {
        "title": chat_title(web_widget, account),
        "tagline": (web_widget.welcome_tagline or "").strip(),
        "color": chat_color(web_widget),
        # Empty, the window says it in the visitor's language.
        "greeting": (inbox.greeting_message or "").strip() if inbox.greeting_enabled else "",
        "ai": ai,
        # How long a verified visitor can talk to it; 0, only in writing.
        "voice_seconds": await seconds_offered(session, inbox),
        # They can prove their email with their Google account.
        "google": google_enabled(),
        "closed": closed,
        "closed_message": (inbox.out_of_office_message or "").strip() if closed else "",
        "fields": _fields_to_ask(web_widget),
        "attachments": web_widget.attachments,
        "end_conversation": web_widget.end_conversation,
        "allowed_domains": allowed_domains(web_widget),
        **appearance(web_widget),
    }


__all__ = [
    "allowed_domains",
    "appearance",
    "chat_title",
    "clean_updates",
    "panel_settings",
    "parse_domains",
    "script_tag",
    "visitor_settings",
]
