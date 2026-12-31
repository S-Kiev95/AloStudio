"""Runs the flows (F25, PLAN.flujos.md).

What a message does to them is decided as it is saved
(:func:`on_message_created`): it starts one, goes on with the one that was
waiting for it, or ends it. The blocks run afterwards in a worker
(:func:`advance`), one at a time and each in a transaction that also saves
where the flow is. So a worker that dies never sends a message twice, and
somebody of the team who writes meanwhile stops it before the next block.

A run follows one path at a time, to its end: every button gets its answer, in
the order they were tapped. A wait doesn't hold the others back, and goes on
whatever they tap.

Both lock the conversation first and the run after it: whoever writes a
message already holds the conversation.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, update
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import release_connection
from app.core.errors import ChatwootHTTPException
from app.core.i18n import DEFAULT_LOCALE, t
from app.core.words import fold, says_any
from app.domains.ai_agent import service as ai
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.conversations.activities import create_activity_message
from app.domains.conversations.models import (
    CONTENT_TYPE_VOICE_CALL,
    MESSAGE_TYPE_INCOMING,
    MESSAGE_TYPE_OUTGOING,
    SENDER_TYPE_USER,
    Conversation,
    Message,
)
from app.domains.flows import graph as g
from app.domains.flows import messages
from app.domains.flows.models import (
    ACTIVE,
    ENDED,
    FAILED,
    FINISHED,
    OPT_OUT,
    OTHER,
    PERSON,
    REPLACED,
    RUNNING,
    SLEEPING,
    STEPS,
    WAITING,
    WINDOW,
    Flow,
    FlowRun,
    FlowStep,
    FlowVersion,
)
from app.domains.inboxes.models import CHANNEL_TYPE_INSTAGRAM, Inbox, InstagramChannel

log = logging.getLogger(__name__)

# How long a worker has a run before another one can take it.
LEASE = timedelta(minutes=5)
# Blocks in a row without the customer answering.
MAX_STEPS = 50
# Somebody of the team wrote this recently: the conversation is theirs.
TEAM_QUIET = timedelta(hours=24)
# How many times in 24 h the same person starts the same flow. The one for
# any message, once: it would answer each of them. The others, a few: enough
# for a person, and two machines that answer each other stop.
STARTS_A_DAY = {g.ON_ANY_MESSAGE: 1}
STARTS_A_DAY_BY_WORD = 5
# A button tapped twice in a row is one tap.
DOUBLE_TAP = timedelta(minutes=1)

# The answer to something else: never the start of a flow.
_ANSWERS = ("poll_answer", "form_response", "whatsapp_order", "call_permission")


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# What a message does
# ---------------------------------------------------------------------------
async def on_message_created(
    session: AsyncSession, message: Message, *, opted_out: bool = False
) -> bool:
    """True when a flow takes the customer's message, so the AI doesn't
    answer it. ``opted_out``: it was a «BAJA», already answered."""
    theirs = by_the_team(message)
    if (
        message.private
        or message.conversation_id is None
        or message.content_type == CONTENT_TYPE_VOICE_CALL
        or not (theirs or message.message_type == MESSAGE_TYPE_INCOMING)
    ):
        return False
    # A savepoint: a failure in here never loses the message.
    async with session.begin_nested():
        if theirs or opted_out:
            run = await active_run(session, message.conversation_id)
            if run is not None:
                await end(session, run, PERSON if theirs else OPT_OUT)
            return False
        return await _take(session, message)


async def _take(session: AsyncSession, message: Message) -> bool:
    conversation = await session.get(Conversation, message.conversation_id)
    if conversation is None:
        return False
    run = await active_run(session, message.conversation_id)
    free = await is_free(session, conversation)
    if free:
        answered = await _answered(session, conversation, message, run)
        if answered is not None:
            return await _go_on(session, conversation, message, run, *answered)
    if run is not None:
        _they_wrote(run)
        if run.status != RUNNING:
            await _rest(session, run, OTHER)
        if run.status == ENDED:
            run = None
    if not free:
        return False
    version = await _starts(session, conversation, message, busy=run is not None)
    if version is None:
        return False
    if run is not None:
        await end(session, run, REPLACED)
    start, now = g.start_of(version.graph), _now()
    assert start is not None  # Published with one.
    started = FlowRun(
        account_id=conversation.account_id,
        flow_id=version.flow_id,
        version_id=version.id,
        contact_id=conversation.contact_id,
        conversation_id=conversation.id,
        status=RUNNING,
        resume_at=now,
    )
    _put(started, start["id"], g.NEXT, now, unanswered=message.id)
    await _queue(session, started)
    return True


def by_the_team(message: Any) -> bool:
    """Somebody answered the customer, in the panel or in the network's own
    app. Not an automation, nor what was scheduled for later."""
    own, more = message.content_attributes or {}, message.additional_attributes or {}
    if (
        message.message_type != MESSAGE_TYPE_OUTGOING
        or message.private
        or message.content_type == CONTENT_TYPE_VOICE_CALL
    ):
        return False
    if message.sender_type == SENDER_TYPE_USER:
        return not (
            own.get("automation_rule_id")
            or own.get("scheduled_message_id")
            or more.get("campaign_id")
        )
    return (
        message.sender_type is None
        and bool(own.get("external_echo"))
        and not (own.get("automation") or own.get("call_permission_request"))
    )


async def team_wrote(
    session: AsyncSession,
    conversation_id: int,
    *,
    since: datetime | None = None,
    after: int | None = None,
) -> bool:
    """Whether somebody of the team wrote ``since`` then, or ``after`` that
    message."""
    stmt = select(  # type: ignore[call-overload]
        Message.message_type,
        Message.private,
        Message.content_type,
        Message.sender_type,
        Message.content_attributes,
        Message.additional_attributes,
    ).where(
        Message.conversation_id == conversation_id,
        Message.message_type == MESSAGE_TYPE_OUTGOING,
        col(Message.private).is_(False),
    )
    if since is not None:
        stmt = stmt.where(col(Message.created_at) >= since)
    if after is not None:
        stmt = stmt.where(col(Message.id) > after)
    return any(by_the_team(row) for row in (await session.exec(stmt)).all())


async def is_free(session: AsyncSession, conversation: Conversation) -> bool:
    """Not somebody else's to answer: a blocked contact's, an outside AI's
    (``set_ai_mode``), or Meta's agent's."""
    from app.domains.whatsapp.business_agent import OWNER_AI_AGENT, thread_owner

    contact = await session.get(Contact, conversation.contact_id)
    return not (
        contact is None
        or contact.blocked
        or conversation.ai_mode
        or thread_owner(conversation) == OWNER_AI_AGENT
    )


# -- going on ---------------------------------------------------------------
async def _answered(
    session: AsyncSession, conversation: Conversation, message: Message, run: FlowRun | None
) -> tuple[FlowStep, str] | None:
    """The flow's message this one answers, and the exit it takes: a tap, the
    title of a button written out or, when nothing was asked, anything."""
    tapped = g.read_payload(
        ((message.content_attributes or {}).get("postback") or {}).get("payload")
    )
    if tapped is not None:
        step = await session.get(FlowStep, tapped[0])
        if step is None or not await _still_good(session, conversation, step, tapped[1]):
            return None
        return step, tapped[1]
    if run is None or run.node_id is None:
        return None
    node = g.find(await graph_of(session, run), run.node_id)
    if node is None:
        return None
    port = g.typed(node, message.content or "") if g.answers(node) else g.NEXT
    if port is None:
        return None
    asked = (
        await session.exec(
            select(FlowStep)
            .where(FlowStep.run_id == run.id, FlowStep.node_id == node["id"])
            .where(col(FlowStep.parent_id).is_(None))
            .order_by(col(FlowStep.id).desc())
            .limit(1)
        )
    ).first()
    return None if asked is None else (asked, port)


async def _still_good(
    session: AsyncSession, conversation: Conversation, step: FlowStep, port: str
) -> bool:
    """A button of this account's, in a message to this person, of a flow
    that is still on and that nobody of the team answered after."""
    if step.account_id != conversation.account_id or step.parent_id is not None:
        return False
    run = await session.get(FlowRun, step.run_id)
    flow = None if run is None else await session.get(Flow, run.flow_id)
    if run is None or flow is None or flow.status != ACTIVE:
        return False
    node = g.find(await graph_of(session, run), step.node_id)
    return (
        run.contact_id in (None, conversation.contact_id)
        and node is not None
        and port in g.ports(node)
        and not (
            step.message_id is not None
            and await team_wrote(session, conversation.id, after=step.message_id)  # type: ignore[arg-type]
        )
    )


async def _go_on(
    session: AsyncSession,
    conversation: Conversation,
    message: Message,
    active: FlowRun | None,
    step: FlowStep,
    port: str,
) -> bool:
    """The flow takes that exit, after the ones it already had to follow. If
    it had ended, from there."""
    run = await locked(session, step.run_id)
    if run is None:
        return False
    just_did = (
        await session.exec(
            select(FlowStep.id).where(
                FlowStep.parent_id == step.id,
                FlowStep.port == port,
                col(FlowStep.created_at) > _now() - DOUBLE_TAP,
            )
        )
    ).first()
    if just_did is not None:
        return True
    if active is not None and active.id != run.id:
        await end(session, active, REPLACED)
    if run.status == ENDED:
        run.pending = []  # What it had left ended with it.
    session.add(
        FlowStep(
            account_id=run.account_id,
            run_id=step.run_id,
            node_id=step.node_id,
            port=port,
            message_id=message.id,
            parent_id=step.id,
        )
    )
    run.contact_id, run.conversation_id = conversation.contact_id, conversation.id
    _they_wrote(run)
    _put(run, step.node_id, port, _now(), unanswered=message.id)
    run.steps = 0
    if run.status != RUNNING:  # Else whoever has it gets to this one too.
        run.status, run.reason, run.resume_at = RUNNING, None, _now()
    await _queue(session, run)
    return True


# -- starting ---------------------------------------------------------------
async def live_versions(session: AsyncSession, inbox_id: int) -> list[tuple[Flow, FlowVersion]]:
    """The inbox's flows that are on, each with what it does today. Oldest
    first."""
    rows = await session.exec(
        select(Flow, FlowVersion)
        .join(FlowVersion, (Flow.id == FlowVersion.flow_id) & (Flow.version == FlowVersion.number))  # type: ignore[arg-type]
        .where(Flow.inbox_id == inbox_id, Flow.status == ACTIVE)
        .order_by(col(Flow.id))
    )
    return list(rows.all())


async def _starts(
    session: AsyncSession, conversation: Conversation, message: Message, *, busy: bool
) -> FlowVersion | None:
    """The flow this message starts: the one for its words, else the one for
    a first message, else the one for any. With another under way
    (``busy``), only the words, that ask for something else."""
    if any(key in (message.content_attributes or {}) for key in _ANSWERS):
        return None
    by_start: dict[str, FlowVersion] = {}
    for _, version in await live_versions(session, conversation.inbox_id):
        data = (g.start_of(version.graph) or {}).get("data") or {}
        if data.get("on") != g.ON_KEYWORD or says_any(data["words"], message.content or ""):
            by_start.setdefault(str(data.get("on")), version)
    if busy or not await _is_first(session, conversation, message, by_start):
        by_start.pop(g.ON_FIRST_MESSAGE, None)
    if busy:
        by_start.pop(g.ON_ANY_MESSAGE, None)
    found = [
        (on, by_start[on])
        for on in (g.ON_KEYWORD, g.ON_FIRST_MESSAGE, g.ON_ANY_MESSAGE)
        if on in by_start
    ]
    if not found or await team_wrote(session, conversation.id, since=_now() - TEAM_QUIET):  # type: ignore[arg-type]
        return None
    for on, version in found:
        starts = (
            await session.exec(
                select(func.count(col(FlowRun.id))).where(
                    FlowRun.flow_id == version.flow_id,
                    FlowRun.contact_id == conversation.contact_id,
                    col(FlowRun.created_at) > _now() - timedelta(hours=24),
                )
            )
        ).one()
        if starts < STARTS_A_DAY.get(on, STARTS_A_DAY_BY_WORD):
            return version
    return None


async def _is_first(
    session: AsyncSession, conversation: Conversation, message: Message, wanted: dict[str, Any]
) -> bool:
    """Whether the contact never wrote to this inbox before."""
    if g.ON_FIRST_MESSAGE not in wanted:
        return False
    earlier = (
        await session.exec(
            select(Message.id)
            .join(Conversation, col(Conversation.id) == Message.conversation_id)
            .where(
                Conversation.contact_id == conversation.contact_id,
                Message.inbox_id == conversation.inbox_id,
                Message.message_type == MESSAGE_TYPE_INCOMING,
                Message.id != message.id,
            )
            .limit(1)
        )
    ).first()
    return earlier is None


# -- the run ----------------------------------------------------------------
async def graph_of(session: AsyncSession, run: FlowRun) -> dict[str, Any]:
    version = await session.get(FlowVersion, run.version_id)
    assert version is not None  # Deleted, it would have taken the run along.
    return version.graph


async def locked(session: AsyncSession, run_id: int) -> FlowRun | None:
    return (
        await session.exec(
            select(FlowRun)
            .where(FlowRun.id == run_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).first()


async def active_run(session: AsyncSession, conversation_id: int) -> FlowRun | None:
    return (
        await session.exec(
            select(FlowRun)
            .where(FlowRun.conversation_id == conversation_id, FlowRun.status != ENDED)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).first()


async def end(session: AsyncSession, run: FlowRun, reason: str) -> None:
    """Flushed on its own: the conversation is free for another run."""
    run.status, run.reason, run.resume_at = ENDED, reason, None
    session.add(run)
    await session.flush()


async def _queue(session: AsyncSession, run: FlowRun) -> None:
    from app.workers.flows import enqueue_after_commit

    session.add(run)
    await session.flush()
    enqueue_after_commit(session, run.id)  # type: ignore[arg-type]


# -- what it has left to do -------------------------------------------------
def _at(path: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(path["at"])


def _is_due(run: FlowRun) -> bool:
    return bool(run.pending) and _at(run.pending[0]) <= _now()


def _put(
    run: FlowRun,
    node_id: str,
    port: str,
    at: datetime,
    *,
    unanswered: int | None = None,
    unless_they_write: bool = False,
) -> None:
    """Follow that exit, from ``at`` on. If it already had to (the same wait,
    that they got to again), only the new one counts."""
    others = [each for each in run.pending if (each["node"], each["port"]) != (node_id, port)]
    path = {
        "node": node_id,
        "port": port,
        "at": at.isoformat(),
        "unanswered": unanswered,
        "unless_they_write": unless_they_write,
    }
    run.pending = sorted([*others, path], key=_at)


def _they_wrote(run: FlowRun) -> None:
    """The question is over, and so are the waits that end if they write."""
    run.node_id = None
    run.pending = [each for each in run.pending if not each["unless_they_write"]]


async def _for_the_ai(session: AsyncSession, paths: list[dict[str, Any]]) -> None:
    """These ended without a word: the AI answers what the customer wrote,
    like a message that just came in."""
    unanswered = [path["unanswered"] for path in paths if path["unanswered"]]
    message = await session.get(Message, max(unanswered)) if unanswered else None
    if message is not None:
        # Somebody of the team can have taken it since the last block read it.
        await session.get(Conversation, message.conversation_id, populate_existing=True)
        await ai.on_message_created(session, message)


async def _rest(session: AsyncSession, run: FlowRun, reason: str = FINISHED) -> None:
    """Nothing to do for now: it waits for an answer, for the time of what
    is pending, or for both. Without either, it ends."""
    if run.node_id is None and not run.pending:
        return await end(session, run, reason)
    run.status = SLEEPING if run.node_id is None else WAITING
    run.resume_at = _at(run.pending[0]) if run.pending else None
    session.add(run)
    await session.flush()


# ---------------------------------------------------------------------------
# Running it
# ---------------------------------------------------------------------------
async def due(session: AsyncSession, limit: int) -> list[int]:
    """The runs whose time came, or whose worker died."""
    rows = await session.exec(
        select(FlowRun.id)
        .where(col(FlowRun.resume_at) <= _now())
        .order_by(col(FlowRun.resume_at))
        .limit(limit)
    )
    return [run_id for run_id in rows.all() if run_id is not None]


async def advance(session: AsyncSession, run_id: int) -> None:
    """Run the flow until it waits, sleeps or ends. Nothing happens when it
    isn't its turn, or another worker has it."""
    lease: datetime | None = _now() + LEASE
    taken = await session.exec(
        update(FlowRun)
        .where(col(FlowRun.id) == run_id, col(FlowRun.resume_at) <= _now())
        .values(status=RUNNING, resume_at=lease)
        .returning(col(FlowRun.id))
        .execution_options(synchronize_session=False)
    )
    if taken.first() is None:
        lease = None
    await session.commit()
    while lease is not None:
        lease = await _block(session, run_id, lease)


