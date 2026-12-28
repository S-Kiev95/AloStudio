"""Integration tests for IMAP ingest on ``Channel::Email`` inboxes.

Two layers:
  * :func:`process_inbound_email` — given a parsed :class:`Email
    Message` + a Channel, creates Contact + ContactInbox + Conversation
    + Message rows. Tested directly with hand-built mails so we can
    cover threading edges without orchestrating SMTP.
  * :func:`fetch_inbox_once` — connects to Greenmail's IMAP server,
    pulls UNSEEN, hands off to ``process_inbound_email``. Tests inject
    mail by sending it through Greenmail's SMTP, then run the fetcher.

Anchors:
  reference/chatwoot/app/services/imap/imap_mailbox.rb
  reference/chatwoot/app/services/imap/fetch_email_service.rb
"""

from __future__ import annotations

from email.message import EmailMessage
from typing import Any

import aiosmtplib
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.conversations.models import (
    MESSAGE_TYPE_INCOMING,
    Conversation,
    Message,
)
from app.domains.email.imap_fetch import _parse_email_bytes, fetch_inbox_once
from app.domains.email.inbound import process_inbound_email
from app.domains.inboxes.models import EmailChannel, Inbox
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams

# Imported only so the SQLAlchemy mapper resolves Conversation.team
# before the first DB op. See note in app/domains/labels/models.py.
from app.domains.teams import models as _teams  # noqa: F401
from app.workers.email_poll import fetch_imap_inboxes_task
from tests.integration import _greenmail

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _reset_greenmail() -> None:
    _greenmail.reset()


async def _seed_email_inbox(
    db_session,
    *,
    inbox_email: str = "support@example.com",
    suffix: str = "",
    imap_enabled: bool = True,
) -> tuple[Inbox, EmailChannel]:
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@em-in.example.com",
            account_name=f"EmIn{suffix}",
            user_full_name=f"Em In Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    result = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="Support",
            channel_type="email",
            channel_params={
                "email": inbox_email,
                "imap_enabled": imap_enabled,
                "imap_address": _greenmail.GREENMAIL_IMAP_HOST,
                "imap_port": _greenmail.GREENMAIL_IMAP_PORT,
                "imap_login": inbox_email,
                "imap_password": "ignored",
                "imap_enable_ssl": False,
            },
        ),
    ).perform()
    assert isinstance(result.channel, EmailChannel)
    return result.inbox, result.channel


def _build_mail(
    *,
    sender: str,
    sender_name: str | None,
    to: str,
    subject: str,
    body: str,
    message_id: str | None = None,
    in_reply_to: str | None = None,
    references: str | None = None,
) -> EmailMessage:
    mail = EmailMessage()
    if sender_name:
        mail["From"] = f"{sender_name} <{sender}>"
    else:
        mail["From"] = sender
    mail["To"] = to
    mail["Subject"] = subject
    if message_id:
        mail["Message-ID"] = (
            message_id if message_id.startswith("<") else f"<{message_id}>"
        )
    if in_reply_to:
        mail["In-Reply-To"] = (
            in_reply_to if in_reply_to.startswith("<") else f"<{in_reply_to}>"
        )
    if references:
        mail["References"] = references
    mail.set_content(body)
    return mail


# ---------------------------------------------------------------------------
# process_inbound_email — pure ingest unit (no IMAP)
# ---------------------------------------------------------------------------
async def test_process_creates_contact_conversation_and_message(db_session):
    inbox, channel = await _seed_email_inbox(db_session)

    mail = _build_mail(
        sender="alice@external.example.com",
        sender_name="Alice",
        to="support@example.com",
        subject="My account is locked",
        body="Please help me regain access.",
        message_id="external-1@client.example.com",
    )
    msg = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=mail
    )
    assert msg is not None
    assert msg.message_type == MESSAGE_TYPE_INCOMING
    assert msg.content.strip() == "Please help me regain access."
    assert msg.source_id == "external-1@client.example.com"
    # content_attributes carries the email metadata so the outbound
    # mailer can reference it on a reply.
    email_meta = (msg.content_attributes or {}).get("email", {})
    assert email_meta.get("message_id") == "external-1@client.example.com"

    # Contact was minted with the from-address as email.
    contact = (
        await db_session.exec(
            select(Contact).where(Contact.email == "alice@external.example.com")
        )
    ).first()
    assert contact is not None
    assert contact.name == "Alice"

    # Conversation tagged with the subject line via additional_attributes.
    conv = await db_session.get(Conversation, msg.conversation_id)
    assert conv is not None
    assert (conv.additional_attributes or {}).get("mail_subject") == "My account is locked"


