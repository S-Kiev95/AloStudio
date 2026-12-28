"""Integration tests for SMTP outbound on ``Channel::Email`` inboxes.

The message-create cascade queues the reply when an outgoing message
lands on an Email inbox with ``smtp_enabled``; once that commits the
worker runs :func:`deliver_email_reply`, which builds the RFC-2822
envelope + sends via SMTP + stamps the Message-ID on
``message.source_id`` so threading works on the reply. The tests play
the worker's part on the test session (:func:`_create_outbound`).

Anchors:
  reference/chatwoot/app/mailers/conversation_reply_mailer.rb
  reference/chatwoot/app/mailers/concerns/references_header_builder.rb
  app/domains/email/mailer.py

Greenmail provides the SMTP server. Tests reset its state per-test
so messages from one test never leak into another.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from email import message_from_string, policy

import aiosmtplib
import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder
from app.domains.conversations.models import (
    Conversation,
    Message,
)
from app.domains.conversations.service import (
    ConversationBuilderParams,
    MessageBuilderParams,
    create_conversation,
    create_message,
    deliver_email_reply,
)
from app.domains.email import mailer as mailer_mod
from app.domains.email.imap_fetch import fetch_inbox_once
from app.domains.inboxes.models import EmailChannel
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.main import app
from tests.integration import _greenmail

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _reset_greenmail() -> None:
    """Drop every queued mail before each test so assertions are deterministic."""
    _greenmail.reset()


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


async def _seed_email_inbox(
    db_session, *, smtp_enabled: bool = True, mailbox: str = "support@example.com"
):
    """Account + Email inbox with Greenmail SMTP + a contact w/ email."""
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="admin@em-out.example.com",
            account_name="EmOut",
            user_full_name="Em Out Admin",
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
                "email": mailbox,
                "smtp_enabled": smtp_enabled,
                "smtp_address": _greenmail.GREENMAIL_SMTP_HOST,
                "smtp_port": _greenmail.GREENMAIL_SMTP_PORT,
                "smtp_login": mailbox,
                "smtp_password": "ignored",  # auth disabled
                "smtp_enable_starttls_auto": False,
                "smtp_enable_ssl_tls": False,
            },
        ),
    ).perform()
    inbox = result.inbox
    channel = result.channel
    assert isinstance(channel, EmailChannel)

    contact = Contact(
        account_id=owner.account.id,
        email="alice@example.com",
        name="Alice",
    )
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox
    ).perform()
    return owner, inbox, channel, contact, ci


def _queued(db_session) -> list[int]:
    """Replies waiting for this session's commit to reach the worker."""
    return mailer_mod._replies.pending(db_session)


async def _create_outbound(
    db_session, *, ci, content: str, user_id: int
) -> tuple[Conversation, Message]:
    """Create a fresh conversation + outbound message via the service layer,
    then do the worker's part: send the reply it queued."""
    conv = await create_conversation(
        db_session,
        contact_inbox=ci,
        params=ConversationBuilderParams(),
    )
    msg = await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(
            content=content,
            message_type="outgoing",
        ),
        user_id=user_id,
    )
    if msg.id in _queued(db_session):
        await deliver_email_reply(db_session, message_id=msg.id)
    return conv, msg


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------
async def test_outgoing_message_sends_email_via_smtp(client, db_session):
    """An outgoing message on an Email inbox lands in Greenmail with
    sane From/To/Subject/Date headers."""
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    _conv, _msg = await _create_outbound(
        db_session, ci=ci, content="Thanks for reaching out!", user_id=owner.user.id
    )

    received = _greenmail.messages_for(contact.email)
    assert len(received) == 1, received
    raw = received[0]["mimeMessage"]
    assert "From: " in raw
    assert "support@example.com" in raw
    assert "To: " in raw
    assert "alice@example.com" in raw
    assert "Thanks for reaching out!" in raw


async def test_the_sender_is_never_the_agents_own_email(client, db_session):
    """Some have the email they sign in with as their name."""
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    owner.user.name = owner.user.email
    await _create_outbound(db_session, ci=ci, content="hi", user_id=owner.user.id)
    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    assert "From: Support <support@example.com>" in raw
    assert owner.user.email not in raw