async def let_go(session: AsyncSession, run_id: int) -> None:
    """Its worker stops half way: another one can take it already."""
    await session.exec(
        update(FlowRun)
        .where(col(FlowRun.id) == run_id, col(FlowRun.status) == RUNNING)
        .values(resume_at=_now())
        .execution_options(synchronize_session=False)
    )
    await session.commit()


async def give_up(session: AsyncSession, run_id: int) -> None:
    """It crashed: the flow ends there."""
    run = await _hold(session, run_id)
    if run is not None and run.status != ENDED:
        await _finish(session, run, FAILED)
    await session.commit()


async def _hold(
    session: AsyncSession, run_id: int, lease: datetime | None = None
) -> FlowRun | None:
    """The run as it is now, held with its conversation for this
    transaction. With a ``lease``, only if it still is this worker's."""
    await session.exec(
        select(Conversation.id)
        .join(FlowRun, col(FlowRun.conversation_id) == Conversation.id)
        .where(FlowRun.id == run_id)
        .with_for_update(of=Conversation)
    )
    run = await locked(session, run_id)
    return None if run is None or (lease is not None and run.resume_at != lease) else run


async def _conversation(session: AsyncSession, run: FlowRun) -> Conversation:
    """As it is now. It brings along all it is related to, some fifty
    queries: only for the blocks that need it."""
    return (
        await session.exec(
            select(Conversation)
            .where(Conversation.id == run.conversation_id)
            .execution_options(populate_existing=True)
        )
    ).one()


