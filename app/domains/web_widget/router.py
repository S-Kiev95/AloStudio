"""``/api/v1/widget`` HTTP surface — the chat on a customer's own site.

Ported from Chatwoot's widget controllers, with its endpoints' names. They
are public: whoever opens the page holds the ``website_token``, so since F22
they differ from Chatwoot in what they trust and what they tell:

  * the answers are the visitor's own
    (:mod:`app.domains.web_widget.presenters`), without the labels, notes
    or contact record the dashboard's carry;
  * what a visitor types about themselves never joins them to another
    contact; only a code sent to their email (``/verification``), their
    Google account (``/google``, ``/verification/google``) or
    ``set_user`` with the business's signature does;
  * new visitors, messages and files are counted per address and inbox.

Endpoints:
  * ``GET  /settings`` — the look and the rules of this chat. Writes nothing.
  * ``POST /config`` — a visitor's session (contact + JWT token): the one
    their ``X-Auth-Token`` names, or a new one.
  * ``GET`` / ``PATCH /contact``, ``POST /contact/set_user``
  * ``POST /verification``, ``POST /verification/confirm``
  * ``GET /google/authorize_url``, ``POST /google``,
    ``POST /verification/google`` — the same with their Google account
  * ``GET  /conversations``, ``POST /conversations/{update_last_seen,
    toggle_typing,toggle_status}``
  * ``GET`` / ``POST /messages``, ``POST /uploads``
  * ``POST /calls``, ``POST /calls/{end,rating}`` — talking to the AI
  * ``GET  /campaigns``, ``POST /events``

Anchors:
  reference/chatwoot/app/controllers/api/v1/widget/
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.errors import ChatwootHTTPException
from app.core.i18n import normalize_locale
from app.core.oauth_state import sign_oauth_state, verify_oauth_state
from app.core.throttle import allow_widget, allow_widget_code, client_address
from app.domains.accounts.models import Account
from app.domains.auth.google import consent_url, google_enabled, proved_identity
from app.domains.calls import voice as calls_voice
from app.domains.campaigns.builder import build_campaign_conversation
from app.domains.campaigns.models import CAMPAIGN_TYPE_ONGOING, Campaign
from app.domains.contacts.models import ContactInbox
from app.domains.contacts.service import ContactIdentifyAction
from app.domains.conversations.activities import (
    create_activity_message,
    status_change_activity_content,
)
from app.domains.conversations.events import (
    CONVERSATION_TYPING_OFF,
    CONVERSATION_TYPING_ON,
    dispatcher,
)
from app.domains.conversations.models import (
    CONTENT_TYPE_INPUT_CSAT,
    CONVERSATION_STATUS_RESOLVED,
    MESSAGE_TYPE_ACTIVITY,
    Conversation,
    Message,
)
from app.domains.conversations.service import (
    ConversationBuilderParams,
    MessageBuilderParams,
    create_conversation,
    create_message,
    toggle_status,
)
from app.domains.uploads.service import store_upload_blob
from app.domains.web_widget import voice as web_voice
from app.domains.web_widget.deps import (
    WidgetContext,
    widget_context,
    widget_context_required,
)
from app.domains.web_widget.presenters import (
    present_visitor_conversation,
    present_visitor_message,
    senders_for_visitor,
)
from app.domains.web_widget.service import (
    FILE_MAX_BYTES,
    build_contact_inbox_with_token,
    clean_content,
    conversations_of,
    file_type_of,
    own_attachments,
    page_address,
    save_visitor_details,
    valid_hmac,
    visitor_token,
)
from app.domains.web_widget.settings import chat_color, chat_title, visitor_settings
from app.domains.web_widget.verification import (
    email_proved,
    google_flow,
    google_proof,
    google_proved,
    send_code,
    verified_session,
)

router = APIRouter(
    prefix="/api/v1/widget",
    tags=["widget"],
)

# How many messages of the thread go at once.
PAGE_SIZE = 20


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
async def _count(request: Request, ctx: WidgetContext, action: str) -> None:
    """One more of ``action``; 429 when they are too many."""
    if not await allow_widget(action, inbox_id=ctx.inbox.id, address=client_address(request)):
        raise _too_many()


def _too_many() -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=429,
        detail={"message": "Too many requests", "code": "too_many_requests"},
    )


def _refuse_blocked(ctx: WidgetContext) -> None:
    """The team blocked this person: they can't write or send files."""
    if ctx.contact is not None and ctx.contact.blocked:
        raise ChatwootHTTPException(
            status_code=403,
            detail={"message": "You are not authorized to do this action"},
        )


