"""ARQ tasks that send the automatic answers to Instagram comments
(:mod:`app.domains.instagram.comment_queue`).

Separate from the webhook so Meta gets its 200 at once: it repeats the ones
that take long.
"""

from __future__ import annotations

from functools import partial
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.after_commit import AfterCommit
from app.workers.due import enqueue, run_due, sessions

_answers = AfterCommit("instagram_autoreplies", partial(enqueue, "send_comment_answer_task"))


def enqueue_after_commit(session: AsyncSession, send_id: int) -> None:
    """Send it when this session's transaction commits: a worker that starts
    before that doesn't find it."""
    _answers.add(session, send_id)


async def send_comment_answer_task(ctx: dict[str, Any], send_id: int) -> None:
    from app.domains.instagram import comment_queue

    async with sessions(ctx)() as session:
        await comment_queue.deliver(session, send_id)


async def send_due_comment_answers_task(ctx: dict[str, Any]) -> int:
    from app.domains.instagram import comment_queue

    return await run_due(ctx, comment_queue.due, send_comment_answer_task)


__all__ = ["enqueue_after_commit", "send_comment_answer_task", "send_due_comment_answers_task"]