async def _block(session: AsyncSession, run_id: int, lease: datetime) -> datetime | None:
    """One block. The lease to go on with; None when there is nothing else
    to do for now."""
    run = await _hold(session, run_id, lease)
    if run is None:
        await session.commit()
        return None
    if not _is_due(run):
        return await _save(session, run)
    graph, path = await graph_of(session, run), run.pending[0]
    node = g.find(graph, g.after(graph, path["node"], path["port"]))
    if node is None:  # That path ends here.
        run.pending = run.pending[1:]
        await _for_the_ai(session, [path])
        return await _save(session, run)
    if run.steps >= MAX_STEPS:
        return await _finish(session, run, STEPS)
    run.steps += 1
    session.add(run)
    await session.flush()
    if node["kind"] == g.MESSAGE:
        return await _say(session, run, graph, node)

    port, data, unanswered = g.NEXT, node["data"], path["unanswered"]
    if node["kind"] == g.CONDITION:
        conversation = await _conversation(session, run)
        if data["test"] == g.TEST_FOLLOWS:
            # Nobody waits for the conversation while Instagram answers.
            follows = await _follows(session, conversation)
            run = await _hold(session, run_id, lease)
            if run is None:
                await session.commit()
                return None
        else:
            follows = await _holds(session, conversation, data)
        port = g.YES if follows else g.NO
    elif node["kind"] == g.ACTION:
        await _act(session, await _conversation(session, run), data)
    session.add(
        FlowStep(
            account_id=run.account_id,
            run_id=run_id,
            node_id=node["id"],
            port=port if node["kind"] == g.CONDITION else None,
        )
    )
    # By what it is: a tap can have changed the list while Instagram answered.
    run.pending = [each for each in run.pending if each != path]
    if node["kind"] == g.WAIT and g.after(graph, node["id"], port) is not None:
        if await _on_their_own(session, run):
            await _for_the_ai(session, [path])
            unanswered = None
        until, stops = _now() + timedelta(minutes=data["minutes"]), data["stop_if_writes"]
        _put(run, node["id"], port, until, unanswered=unanswered, unless_they_write=stops)
    else:
        _put(run, node["id"], port, _at(path), unanswered=unanswered)
    return await _save(session, run)


