"""Who doesn't get campaigns: the contact's "no campaigns" mark.

A contact stops getting campaigns when:

  * a person ticks «No recibir campañas» on the contact;
  * the customer writes just «BAJA» (or STOP, «no me manden más»…): the
    mark is set, the team sees a line in the conversation and the customer
    gets one confirmation; «ALTA» (or START) undoes it;
  * Meta refuses a message because the person stopped marketing messages
    from the business on WhatsApp (error 131050).

Blocked contacts never get campaigns either
(:func:`app.domains.campaigns.service.resolve_audience_contact_ids`).
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import UTC, datetime

from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.i18n import t
from app.domains.contacts.models import Contact
from app.domains.conversations.models import (
    MESSAGE_TYPE_INCOMING,
    Conversation,
    Message,
)

log = logging.getLogger(__name__)

# The whole message, once normalized (lowercase, no accents nor signs), and
# the language the confirmation goes in.
OPT_OUT_WORDS: dict[str, str] = {
    "baja": "es",
    "dar de baja": "es",
    "darme de baja": "es",
    "me doy de baja": "es",
    "desuscribir": "es",
    "desuscribirme": "es",
    "cancelar suscripcion": "es",
    "no me manden mas": "es",
    "no me manden mas mensajes": "es",
    "no quiero recibir mas mensajes": "es",
    "no quiero mas mensajes": "es",
    "parar": "es",
    "stop": "en",
    "unsubscribe": "en",
    "sair": "pt",
}
OPT_IN_WORDS: dict[str, str] = {
    "alta": "es",
    "darme de alta": "es",
    "suscribirme": "es",
    "quiero recibir mensajes": "es",
    "start": "en",
    "subscribe": "en",
}
# Meta: "This recipient has chosen to stop receiving marketing messages".
META_MARKETING_OPT_OUT = "131050"
_MAX_LEN = 40


def normalize(text: str) -> str:
    """«¡BAJA!» → «baja»: lowercase, no accents, signs or extra spaces."""
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", plain).split())


def opted_out(contact: Contact) -> bool:
    return contact.campaigns_opted_out_at is not None


def set_opt_out(contact: Contact, value: bool) -> bool:
    """Mark or clear it; whether anything changed."""
    if value == opted_out(contact):
        return False
    contact.campaigns_opted_out_at = datetime.now(UTC) if value else None
    return True


async def on_message_created(session: AsyncSession, message: Message) -> bool:
    """A customer's «BAJA» / «ALTA». True when the message was one, so the
    AI doesn't answer it as a question."""
    if (
        message.message_type != MESSAGE_TYPE_INCOMING
        or message.private
        or message.conversation_id is None
        or not message.content
        or len(message.content) > _MAX_LEN
    ):
        return False
    word = normalize(message.content)
    if word in OPT_OUT_WORDS:
        wanted, locale = True, OPT_OUT_WORDS[word]
    elif word in OPT_IN_WORDS:
        wanted, locale = False, OPT_IN_WORDS[word]
    else:
        return False
    conversation = await session.get(Conversation, message.conversation_id)
    if conversation is None or conversation.contact_id is None:
        return False
    contact = await session.get(Contact, conversation.contact_id)
    if contact is None or not set_opt_out(contact, wanted):
        # «ALTA» from someone who never left is just a message.
        return wanted
    session.add(contact)
    await session.flush()
    await _tell(session, conversation, locale, "out" if wanted else "in")
    return True


async def mark_from_meta(session: AsyncSession, message: Message, code: str) -> None:
    """Meta refused a message because the person stopped marketing
    messages from the business: no more campaigns for them."""
    if code != META_MARKETING_OPT_OUT or message.conversation_id is None:
        return
    conversation = await session.get(Conversation, message.conversation_id)
    if conversation is None or conversation.contact_id is None:
        return
    contact = await session.get(Contact, conversation.contact_id)
    if contact is None or not set_opt_out(contact, True):
        return
    session.add(contact)
    await session.flush()
    await _note(session, conversation, "campaigns.opt_out.meta")


async def _tell(session: AsyncSession, conversation: Conversation, locale: str, way: str) -> None:
    """The team's line and the customer's one confirmation. A failure to
    send the confirmation never undoes the mark."""
    from app.domains.conversations.service import MessageBuilderParams, create_message

    await _note(session, conversation, f"campaigns.opt_{way}.activity")
    try:
        await create_message(
            session,
            conversation=conversation,
            params=MessageBuilderParams(
                content=t(locale, f"campaigns.opt_{way}.reply"),
                message_type="outgoing",
                private=False,
            ),
            user_id=None,
        )
    except Exception:
        log.exception("campaigns.opt_%s.reply_failed conversation=%s", way, conversation.id)


async def _note(session: AsyncSession, conversation: Conversation, key: str) -> None:
    from app.core.i18n import DEFAULT_LOCALE
    from app.domains.conversations.activities import create_activity_message

    await create_activity_message(session, conversation=conversation, content=t(DEFAULT_LOCALE, key))


__all__ = [
    "META_MARKETING_OPT_OUT",
    "OPT_IN_WORDS",
    "OPT_OUT_WORDS",
    "mark_from_meta",
    "normalize",
    "on_message_created",
    "opted_out",
    "set_opt_out",
]
