"""Who the visitor of the website chat is (F22): a code sent to their email.

What a visitor types about themselves proves nothing, so it never joins them
to another contact (``service.save_visitor_details``). The code does: whoever
reads it owns the address, and gets that contact's chat on any device.

A request is a random ``challenge`` the window keeps, with its email and code
in Redis for :data:`CODE_SECONDS`. Nothing is written in the database until
the code comes back right, and no answer tells whether the address was
already a customer's.
"""

from __future__ import annotations

import json
import re
import secrets
from typing import Any

from redis import asyncio as redis_asyncio
from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.i18n import DEFAULT_LOCALE, t
from app.core.mail import send_mail_later, system_message
from app.core.throttle import CODE_SECONDS, allow_widget_code_try
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.contacts.service import (
    ContactInboxBuilder,
    ContactMergeAction,
    contact_snapshot,
    dispatch_contact_updated,
)
from app.domains.conversations.activities import create_activity_message
from app.domains.conversations.models import Conversation
from app.domains.inboxes.models import CHANNEL_TYPE_WEB_WIDGET, Inbox, WebWidget
from app.domains.web_widget.service import build_contact_inbox_with_token


def _redis() -> redis_asyncio.Redis:
    return redis_asyncio.from_url(get_settings().redis_url, decode_responses=True)


def _key(challenge: str) -> str:
    return f"web_chat:code:{challenge}"


def _mailable(business: str) -> str:
    """The business's name for a mail anybody can have sent to anybody: one
    line, short, and without an address a mail program would make a link."""
    name = " ".join(business.split())[:60]
    return re.sub(r"://|@|(?<=\w)\.(?=[^\W\d_]{2})", " ", name)