async def test_process_threads_reply_under_existing_conversation(db_session):
    """A reply whose ``In-Reply-To`` matches a stamped message-id lands
    on the SAME conversation as the original."""
    inbox, channel = await _seed_email_inbox(db_session, suffix="-thread")

    # First mail: starts a conversation.
    first = _build_mail(
        sender="alice@external.example.com",
        sender_name="Alice",
        to="support@example.com",
        subject="Help!",
        body="please",
        message_id="root-1@client.example.com",
    )
    first_msg = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=first
    )
    assert first_msg is not None

    # Second mail: a reply (In-Reply-To = the first's Message-ID).
    reply = _build_mail(
        sender="alice@external.example.com",
        sender_name="Alice",
        to="support@example.com",
        subject="Re: Help!",
        body="any update?",
        message_id="reply-1@client.example.com",
        in_reply_to="root-1@client.example.com",
        references="<root-1@client.example.com>",
    )
    reply_msg = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=reply
    )
    assert reply_msg is not None
    assert reply_msg.conversation_id == first_msg.conversation_id


LONG_ID = "AM0PR04MB4321A1B2C3D4E5F60718293A4B5C6@AM0PR04MB4321.eurprd04.prod.outlook.com"


@pytest.mark.parametrize(
    "references",
    [
        f"\r\n <otro@client.example.com>\r\n\t<{LONG_ID}>",
        f" <{LONG_ID[:52]}\r\n {LONG_ID[52:]}>",
        # As our replies carried it until 2026-12-28, and the customer's mail
        # program copies it back.
        " =?utf-8?q?=3CAM0PR04MB4321A1B2C3D4E5F60718293A4B5C6=40AM0PR04MB?=\r\n"
        " =?utf-8?q?4321=2Eeurprd04=2Eprod=2Eoutlook=2Ecom=3E?=",
    ],
    ids=["folded", "cut in two", "encoded"],
)
async def test_process_threads_a_reply_by_a_long_identifier(db_session, references):
    inbox, channel = await _seed_email_inbox(db_session, suffix="-long")
    first = await process_inbound_email(
        db_session,
        channel=channel,
        inbox=inbox,
        mail=_build_mail(
            sender="alice@external.example.com",
            sender_name="Alice",
            to="support@example.com",
            subject="Help!",
            body="please",
            message_id=LONG_ID,
        ),
    )
    assert first is not None and first.source_id == LONG_ID

    reply = await process_inbound_email(
        db_session,
        channel=channel,
        inbox=inbox,
        mail=_parse_email_bytes(
            "From: alice@external.example.com\r\n"
            "Message-ID: <reply-long@client.example.com>\r\n"
            f"References:{references}\r\n\r\nany update?".encode()
        ),
    )
    assert reply is not None
    assert reply.conversation_id == first.conversation_id


async def test_process_skips_duplicate_message_id(db_session):
    """Same Message-ID twice → the second insert is dropped (idempotent
    ingest). Mirrors ``Message.find_by(source_id:)`` short-circuit."""
    inbox, channel = await _seed_email_inbox(db_session, suffix="-dup")
    mail = _build_mail(
        sender="bob@external.example.com",
        sender_name="Bob",
        to="support@example.com",
        subject="hello",
        body="hi",
        message_id="dup-1@client.example.com",
    )
    first = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=mail
    )
    second = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=mail
    )
    assert first is not None
    assert second is None
    # Only one message row exists.
    rows = list(
        (
            await db_session.exec(
                select(Message).where(Message.source_id == "dup-1@client.example.com")
            )
        ).all()
    )
    assert len(rows) == 1


async def test_process_skips_when_from_unparseable(db_session):
    inbox, channel = await _seed_email_inbox(db_session, suffix="-nofrom")
    mail = EmailMessage()
    mail["Subject"] = "no from header"
    mail.set_content("orphan")
    msg = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=mail
    )
    assert msg is None