async def _save(session: AsyncSession, run: FlowRun) -> datetime | None:
    """The lease to go on with, if there is something to do already."""
    lease = _now() + LEASE if _is_due(run) else None
    if lease is None:
        await _rest(session, run)
    else:
        run.resume_at = lease
        session.add(run)
    await session.commit()
    return lease


async def _on_their_own(session: AsyncSession, run: FlowRun) -> bool:
    """The last thing here is what they wrote after a comment's message
    without buttons. It went on with the flow, but nobody had asked them
    anything: it still needs an answer."""
    last = (
        await session.exec(
            select(FlowStep.parent_id, FlowStep.port)
            .where(FlowStep.run_id == run.id, col(FlowStep.message_id).is_not(None))
            .order_by(col(FlowStep.id).desc())
            .limit(1)
        )
    ).first()
    return last is not None and last[0] is not None and last[1] == g.NEXT


async def _finish(session: AsyncSession, run: FlowRun, reason: str) -> datetime | None:
    """The end of all of it, so no lease."""
    await end(session, run, reason)
    if reason != WINDOW:  # Past it nothing goes out.
        await _for_the_ai(session, run.pending)
    await session.commit()
    return None


async def _tell(session: AsyncSession, conversation: Conversation, key: str, flow: Flow) -> None:
    await create_activity_message(
        session, conversation=conversation, content=t(DEFAULT_LOCALE, key, name=flow.name)
    )