async def test_message_id_is_stamped_on_source_id(client, db_session):
    """The Message-ID header value (without angle brackets) is written
    to ``message.source_id`` so the threading lookup hits it on the
    inbound reply."""
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    _conv, msg = await _create_outbound(
        db_session, ci=ci, content="hi", user_id=owner.user.id
    )

    await db_session.refresh(msg)
    assert msg.source_id is not None
    # Format mirrors Chatwoot:
    #   conversation/<uuid>/messages/<msg_id>@<channel-domain>
    assert "conversation/" in msg.source_id
    assert f"messages/{msg.id}@example.com" in msg.source_id

    # That same Message-ID must appear in the headers Greenmail received.
    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    assert msg.source_id in raw  # bare value sits inside <...>


async def test_in_reply_to_root_when_no_inbound(client, db_session):
    """Without an inbound message yet, In-Reply-To points at the
    synthetic per-conversation root."""
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    conv, _msg = await _create_outbound(
        db_session, ci=ci, content="agent-initiated", user_id=owner.user.id
    )

    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    # Long headers ($value > 78 chars) get folded to a continuation line
    # per RFC-2822, so we assert on the bracketed value rather than the
    # ``Header: value`` form.
    expected = f"<account/{conv.account_id}/conversation/{conv.uuid}@example.com>"
    assert expected in raw, f"\nEXPECTED:\n{expected}\n\nRAW:\n{raw}"
    # Sanity: the In-Reply-To header name is present (folded or not).
    assert "In-Reply-To:" in raw


async def test_subject_uses_default_when_no_mail_subject(
    client, db_session
):
    """Default subject is ``[#<display_id>] New messages on this conversation``."""
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    conv, _msg = await _create_outbound(
        db_session, ci=ci, content="hi", user_id=owner.user.id
    )

    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    assert f"Subject: [#{conv.display_id}] New messages on this conversation" in raw


async def test_subject_uses_re_prefix_on_reply(client, db_session):
    """When the conversation has a stored ``mail_subject`` AND there's
    already at least one message, the outbound uses ``Re: <subject>``."""
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    # Seed a conversation with a stored mail_subject + one prior message.
    conv = await create_conversation(
        db_session,
        contact_inbox=ci,
        params=ConversationBuilderParams(
            additional_attributes={"mail_subject": "Account billing question"},
        ),
    )
    # Drop a prior incoming message via direct insert so the chat count is 1
    # before the outbound lands.
    from app.domains.conversations.models import (
        CONTENT_TYPE_TEXT,
        MESSAGE_TYPE_INCOMING,
    )

    incoming = Message(
        account_id=conv.account_id,
        inbox_id=conv.inbox_id,
        conversation_id=conv.id,
        message_type=MESSAGE_TYPE_INCOMING,
        content_type=CONTENT_TYPE_TEXT,
        content="Initial mail",
        sender_type="Contact",
        sender_id=contact.id,
        private=False,
        content_attributes={
            "email": {"message_id": "external-original@client.example.com"}
        },
    )
    db_session.add(incoming)
    await db_session.flush()

    # Now post the outbound — chat count becomes 2 → Re: prefix.
    outbound = await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(
            content="Got it, looking into it.",
            message_type="outgoing",
        ),
        user_id=owner.user.id,
    )
    assert await deliver_email_reply(db_session, message_id=outbound.id) == "sent"

    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    assert "Subject: Re: Account billing question" in raw
    # In-Reply-To should now point at the inbound message-id (with brackets).
    # The header may fold across lines per RFC-2822; assert on value only.
    assert "<external-original@client.example.com>" in raw
    assert "In-Reply-To:" in raw