async def test_process_reuses_existing_contact_by_email(db_session):
    """A second mail from the same address reuses the contact +
    contact_inbox — the source_id stays the email address."""
    inbox, channel = await _seed_email_inbox(db_session, suffix="-reuse")
    for n in range(2):
        await process_inbound_email(
            db_session,
            channel=channel,
            inbox=inbox,
            mail=_build_mail(
                sender="carol@external.example.com",
                sender_name="Carol",
                to="support@example.com",
                subject=f"hi-{n}",
                body=f"msg-{n}",
                message_id=f"unique-{n}@client.example.com",
            ),
        )
    contacts = list(
        (
            await db_session.exec(
                select(Contact).where(
                    Contact.email == "carol@external.example.com"
                )
            )
        ).all()
    )
    assert len(contacts) == 1
    cis = list(
        (
            await db_session.exec(
                select(ContactInbox).where(
                    ContactInbox.contact_id == contacts[0].id,
                    ContactInbox.inbox_id == inbox.id,
                )
            )
        ).all()
    )
    assert len(cis) == 1


# ---------------------------------------------------------------------------
# fetch_inbox_once — IMAP transport via Greenmail
# ---------------------------------------------------------------------------
async def test_fetch_pulls_unseen_messages_via_imap(db_session):
    inbox, channel = await _seed_email_inbox(db_session, suffix="-imap")

    # Drop a mail into Greenmail addressed to the inbox via SMTP.
    mail = EmailMessage()
    mail["From"] = "Diane <diane@external.example.com>"
    mail["To"] = "support@example.com"
    mail["Subject"] = "imap roundtrip"
    mail["Message-ID"] = "<imap-1@client.example.com>"
    mail.set_content("delivered via imap")
    await aiosmtplib.send(
        mail,
        hostname=_greenmail.GREENMAIL_SMTP_HOST,
        port=_greenmail.GREENMAIL_SMTP_PORT,
    )

    ingested = await fetch_inbox_once(
        db_session, channel=channel, inbox=inbox
    )
    assert ingested == 1

    msg = (
        await db_session.exec(
            select(Message).where(Message.source_id == "imap-1@client.example.com")
        )
    ).first()
    assert msg is not None
    assert msg.message_type == MESSAGE_TYPE_INCOMING
    assert "delivered via imap" in (msg.content or "")


async def test_fetch_marks_seen_so_second_run_is_noop(db_session):
    inbox, channel = await _seed_email_inbox(db_session, suffix="-seen")

    mail = EmailMessage()
    mail["From"] = "eve@external.example.com"
    mail["To"] = "support@example.com"
    mail["Subject"] = "once"
    mail["Message-ID"] = "<once-1@client.example.com>"
    mail.set_content("seen-flag check")
    await aiosmtplib.send(
        mail,
        hostname=_greenmail.GREENMAIL_SMTP_HOST,
        port=_greenmail.GREENMAIL_SMTP_PORT,
    )

    first = await fetch_inbox_once(
        db_session, channel=channel, inbox=inbox
    )
    second = await fetch_inbox_once(
        db_session, channel=channel, inbox=inbox
    )
    assert first == 1
    assert second == 0


async def test_fetch_short_circuits_when_imap_disabled(db_session):
    inbox, channel = await _seed_email_inbox(
        db_session, suffix="-noimap", imap_enabled=False
    )
    n = await fetch_inbox_once(db_session, channel=channel, inbox=inbox)
    assert n == 0


async def test_a_brand_new_contact_inbox_does_not_break_the_ingest(db_session):
    """The bug that lost the first real test email.

    ``ContactInbox.inbox`` is selectin-loaded, but that only applies to
    rows a query returned. On one just created in this session the
    attribute is unloaded, and reading it asks SQLAlchemy to emit IO
    lazily — MissingGreenlet under async, which took the whole message
    down and left it marked read on the server.
    """
    from app.domains.contacts.service import ContactInboxBuilder
    from app.domains.conversations.service import (
        ConversationBuilderParams,
        create_conversation,
    )

    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="admin@newci.example.com",
            account_name="NewCI Inc",
            user_full_name="Admin NewCI",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    result = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="Soporte",
            channel_type="email",
            channel_params={"email": "soporte@newci.example.com"},
        ),
    ).perform()

    contact = Contact(account_id=owner.account.id, name="Quien escribe")
    db_session.add(contact)
    await db_session.flush()

    # Fresh, never queried back — the state the ingest path produces.
    contact_inbox = await ContactInboxBuilder(
        session=db_session,
        contact=contact,
        inbox=result.inbox,
        source_id="quien@escribe.com",
    ).perform()

    conversation = await create_conversation(
        db_session,
        contact_inbox=contact_inbox,
        params=ConversationBuilderParams(),
    )
    assert conversation.inbox_id == result.inbox.id