# -- a message --------------------------------------------------------------
async def _say(
    session: AsyncSession, run: FlowRun, graph: dict[str, Any], node: dict[str, Any]
) -> datetime | None:
    from app.domains.conversations.service import (
        create_message,
        finish_sends,
        whatsapp_window_closes_at,
    )

    conversation, flow = await _conversation(session, run), await session.get(Flow, run.flow_id)
    assert flow is not None
    if not await is_free(session, conversation):
        return await _finish(session, run, OTHER)
    closes = await whatsapp_window_closes_at(session, conversation)  # Instagram's is the same.
    if closes is None or closes <= _now():
        await _tell(session, conversation, "flows.activity.window", flow)
        return await _finish(session, run, WINDOW)
    said_before = (
        await session.exec(
            select(FlowStep.id).where(
                FlowStep.run_id == run.id,
                col(FlowStep.parent_id).is_(None),
                col(FlowStep.message_id).is_not(None),
            )
        )
    ).first()
    step = FlowStep(account_id=run.account_id, run_id=run.id, node_id=node["id"])
    session.add(step)
    await session.flush()
    try:
        async with session.begin_nested():
            message = await create_message(
                session,
                conversation=conversation,
                params=messages.params(
                    node,
                    network(conversation.inbox),
                    step_id=step.id,  # type: ignore[arg-type]
                    locale=graph["locale"],
                    notice=graph["notice"] and said_before is None,
                    more={"flow": {"id": flow.id, "name": flow.name}},
                ),
                user_id=None,
            )
    except ChatwootHTTPException as exc:
        log.warning("flows.message_refused run=%s node=%s err=%s", run.id, node["id"], exc.detail)
        await session.refresh(conversation)
        await _tell(session, conversation, "flows.activity.failed", flow)
        return await _finish(session, run, FAILED)
    step.message_id = message.id
    session.add(step)
    path, run.pending = run.pending[0], run.pending[1:]
    if g.answers(node):
        run.node_id = node["id"]
    else:
        run.node_id = None
        _put(run, node["id"], g.NEXT, _at(path))
    lease, run_id = _now() + LEASE, run.id
    run.resume_at = lease
    session.add(run)
    await session.flush()
    # It goes out now, once saved, and nothing else runs until it did.
    failed = await finish_sends(session)
    if failed:
        # The message says why, in the conversation. They got nothing, so
        # what they wrote still needs an answer.
        now = await _hold(session, run_id)  # type: ignore[arg-type]
        if now is not None and now.status != ENDED:
            now.pending = [path, *now.pending]
            return await _finish(session, now, FAILED)
    await session.commit()
    return None if failed else lease


