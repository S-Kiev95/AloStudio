"""WhatsApp polls (F20): build the message, read the answers, report them.

  * A poll goes out as ``content_attributes["whatsapp_poll"]``; the outbound
    sender turns it into Meta's interactive message (:func:`interactive_for`).
  * Outside the 24 h window it goes in a campaign, as an approved template
    whose quick-reply buttons are the poll's options
    (:func:`poll_template_params`): each button's payload names the poll and
    the option.
  * The contact's tap comes back as a ``button_reply`` or ``list_reply``
    whose id is ``poll:{poll_id}:{index}``, or as a template ``button``
    whose payload is that (:func:`answer_from_message`);
    :func:`record_answer` stores it (one per contact and poll) and, when the
    poll says so, copies it into an attribute of the contact.
  * :func:`poll_report` counts the answers per option and lists who said
    what; :func:`answers_table` is the same list as spreadsheet rows.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.core.i18n import normalize_locale, t
from app.domains.contacts.models import Contact
from app.domains.conversations.models import Conversation, Message
from app.domains.polls.models import Poll, PollAnswer

log = logging.getLogger(__name__)

POLL_KEY = "whatsapp_poll"
ANSWER_KEY = "poll_answer"
MIN_OPTIONS = 2
MAX_OPTIONS = 10
# Meta's limits: up to 3 reply buttons of 20 characters; a list holds up to
# 10 rows of 24 characters and its button says up to 20.
MAX_BUTTONS = 3
BUTTON_TITLE_MAX = 20
ROW_TITLE_MAX = 24
QUESTION_MAX = 1024
_ATTRIBUTE_RE = re.compile(r"^[a-z0-9_]{1,64}$")
_REPLY_ID_RE = re.compile(r"^poll:(\d+):(\d+)$")


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def option_max(count: int) -> int:
    """How long an option may be: buttons are shorter than list rows."""
    return BUTTON_TITLE_MAX if count <= MAX_BUTTONS else ROW_TITLE_MAX


def clean_poll(
    question: str, options: list[str], contact_attribute: str | None
) -> tuple[str, list[str], str | None]:
    """The poll as it will be stored, or 422 saying what to fix."""
    question = (question or "").strip()
    if not question:
        raise _unprocessable("Escribí la pregunta.")
    if len(question) > QUESTION_MAX:
        raise _unprocessable(f"La pregunta puede tener hasta {QUESTION_MAX} caracteres.")
    cleaned = [str(o or "").strip() for o in options]
    cleaned = [o for o in cleaned if o]
    if not MIN_OPTIONS <= len(cleaned) <= MAX_OPTIONS:
        raise _unprocessable(f"Poné entre {MIN_OPTIONS} y {MAX_OPTIONS} opciones.")
    if len({o.casefold() for o in cleaned}) != len(cleaned):
        raise _unprocessable("Hay opciones repetidas.")
    limit = option_max(len(cleaned))
    if any(len(o) > limit for o in cleaned):
        raise _unprocessable(
            f"Con {len(cleaned)} opciones, cada una puede tener hasta {limit} caracteres."
        )
    attribute = (contact_attribute or "").strip() or None
    if attribute is not None and not _ATTRIBUTE_RE.match(attribute):
        raise _unprocessable(
            "El atributo del contacto va en minúsculas, sin espacios ni tildes (ej.: interes_curso)."
        )
    return question, cleaned, attribute


async def create_poll(
    session: AsyncSession,
    *,
    account_id: int,
    user_id: int | None,
    question: str,
    options: list[str],
    contact_attribute: str | None,
) -> Poll:
    question, cleaned, attribute = clean_poll(question, options, contact_attribute)
    poll = Poll(
        account_id=account_id,
        question=question,
        options=cleaned,
        contact_attribute=attribute,
        user_id=user_id,
    )
    session.add(poll)
    await session.flush()
    return poll


async def get_poll(session: AsyncSession, account_id: int, poll_id: int) -> Poll:
    poll = await session.get(Poll, poll_id)
    if poll is None or poll.account_id != account_id:
        raise ChatwootHTTPException(
            status_code=404, detail={"error": "Resource could not be found"}
        )
    return poll


async def answer_counts(session: AsyncSession, poll_ids: list[int]) -> dict[int, int]:
    if not poll_ids:
        return {}
    rows = (
        await session.exec(
            select(PollAnswer.poll_id, func.count())
            .where(PollAnswer.poll_id.in_(poll_ids))  # type: ignore[attr-defined]
            .group_by(col(PollAnswer.poll_id))
        )
    ).all()
    return {int(pid): int(n) for pid, n in rows}


async def list_polls(session: AsyncSession, account_id: int) -> list[dict[str, Any]]:
    polls = (
        await session.exec(
            select(Poll)
            .where(Poll.account_id == account_id)
            .order_by(Poll.id.desc())  # type: ignore[union-attr]
        )
    ).all()
    counts = await answer_counts(session, [p.id for p in polls if p.id is not None])
    return [present_poll(p, counts.get(p.id or 0, 0)) for p in polls]


def present_poll(poll: Poll, answers: int = 0) -> dict[str, Any]:
    return {
        "id": poll.id,
        "question": poll.question,
        "options": list(poll.options or []),
        "contact_attribute": poll.contact_attribute,
        "answers": answers,
        "created_at": poll.created_at.isoformat() if poll.created_at else None,
    }


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------
def poll_message(poll: Poll, locale: str) -> tuple[str, dict[str, Any]]:
    """``(content, content_attributes)`` of the message that sends it. The
    list's button and section say their words in the account's language,
    since the contact reads them."""
    options = list(poll.options or [])
    lines = [poll.question, *(f"• {o}" for o in options)]
    locale = normalize_locale(locale)
    return "\n".join(lines), {
        POLL_KEY: {
            "poll_id": poll.id,
            "question": poll.question,
            "options": options,
            "list_button": t(locale, "polls.list_button"),
            "list_section": t(locale, "polls.list_section"),
        }
    }


def interactive_for(spec: dict[str, Any]) -> dict[str, Any] | None:
    """The ``interactive`` object Meta takes: buttons for up to 3 options,
    a list for more."""
    poll_id = spec.get("poll_id")
    options = [str(o) for o in spec.get("options") or []]
    question = str(spec.get("question") or "")
    if not poll_id or not question or len(options) < MIN_OPTIONS:
        return None
    if len(options) <= MAX_BUTTONS:
        return {
            "type": "button",
            "body": {"text": question[:QUESTION_MAX]},
            "action": {
                "buttons": [
                    {
                        "type": "reply",
                        "reply": {"id": f"poll:{poll_id}:{i}", "title": o[:BUTTON_TITLE_MAX]},
                    }
                    for i, o in enumerate(options)
                ]
            },
        }
    return {
        "type": "list",
        "body": {"text": question[:QUESTION_MAX]},
        "action": {
            "button": str(spec.get("list_button") or t("es", "polls.list_button"))[
                :BUTTON_TITLE_MAX
            ],
            "sections": [
                {
                    "title": str(spec.get("list_section") or t("es", "polls.list_section"))[
                        :ROW_TITLE_MAX
                    ],
                    "rows": [
                        {"id": f"poll:{poll_id}:{i}", "title": o[:ROW_TITLE_MAX]}
                        for i, o in enumerate(options[:MAX_OPTIONS])
                    ],
                }
            ],
        },
    }


# ---------------------------------------------------------------------------
# Answers
# ---------------------------------------------------------------------------
def _answer(reply_id: str, title: str) -> tuple[str, dict[str, Any]] | None:
    match = _REPLY_ID_RE.match(reply_id)
    if match is None:
        return None
    return title, {
        ANSWER_KEY: {
            "poll_id": int(match.group(1)),
            "option_index": int(match.group(2)),
            "option": title,
        }
    }


def answer_from_message(msg: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    """``(content, content_attributes)`` for a contact's tap on a poll (a
    button or list row, or a template's quick-reply button), or ``None`` for
    any other message."""
    button = msg.get("button")
    if msg.get("type") == "button" and isinstance(button, dict):
        return _answer(str(button.get("payload") or ""), str(button.get("text") or ""))
    interactive = msg.get("interactive")
    if not isinstance(interactive, dict):
        return None
    for key in ("button_reply", "list_reply"):
        reply = interactive.get(key)
        if isinstance(reply, dict):
            return _answer(str(reply.get("id") or ""), str(reply.get("title") or ""))
    return None


def _same_text(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


async def poll_template_params(
    session: AsyncSession,
    *,
    account_id: int,
    inbox_id: int,
    template_params: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """A campaign's template with its poll: when ``template_params`` names a
    ``poll_id``, the template's quick-reply buttons must be the poll's
    options (same texts, same order), and each one gets the payload that
    names the poll and the option. 422 when they don't match."""
    if not isinstance(template_params, dict):
        return template_params
    if not template_params.get("poll_id"):
        # Without a poll, no payloads left over from an earlier one.
        processed = template_params.get("processed_params")
        if isinstance(processed, dict) and "buttons" in processed:
            processed = {k: v for k, v in processed.items() if k != "buttons"}
            return {**template_params, "processed_params": processed}
        return template_params
    from app.domains.inboxes.models import Inbox, WhatsappChannel
    from app.domains.whatsapp.template_processor import (
        find_approved_template,
        quick_replies,
    )

    try:
        poll_id = int(template_params["poll_id"])
    except (TypeError, ValueError) as exc:
        raise _unprocessable("La encuesta no es válida.") from exc
    poll = await session.get(Poll, poll_id)
    if poll is None or poll.account_id != account_id:
        raise _unprocessable("La encuesta ya no existe: elegí otra o quitala.")
    inbox = await session.get(Inbox, inbox_id)
    channel = (
        await session.get(WhatsappChannel, inbox.channel_id)
        if inbox is not None and inbox.account_id == account_id
        else None
    )
    template = (
        find_approved_template(
            channel.message_templates,
            str(template_params.get("name") or ""),
            template_params.get("language"),
        )
        if isinstance(channel, WhatsappChannel)
        else None
    )
    if template is None:
        raise _unprocessable("Elegí una plantilla aprobada de WhatsApp para la encuesta.")
    buttons = quick_replies(template)
    options = [str(o) for o in poll.options or []]
    if len(buttons) != len(options) or not all(
        _same_text(text, option) for (_, text), option in zip(buttons, options, strict=False)
    ):
        shown = ", ".join(f"«{text}»" for _, text in buttons) or "ninguno"
        raise _unprocessable(
            "Los botones de respuesta rápida de la plantilla tienen que ser las opciones "
            f"de la encuesta, en el mismo orden. La plantilla tiene: {shown}."
        )
    processed = dict(template_params.get("processed_params") or {})
    processed["buttons"] = {
        str(position): f"poll:{poll.id}:{k}" for k, (position, _) in enumerate(buttons)
    }
    return {**template_params, "poll_id": poll.id, "processed_params": processed}


