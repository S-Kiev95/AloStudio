"""A comment on Instagram that starts a flow (F25).

Instagram takes one private message for a comment, and only then says whose it
is. So the run begins with that message in the queue
(:mod:`app.domains.instagram.comment_queue`), without a contact or a
conversation. Once it goes out (:func:`went_out`) it is like any other, and
goes on when they tap a button or, if it had none, when they write.
"""

from __future__ import annotations

import logging
import random
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import release_connection
from app.core.words import says_any
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.conversations.models import Conversation, Message
from app.domains.flows import engine, messages
from app.domains.flows import graph as g
from app.domains.flows.models import (
    FAILED,
    FINISHED,
    OTHER,
    PERSON,
    REPLACED,
    WAITING,
    Flow,
    FlowRun,
    FlowStep,
    FlowVersion,
)
from app.domains.inboxes.models import CHANNEL_TYPE_INSTAGRAM, Inbox, InstagramChannel
from app.domains.instagram.autoreply import stays_quiet
from app.domains.instagram.models import InstagramComment
from app.domains.instagram.post_autoreply_models import DELIVERY_DM

log = logging.getLogger(__name__)

# How many comments of the same person start the same flow in 24 h: the one
# for any comment, once; the one for a word, a few.
_A_DAY = 1
_A_DAY_BY_WORD = 5

# Posts older than a flow that waits for the next one, as (version, post):
# asked once.
_older: set[tuple[int, str]] = set()


# ---------------------------------------------------------------------------
# The comment
# ---------------------------------------------------------------------------
async def on_comment(
    session: AsyncSession,
    comment: InstagramComment,
    channel: InstagramChannel,
    *,
    original: str | None = None,
) -> bool:
    """True when a flow takes it, so the rules of its post don't answer it
    too. ``original``: the post, when the comment is on an ad made from it."""
    if stays_quiet(comment, channel.instagram_id) is not None:
        return False
    inbox_id = (
        await session.exec(
            select(Inbox.id).where(
                Inbox.channel_type == CHANNEL_TYPE_INSTAGRAM, Inbox.channel_id == channel.id
            )
        )
    ).first()
    if inbox_id is None:
        return False
    found = [
        (flow, version, start["data"])
        for flow, version in await engine.live_versions(session, inbox_id)
        if (start := g.start_of(version.graph)) and start["data"]["on"] == g.ON_COMMENT
    ]
    if not found or await _is_blocked(session, inbox_id, comment):
        return False
    await _find_next_post(
        session,
        channel,
        original or comment.ig_media_id,
        [(flow, version) for flow, version, data in found if data["post"] == g.POST_NEXT],
    )
    # A flow for that post before one for any, and one for a word before one
    # for whatever they write.
    found.sort(key=lambda each: (each[2]["post"] == g.POST_ANY, not each[2]["words"]))
    for flow, version, data in found:
        post = flow.next_media_id if data["post"] == g.POST_NEXT else data["post"]
        if (
            post in (g.POST_ANY, comment.ig_media_id, original)
            and post is not None
            and (not data["words"] or says_any(data["words"], comment.text or ""))
            and not await _enough(session, flow, comment, by_word=bool(data["words"]))
        ):
            await _start(session, comment, version)
            return True
    return False


async def _is_blocked(session: AsyncSession, inbox_id: int, comment: InstagramComment) -> bool:
    known = select(Contact.blocked).join(ContactInbox, col(ContactInbox.contact_id) == Contact.id)
    row = await session.exec(
        known.where(ContactInbox.inbox_id == inbox_id, ContactInbox.source_id == comment.from_id)
    )
    return bool(row.first())