def network(inbox: Inbox | None) -> str:
    is_instagram = inbox is not None and inbox.channel_type == CHANNEL_TYPE_INSTAGRAM
    return g.INSTAGRAM if is_instagram else g.WHATSAPP


# -- a condition ------------------------------------------------------------
async def _holds(session: AsyncSession, conversation: Conversation, data: dict[str, Any]) -> bool:
    if data["test"] == g.TEST_LABEL:
        labels = (conversation.cached_label_list or "").split(",")
        return fold(data["value"]) in [fold(label.strip()) for label in labels]
    if data["test"] == g.TEST_STAGE:
        from app.domains.lifecycle.service import contact_stage

        info = await contact_stage(
            session, account_id=conversation.account_id, contact_id=conversation.contact_id
        )
        return bool((info["stage"] or {}).get("key") == data["value"])
    if data["test"] == g.TEST_WORDS:
        last = (
            await session.exec(
                select(Message.content)
                .where(
                    Message.conversation_id == conversation.id,
                    Message.message_type == MESSAGE_TYPE_INCOMING,
                )
                .order_by(col(Message.id).desc())
                .limit(1)
            )
        ).first()
        return says_any(data["words"], last or "")
    # Whether it is open. Without a schedule, always.
    from app.domains.working_hours.service import list_for_inbox, open_at

    inbox = conversation.inbox
    if inbox is None or not inbox.working_hours_enabled:
        return True
    rows = await list_for_inbox(session, inbox_id=inbox.id)  # type: ignore[arg-type]
    return open_at(rows=rows, timezone_name=inbox.timezone, moment=_now())


