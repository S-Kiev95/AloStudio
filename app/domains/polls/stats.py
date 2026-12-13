"""Statistics of a poll (F20), by period and source
(:mod:`app.domains.campaigns.survey_stats`).

A poll goes out in a chat (``content_attributes["whatsapp_poll"]``) or in a
campaign's template (``template_params["poll_id"]``). Each contact has one
answer, the last one they gave, counted by its option's position.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.campaigns import survey_stats as stats
from app.domains.conversations.models import Message
from app.domains.polls.models import Poll, PollAnswer
from app.domains.polls.service import POLL_KEY, present_poll

# The key of the poll's only question in the statistics.
ANSWER_KEY = "answer"


async def _answers(session: AsyncSession, poll: Poll) -> list[stats.Answer]:
    options = [str(o) for o in poll.options or []]
    rows = (
        await session.exec(
            select(PollAnswer.contact_id, PollAnswer.answered_at, PollAnswer.option_index).where(
                PollAnswer.poll_id == poll.id
            )
        )
    ).all()
    return [
        stats.Answer(
            contact_id=contact_id,
            at=at,
            values={ANSWER_KEY: options[index] if 0 <= index < len(options) else None},
        )
        for contact_id, at, index in rows
    ]


async def poll_stats(
    session: AsyncSession, poll: Poll, filters: stats.Filters, locale: str
) -> dict[str, Any]:
    """Who got the poll and who answered, how fast, when, from which source
    and what, in the period: everything :mod:`survey_stats` counts, plus the
    rows of the breakdown table in ``locale``."""
    sends = await stats.sends_of(
        session,
        account_id=poll.account_id,
        since=poll.created_at,
        match=or_(
            Message.content_attributes[POLL_KEY]["poll_id"].astext == str(poll.id),
            Message.additional_attributes["template_params"]["poll_id"].astext == str(poll.id),
        ),
    )
    answers = await _answers(session, poll)
    labels = await stats.campaign_labels(session, poll.account_id, sends)
    body, in_period = stats.overview(sends=sends, answers=answers, filters=filters, labels=labels)
    question = {
        "key": ANSWER_KEY,
        "label": poll.question,
        "type": "choice",
        "options": list(poll.options or []),
        "required": True,
    }
    body["questions"] = [
        stats.question_summary(question, [a.values.get(ANSWER_KEY) for a in in_period])
    ]
    body["breakdown"] = stats.breakdown_rows(body, locale)
    return {"poll": present_poll(poll, len(answers)), **body}


__all__ = ["ANSWER_KEY", "poll_stats"]