async def _enough(
    session: AsyncSession, flow: Flow, comment: InstagramComment, *, by_word: bool
) -> bool:
    """Whether this person started it enough times today."""
    if not comment.from_id:
        return False
    times = (
        await session.exec(
            select(func.count(col(FlowRun.id)))
            .join(InstagramComment, col(InstagramComment.id) == FlowRun.comment_id)
            .where(
                FlowRun.flow_id == flow.id,
                InstagramComment.from_id == comment.from_id,
                col(FlowRun.created_at) > datetime.now(UTC) - timedelta(hours=24),
            )
        )
    ).one()
    return times >= (_A_DAY_BY_WORD if by_word else _A_DAY)


async def _start(session: AsyncSession, comment: InstagramComment, version: FlowVersion) -> None:
    from app.domains.instagram import comment_queue

    graph = version.graph
    start = g.start_of(graph)
    first = g.find(graph, g.after(graph, start["id"], g.NEXT)) if start else None
    assert first is not None  # Published with a text there.
    run = FlowRun(
        account_id=comment.account_id,
        flow_id=version.flow_id,
        version_id=version.id,
        comment_id=comment.id,
        status=WAITING,
        node_id=first["id"],
        steps=1,
    )
    session.add(run)
    await session.flush()
    step = FlowStep(account_id=run.account_id, run_id=run.id, node_id=first["id"])
    session.add(step)
    comment.auto_replied_at = datetime.now(UTC)
    session.add(comment)
    await session.flush()
    locale = graph["locale"]
    text = messages.text_of(first, locale, notice=graph["notice"])
    await comment_queue.add(
        session,
        comment,
        delivery=DELIVERY_DM,
        text=messages.without_buttons(first, text, locale),
        step_id=step.id,
    )


# ---------------------------------------------------------------------------
# «The next post»
# ---------------------------------------------------------------------------
async def _find_next_post(
    session: AsyncSession,
    channel: InstagramChannel,
    post: str,
    flows: list[tuple[Flow, FlowVersion]],
) -> None:
    """Instagram doesn't say when a post is published. So the first comment on
    one that isn't known asks for it, and for the ones before it: the flow is
    for the first that came after publishing it, commented or not."""
    waiting = [
        (flow, version)
        for flow, version in flows
        if flow.next_media_id is None and (version.id, post) not in _older
    ]
    if not waiting:
        return
    published = await _published(session, channel, post)
    for flow, version in waiting:
        flow.next_media_id = _first_after(published, version.created_at)
        session.add(flow)
        if published and flow.next_media_id is None:
            _older.add((version.id, post))  # type: ignore[arg-type]
    await session.flush()


async def post_to_keep(session: AsyncSession, flow: Flow, live: FlowVersion | None) -> str | None:
    """The one that a flow for «the next post» stays with when it is
    published again: correcting a text doesn't make it wait for another."""
    drafts = [g.start_of(graph) for graph in (flow.draft, live.graph if live else flow.draft)]
    for_next = all(start and _is_for_next(start) for start in drafts)
    if live is None or not for_next or flow.next_media_id is not None:
        return flow.next_media_id if for_next else None
    inbox = await session.get(Inbox, flow.inbox_id)
    channel = None if inbox is None else await session.get(InstagramChannel, inbox.channel_id)
    if channel is None:
        return None
    # Out already, and nobody commented it yet.
    return _first_after(await _published(session, channel), live.created_at)


def _is_for_next(start: dict[str, Any]) -> bool:
    return bool(start["data"]["on"] == g.ON_COMMENT and start["data"]["post"] == g.POST_NEXT)


async def _published(
    session: AsyncSession, channel: InstagramChannel, *posts: str
) -> list[tuple[datetime, str]]:
    """When the last posts of the account, and ``posts``, were published.
    Nothing if Instagram doesn't say: the next comment asks again."""
    from app.domains.instagram.graph import graph_host
    from app.domains.instagram.publishing_service import (
        _graph_host_for_channel,
        _parse_ig_timestamp,
    )
    from app.domains.raffles.media import MediaError, one_media, recent_media

    host = await _graph_host_for_channel(session, channel)
    await release_connection(session)
    try:
        with graph_host(host):
            found = [await one_media(channel, post) for post in posts]
            found += await recent_media(channel)
    except MediaError as exc:
        log.warning("flows.next_post_unknown channel=%s err=%s", channel.id, exc)
        return []
    times = ((_parse_ig_timestamp(media["published_at"]), media["id"]) for media in found)
    return [(at, media_id) for at, media_id in times if at is not None]


