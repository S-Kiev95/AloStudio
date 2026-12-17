"""Widget-specific service helpers.

Ports the small bits of Chatwoot's widget that don't belong in a
controller: the ``build_contact_inbox_with_token`` helper that bootstraps
a fresh anonymous visitor + token, and the HMAC validator used by
``set_user``. And, since F22, what a visitor of the customer's site may
write: the checks on their message, their files and their details.

Anchors:
  reference/chatwoot/app/helpers/widget_helper.rb
  reference/chatwoot/app/builders/contact_inbox_with_contact_builder.rb
  reference/chatwoot/app/controllers/api/v1/widget/contacts_controller.rb
    (``valid_hmac?``)
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.core.i18n import DEFAULT_LOCALE, t
from app.core.storage import stored_key
from app.core.widget_token import encode_widget_token
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.contacts.service import (
    ContactInboxBuilder,
    assert_valid_contact_identity,
    contact_snapshot,
    dispatch_contact_created,
    dispatch_contact_updated,
)
from app.domains.conversations.models import Conversation
from app.domains.conversations.service import _AttachmentSpec
from app.domains.inboxes.models import Inbox, WebWidget

# What fits in a chat message; the window's box stops there too.
MESSAGE_MAX = 4000
FILE_MAX_BYTES = 10 * 1024 * 1024
FILES_PER_MESSAGE = 5

# What a stranger may send to the team, by extension. The type is ours and
# not the one the browser says: it decides how the file is served later.
FILE_TYPES: dict[str, tuple[str, str]] = {
    "jpg": ("image", "image/jpeg"),
    "jpeg": ("image", "image/jpeg"),
    "png": ("image", "image/png"),
    "gif": ("image", "image/gif"),
    "webp": ("image", "image/webp"),
    "heic": ("file", "image/heic"),
    "mp3": ("audio", "audio/mpeg"),
    "m4a": ("audio", "audio/mp4"),
    "ogg": ("audio", "audio/ogg"),
    "opus": ("audio", "audio/ogg"),
    "wav": ("audio", "audio/wav"),
    "mp4": ("video", "video/mp4"),
    "mov": ("video", "video/quicktime"),
    "webm": ("video", "video/webm"),
    "pdf": ("file", "application/pdf"),
    "txt": ("file", "text/plain"),
    "csv": ("file", "text/csv"),
    "doc": ("file", "application/msword"),
    "docx": ("file", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "xls": ("file", "application/vnd.ms-excel"),
    "xlsx": ("file", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "ppt": ("file", "application/vnd.ms-powerpoint"),
    "pptx": ("file", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    "odt": ("file", "application/vnd.oasis.opendocument.text"),
    "ods": ("file", "application/vnd.oasis.opendocument.spreadsheet"),
}


@dataclass(slots=True)
class WidgetSession:
    """Bundle returned by :func:`build_contact_inbox_with_token`.

    Mirrors the Ruby tuple ``[contact_inbox, token]`` plus the resolved
    contact for caller convenience.
    """

    contact: Contact
    contact_inbox: ContactInbox
    token: str


async def build_contact_inbox_with_token(
    session: AsyncSession,
    *,
    web_widget: WebWidget,
    inbox: Inbox,
) -> WidgetSession:
    """Mirror ``WidgetHelper#build_contact_inbox_with_token``.

    Creates a fresh anonymous Contact + ContactInbox and a JWT token
    encoding ``{source_id, inbox_id}``. The button's script keeps the token
    in the customer's site and the window sends it on every request via the
    ``X-Auth-Token`` header.
    """
    if web_widget.account_id is None or inbox.id is None:
        raise RuntimeError(
            "build_contact_inbox_with_token requires a persisted "
            "WebWidget + Inbox"
        )
    # Chatwoot makes up a name («wispy-river»); ours says what they are.
    # ``Contact.is_unnamed`` keeps it from passing for a real one.
    name = t(DEFAULT_LOCALE, "web_chat.visitor", code=secrets.token_hex(2).upper())
    contact = Contact(
        account_id=web_widget.account_id,
        name=name,
        additional_attributes={"placeholder_name": name},
    )
    session.add(contact)
    await session.flush()
    await session.refresh(contact)
    await dispatch_contact_created(session, contact)

    contact_inbox = await ContactInboxBuilder(
        session=session,
        contact=contact,
        inbox=inbox,
    ).perform()

    return WidgetSession(
        contact=contact,
        contact_inbox=contact_inbox,
        token=visitor_token(contact_inbox),
    )


def visitor_token(contact_inbox: ContactInbox) -> str:
    return encode_widget_token(source_id=contact_inbox.source_id, inbox_id=contact_inbox.inbox_id)


def conversations_of(contact_inbox: ContactInbox) -> Any:
    """The condition for a visitor's conversations: those of their session
    and, once they proved who they are, of all their devices in this chat."""
    if not contact_inbox.hmac_verified:
        return Conversation.contact_inbox_id == contact_inbox.id
    devices = select(ContactInbox.id).where(
        ContactInbox.contact_id == contact_inbox.contact_id,
        ContactInbox.inbox_id == contact_inbox.inbox_id,
        col(ContactInbox.hmac_verified).is_(True),
    )
    return col(Conversation.contact_inbox_id).in_(devices)


# ---------------------------------------------------------------------------
# What the visitor says about themselves
# ---------------------------------------------------------------------------
def _international(phone: str) -> str | None:
    """``+598 99 123 456`` → ``+59899123456``. None without the country's
    code: ``099 123 456`` is a number in many countries."""
    digits = re.sub(r"[\s().\-/]", "", phone)
    if digits.startswith("00"):
        digits = f"+{digits[2:]}"
    return digits if re.fullmatch(r"\+[1-9]\d{6,14}", digits) else None


async def _owner_of(
    session: AsyncSession, contact: Contact, column: Any, value: str
) -> Contact | None:
    """Another contact of the account that already has this email or phone."""
    return (
        await session.exec(
            select(Contact).where(
                Contact.account_id == contact.account_id,
                column == value,
                col(Contact.id) != contact.id,
            )
        )
    ).first()


async def save_visitor_details(
    session: AsyncSession, contact: Contact, details: dict[str, Any]
) -> list[str]:
    """Write in their record what the visitor typed, and return notes for the
    team with what could not be.

    Nobody checked it, so it never joins them to another contact (Chatwoot's
    merge would): typing a customer's email is not proof of being that
    customer, whose history and data the team and the AI would then use.
    """
    notes: list[str] = []
    before = contact_snapshot(contact)
    name = " ".join(str(details.get("name") or "").split())[:80]
    if name and contact.is_unnamed:
        contact.name = name

    email = str(details.get("email") or "").strip().lower()[:255]
    if email and not contact.email:
        try:
            assert_valid_contact_identity({"email": email})
        except ChatwootHTTPException:
            # Not a reason to refuse the message that comes with it.
            notes.append(t(DEFAULT_LOCALE, "web_chat.note.email", email=email))
        else:
            owner = await _owner_of(session, contact, func.lower(Contact.email), email)
            if owner is None:
                contact.email = email
                contact.additional_attributes = {
                    **(contact.additional_attributes or {}),
                    "told_email": email,
                }
            else:
                notes.append(_taken(email, owner))

    typed = " ".join(str(details.get("phone_number") or "").split())[:40]
    if typed and not contact.phone_number:
        phone = _international(typed)
        owner = (
            await _owner_of(session, contact, Contact.phone_number, phone) if phone else None
        )
        if phone is None:
            notes.append(t(DEFAULT_LOCALE, "web_chat.note.phone", phone=typed))
        elif owner is None:
            contact.phone_number = phone
        else:
            notes.append(_taken(phone, owner))

    session.add(contact)
    await session.flush()
    await dispatch_contact_updated(session, contact, before)
    return notes


def _taken(value: str, owner: Contact) -> str:
    return t(
        DEFAULT_LOCALE,
        "web_chat.note.taken",
        value=value,
        contact=f"{(owner.name or '').strip() or '-'} (#{owner.id})",
    )


# ---------------------------------------------------------------------------
# What the visitor sends
# ---------------------------------------------------------------------------
def clean_content(value: Any) -> str:
    """The message's text; 422 when it is longer than a chat message."""
    # Postgres refuses NUL in a text column.
    content = str(value or "").replace("\x00", "").strip()
    if len(content) > MESSAGE_MAX:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Message is too long", "code": "message_too_long"},
        )
    return content