@pytest.mark.parametrize(
    ("where", "header", "sent"),
    [
        ("subject", "Subject", "Hola chau"),
        ("customer", "To", "Hola chau <alice@example.com>"),
        ("agent", "From", "Hola chau <support@example.com>"),
    ],
)
async def test_a_line_break_doesnt_keep_the_reply_from_leaving(
    client, db_session, where, header, sent
):
    """The customer's subject brought it encoded (``=0D=0A``) and it was
    saved so; a name can have it too. Python refuses such a header: the reply
    stayed in the panel as sent and never left."""
    broken = "Hola\r\nchau"
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    if where == "customer":
        contact.name = broken
    if where == "agent":
        owner.user.display_name = broken
    conv = await create_conversation(
        db_session,
        contact_inbox=ci,
        params=ConversationBuilderParams(
            additional_attributes={"mail_subject": broken if where == "subject" else "Consulta"}
        ),
    )
    reply = await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(content="Lo vemos", message_type="outgoing"),
        user_id=owner.user.id,
    )
    assert await deliver_email_reply(db_session, message_id=reply.id) == "sent"

    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    assert message_from_string(raw, policy=policy.default)[header] == sent


# ---------------------------------------------------------------------------
# Threading headers as they travel
# ---------------------------------------------------------------------------
# No line of 78 holds ``<account/<id>/conversation/<uuid>@<domain>>`` with
# this domain, nor an identifier of Microsoft 365 with any.
LONG_DOMAIN = "atencion.mi-empresa.example.com"
OUTLOOK_ID = "AM0PR04MB4321A1B2C3D4E5F60718293A4B5C6@AM0PR04MB4321.eurprd04.prod.outlook.com"


def _ids_as_sent(raw: str, header: str) -> list[str]:
    """What a header carried on the wire, unfolded and with nothing decoded."""
    return message_from_string(raw)[header].split()


async def test_our_long_identifier_leaves_whole(client, db_session):
    """It used to leave RFC 2047-encoded (``=?utf-8?q?=3Caccount/1…?=``),
    which no mail client reads as an identifier: the reply lost its thread."""
    owner, _, _channel, contact, ci = await _seed_email_inbox(
        db_session, mailbox=f"soporte@{LONG_DOMAIN}"
    )
    conv, msg = await _create_outbound(
        db_session, ci=ci, content="hola", user_id=owner.user.id
    )

    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    root = f"<account/{conv.account_id}/conversation/{conv.uuid}@{LONG_DOMAIN}>"
    assert _ids_as_sent(raw, "Message-ID") == [f"<{msg.source_id}>"]
    assert _ids_as_sent(raw, "In-Reply-To") == [root]
    assert _ids_as_sent(raw, "References") == [root]


async def test_a_thread_of_long_identifiers_holds_both_ways(client, db_session):
    """A customer writes from Outlook, we answer and they answer back: each
    side gets the other's identifiers whole, and it is one conversation."""
    mailbox = f"soporte@{LONG_DOMAIN}"
    owner, inbox, channel, contact, _ci = await _seed_email_inbox(
        db_session, mailbox=mailbox
    )
    channel.imap_enabled = True
    channel.imap_address = _greenmail.GREENMAIL_IMAP_HOST
    channel.imap_port = _greenmail.GREENMAIL_IMAP_PORT
    channel.imap_login = mailbox
    channel.imap_password = "ignored"
    channel.imap_enable_ssl = False

    async def _customer_writes(message_id: str, *headers: str) -> Message:
        # Outlook folds right after the header's name.
        lines = [
            f"From: {contact.email}",
            f"To: {mailbox}",
            "Subject: Consulta",
            f"Message-ID:\r\n <{message_id}>",
            *headers,
            "",
            "Hola",
        ]
        await aiosmtplib.send(
            "\r\n".join(lines).encode(),
            sender=contact.email,
            recipients=[mailbox],
            hostname=_greenmail.GREENMAIL_SMTP_HOST,
            port=_greenmail.GREENMAIL_SMTP_PORT,
        )
        assert await fetch_inbox_once(db_session, channel=channel, inbox=inbox) == 1
        return (
            await db_session.exec(select(Message).where(Message.source_id == message_id))
        ).one()

    first = await _customer_writes(OUTLOOK_ID)
    conv = await db_session.get(Conversation, first.conversation_id)
    reply = await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(content="Lo vemos", message_type="outgoing"),
        user_id=owner.user.id,
    )
    assert await deliver_email_reply(db_session, message_id=reply.id) == "sent"

    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    root = f"<account/{conv.account_id}/conversation/{conv.uuid}@{LONG_DOMAIN}>"
    ours = f"<{reply.source_id}>"
    assert _ids_as_sent(raw, "Message-ID") == [ours]
    assert _ids_as_sent(raw, "In-Reply-To") == [f"<{OUTLOOK_ID}>"]
    assert _ids_as_sent(raw, "References") == [root, f"<{OUTLOOK_ID}>"]

    second = await _customer_writes(
        f"2{OUTLOOK_ID}",
        f"In-Reply-To:\r\n {ours}",
        f"References:\r\n {root}\r\n <{OUTLOOK_ID}>\r\n {ours}",
    )
    assert second.conversation_id == conv.id