def _first_after(published: list[tuple[datetime, str]], moment: datetime) -> str | None:
    return min((each for each in published if each[0] > moment), default=(None, None))[1]


# ---------------------------------------------------------------------------
# Its message, in the queue
# ---------------------------------------------------------------------------
async def _step(session: AsyncSession, step_id: int) -> FlowStep:
    step = await session.get(FlowStep, step_id)
    assert step is not None  # Without it the queue has no row.
    return step


async def _held_back(session: AsyncSession, step: FlowStep) -> FlowRun | None:
    """Its run, while it waits for the message to go out. None once it was
    stopped, or they tapped a button before we knew that it had."""
    run = await engine.locked(session, step.run_id)
    waits = run is not None and run.status == WAITING and run.conversation_id is None
    return run if waits else None


async def first_message(session: AsyncSession, step_id: int) -> tuple[str, dict[str, Any]] | None:
    """What it says and the attributes it is kept with, buttons included.
    None when there is no need to send it any more."""
    step = await _step(session, step_id)
    run = await _held_back(session, step)
    if run is None:
        return None
    flow, graph = await session.get(Flow, run.flow_id), await engine.graph_of(session, run)
    node = g.find(graph, step.node_id)
    assert flow is not None and node is not None
    locale = graph["locale"]
    return messages.text_of(node, locale, notice=graph["notice"]), {
        **messages.attributes(node, g.INSTAGRAM, step_id=step_id, locale=locale),
        "flow": {"id": flow.id, "name": flow.name},
    }


async def public_reply(session: AsyncSession, step_id: int) -> str | None:
    """What goes under the comment, one of the ones it has."""
    run = await session.get(FlowRun, (await _step(session, step_id)).run_id)
    start = None if run is None else g.start_of(await engine.graph_of(session, run))
    replies = start["data"]["public_replies"] if start else []
    return random.choice(replies) if replies else None


async def went_out(session: AsyncSession, step_id: int, message: Message) -> None:
    """The run has a conversation now, and waits there."""
    conversation = (
        await session.exec(
            select(Conversation)
            .where(Conversation.id == message.conversation_id)
            .with_for_update(of=Conversation)
        )
    ).one()
    step = await _step(session, step_id)
    step.message_id = message.id
    session.add(step)
    run = await _held_back(session, step)
    if run is None:
        return
    graph = await engine.graph_of(session, run)
    node = g.find(graph, step.node_id)
    assert node is not None
    since = datetime.now(UTC) - engine.TEAM_QUIET
    reason: str | None = None
    if not await engine.is_free(session, conversation):
        reason = OTHER
    elif await engine.team_wrote(session, conversation.id, since=since):  # type: ignore[arg-type]
        reason = PERSON
    elif not g.answers(node) and g.after(graph, step.node_id, g.NEXT) is None:
        reason = FINISHED
    if reason is None:
        other = await engine.active_run(session, conversation.id)  # type: ignore[arg-type]
        if other is not None:
            await engine.end(session, other, REPLACED)
    run.contact_id, run.conversation_id = conversation.contact_id, conversation.id
    if reason is not None:
        await engine.end(session, run, reason)
    session.add(run)
    await session.flush()


async def gave_up(session: AsyncSession, step_id: int) -> None:
    """Instagram won't take it."""
    run = await _held_back(session, await _step(session, step_id))
    if run is not None:
        await engine.end(session, run, FAILED)


__all__ = [
    "first_message",
    "gave_up",
    "on_comment",
    "post_to_keep",
    "public_reply",
    "went_out",
]