def page_address(value: Any) -> str | None:
    """The page they write from, without what follows the ``?``: it can
    carry personal data or a link's secret."""
    try:
        parts = urlsplit(str(value or "").strip())
        port = f":{parts.port}" if parts.port else ""
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return f"{parts.scheme}://{parts.hostname}{port}{parts.path}"[:500]


def file_type_of(filename: str | None) -> tuple[str, str] | None:
    """``(file_type, content type)`` of a file a visitor may send."""
    return FILE_TYPES.get(PurePosixPath(filename or "").suffix.lstrip(".").lower())


def own_attachments(raw: Any, *, account_id: int) -> list[_AttachmentSpec]:
    """The files of a message, only those uploaded through the chat: any
    other address would make the server, and the team, open a stranger's."""
    specs: list[_AttachmentSpec] = []
    for entry in (raw if isinstance(raw, list) else [])[:FILES_PER_MESSAGE]:
        url = str(entry.get("external_url") or "") if isinstance(entry, dict) else ""
        key = stored_key(url) or ""
        kind = file_type_of(key)
        if kind is None or not key.startswith(f"accounts/{account_id}/uploads/"):
            raise ChatwootHTTPException(
                status_code=422, detail={"message": "attachments: invalid file"}
            )
        path = PurePosixPath(key)
        specs.append(
            _AttachmentSpec(
                file_type=kind[0],
                external_url=url,
                fallback_title=" ".join(str(entry.get("name") or path.name).split())[:120],
                extension=path.suffix.lstrip(".").lower(),
            )
        )
    return specs


def valid_hmac(
    *, hmac_token: str, identifier: str, identifier_hash: str
) -> bool:
    """Mirror ``ContactsController#valid_hmac?``.

    HMAC-SHA256 of ``identifier`` with the per-widget ``hmac_token``,
    compared in constant time to the client-supplied ``identifier_hash``.
    Constant-time compare matters here — Rails uses Ruby's
    ``OpenSSL::HMAC.hexdigest`` whose return value flows into Ruby's
    plain ``==``, so technically Rails is timing-leaky. We harden ours
    a notch with :func:`hmac.compare_digest`.
    """
    if not (hmac_token and identifier and identifier_hash):
        return False
    digest = hmac.new(
        hmac_token.encode("utf-8"),
        identifier.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(digest.encode(), identifier_hash.encode("utf-8"))


__all__ = [
    "FILE_MAX_BYTES",
    "MESSAGE_MAX",
    "WidgetSession",
    "build_contact_inbox_with_token",
    "clean_content",
    "conversations_of",
    "file_type_of",
    "own_attachments",
    "page_address",
    "save_visitor_details",
    "valid_hmac",
    "visitor_token",
]
