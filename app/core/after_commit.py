"""Work that waits for the commit, like Rails' ``after_commit``.

A module keeps one :class:`AfterCommit` with what to run. What it adds to a
session runs once the outermost transaction commits, in order and in a task
of its own, and is dropped when that transaction, or the savepoint it was
added in, rolls back.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session
from sqlmodel.ext.asyncio.session import AsyncSession

# What every one of them has running.
_running: set[asyncio.Task[None]] = set()


async def drain() -> None:
    """Until all of it is done, and what it started too (shutdown)."""
    while _running:
        # Not ``gather``: when all of them are done it returns without letting
        # the loop take them off the list, and this would spin forever.
        await asyncio.wait(_running)


class AfterCommit:
    def __init__(self, name: str, run: Callable[[list[Any]], Coroutine[Any, Any, None]]) -> None:
        """``run`` gets the items of one commit; it must not raise."""
        self._key = f"{name}_after_commit"
        self._run = run
        self._in_flight: set[asyncio.Task[None]] = set()
        event.listen(Session, "after_soft_rollback", self._drop_rolled_back)
        event.listen(Session, "after_commit", self._start)

    def add(self, session: AsyncSession, item: Any) -> None:
        sync = session.sync_session
        transaction = sync.get_nested_transaction() or sync.get_transaction()
        sync.info.setdefault(self._key, []).append((transaction, item))

    def pending(self, session: AsyncSession) -> list[Any]:
        """What waits for this session's commit."""
        return [item for _, item in session.sync_session.info.get(self._key, [])]

    async def wait(self, session: AsyncSession | None = None) -> None:
        """Until what this session's last commit started is done; without a
        session, everything of this one still running (tests). Whoever waits
        can be cancelled (a worker that stops), and the work goes on."""
        if session is None:
            tasks = list(self._in_flight)
        else:
            task = session.sync_session.info.pop(f"{self._key}_task", None)
            tasks = [] if task is None else [task]
        if tasks:
            await asyncio.wait(tasks)

    def _drop_rolled_back(self, session: Session, previous_transaction: Any) -> None:
        pending = session.info.get(self._key)
        if pending:
            session.info[self._key] = [
                (tx, item) for tx, item in pending if not _within(tx, previous_transaction)
            ]

    def _start(self, session: Session) -> None:
        # Also raised when a savepoint is released: the outer transaction
        # may still roll back, so wait for it.
        if session.in_nested_transaction():
            return
        pending = session.info.pop(self._key, None)
        if not pending:
            return
        task = asyncio.get_running_loop().create_task(self._run([item for _, item in pending]))
        session.info[f"{self._key}_task"] = task
        for tasks in (self._in_flight, _running):
            tasks.add(task)
            task.add_done_callback(tasks.discard)


def _within(transaction: Any, closed: Any) -> bool:
    while transaction is not None:
        if transaction is closed:
            return True
        transaction = transaction.parent
    return False


__all__ = ["AfterCommit", "drain"]
