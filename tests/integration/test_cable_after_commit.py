"""The realtime events of conversations and messages go out after the commit
(audit of 2026-11-26, H1): a panel that refetches when one arrives must find
the change in the database, and an event about something rolled back must
never go out at all."""

from __future__ import annotations

from typing import Any

import pytest
from sqlmodel import text

from app.core.after_commit import drain
from app.domains.conversations import events as ev
from app.domains.conversations.listeners import (
    ActionCableListener,
    wait_for_pending_broadcasts,
)

pytestmark = pytest.mark.integration


class _Recorder:
    def __init__(self) -> None:
        self.sent: list[tuple[list[str], str, dict[str, Any]]] = []

    async def publish(self, channels: list[str], event: str, data: dict[str, Any]) -> int:
        self.sent.append((list(channels), event, data))
        return len(channels)


async def test_an_event_waits_for_the_commit(db_session):
    rec = _Recorder()
    listener = ActionCableListener(session=db_session, broadcaster=rec)  # type: ignore[arg-type]
    await db_session.exec(text("SELECT 1"))  # the request's transaction is open

    await listener._broadcast(
        account_id=1, tokens=["t1"], event_name=ev.CONVERSATION_STATUS_CHANGED, data={"id": 7}
    )
    assert rec.sent == []

    await db_session.commit()
    await wait_for_pending_broadcasts()
    assert rec.sent == [(["t1"], ev.CONVERSATION_STATUS_CHANGED, {"id": 7, "account_id": 1})]


async def test_an_event_of_a_rolled_back_change_never_goes_out(db_session):
    rec = _Recorder()
    listener = ActionCableListener(session=db_session, broadcaster=rec)  # type: ignore[arg-type]
    await db_session.exec(text("SELECT 1"))

    savepoint = await db_session.begin_nested()
    await listener._broadcast(
        account_id=1, tokens=["t1"], event_name=ev.MESSAGE_CREATED, data={"id": 1}
    )
    await savepoint.rollback()
    await listener._broadcast(
        account_id=1, tokens=["t1"], event_name=ev.CONVERSATION_UPDATED, data={"id": 7}
    )

    await db_session.commit()
    await wait_for_pending_broadcasts()
    assert [event for _, event, _ in rec.sent] == [ev.CONVERSATION_UPDATED]


async def test_an_event_raised_in_a_savepoint_waits_for_the_whole_commit(db_session):
    rec = _Recorder()
    listener = ActionCableListener(session=db_session, broadcaster=rec)  # type: ignore[arg-type]

    async with db_session.begin_nested():
        await listener._broadcast(
            account_id=1, tokens=["t1"], event_name=ev.MESSAGE_CREATED, data={"id": 1}
        )
    await wait_for_pending_broadcasts()
    assert rec.sent == []

    await db_session.commit()
    await drain()  # what a process that shuts down waits for
    assert [event for _, event, _ in rec.sent] == [ev.MESSAGE_CREATED]