def _present_session(contact_inbox: ContactInbox) -> dict[str, Any]:
    """What the window keeps of a visitor. Not their contact's data: the
    team may have renamed it or joined it to a customer's record."""
    return {
        "auth_token": visitor_token(contact_inbox),
        "pubsub_token": contact_inbox.pubsub_token,
        "contact": {"id": contact_inbox.contact_id},
    }


async def _tell_team(session: AsyncSession, conv: Conversation, notes: list[str]) -> None:
    for note in notes:
        await create_activity_message(session, conversation=conv, content=note)


# ---------------------------------------------------------------------------
# Settings + session
# ---------------------------------------------------------------------------
@router.get("/settings")
async def widget_settings(
    ctx: Annotated[WidgetContext, Depends(widget_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """What the button and the window need to draw themselves. Every page
    view of the customer's site can ask for it, so it creates nothing."""
    return await visitor_settings(session, web_widget=ctx.web_widget, inbox=ctx.inbox)


@router.post("/config")
async def widget_config(
    request: Request,
    ctx: Annotated[WidgetContext, Depends(widget_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The visitor's session: mints a contact + token if the request didn't
    carry a valid one. Our window only asks when they send their first
    message, so a page view never leaves an empty contact.

    Mirrors ``Api::V1::Widget::ConfigsController#create``.
    """
    contact_inbox = ctx.contact_inbox
    if contact_inbox is None:
        await _count(request, ctx, "visitor")
        fresh = await build_contact_inbox_with_token(
            session, web_widget=ctx.web_widget, inbox=ctx.inbox
        )
        contact_inbox = fresh.contact_inbox
    return _present_session(contact_inbox)


# ---------------------------------------------------------------------------
# Contact
# ---------------------------------------------------------------------------
@router.get("/contact")
async def widget_contact_show(
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
) -> dict[str, Any]:
    """Mirror ``Api::V1::Widget::ContactsController#show``."""
    assert ctx.contact_inbox is not None
    return _present_session(ctx.contact_inbox)


@router.patch("/contact")
async def widget_contact_update(
    payload: dict[str, Any],
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The ``name``, ``email`` and ``phone_number`` the visitor typed.

    Chatwoot (``ContactsController#update``) would also join them to the
    contact that already has that email or phone; here nobody checked it.
    """
    assert ctx.contact is not None and ctx.contact_inbox is not None
    notes = await save_visitor_details(session, ctx.contact, payload)
    conv = await _last_conversation_for(session, ctx) if notes else None
    if conv is not None:
        await _tell_team(session, conv, notes)
    return _present_session(ctx.contact_inbox)


@router.post("/contact/set_user")
async def widget_contact_set_user(
    payload: dict[str, Any],
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Mirror ``Api::V1::Widget::ContactsController#set_user``: the business
    says who its logged-in user is.

    The ``identifier`` always comes signed with the widget's HMAC key
    (Chatwoot lets a widget skip it, and then anybody can be anybody). Only
    the identifier is signed, so only it joins contacts; the rest counts as
    typed by the visitor.
    """
    assert ctx.contact is not None and ctx.contact_inbox is not None
    identifier = payload.get("identifier")
    identifier_hash = payload.get("identifier_hash")
    if (
        not isinstance(identifier, str)
        or not isinstance(identifier_hash, str)
        or not valid_hmac(
            hmac_token=ctx.web_widget.hmac_token,
            identifier=identifier,
            identifier_hash=identifier_hash,
        )
    ):
        raise ChatwootHTTPException(
            status_code=401,
            detail={"error": "HMAC failed: Invalid Identifier Hash Provided"},
        )

    contact, contact_inbox = ctx.contact, ctx.contact_inbox
    # ``a_different_contact?``: another user on the same browser gets a
    # session of their own, not the previous one's conversation.
    if contact.identifier and contact.identifier != identifier:
        fresh = await build_contact_inbox_with_token(
            session, web_widget=ctx.web_widget, inbox=ctx.inbox
        )
        contact, contact_inbox = fresh.contact, fresh.contact_inbox

    contact_inbox.hmac_verified = True
    session.add(contact_inbox)
    await session.flush()
    contact = await ContactIdentifyAction(
        session=session, contact=contact, params={"identifier": identifier}
    ).perform()
    await save_visitor_details(session, contact, payload)
    await session.refresh(contact_inbox)
    return _present_session(contact_inbox)


@router.post("/verification")
async def widget_verification_start(
    payload: dict[str, Any],
    request: Request,
    ctx: Annotated[WidgetContext, Depends(widget_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Send a code to the ``email`` the visitor says is theirs. The answer
    is the same whether or not a contact has it."""
    _refuse_blocked(ctx)
    try:
        # Stricter than a contact's: a mail goes out to what is written here.
        typed = validate_email(
            str(payload.get("email") or "").strip(),
            check_deliverability=False,
            allow_smtputf8=False,
        )
    except EmailNotValidError as exc:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Email is invalid", "code": "invalid_email"},
        ) from exc
    email = (typed.ascii_email or typed.normalized).lower()
    await _count(request, ctx, "code")
    if not await allow_widget_code(email):
        raise _too_many()
    assert ctx.inbox.id is not None
    account = await session.get(Account, ctx.inbox.account_id)
    challenge = await send_code(
        email,
        inbox_id=ctx.inbox.id,
        business=chat_title(ctx.web_widget, account),
        color=chat_color(ctx.web_widget),
        locale=normalize_locale(str(payload.get("locale") or "")),
    )
    return {"challenge": challenge}


@router.post("/verification/confirm")
async def widget_verification_confirm(
    payload: dict[str, Any],
    ctx: Annotated[WidgetContext, Depends(widget_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The visitor's session once the code proved their email. It can be
    another than the one they had: the window keeps what comes here."""
    _refuse_blocked(ctx)
    assert ctx.inbox.id is not None
    email = await email_proved(
        str(payload.get("challenge") or "")[:64],
        str(payload.get("code") or "").strip()[:16],
        inbox_id=ctx.inbox.id,
    )
    if email is None:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "The code is wrong or expired", "code": "wrong_code"},
        )
    contact_inbox = await verified_session(
        session,
        web_widget=ctx.web_widget,
        inbox=ctx.inbox,
        contact=ctx.contact,
        contact_inbox=ctx.contact_inbox,
        email=email,
    )
    return _present_session(contact_inbox)


@router.get("/google/authorize_url")
async def widget_google_authorize_url(
    ctx: Annotated[WidgetContext, Depends(widget_context)],
    nonce: Annotated[str, Query(min_length=16, max_length=128)],
) -> dict[str, str]:
    """Where the window our page opened has to go. ``nonce`` stays in a
    cookie of that browser, and has to come back with Google's answer."""
    if not google_enabled():
        raise ChatwootHTTPException(
            status_code=404, detail={"message": "Google sign-in is off", "code": "google_off"}
        )
    assert ctx.inbox.id is not None
    return {"url": consent_url(sign_oauth_state(0, flow=google_flow(ctx.inbox.id, nonce)))}


@router.post("/google")
async def widget_google_back(payload: dict[str, Any]) -> dict[str, str]:
    """Google's answer, for a proof the chat's window can use once. Which
    chat it is comes in the ``state`` we signed."""
    flow = str(verify_oauth_state(str(payload.get("state") or "")).get("flow") or "")
    kind, _, rest = flow.partition(":")
    inbox_id, _, nonce = rest.partition(":")
    if kind != "web_chat" or not nonce or nonce != payload.get("nonce"):
        raise ChatwootHTTPException(
            status_code=401, detail={"message": "Expired", "code": "google_expired"}
        )
    who = await proved_identity(str(payload.get("code") or ""))
    name = " ".join(str(who.get("name") or "").split())[:100]
    return {"proof": await google_proof(who["email"], name, inbox_id=int(inbox_id))}


@router.post("/verification/google")
async def widget_verification_google(
    payload: dict[str, Any],
    request: Request,
    ctx: Annotated[WidgetContext, Depends(widget_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Like ``/verification/confirm``, with what Google proved."""
    _refuse_blocked(ctx)
    await _count(request, ctx, "google")
    assert ctx.inbox.id is not None
    who = await google_proved(str(payload.get("proof") or "")[:64], inbox_id=ctx.inbox.id)
    if who is None:
        raise ChatwootHTTPException(
            status_code=422, detail={"message": "Expired", "code": "google_expired"}
        )
    email, name = who
    contact_inbox = await verified_session(
        session,
        web_widget=ctx.web_widget,
        inbox=ctx.inbox,
        contact=ctx.contact,
        contact_inbox=ctx.contact_inbox,
        email=email,
        name=name,
    )
    return _present_session(contact_inbox)


# ===========================================================================
# Conversations + messages (5a.3)
# ===========================================================================
async def _last_conversation_for(
    session: AsyncSession, ctx: WidgetContext
) -> Conversation | None:
    """Mirror ``Api::V1::Widget::BaseController#conversation``.

    Picks the most recent conversation linked to either the
    contact_inbox (when not HMAC-verified) or any verified
    contact_inbox of the same contact (when HMAC-verified). The
    HMAC-verified branch matters for cross-device session resume.
    """
    assert ctx.contact_inbox is not None
    assert ctx.inbox.id is not None
    stmt = (
        select(Conversation)
        .where(conversations_of(ctx.contact_inbox))
        .order_by(Conversation.id.desc())
        .limit(1)
    )
    return (await session.exec(stmt)).first()


@router.get("/conversations")
async def widget_conversation_index(
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any] | None:
    """Mirror ``Api::V1::Widget::ConversationsController#index``.

    Returns the most recent conversation in the verified set (or null
    when the visitor has none).
    """
    conv = await _last_conversation_for(session, ctx)
    return present_visitor_conversation(conv) if conv is not None else None


@router.get("/messages")
async def widget_messages_index(
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
    before: int | None = Query(None, description="Message id cursor"),
) -> dict[str, Any]:
    """Mirror ``Api::V1::Widget::MessagesController#index``.

    Leaves out what the window doesn't show (see
    ``presenters.visible_to_visitor``): private notes, activity lines (who
    assigned, priorities, the AI's notes) and the satisfaction survey.
    ``payload`` is empty when the visitor has no conversation yet (Rails
    short-circuits with ``conversation.nil? ? [] : ...``).
    """
    assert ctx.contact_inbox is not None
    meta: dict[str, Any] = {
        "pubsub_token": ctx.contact_inbox.pubsub_token,
        "verified": bool(ctx.contact_inbox.hmac_verified),
    }
    conv = await _last_conversation_for(session, ctx)
    if conv is None:
        return {"meta": meta, "payload": []}

    # Someone verified may have written from several devices: one thread.
    stmt = select(Message).where(
        Message.conversation_id.in_(  # type: ignore[attr-defined]
            select(Conversation.id).where(conversations_of(ctx.contact_inbox))
        ),
        Message.private.is_(False),
        Message.message_type != MESSAGE_TYPE_ACTIVITY,
        Message.content_type != CONTENT_TYPE_INPUT_CSAT,
    )
    if before is not None:
        stmt = stmt.where(Message.id < before)  # type: ignore[operator]
    stmt = stmt.order_by(Message.id.desc()).limit(PAGE_SIZE)
    rows = list((await session.exec(stmt)).all())
    rows.reverse()  # oldest first, matches MessageFinder
    senders = await senders_for_visitor(session, rows)
    return {
        "meta": {**meta, **present_visitor_conversation(conv)},
        "payload": [present_visitor_message(m, senders=senders) for m in rows],
    }


@router.post("/messages")
async def widget_messages_create(
    payload: dict[str, Any],
    request: Request,
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Mirror ``Api::V1::Widget::MessagesController#create``.

    Auto-creates a Conversation (via ConversationBuilder) when the
    visitor has none yet, then writes the incoming message. The reply
    is the message as the window shows it, plus the ``conversation``'s
    state (``pending``: the AI has it).

    Payload: ``{message: {content, echo_id, referer_url, attachments:
    [{external_url, name}]}, contact: {name, email, phone_number}}``, with
    files uploaded before through ``/uploads``.
    """
    assert ctx.contact is not None and ctx.contact_inbox is not None
    assert ctx.inbox.account_id is not None
    _refuse_blocked(ctx)
    await _count(request, ctx, "message")

    msg_in = payload.get("message") or {}
    if not isinstance(msg_in, dict):
        raise ChatwootHTTPException(
            status_code=422, detail={"message": "message: invalid payload"}
        )
    content = clean_content(msg_in.get("content"))
    files = (
        own_attachments(msg_in.get("attachments"), account_id=ctx.inbox.account_id)
        if ctx.web_widget.attachments
        else []
    )
    if not content and not files:
        raise ChatwootHTTPException(
            status_code=422, detail={"message": "Content can't be blank"}
        )
    echo_id = str(msg_in.get("echo_id") or "")[:64] or None

    details = payload.get("contact")
    notes = (
        await save_visitor_details(session, ctx.contact, details)
        if isinstance(details, dict)
        else []
    )
    conv = await _last_conversation_for(session, ctx)
    if conv is None:
        page = page_address(msg_in.get("referer_url"))
        conv = await create_conversation(
            session,
            contact_inbox=ctx.contact_inbox,
            params=ConversationBuilderParams(
                additional_attributes={"referer": page} if page else None
            ),
        )
    await _tell_team(session, conv, notes)

    # ``_resolve_sender`` makes the contact the sender of an incoming one.
    msg = await create_message(
        session,
        conversation=conv,
        params=MessageBuilderParams(
            content=content or None,
            message_type="incoming",
            echo_id=echo_id,
            attachments=files or None,
        ),
        user_id=None,
    )
    return {
        **present_visitor_message(msg, echo_id=echo_id),
        "conversation": present_visitor_conversation(conv),
    }


@router.post("/calls")
async def widget_call_start(
    payload: dict[str, Any],
    request: Request,
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The visitor talks to the AI: their browser's WebRTC offer (``sdp``,
    whole) in, ours out, with how long they have. Only with their email
    verified. Nothing is written if the AI can't take it."""
    assert ctx.contact is not None and ctx.contact_inbox is not None
    _refuse_blocked(ctx)
    if not ctx.contact_inbox.hmac_verified:
        raise ChatwootHTTPException(
            status_code=403, detail={"message": "not_verified", "code": "not_verified"}
        )
    sdp = payload.get("sdp")
    if not isinstance(sdp, str) or not 10 <= len(sdp) <= 20000:
        raise ChatwootHTTPException(status_code=422, detail={"message": "sdp: invalid"})
    await _count(request, ctx, "call")
    conv = await _last_conversation_for(session, ctx)
    call, answer, seconds = await web_voice.start(
        session, inbox=ctx.inbox, contact=ctx.contact, conversation=conv, sdp=sdp
    )
    try:
        if conv is None:
            page = page_address(payload.get("referer_url"))
            conv = await create_conversation(
                session,
                contact_inbox=ctx.contact_inbox,
                params=ConversationBuilderParams(
                    additional_attributes={"referer": page} if page else None
                ),
            )
        saved = await web_voice.keep(
            session, call=call, contact=ctx.contact, conversation=conv
        )
    except Exception:
        # The AI is already waiting for them, for a call that isn't there.
        await calls_voice.end_ai_call(call.provider_call_id)
        raise
    return {"sdp_answer": answer, "seconds": seconds, "message_id": saved.message_id}


@router.post("/calls/end")
async def widget_call_end(
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The visitor hung up, or closed the page."""
    assert ctx.contact is not None and ctx.contact.id is not None
    await web_voice.hang_up(session, ctx.contact.id)
    return {"status": "ok"}


class CallRating(BaseModel):
    message_id: int
    rating: int = Field(ge=1, le=5)
    feedback: str | None = Field(default=None, max_length=1000)


@router.post("/calls/rating")
async def widget_call_rating(
    payload: CallRating,
    request: Request,
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """From 1 to 5, how the call went (``message_id``, as ``POST /calls``
    gave it), and a comment if they want."""
    assert ctx.contact is not None and ctx.contact.id is not None
    _refuse_blocked(ctx)
    await _count(request, ctx, "rating")
    await web_voice.rate(
        session,
        ctx.contact.id,
        message_id=payload.message_id,
        rating=payload.rating,
        feedback=(payload.feedback or "").strip() or None,
    )
    return {"status": "ok"}


@router.post("/uploads")
async def widget_upload(
    request: Request,
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    file: Annotated[UploadFile, File()],
) -> dict[str, Any]:
    """Store a visitor's file, to send in their next message.

    Gated on the widget's ``attachments`` feature flag (Rails: ``head
    :forbidden unless @web_widget.attachments?``). The bytes go through us
    (the store isn't reachable from outside), and under the account's own
    uploads, the only place ``/messages`` takes files from.
    """
    if not ctx.web_widget.attachments:
        raise ChatwootHTTPException(
            status_code=403,
            detail={"error": "Attachments are not enabled for this widget"},
        )
    _refuse_blocked(ctx)
    await _count(request, ctx, "upload")
    kind = file_type_of(file.filename)
    if kind is None:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "This type of file is not allowed", "code": "file_type"},
        )
    data = await file.read(FILE_MAX_BYTES + 1)
    if len(data) > FILE_MAX_BYTES:
        raise ChatwootHTTPException(
            status_code=413,
            detail={"message": "The file is too large", "code": "file_too_large"},
        )
    assert ctx.inbox.account_id is not None
    stored = await store_upload_blob(
        ctx.inbox.account_id, filename=file.filename, content_type=kind[1], data=data
    )
    return {"external_url": stored["file_url"], "name": file.filename, "file_type": kind[0]}


@router.post("/conversations/update_last_seen")
async def widget_update_last_seen(
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Mirror ``Api::V1::Widget::ConversationsController#update_last_seen``."""
    conv = await _last_conversation_for(session, ctx)
    if conv is None:
        return {"status": "ok"}
    conv.contact_last_seen_at = datetime.now(UTC)
    session.add(conv)
    await session.flush()
    return {"status": "ok"}


@router.post("/conversations/toggle_typing")
async def widget_toggle_typing(
    payload: dict[str, Any],
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Mirror ``Api::V1::Widget::ConversationsController#toggle_typing``."""
    conv = await _last_conversation_for(session, ctx)
    if conv is None:
        return {"status": "ok"}

    typing_status = payload.get("typing_status")
    if typing_status == "on":
        await dispatcher.dispatch(
            session,
            CONVERSATION_TYPING_ON,
            conversation=conv,
            user=ctx.contact,
        )
    elif typing_status == "off":
        await dispatcher.dispatch(
            session,
            CONVERSATION_TYPING_OFF,
            conversation=conv,
            user=ctx.contact,
        )
    return {"status": "ok"}


@router.post("/conversations/toggle_status")
async def widget_toggle_status(
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Mirror ``Api::V1::Widget::ConversationsController#toggle_status``.

    403 when the widget has ``end_conversation`` disabled (Rails:
    ``return head :forbidden unless @web_widget.end_conversation?``).
    Resolves the conversation otherwise; writing again reopens it.
    """
    if not ctx.web_widget.end_conversation:
        raise ChatwootHTTPException(
            status_code=403,
            detail={"error": "End conversation is not enabled for this widget"},
        )
    conv = await _last_conversation_for(session, ctx)
    if conv is not None and conv.status != CONVERSATION_STATUS_RESOLVED:
        assert ctx.contact is not None
        await toggle_status(session, conversation=conv, status="resolved")
        line = status_change_activity_content(status="resolved", user_name=ctx.contact.name)
        await create_activity_message(session, conversation=conv, content=line or "")
    return {"status": "ok"}


# ===========================================================================
# Campaigns (ongoing) — list + trigger
# ===========================================================================
def _present_widget_campaign(campaign: Campaign) -> dict[str, Any]:
    """Mirror ``api/v1/widget/campaigns/index.json.jbuilder``."""
    return {
        "id": campaign.display_id,
        "trigger_rules": campaign.trigger_rules or {},
        "trigger_only_during_business_hours": (
            campaign.trigger_only_during_business_hours
        ),
        "message": campaign.message,
        # sender.push_event_data — deferred; the SDK tolerates a null sender.
        "sender": None,
    }


@router.get("/campaigns")
async def widget_campaigns_index(
    ctx: Annotated[WidgetContext, Depends(widget_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[dict[str, Any]]:
    """Mirror ``Api::V1::Widget::CampaignsController#index`` — the enabled
    ongoing campaigns on this widget's inbox. The SDK evaluates each
    campaign's ``trigger_rules`` client-side and posts a
    ``campaign.triggered`` event back when one matches."""
    rows = list(
        (
            await session.exec(
                select(Campaign).where(
                    Campaign.inbox_id == ctx.inbox.id,
                    Campaign.campaign_type == CAMPAIGN_TYPE_ONGOING,
                    Campaign.enabled.is_(True),
                )
            )
        ).all()
    )
    return [_present_widget_campaign(c) for c in rows]


@router.post("/events")
async def widget_events(
    payload: dict[str, Any],
    ctx: Annotated[WidgetContext, Depends(widget_context_required)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Mirror ``Api::V1::Widget::EventsController#create`` — the widget's
    generic event bus. Today only ``campaign.triggered`` is handled: it
    runs the campaign conversation builder for the visitor's ContactInbox
    (ports ``CampaignListener#campaign_triggered``)."""
    event_info = payload.get("event_info")
    if payload.get("name") == "campaign.triggered" and isinstance(event_info, dict):
        await _on_campaign_triggered(session, ctx, event_info)
    return {"status": "ok"}


async def _on_campaign_triggered(
    session: AsyncSession, ctx: WidgetContext, event_info: dict[str, Any]
) -> None:
    """Port of ``CampaignListener#campaign_triggered`` — resolve the
    ongoing campaign by display id (scoped to the widget's inbox) and run
    the builder for the visitor's ContactInbox."""
    if ctx.contact_inbox is None:
        return
    raw_id = event_info.get("campaign_id")
    try:
        display_id = int(raw_id)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return
    campaign = (
        await session.exec(
            select(Campaign).where(
                Campaign.inbox_id == ctx.inbox.id,
                Campaign.display_id == display_id,
                Campaign.campaign_type == CAMPAIGN_TYPE_ONGOING,
                Campaign.enabled.is_(True),
            )
        )
    ).first()
    if campaign is None:
        return
    # Of what the browser says, only the page: the rest would be a
    # stranger's attributes on the conversation.
    page = page_address(event_info.get("referer_url"))
    await build_campaign_conversation(
        session,
        campaign=campaign,
        contact_inbox=ctx.contact_inbox,
        additional_attributes={"referer": page} if page else None,
    )


__all__ = ["router"]