async def send_code(email: str, *, inbox_id: int, business: str, locale: str) -> str:
    """Mail a code to ``email``; the challenge to answer it with."""
    challenge = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(1_000_000):06d}"
    async with _redis() as r:
        await r.set(
            _key(challenge),
            json.dumps({"inbox_id": inbox_id, "email": email, "code": code}),
            ex=CODE_SECONDS,
        )
    business = _mailable(business)
    send_mail_later(
        system_message(
            to=email,
            subject=t(locale, "web_chat.code.subject", code=code, business=business),
            body=t(
                locale,
                "web_chat.code.body",
                code=code,
                business=business,
                minutes=str(CODE_SECONDS // 60),
            ),
        ),
        context="web_chat.code",
    )
    return challenge


async def email_proved(challenge: str, code: str, *, inbox_id: int) -> str | None:
    """The address whose code this is, once. None when it is wrong, expired,
    used, or was tried too many times: the visitor isn't told which."""
    async with _redis() as r:
        stored = await r.get(_key(challenge))
        if stored is None or not await allow_widget_code_try(challenge):
            return None
        asked = json.loads(stored)
        if asked["inbox_id"] != inbox_id or not secrets.compare_digest(
            asked["code"].encode(), code.encode()
        ):
            return None
        # Two requests at once with the right code: only one deletes it.
        return asked["email"] if await r.delete(_key(challenge)) else None


# ---------------------------------------------------------------------------
# Joining them to their contact
# ---------------------------------------------------------------------------
async def _tell(session: AsyncSession, whose: Any, key: str, **values: str) -> None:
    """A line for the team in the last conversation that meets ``whose``."""
    conv = (
        await session.exec(
            select(Conversation).where(whose).order_by(col(Conversation.id).desc()).limit(1)
        )
    ).first()
    if conv is not None:
        await create_activity_message(
            session, conversation=conv, content=t(DEFAULT_LOCALE, key, **values)
        )


def _label(contact: Contact) -> str:
    return f"{(contact.name or '').strip() or '-'} (#{contact.id})"


async def _made_by_the_chat(session: AsyncSession, contact: Contact) -> bool:
    """A record a website chat made for someone who never proved who they
    are, and that is nothing else: no other channel, no signed identifier."""
    rows = (
        await session.exec(
            select(Inbox.channel_type, ContactInbox.hmac_verified)
            .join(ContactInbox, col(ContactInbox.inbox_id) == col(Inbox.id))
            .where(ContactInbox.contact_id == contact.id)
        )
    ).all()
    return (
        bool(rows)
        and not contact.identifier
        and all(kind == CHANNEL_TYPE_WEB_WIDGET and not verified for kind, verified in rows)
    )


async def _set_email(session: AsyncSession, contact: Contact, email: str | None) -> None:
    before = contact_snapshot(contact)
    contact.email = email
    # Proved, or gone: either way no longer something they just said.
    contact.additional_attributes = {
        key: value
        for key, value in (contact.additional_attributes or {}).items()
        if key not in ("told_email", "email_from_ai")
    }
    session.add(contact)
    await session.flush()
    await dispatch_contact_updated(session, contact, before)


async def _owner_of(
    session: AsyncSession, email: str, *, account_id: int, asking: Contact | None
) -> tuple[Contact | None, Contact | None]:
    """``(owner, teller)``: the contact whose email this is, or the one who
    only said so.

    Joining a teller would hand their chat, which may be a stranger's, the
    record and the documents of the one who proved the address. They lose it
    and the team is told, who can join them if they are the same person.
    """
    found = (
        await session.exec(
            select(Contact).where(
                Contact.account_id == account_id, func.lower(Contact.email) == email
            )
        )
    ).first()
    if (
        found is None
        or (asking is not None and found.id == asking.id)
        or not (found.email_is_only_told or await _made_by_the_chat(session, found))
    ):
        return found, None
    await _set_email(session, found, None)
    return None, found


async def verified_session(
    session: AsyncSession,
    *,
    web_widget: WebWidget,
    inbox: Inbox,
    contact: Contact | None,
    contact_inbox: ContactInbox | None,
    email: str,
) -> ContactInbox:
    """The visitor's session as the owner of ``email``.

    ``contact`` is who they were until now. The record the chat itself made
    for them joins the owner's. A record that is more than that (the team
    joined it to a customer, or it proved another address) stays as it is,
    and the owner of ``email`` gets a session of their own.
    """
    owner, teller = await _owner_of(
        session, email, account_id=web_widget.account_id, asking=contact
    )
    if (
        contact is not None
        and contact_inbox is not None
        and (
            (owner is not None and owner.id == contact.id)
            or await _made_by_the_chat(session, contact)
        )
    ):
        replaced = contact.email if contact.email != email else None
        if owner is None or owner.id == contact.id:
            await _set_email(session, contact, email)
        else:
            if owner.is_unnamed and not contact.is_unnamed:
                owner.name = contact.name
            contact = await ContactMergeAction(
                session=session, account_id=owner.account_id, base=owner, mergee=contact
            ).perform()
            await session.refresh(contact_inbox)
        contact_inbox.hmac_verified = True
        session.add(contact_inbox)
        await session.flush()
        here: Any = Conversation.contact_inbox_id == contact_inbox.id
        if replaced:
            await _tell(
                session, here, "web_chat.note.verified_instead", email=email, old=replaced
            )
        else:
            await _tell(session, here, "web_chat.note.verified", email=email)
        if teller is not None:
            await _tell(session, here, "web_chat.note.told_by", contact=_label(teller))
    elif owner is not None:
        contact = owner
        contact_inbox = await ContactInboxBuilder(
            session=session, contact=owner, inbox=inbox, hmac_verified=True
        ).perform()
    else:
        fresh = await build_contact_inbox_with_token(session, web_widget=web_widget, inbox=inbox)
        contact, contact_inbox = fresh.contact, fresh.contact_inbox
        contact_inbox.hmac_verified = True
        session.add(contact_inbox)
        await _set_email(session, contact, email)

    if teller is not None:
        await _tell(
            session,
            Conversation.contact_id == teller.id,
            "web_chat.note.email_moved",
            email=email,
            contact=_label(contact),
        )
    return contact_inbox


__all__ = ["email_proved", "send_code", "verified_session"]
