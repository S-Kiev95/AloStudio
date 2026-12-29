"""``drain``: what the app, the voice server and the worker wait for when
they shut down."""

from __future__ import annotations

import asyncio

import pytest

from app.core import after_commit

pytestmark = pytest.mark.unit


async def test_drain_ends_when_all_of_it_is_already_done(monkeypatch):
    """Done, but the loop has yet to take it off the list. ``gather`` came
    back at once and never let it: the process spun instead of ending."""

    class Listed(set):
        looks = 0

        def __len__(self) -> int:
            self.looks += 1
            assert self.looks < 10, "it spins"
            return super().__len__()

    running = Listed()
    monkeypatch.setattr(after_commit, "_running", running)

    async def quick() -> None:
        return None

    task = asyncio.create_task(quick())
    running.add(task)
    task.add_done_callback(running.discard)
    await asyncio.sleep(0)
    assert task.done() and task in running

    await after_commit.drain()
    assert not running
