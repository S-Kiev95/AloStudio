"""What a number's Meta Business Agent was taught, for the voice AI (F7).

A business with Meta Business Agent already wrote there what its customers
ask: who it is, its questions and answers, and its skills (when a customer
wants this, do that). Meta's agent answers the chat only, so the AI that
answers the same number's calls reads it too: nobody loads it twice, and a
change in Business Suite reaches the calls.

It is read with the number's own token (``agent_config/business_info``,
``faq`` and ``skills``) when a call comes in, at most every
``FRESH_SECONDS``. It never gets in the way of the call: whatever Meta does
not answer in ``FETCH_SECONDS`` comes from the last copy, if any.

Meta does not give the text its agent read in the business's website, nor
the files it was given: those go in our own knowledge base (F19).

Anchor:
  https://developers.facebook.com/documentation/meta-business-agent/reference/configure/agent-instructions
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
import unicodedata
from typing import Any

import httpx
from redis import asyncio as redis_asyncio
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.domains.inboxes.models import WhatsappChannel
from app.domains.whatsapp.business_agent import _api_base, business_agent_enabled

log = logging.getLogger(__name__)

FRESH_SECONDS = 15 * 60
# The last copy covers for Meta this long.
KEEP_SECONDS = 7 * 24 * 60 * 60
# The customer hears it ring meanwhile.
FETCH_SECONDS = 4.0
MAX_CHARS = 30_000
_API_VERSION = "2.0.0"
_PARTS = ("business_info", "faq", "skills")
_BUSINESS_FIELDS = (
    ("business_description", "Qué es"),
    ("purchase_info", "Cómo comprar"),
    ("payment_method", "Formas de pago"),
    ("delivery_and_shipping", "Envíos"),
    ("return_policy", "Cambios y devoluciones"),
)
_CONTACT_FIELDS = (
    ("hours_of_operation", "Horario"),
    ("address", "Dirección"),
    ("email", "Email"),
    ("phone_number", "Teléfono"),
    ("website", "Sitio web"),
)


def _redis() -> redis_asyncio.Redis:
    return redis_asyncio.from_url(get_settings().redis_url, decode_responses=True)


def _key(channel: WhatsappChannel) -> str:
    return f"whatsapp:business_agent_knowledge:{channel.id}"


def _plain(value: Any) -> str:
    """One line, without the emojis a chat carries and nobody says."""
    text = "".join(
        c
        for c in str(value or "")
        if c != "\u200d" and not (c > "\u2190" and unicodedata.category(c) in ("So", "Sk", "Mn"))
    )
    return re.sub(r"\s+", " ", text).strip()


def _business_text(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    contact = body.get("contact_info")
    found = [(label, _plain(body.get(key))) for key, label in _BUSINESS_FIELDS]
    if isinstance(contact, dict):
        found += [(label, _plain(contact.get(key))) for key, label in _CONTACT_FIELDS]
    return "\n".join(f"- {label}: {text}" for label, text in found if text)


def _faq_text(body: Any) -> str:
    rows = [r for r in body if isinstance(r, dict)] if isinstance(body, list) else []
    pairs = [(_plain(r.get("question")), _plain(r.get("answer"))) for r in rows]
    return "\n".join(f"- {question}: {answer}" for question, answer in pairs if question and answer)


def _skills_text(body: Any) -> str:
    """The skills Meta applies on WhatsApp: not the ones it blocked or is
    still reviewing, nor another channel's."""
    lines = []
    for row in body if isinstance(body, list) else []:
        if not isinstance(row, dict) or row.get("status") != "active":
            continue
        if row.get("channel") not in (None, "unknown", "whatsapp"):
            continue
        what = _plain(row.get("skill"))
        when = _plain(row.get("description")) or _plain(row.get("title"))
        if what:
            lines.append(f"- {when}: {what}" if when else f"- {what}")
    return "\n".join(lines)


_READERS = {"business_info": _business_text, "faq": _faq_text, "skills": _skills_text}


async def _fetch(channel: WhatsappChannel) -> dict[str, str]:
    """Each part Meta answered, as text. The ones it did not are left out."""
    cfg = channel.provider_config or {}
    base = f"{_api_base()}/{cfg.get('phone_number_id')}/agent_config"
    headers = {"Authorization": f"Bearer {cfg.get('api_key')}", "X-API-Version": _API_VERSION}
    async with httpx.AsyncClient() as client:
        answers = await asyncio.gather(
            *(
                asyncio.wait_for(client.get(f"{base}/{part}", headers=headers), FETCH_SECONDS)
                for part in _PARTS
            ),
            return_exceptions=True,
        )
    out: dict[str, str] = {}
    for part, answer in zip(_PARTS, answers, strict=True):
        problem: Any = answer
        if isinstance(answer, httpx.Response):
            problem = answer.status_code
            if answer.status_code < 400:
                try:
                    out[part] = _READERS[part](answer.json())
                    continue
                except ValueError:
                    problem = "not json"
        log.warning(
            "whatsapp.business_agent_knowledge.unread channel_id=%s part=%s problem=%s",
            channel.id,
            part,
            problem if isinstance(problem, int | str) else type(problem).__name__,
        )
    return out


def _joined(parts: dict[str, str]) -> str:
    titles = {
        "business_info": "El negocio",
        "faq": "Preguntas y respuestas",
        "skills": "Indicaciones",
    }
    found = [f"{titles[part]}:\n{parts[part]}" for part in _PARTS if parts.get(part)]
    return "\n\n".join(found)[:MAX_CHARS]


async def agent_knowledge(channel: WhatsappChannel) -> str:
    """What the number's Meta Business Agent was taught, as text for another
    AI. Empty when the number has none. Never raises."""
    if not business_agent_enabled(channel):
        return ""
    parts: dict[str, str] = {}
    client = _redis()
    try:
        with contextlib.suppress(RedisError, OSError, ValueError):
            copy = json.loads(await client.get(_key(channel)) or "{}")
            parts = dict(copy.get("parts") or {})
            if float(copy.get("at") or 0) > time.time() - FRESH_SECONDS:
                return _joined(parts)
        read = await _fetch(channel)
        if read:
            parts.update(read)
            # With a part missing it is asked again on the next call.
            at = time.time() if len(read) == len(_PARTS) else 0
            with contextlib.suppress(RedisError, OSError):
                await client.set(
                    _key(channel), json.dumps({"at": at, "parts": parts}), ex=KEEP_SECONDS
                )
    except Exception:
        log.exception("whatsapp.business_agent_knowledge.failed channel_id=%s", channel.id)
    finally:
        with contextlib.suppress(RedisError, OSError):
            await client.aclose()
    return _joined(parts)