async def _follows(session: AsyncSession, conversation: Conversation) -> bool:
    """Whether they follow the account. Instagram says it once the person
    wrote or tapped a button; when it doesn't, no."""
    from app.domains.instagram.graph import fetch_follows, graph_host
    from app.domains.instagram.publishing_service import _graph_host_for_channel

    inbox = conversation.inbox
    channel = (
        await session.get(InstagramChannel, inbox.channel_id)
        if network(inbox) == g.INSTAGRAM and inbox is not None
        else None
    )
    igsid = (
        await session.exec(
            select(ContactInbox.source_id).where(
                ContactInbox.contact_id == conversation.contact_id,
                ContactInbox.inbox_id == conversation.inbox_id,
            )
        )
    ).first()
    if channel is None or not igsid:
        return False
    host = await _graph_host_for_channel(session, channel)
    await release_connection(session)
    with graph_host(host):
        return await fetch_follows(user_id=igsid, access_token=channel.access_token)


# -- an action --------------------------------------------------------------
# What automations already do the same way.
_LIKE_AUTOMATIONS = {
    g.DO_ADD_LABEL: "add_label",
    g.DO_REMOVE_LABEL: "remove_label",
    g.DO_ASSIGN_AGENT: "assign_agent",
    g.DO_ASSIGN_TEAM: "assign_team",
    g.DO_PRIVATE_NOTE: "add_private_note",
}


async def _act(session: AsyncSession, conversation: Conversation, data: dict[str, Any]) -> None:
    """One that can't be done (its label was deleted, say) doesn't leave the
    customer half way: the flow goes on."""
    try:
        async with session.begin_nested():
            await _do(session, conversation, data["do"], data["value"])
    except Exception:
        log.exception("flows.action_failed do=%s", data["do"])
        await session.refresh(conversation)


async def _do(session: AsyncSession, conversation: Conversation, do: str, value: Any) -> None:
    from app.domains.automation.actions import ActionExecutor
    from app.domains.lifecycle.service import set_stage

    if do in _LIKE_AUTOMATIONS:
        await ActionExecutor(session, conversation=conversation).execute(
            [{"action_name": _LIKE_AUTOMATIONS[do], "action_params": [value]}]
        )
        if do == g.DO_ASSIGN_TEAM:
            await ai.release_ai_hold(session, conversation)
    elif do == g.DO_SET_STAGE:
        contact = await session.get(Contact, conversation.contact_id)
        assert contact is not None
        await set_stage(
            session,
            account_id=conversation.account_id,
            contact=contact,
            stage_key=value,
            user=None,
            conversation=conversation,
        )
    elif do == g.DO_OPPORTUNITY:
        await _open_opportunity(session, conversation, value)
    elif do == g.DO_HAND_TO_AI:
        bot = await ai.assignable_bot(session, conversation)
        if bot is not None:
            await ai.assign_to_ai(session, conversation, bot_id=bot.id, user_name=None)  # type: ignore[arg-type]


async def _open_opportunity(session: AsyncSession, conversation: Conversation, title: str) -> None:
    """One at a time in each conversation: going through the flow again isn't
    another sale."""
    from app.domains.crm.models import CrmOpportunity
    from app.domains.crm.service import save_opportunity

    already = (
        await session.exec(
            select(CrmOpportunity.id).where(
                CrmOpportunity.conversation_id == conversation.id,
                col(CrmOpportunity.closed_at).is_(None),
            )
        )
    ).first()
    contact = await session.get(Contact, conversation.contact_id)
    if already is not None or contact is None:
        return
    name = title or contact.name or contact.phone_number or f"#{conversation.display_id}"
    await save_opportunity(
        session,
        account_id=conversation.account_id,
        opportunity=None,
        payload={
            "title": name[:255],
            "contact_id": contact.id,
            "conversation_id": conversation.id,
        },
    )


__all__ = [
    "TEAM_QUIET",
    "active_run",
    "advance",
    "by_the_team",
    "due",
    "end",
    "give_up",
    "graph_of",
    "is_free",
    "let_go",
    "live_versions",
    "locked",
    "network",
    "on_message_created",
    "team_wrote",
]
