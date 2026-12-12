"""AloStudio forms inside Instagram (F21, step 4).

Instagram has nothing like WhatsApp Flows, so the same form (F20) goes as
a message with a link button. The link opens a page of AloStudio in
Instagram's own browser, signed for that conversation and that form: no
login, and nobody can guess another one. What the contact sends lands in
the conversation as their message and is kept like a WhatsApp answer
(:func:`app.domains.forms.service.record_response`), so the form's report
counts both.
"""

from __future__ import annotations

import logging
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel
from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.deps import AccountContext, account_context
from app.core.errors import ChatwootHTTPException
from app.core.signed_links import is_valid_permanent, sign_permanent
from app.domains.conversations.models import Conversation
from app.domains.conversations.presenters import present_message_create
from app.domains.conversations.service import MessageBuilderParams, create_message
from app.domains.forms import service as forms
from app.domains.forms.models import WhatsappForm, WhatsappFormResponse
from app.domains.inboxes.models import Inbox
from app.domains.instagram import buttons

log = logging.getLogger(__name__)

KEY = "instagram_form"
PAGE_PATH = "/f"
# A link opened by anyone who has it: enough for a contact who sends it
# twice, not enough to flood the conversation.
MAX_RESPONSES = 20
_TOKEN_RE = re.compile(r"^(\d{1,18})\.(\d{1,18})\.([0-9a-f]{32})$")


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def _not_found() -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=404, detail={"message": "Este formulario ya no está disponible."}
    )


def token_for(conversation_id: int, form_id: int) -> str:
    sig = sign_permanent(f"igform:{conversation_id}:{form_id}")
    return f"{conversation_id}.{form_id}.{sig}"


def link_for(conversation_id: int, form_id: int) -> str:
    base = get_settings().app_base_url.rstrip("/")
    return f"{base}{PAGE_PATH}/{token_for(conversation_id, form_id)}"


def parse(token: str) -> tuple[int, int] | None:
    m = _TOKEN_RE.match(token or "")
    if not m:
        return None
    conversation_id, form_id, sig = int(m.group(1)), int(m.group(2)), m.group(3)
    if not is_valid_permanent(f"igform:{conversation_id}:{form_id}", sig):
        return None
    return conversation_id, form_id


async def _load(session: AsyncSession, token: str) -> tuple[Conversation, WhatsappForm]:
    ids = parse(token)
    if ids is None:
        raise _not_found()
    conversation = await session.get(Conversation, ids[0])
    form = await session.get(WhatsappForm, ids[1])
    if conversation is None or form is None or form.account_id != conversation.account_id:
        raise _not_found()
    return conversation, form


def message_for(form: WhatsappForm, conversation_id: int) -> tuple[str, dict[str, Any]]:
    """``(content, content_attributes)`` of the chat message: the form's
    message with one button that opens it."""
    assert form.id is not None
    title = (form.cta or "Abrir").strip()[: buttons.TITLE_MAX]
    return form.message, {
        buttons.KEY: [{"title": title, "url": link_for(conversation_id, form.id)}],
        KEY: {"form_id": form.id, "title": form.title},
    }


def _missing(form: WhatsappForm, answers: dict[str, Any]) -> list[str]:
    return [
        str(q.get("label") or "")
        for q in form.questions or []
        if isinstance(q, dict) and q.get("required") and q.get("key") not in answers
    ]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
router = APIRouter(prefix="/api/v1/accounts/{account_id}", tags=["forms"])
public_router = APIRouter(prefix="/public/forms", tags=["forms"])


class SendBody(BaseModel):
    form_id: int


class AnswersBody(BaseModel):
    # {question key: text, an option's position, or a list of positions}
    answers: dict[str, Any]


@router.post("/conversations/{display_id}/instagram/form")
async def send_form(
    display_id: Annotated[int, Path()],
    payload: SendBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    from app.domains.conversations.router import _load_conversation_by_display_id

    assert ctx.account.id is not None
    conv = await _load_conversation_by_display_id(session, ctx=ctx, display_id=display_id)
    inbox = await session.get(Inbox, conv.inbox_id)
    if inbox is None or inbox.channel_type != "Channel::Instagram":
        raise _unprocessable("Este envío es para conversaciones de Instagram.")
    form = await forms.get_form(session, ctx.account.id, payload.form_id)
    assert conv.id is not None
    content, attrs = message_for(form, conv.id)
    msg = await create_message(
        session,
        conversation=conv,
        params=MessageBuilderParams(
            content=content, message_type="outgoing", content_attributes=attrs
        ),
        user_id=ctx.user.id,
    )
    body = present_message_create(msg, echo_id=None)
    await session.commit()
    return body


@public_router.get("/{token}")
async def show_form(
    token: Annotated[str, Path(max_length=80)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """What the page needs to draw the form, and nothing about the account."""
    _conv, form = await _load(session, token)
    return {
        "title": form.title,
        "intro": form.intro,
        "questions": [
            {
                "key": q.get("key"),
                "type": q.get("type"),
                "label": q.get("label"),
                "help": q.get("help"),
                "required": bool(q.get("required")),
                "options": q.get("options") or [],
                "new_page": bool(q.get("new_page")),
            }
            for q in form.questions or []
            if isinstance(q, dict) and q.get("key")
        ],
    }


@public_router.post("/{token}")
async def submit_form(
    token: Annotated[str, Path(max_length=80)],
    payload: AnswersBody,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    conversation, form = await _load(session, token)
    content, attrs = forms.response_for(form, payload.answers)
    answers = attrs[forms.RESPONSE_KEY]["answers"]
    if missing := _missing(form, answers):
        raise _unprocessable("Falta responder: " + ", ".join(missing))
    sent = (
        await session.exec(
            select(func.count()).where(
                WhatsappFormResponse.form_id == form.id,
                WhatsappFormResponse.conversation_id == conversation.id,
            )
        )
    ).one()
    if sent >= MAX_RESPONSES:
        raise _unprocessable("Este formulario ya se respondió muchas veces desde este chat.")
    message = await create_message(
        session,
        conversation=conversation,
        params=MessageBuilderParams(
            content=content, message_type="incoming", content_attributes=attrs
        ),
        user_id=None,
    )
    if not await forms.record_response(session, message=message, conversation=conversation):
        log.warning("instagram.web_form.record_failed form_id=%s", form.id)
    await session.commit()
    return {"ok": True}


__all__ = ["KEY", "link_for", "message_for", "parse", "public_router", "router", "token_for"]
