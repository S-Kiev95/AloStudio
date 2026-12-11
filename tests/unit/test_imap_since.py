"""Bounding the first poll to mail that arrived after connecting.

``SEARCH UNSEEN`` answers with a mailbox's whole unread backlog.
Connecting a real Gmail account to staging turned 114 newsletters into
114 conversations in three minutes — on a desk that has been running for
years it is thousands, each one something a person has to close.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.domains.email.imap_fetch import _fetch_unseen_uids

pytestmark = pytest.mark.unit


class _Imap:
    """Records the search criteria it was handed."""

    def __init__(self, uids: bytes = b"1 2 3"):
        self.criteria: str | None = None
        self._uids = uids

    async def search(self, criteria: str):
        self.criteria = criteria
        return SimpleNamespace(result="OK", lines=[self._uids])


async def test_an_unbounded_mailbox_searches_everything_unread():
    """Null means no bound — what every mailbox connected before had."""
    imap = _Imap()
    await _fetch_unseen_uids(imap, since=None)
    assert imap.criteria == "UNSEEN"


async def test_a_bounded_mailbox_asks_only_for_recent_mail():
    imap = _Imap()
    await _fetch_unseen_uids(imap, since=datetime(2026, 8, 18, tzinfo=UTC))
    assert imap.criteria == "UNSEEN SINCE 18-Aug-2026"


async def test_the_date_is_in_the_format_imap_understands():
    # IMAP wants dd-Mon-yyyy with an English month; a locale-formatted
    # date is rejected by the server, which would read as "no new mail".
    imap = _Imap()
    await _fetch_unseen_uids(imap, since=datetime(2026, 1, 5, tzinfo=UTC))
    assert imap.criteria == "UNSEEN SINCE 05-Jan-2026"


async def test_it_still_returns_the_uids():
    imap = _Imap(b"7 8")
    uids = await _fetch_unseen_uids(imap, since=datetime(2026, 8, 18, tzinfo=UTC))
    assert uids == [b"7", b"8"]


class _FetchImap:
    """Records the FETCH command it was handed."""

    def __init__(self):
        self.command: str | None = None

    async def fetch(self, uid: str, command: str):
        self.command = command
        return SimpleNamespace(result="NO", lines=[])


async def test_downloading_a_message_does_not_mark_it_read():
    """RFC822 sets the Seen flag as a side effect.

    A message that then failed to process was already invisible to the
    next SEARCH UNSEEN, so the retry this module promises never happened —
    an inbound email that hit an error was lost with nothing to find it
    by. That is exactly what swallowed the first real test email.
    """
    from app.domains.email.imap_fetch import _fetch_one

    imap = _FetchImap()
    await _fetch_one(imap, b"7")
    assert "PEEK" in (imap.command or "")
    assert "RFC822" not in (imap.command or "")


class _SlowImap:
    """A server that stops answering SEARCH, as Gmail now and then does."""

    def __init__(self):
        self.logged_out = False

    async def search(self, criteria: str):
        raise TimeoutError

    async def logout(self):
        self.logged_out = True


async def test_a_server_that_stops_answering_is_tried_again_next_poll(monkeypatch):
    """A timeout mid-session is logged and the poll returns, like a failed
    connect: the unread mail stays unread for the next one. Before, it went
    up to the worker as an error (GlitchTip) on every slow SEARCH."""
    from app.domains.email import imap_fetch
    from app.domains.inboxes.models import CHANNEL_TYPE_EMAIL

    imap = _SlowImap()

    async def connect(channel):
        return imap

    monkeypatch.setattr(imap_fetch, "_connect_and_select", connect)
    channel = SimpleNamespace(
        id=1,
        imap_enabled=True,
        imap_address="imap.example.com",
        imap_port=993,
        imap_login="desk",
        imap_fetch_since=None,
    )
    inbox = SimpleNamespace(channel_type=CHANNEL_TYPE_EMAIL)
    assert await imap_fetch.fetch_inbox_once(None, channel=channel, inbox=inbox) == 0
    assert imap.logged_out


async def test_a_connect_timeout_is_retried_once(monkeypatch) -> None:
    """Gmail drops a connect now and then; one retry hides it."""
    from types import SimpleNamespace

    from app.domains.email import imap_fetch

    calls = []

    async def flaky(channel):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError
        return "imap"

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(imap_fetch, "_connect_and_select", flaky)
    monkeypatch.setattr(imap_fetch.asyncio, "sleep", no_wait)
    channel = SimpleNamespace(id=1)

    assert await imap_fetch._connect_with_retry(channel) == "imap"
    assert len(calls) == 2


async def test_a_login_error_is_not_retried(monkeypatch) -> None:
    from types import SimpleNamespace

    from app.domains.email import imap_fetch

    calls = []

    async def bad_login(channel):
        calls.append(1)
        raise RuntimeError("IMAP login failed")

    monkeypatch.setattr(imap_fetch, "_connect_and_select", bad_login)

    assert await imap_fetch._connect_with_retry(SimpleNamespace(id=1)) is None
    assert len(calls) == 1