async def record_answer(
    session: AsyncSession, *, message: Message, conversation: Conversation
) -> bool:
    """Store the contact's answer (replacing an earlier one) and copy it to
    the contact when the poll says so. A tap on a poll that isn't this
    account's (or no longer exists) is not an answer: the message loses its
    ``poll_answer`` and stays as plain text. Never raises: the webhook must
    not fail over a poll."""
    spec = (message.content_attributes or {}).get(ANSWER_KEY)
    if not isinstance(spec, dict):
        return False
    try:
        async with session.begin_nested():
            poll = await session.get(Poll, int(spec.get("poll_id") or 0))
            options = list(poll.options or []) if poll else []
            index = int(spec.get("option_index") or 0)
            if (
                poll is None
                or poll.account_id != conversation.account_id
                or not 0 <= index < len(options)
            ):
                log.info(
                    "polls.answer.skip reason=unknown_poll message_id=%s", message.id
                )
                attrs = dict(message.content_attributes or {})
                attrs.pop(ANSWER_KEY, None)
                message.content_attributes = attrs
                session.add(message)
                await session.flush()
                return False
            option = str(options[index])
            now = datetime.now(UTC)
            values = {
                "account_id": conversation.account_id,
                "poll_id": poll.id,
                "contact_id": conversation.contact_id,
                "conversation_id": conversation.id,
                "option_index": index,
                "option": option[:64],
                "answered_at": now,
            }
            stmt = insert(PollAnswer).values(**values)
            await session.exec(
                stmt.on_conflict_do_update(
                    constraint="uq_poll_answers_poll_contact",
                    set_={
                        "conversation_id": stmt.excluded.conversation_id,
                        "option_index": stmt.excluded.option_index,
                        "option": stmt.excluded.option,
                        "answered_at": stmt.excluded.answered_at,
                        "updated_at": now,
                    },
                )
            )
            if poll.contact_attribute:
                contact = await session.get(Contact, conversation.contact_id)
                if contact is not None:
                    attrs = dict(contact.custom_attributes or {})
                    attrs[poll.contact_attribute] = option
                    contact.custom_attributes = attrs
                    session.add(contact)
            await session.flush()
        return True
    except Exception:
        log.exception("polls.answer.record_failed message_id=%s", message.id)
        return False