# ---------------------------------------------------------------------------
# Skip branches
# ---------------------------------------------------------------------------
async def test_skipped_when_smtp_disabled(client, db_session):
    owner, _, _channel, contact, ci = await _seed_email_inbox(
        db_session, smtp_enabled=False
    )
    await _create_outbound(
        db_session, ci=ci, content="hi", user_id=owner.user.id
    )
    assert _queued(db_session) == []
    assert _greenmail.messages_for(contact.email) == []


async def test_skipped_when_contact_has_no_email(client, db_session):
    """A contact without an email address can't be the recipient — the
    mailer logs + skips. Mirrors Rails' ``return unless to_emails.compact``."""
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    contact.email = None
    db_session.add(contact)
    await db_session.flush()

    await _create_outbound(
        db_session, ci=ci, content="hi", user_id=owner.user.id
    )
    # Greenmail saw nothing addressed to alice (the now-empty contact).
    # We assert across all queued mail to be safe.
    # (Greenmail's "messages by user" requires a known recipient; we
    #  lean on the SMTP send simply not happening — the message row
    #  has no source_id stamp.)
    msg = (await db_session.exec(select(Message))).first()
    assert msg is not None
    assert msg.source_id is None


async def test_skipped_for_private_message(client, db_session):
    """Private notes (``private=True``) are agent-only timeline entries
    — never sent as email."""
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    conv = await create_conversation(
        db_session,
        contact_inbox=ci,
        params=ConversationBuilderParams(),
    )
    msg = await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(
            content="internal note",
            message_type="outgoing",
            private=True,
        ),
        user_id=owner.user.id,
    )
    assert _queued(db_session) == []
    assert _greenmail.messages_for(contact.email) == []
    assert msg.source_id is None


# ---------------------------------------------------------------------------
# Sent by the worker, after commit (audit of 2026-11-26, H7)
# ---------------------------------------------------------------------------
async def test_the_request_only_queues_the_reply_until_it_commits(
    client, db_session, monkeypatch
):
    """Saving the reply never waits for SMTP: it is queued, handed to the
    worker once committed, and nothing is sent in between."""
    enqueued: list[int] = []

    async def _record(message_id: int) -> None:
        enqueued.append(message_id)

    monkeypatch.setattr(mailer_mod, "enqueue_email_reply", _record)
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    conv = await create_conversation(
        db_session, contact_inbox=ci, params=ConversationBuilderParams()
    )
    msg = await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(content="hola", message_type="outgoing"),
        user_id=owner.user.id,
    )
    assert _queued(db_session) == [msg.id]
    assert enqueued == []
    assert _greenmail.messages_for(contact.email) == []

    await db_session.commit()
    await mailer_mod.wait_for_pending_email_replies()
    assert enqueued == [msg.id]
    assert _queued(db_session) == []
    assert _greenmail.messages_for(contact.email) == []


async def test_a_rolled_back_reply_never_reaches_the_worker(
    client, db_session, monkeypatch
):
    enqueued: list[int] = []

    async def _record(message_id: int) -> None:
        enqueued.append(message_id)

    monkeypatch.setattr(mailer_mod, "enqueue_email_reply", _record)
    owner, _, _channel, _contact, ci = await _seed_email_inbox(db_session)
    conv = await create_conversation(
        db_session, contact_inbox=ci, params=ConversationBuilderParams()
    )
    nested = await db_session.begin_nested()
    await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(content="se deshace", message_type="outgoing"),
        user_id=owner.user.id,
    )
    await nested.rollback()
    await db_session.commit()
    await mailer_mod.wait_for_pending_email_replies()
    assert enqueued == []