async def test_an_ingested_email_is_announced_over_the_cable(
    db_session, monkeypatch
):
    """Otherwise it lands in the database and no browser is told.

    The presenter is sync, so any attribute it reads that needs IO raises
    MissingGreenlet. The listener refreshed only ``attachments``, leaving
    the timestamps — which carry a server-side onupdate and are expired by
    the post-create callbacks — unloaded. The broadcast died there and a
    new conversation only appeared on a manual reload.
    """
    from app.domains.conversations import listeners as listeners_mod

    seen: list[str] = []

    async def _capture(self, account_id, tokens, event_name, payload):
        # Reading the payload matters: it is built by the sync presenter,
        # which is exactly where this failed.
        seen.append(f"{event_name}:{payload['id']}")

    monkeypatch.setattr(
        listeners_mod.ActionCableListener, "_broadcast", _capture
    )

    inbox, channel = await _seed_email_inbox(db_session, suffix="-cable")
    mail = _build_mail(
        sender="quien@escribe.example.com",
        sender_name="Quien Escribe",
        to="support@example.com",
        subject="Consulta",
        body="Hola, una pregunta.",
        message_id="cable-1@client.example.com",
    )
    msg = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=mail
    )

    assert msg is not None
    assert any(
        entry == f"message.created:{msg.id}" for entry in seen
    ), f"no se anuncio el mensaje: {seen}"


async def test_an_ingested_email_keeps_the_headers_a_reader_needs(db_session):
    """Only the message-id was kept before.

    That is enough to thread and not enough to display: an email view has
    to show who it was addressed to, who else got a copy, and what it was
    about, and none of that survived the ingest.
    """
    inbox, channel = await _seed_email_inbox(db_session, suffix="-hdrs")
    mail = _build_mail(
        sender="alice@external.example.com",
        sender_name="Alice Waters",
        to="support@example.com",
        subject="No puedo entrar a mi cuenta",
        body="Me da error al iniciar sesion.",
        message_id="hdrs-1@client.example.com",
    )
    mail["Cc"] = "jefe@external.example.com, otro@external.example.com"

    msg = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=mail
    )
    assert msg is not None

    meta = msg.content_attributes["email"]
    assert meta["subject"] == "No puedo entrar a mi cuenta"
    assert meta["from"] == "alice@external.example.com"
    assert meta["from_name"] == "Alice Waters"
    assert meta["to"] == ["support@example.com"]
    # Several on one header is routine, and re-parsing RFC-2822 in the UI
    # would get it wrong on the first name containing a comma.
    assert meta["cc"] == [
        "jefe@external.example.com",
        "otro@external.example.com",
    ]
    assert meta["message_id"] == "hdrs-1@client.example.com"


async def test_encoded_line_breaks_come_in_as_spaces(db_session):
    """In a name, Python refused the whole ``From`` or ``To`` and the mail
    never came in. In the subject it was saved as it was, and the replies to
    it never left."""
    inbox, channel = await _seed_email_inbox(db_session, suffix="-breaks")
    mail = _parse_email_bytes(
        b"From: =?utf-8?q?L=C3=B3pez=2C=0D=0AAna?= <Ana@external.example.com>\r\n"
        b"To: =?utf-8?q?Soporte=0A?= <support@example.com>, jefe@example.com\r\n"
        b"Subject: =?utf-8?q?Hola=0D=0Achau?=\r\n"
        b"Message-ID: <breaks@external.example.com>\r\n\r\nCuerpo"
    )
    msg = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=mail
    )
    assert msg is not None
    meta = msg.content_attributes["email"]
    assert meta["subject"] == "Hola chau"
    assert (meta["from_name"], meta["from"]) == ("López, Ana", "ana@external.example.com")
    assert meta["to"] == ["support@example.com", "jefe@example.com"]
    conv = await db_session.get(Conversation, msg.conversation_id)
    assert conv.additional_attributes["mail_subject"] == "Hola chau"
    assert conv.contact.name == "López, Ana"