async def _answer_rows(
    session: AsyncSession, poll: Poll
) -> list[tuple[PollAnswer, str | None, str | None]]:
    rows = (
        await session.exec(
            select(PollAnswer, Contact.name, Contact.phone_number)
            .join(Contact, col(Contact.id) == col(PollAnswer.contact_id))
            .where(PollAnswer.poll_id == poll.id)
            .order_by(PollAnswer.answered_at.desc())  # type: ignore[attr-defined]
        )
    ).all()
    return [(a, name, phone) for a, name, phone in rows]


async def poll_report(session: AsyncSession, poll: Poll) -> dict[str, Any]:
    """The poll, how many chose each option, and who answered what."""
    rows = await _answer_rows(session, poll)
    options = list(poll.options or [])
    counts = [0] * len(options)
    for answer, _, _ in rows:
        if 0 <= answer.option_index < len(counts):
            counts[answer.option_index] += 1
    return {
        **present_poll(poll, len(rows)),
        "results": [{"option": o, "count": counts[i]} for i, o in enumerate(options)],
        "responses": [
            {
                "contact_id": answer.contact_id,
                "contact_name": name,
                "phone_number": phone,
                "conversation_id": answer.conversation_id,
                "option": answer.option,
                "answered_at": answer.answered_at.isoformat(),
            }
            for answer, name, phone in rows
        ],
    }


async def answers_table(
    session: AsyncSession, poll: Poll, locale: str
) -> tuple[list[str], list[list[Any]]]:
    """The answers as spreadsheet rows (headers, rows), headed in the
    language of whoever downloads them."""
    rows = await _answer_rows(session, poll)
    return (
        [
            t(locale, "polls.export.contact"),
            t(locale, "polls.export.phone"),
            t(locale, "polls.export.answer"),
            t(locale, "polls.export.date"),
        ],
        [
            [name or "", phone or "", answer.option, answer.answered_at.isoformat()]
            for answer, name, phone in rows
        ],
    )


__all__ = [
    "ANSWER_KEY",
    "POLL_KEY",
    "answer_from_message",
    "answers_table",
    "clean_poll",
    "create_poll",
    "get_poll",
    "interactive_for",
    "list_polls",
    "poll_message",
    "poll_report",
    "poll_template_params",
    "present_poll",
    "record_answer",
]