async def test_a_reply_is_sent_once_even_if_the_worker_runs_twice(
    client, db_session
):
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    _conv, msg = await _create_outbound(
        db_session, ci=ci, content="una vez", user_id=owner.user.id
    )
    assert await deliver_email_reply(db_session, message_id=msg.id) == "skipped"
    assert len(_greenmail.messages_for(contact.email)) == 1


async def test_a_reply_deleted_before_the_worker_runs_is_not_sent(
    client, db_session
):
    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    conv = await create_conversation(
        db_session, contact_inbox=ci, params=ConversationBuilderParams()
    )
    msg = await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(content="me arrepentí", message_type="outgoing"),
        user_id=owner.user.id,
    )
    msg.content_attributes = {**(msg.content_attributes or {}), "deleted": True}
    db_session.add(msg)
    await db_session.flush()
    assert await deliver_email_reply(db_session, message_id=msg.id) == "skipped"
    assert _greenmail.messages_for(contact.email) == []


@pytest.mark.parametrize(("job_try", "retries"), [(1, True), (2, True), (3, False)])
async def test_the_worker_retries_a_reply_the_server_failed(
    monkeypatch, job_try, retries
):
    """A refused or unreachable server gets two more tries, 30 s and 2 min
    apart; a skipped reply (nothing to send) is never retried."""
    from arq.worker import Retry
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.core.config import get_settings
    from app.domains.conversations import service as service_mod

    async def _failed(_session, *, message_id: int) -> str:
        return "failed"

    monkeypatch.setattr(service_mod, "deliver_email_reply", _failed)
    engine = create_async_engine(get_settings().database_url)
    try:
        ctx = {"engine": engine, "job_try": job_try}
        if retries:
            with pytest.raises(Retry) as exc:
                await mailer_mod.send_email_reply_task(ctx, 42)
            assert exc.value.defer_score == (30 if job_try == 1 else 120) * 1000
        else:
            result = await mailer_mod.send_email_reply_task(ctx, 42)
            assert result == {"message_id": 42, "outcome": "failed"}
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Attachments
# ---------------------------------------------------------------------------
async def test_the_reply_is_a_readable_multipart(client, db_session):
    """Text and HTML both present, and in the order clients expect.

    ``add_alternative`` appends, and a client renders the last part it
    understands — so the HTML has to come after the text or everyone sees
    plain text with a signature they cannot style.
    """
    import email as email_mod

    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    await _create_outbound(
        db_session, ci=ci, content="Con formato", user_id=owner.user.id
    )

    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    parsed = email_mod.message_from_string(raw)
    subtypes = [p.get_content_type() for p in parsed.walk()]
    assert "text/plain" in subtypes
    assert "text/html" in subtypes
    assert subtypes.index("text/plain") < subtypes.index("text/html")


async def test_an_attached_file_reaches_the_recipient(
    client, db_session, monkeypatch
):
    """The whole point: what the agent attached arrives with the reply."""
    import email as email_mod

    from app.domains.email import attachments as attach_mod

    async def _fetch(_attachments):
        return [
            attach_mod.FetchedFile(
                filename="presupuesto.pdf",
                content=b"%PDF-1.4 fake",
                maintype="application",
                subtype="pdf",
            )
        ]

    monkeypatch.setattr(
        "app.domains.email.mailer.fetch_attachments", _fetch
    )

    owner, _, _channel, contact, ci = await _seed_email_inbox(db_session)
    await _create_outbound(
        db_session, ci=ci, content="Te paso el presupuesto", user_id=owner.user.id
    )

    raw = _greenmail.messages_for(contact.email)[0]["mimeMessage"]
    parsed = email_mod.message_from_string(raw)
    names = [p.get_filename() for p in parsed.walk() if p.get_filename()]
    assert names == ["presupuesto.pdf"]

    # The body must survive alongside it — attaching before the
    # alternatives would nest the HTML wrongly and hide the message.
    types = [p.get_content_type() for p in parsed.walk()]
    assert "text/plain" in types
    assert "text/html" in types
    assert "application/pdf" in types
    assert "Te paso el presupuesto" in raw