async def test_an_email_without_a_subject_says_so_rather_than_lying(db_session):
    inbox, channel = await _seed_email_inbox(db_session, suffix="-nosubj")
    mail = _build_mail(
        sender="alice@external.example.com",
        sender_name="Alice",
        to="support@example.com",
        subject="",
        body="Sin asunto.",
        message_id="nosubj-1@client.example.com",
    )
    msg = await process_inbound_email(
        db_session, channel=channel, inbox=inbox, mail=mail
    )
    assert msg.content_attributes["email"]["subject"] is None


# ---------------------------------------------------------------------------
# fetch_imap_inboxes_task — from the mail server to the panel, as it runs
# ---------------------------------------------------------------------------
@pytest.fixture
def poll(db_session, monkeypatch):
    """One round of the mail cron; gives back the events the panel got.

    Every round has a session of its own, like the worker's. ``db_session``
    still holds what the previous mail loaded, and with it the reply that no
    panel heard about looked fine.
    """
    from app.domains.conversations import listeners as listeners_mod

    told: list[tuple[str, dict[str, Any]]] = []

    class _Recorder:
        async def publish(self, _channels, event, data) -> int:
            told.append((event, data))
            return 1

    async def _broadcaster():
        return _Recorder()

    monkeypatch.setattr(listeners_mod, "get_broadcaster", _broadcaster)

    async def _poll() -> list[tuple[str, dict[str, Any]]]:
        await db_session.commit()
        told.clear()
        factory = async_sessionmaker(
            bind=await db_session.connection(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
            join_transaction_mode="create_savepoint",
        )
        await fetch_imap_inboxes_task({"session_factory": factory})
        await listeners_mod.wait_for_pending_broadcasts()
        return list(told)

    return _poll


async def _arrives(*headers: str, body: str) -> None:
    """A mail exactly as the customer's program wrote it."""
    await aiosmtplib.send(
        "\r\n".join(("From: Ana <ana@external.example.com>", *headers, "", body)).encode(),
        sender="ana@external.example.com",
        recipients=["support@example.com"],
        hostname=_greenmail.GREENMAIL_SMTP_HOST,
        port=_greenmail.GREENMAIL_SMTP_PORT,
    )


async def test_a_reply_reaches_the_panel_like_a_new_mail_does(db_session, poll):
    """It was saved and nobody was told: no notice, and it only showed up
    with the panel's 15 s refresh. The conversation was found through one of
    its messages, and so came without them for the unread count."""
    await _seed_email_inbox(db_session, suffix="-told")

    await _arrives("Subject: Hola", "Message-ID: <uno@external.example.com>", body="Primero")
    new = await poll()
    assert [event for event, _ in new] == ["conversation.created", "message.created"]

    await _arrives(
        "Subject: Re: Hola",
        "Message-ID: <dos@external.example.com>",
        "In-Reply-To: <uno@external.example.com>",
        body="Hay novedades?",
    )
    reply = await poll()
    assert [event for event, _ in reply] == ["message.created"]
    data = reply[0][1]
    assert data["content"].strip() == "Hay novedades?"
    assert data["conversation_id"] == new[1][1]["conversation_id"]
    # What the live notice is titled with.
    assert data["sender"]["name"] == "Ana"
    assert data["conversation"]["unread_count"] == 2


async def test_mails_whose_identifiers_start_alike_all_arrive(db_session, poll):
    """Both read ``<aviso``: the second was taken for a repeat of the first
    and never saved."""
    await _seed_email_inbox(db_session, suffix="-alike")
    await _arrives("Subject: Aviso 1", "Message-ID: <aviso:1:x@example.org>", body="Uno")
    await _arrives("Subject: Aviso 2", "Message-ID: <aviso:2:y@example.org>", body="Dos")
    messages = [data for event, data in await poll() if event == "message.created"]
    assert [m["source_id"] for m in messages] == [
        "aviso:1:x@example.org",
        "aviso:2:y@example.org",
    ]

    await _arrives(
        "Subject: Re: Aviso 2",
        "Message-ID: <sigue@example.org>",
        "References: <aviso:2:y@example.org>",
        body="Sigue",
    )
    ((_, follow_up),) = await poll()
    assert follow_up["conversation_id"] == messages[1]["conversation_id"]
