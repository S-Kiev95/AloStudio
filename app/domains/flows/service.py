"""Creating, publishing, pausing and deleting flows (F25).

A draft can hold anything. :func:`to_fix` says what keeps it from being
published: the rules of the graph, and what depends on the account (a stage
somebody deleted, another flow with the same word).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Any

from sqlalchemy import func, update
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.core.i18n import user_locale
from app.core.storage import belongs_to, stored_key
from app.core.words import fold
from app.domains.ai_agent.gate import inbox_ai_bot, is_live
from app.domains.automation.actions import can_be_assigned
from app.domains.flows import comments, engine
from app.domains.flows import graph as g
from app.domains.flows.models import (
    ACTIVE,
    ENDED,
    PAUSED,
    STOPPED,
    Flow,
    FlowRun,
    FlowStep,
    FlowVersion,
)
from app.domains.inboxes.models import (
    CHANNEL_TYPE_INSTAGRAM,
    CHANNEL_TYPE_WHATSAPP,
    WHATSAPP_PROVIDER_CLOUD,
    Inbox,
    WhatsappChannel,
)
from app.domains.lifecycle.models import LifecycleSettings
from app.domains.lifecycle.service import stages_of
from app.domains.teams.models import Team
from app.domains.users.models import User

NAME_MAX = 120
# Every message of the inbox reads its flows. This is room for 200 blocks of
# a long text each.
SIZE_MAX = 300_000


def _refuse(code: str, message: str, status: int = 422, **more: Any) -> ChatwootHTTPException:
    """``code`` is for the panel, that says it in the user's language."""
    detail = {"code": code, "message": message, **more}
    return ChatwootHTTPException(status_code=status, detail=detail)


# ---------------------------------------------------------------------------
# Reading them
# ---------------------------------------------------------------------------
async def get_flow(
    session: AsyncSession, account_id: int, flow_id: int, *, lock: bool = False
) -> Flow:
    stmt = select(Flow).where(Flow.id == flow_id, Flow.account_id == account_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    flow = (await session.exec(stmt)).first()
    if flow is None:
        raise ChatwootHTTPException(status_code=404, detail={"message": "Ese flujo no existe."})
    return flow


async def _live(session: AsyncSession, flow: Flow) -> FlowVersion | None:
    return (
        await session.exec(
            select(FlowVersion).where(
                FlowVersion.flow_id == flow.id, FlowVersion.number == flow.version
            )
        )
    ).first()


async def list_flows(
    session: AsyncSession, account_id: int, flow_id: int | None = None
) -> list[dict[str, Any]]:
    """The account's, or that one: the last one touched first, with what
    starts it for customers (or would, if it was never published), how many
    times it was started and in how many of them they chose something."""
    runs = select(func.count(col(FlowRun.id).distinct())).where(FlowRun.flow_id == Flow.id)
    chose = runs.join(FlowStep, col(FlowStep.run_id) == FlowRun.id).where(
        col(FlowStep.parent_id).is_not(None), FlowStep.port != g.NEXT
    )
    stmt = (
        select(Flow, FlowVersion.graph, runs.scalar_subquery(), chose.scalar_subquery())
        .outerjoin(
            FlowVersion,
            (col(FlowVersion.flow_id) == Flow.id) & (col(FlowVersion.number) == Flow.version),
        )
        .where(Flow.account_id == account_id)
        .order_by(col(Flow.updated_at).desc(), col(Flow.id).desc())
    )
    if flow_id is not None:
        stmt = stmt.where(Flow.id == flow_id)
    return [
        {
            "id": flow.id,
            "name": flow.name,
            "status": flow.status,
            "inbox_id": flow.inbox_id,
            "version": flow.version,
            # Something in the draft isn't published yet.
            "changed": flow.draft != published,
            "start": (g.start_of(published or flow.draft) or {}).get("data"),
            "started": started,
            "answered": answered,
            "created_at": flow.created_at.isoformat(),
            "updated_at": flow.updated_at.isoformat(),
        }
        for flow, published, started, answered in (await session.exec(stmt)).all()
    ]


async def present(session: AsyncSession, flow: Flow) -> dict[str, Any]:
    """With its draft, the ``tag`` to send with the next one, what to fix in
    it and how much its network takes (``limits``)."""
    (summary,) = await list_flows(session, flow.account_id, flow.id)
    inbox = await session.get(Inbox, flow.inbox_id) if flow.inbox_id else None
    network = None
    if inbox is not None and inbox.channel_type in (CHANNEL_TYPE_INSTAGRAM, CHANNEL_TYPE_WHATSAPP):
        network = engine.network(inbox)
    return {
        **summary,
        "draft": flow.draft,
        "tag": _tag(flow.draft),
        "to_fix": await to_fix(session, flow, flow.draft),
        "network": network,
        "limits": {
            **(asdict(g.LIMITS[network]) if network else {}),
            "notice_room": g.NOTICE_ROOM,
            "wait": g.WAIT_MAX,
        },
    }


def _tag(draft: dict[str, Any]) -> str:
    """The same for the same draft."""
    return hashlib.sha256(json.dumps(draft, sort_keys=True).encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Drawing them
# ---------------------------------------------------------------------------
async def create_flow(
    session: AsyncSession,
    account_id: int,
    user: User,
    *,
    name: str,
    inbox_id: int | None = None,
    draft: dict[str, Any] | None = None,
) -> Flow:
    blank = {"nodes": [{"id": "start", "kind": g.START}]}
    flow = Flow(
        account_id=account_id,
        name=_name(name),
        inbox_id=await _inbox_id(session, account_id, inbox_id),
        # In the language of whoever draws it, unless it says another.
        draft=_draft(draft or blank, user_locale(user)),
        user_id=user.id,
    )
    session.add(flow)
    await session.flush()
    return flow


async def update_flow(session: AsyncSession, flow: Flow, changes: dict[str, Any]) -> None:
    """``changes``: any of ``name``, ``inbox_id`` and ``draft``. Customers
    get none of it until it is published.

    ``tag``: the one of the draft this was made from. The panel saves by
    itself, so without it two people drawing the same flow would undo each
    other's work without knowing."""
    await get_flow(session, flow.account_id, flow.id, lock=True)  # type: ignore[arg-type]
    draft, again = flow.draft, False
    if changes.get("draft") is not None:
        draft = _draft(changes["draft"], flow.draft["locale"])
        # The one it already has: the panel didn't get the first answer.
        again = draft == flow.draft
    if not again:
        _not_changed(flow, changes.get("tag"))
    if "name" in changes:
        flow.name = _name(changes["name"])
    if "inbox_id" in changes and changes["inbox_id"] != flow.inbox_id:
        if flow.status == ACTIVE:
            raise _refuse("active", "Pausá el flujo para cambiarlo de canal.")
        flow.inbox_id = await _inbox_id(session, flow.account_id, changes["inbox_id"])
        flow.next_media_id = None
    flow.draft = draft
    session.add(flow)
    await session.flush()


def _not_changed(flow: Flow, tag: str | None) -> None:
    """Its draft is still the one with that ``tag``, when they say one."""
    if tag not in (None, _tag(flow.draft)):
        raise _refuse(
            "changed_elsewhere", "Alguien más cambió este flujo mientras lo editabas.", 409
        )


def _name(value: Any) -> str:
    name = str(value or "").strip()
    if not name:
        raise _refuse("no_name", "Poné un nombre.")
    if len(name) > NAME_MAX:
        raise _refuse("name_too_long", f"El nombre puede tener hasta {NAME_MAX} caracteres.")
    return name


def _draft(raw: dict[str, Any], locale: str) -> dict[str, Any]:
    draft = g.clean({"locale": locale, **raw})
    if len(json.dumps(draft)) > SIZE_MAX:
        raise _refuse("too_big", "El flujo es demasiado grande. Sacá bloques o acortá los textos.")
    return draft


async def _inbox_id(session: AsyncSession, account_id: int, inbox_id: Any) -> int | None:
    if inbox_id is None:
        return None
    inbox = await session.get(Inbox, inbox_id)
    if inbox is None or inbox.account_id != account_id:
        raise _refuse("no_inbox", "Ese canal no existe.")
    return inbox.id


# ---------------------------------------------------------------------------
# What to fix before publishing
# ---------------------------------------------------------------------------
async def to_fix(session: AsyncSession, flow: Flow, graph: dict[str, Any]) -> list[dict[str, Any]]:
    """:func:`app.domains.flows.graph.problems` and, in the same shape:

    * ``no_inbox`` and ``inbox_not_supported``, of no block;
    * ``gone``: a person, a team or a stage the account doesn't have now;
    * ``bad_image``: not a file somebody uploaded here;
    * ``no_ai`` and ``no_hours``: the inbox has no AI, or no opening hours;
    * ``taken``: ``flow``, that is on, starts the same way (with ``word``).
    """
    inbox = await session.get(Inbox, flow.inbox_id) if flow.inbox_id else None
    if inbox is None:
        return [{"node": None, "code": "no_inbox"}]
    if not await _takes_flows(session, inbox):
        return [{"node": None, "code": "inbox_not_supported"}]
    found = g.problems(graph, engine.network(inbox))
    for node in g.reachable(graph):
        code = await _missing(session, inbox, node)
        if code is not None:
            found.append({"node": node["id"], "code": code})
    return found + await _taken(session, flow, graph)


async def _takes_flows(session: AsyncSession, inbox: Inbox) -> bool:
    """Instagram, and WhatsApp by Meta's own API."""
    if inbox.channel_type == CHANNEL_TYPE_WHATSAPP:
        channel = await session.get(WhatsappChannel, inbox.channel_id)
        return channel is not None and channel.provider == WHATSAPP_PROVIDER_CLOUD
    return inbox.channel_type == CHANNEL_TYPE_INSTAGRAM


async def _missing(session: AsyncSession, inbox: Inbox, node: dict[str, Any]) -> str | None:
    """What the block names, or needs, that isn't there."""
    data = node["data"]
    if node["kind"] == g.MESSAGE and data["image"]:
        key = stored_key(data["image"])
        return None if key and belongs_to(key, inbox.account_id) else "bad_image"
    if node["kind"] not in (g.CONDITION, g.ACTION):
        return None
    what, value = data.get("do") or data.get("test"), data["value"]
    if what == g.DO_HAND_TO_AI:
        return None if is_live(await inbox_ai_bot(session, inbox.id)) else "no_ai"
    if what == g.TEST_OPEN:
        return None if inbox.working_hours_enabled else "no_hours"
    if not value:
        return None  # Already said.
    known = True
    if what in (g.DO_SET_STAGE, g.TEST_STAGE):
        settings = await session.get(LifecycleSettings, inbox.account_id)
        known = bool(settings and settings.enabled) and value in [
            stage["key"] for stage in stages_of(settings)
        ]
    elif what == g.DO_ASSIGN_AGENT:
        known = await can_be_assigned(session, inbox, value)
    elif what == g.DO_ASSIGN_TEAM:
        team = await session.get(Team, value)
        known = team is not None and team.account_id == inbox.account_id
    return None if known else "gone"


async def _taken(session: AsyncSession, flow: Flow, graph: dict[str, Any]) -> list[dict[str, Any]]:
    """The other flows of the inbox that start with the same."""
    start = g.start_of(graph)
    if start is None:
        return []
    mine, found = start["data"], []
    for other, version in await engine.live_versions(session, flow.inbox_id):  # type: ignore[arg-type]
        theirs = (g.start_of(version.graph) or start)["data"]
        if other.id == flow.id or theirs["on"] != mine["on"]:
            continue
        if mine["on"] == g.ON_COMMENT and _post(flow, mine) != _post(other, theirs):
            continue
        clash = {"node": start["id"], "code": "taken", "flow": {"id": other.id, "name": other.name}}
        by_word = mine["on"] in (g.ON_KEYWORD, g.ON_COMMENT)
        if by_word and (mine["words"] or theirs["words"]):
            already = [fold(word) for word in theirs["words"]]
            found += [{**clash, "word": w} for w in mine["words"] if fold(w) in already]
        else:
            found.append(clash)
    return found


def _post(flow: Flow, start: dict[str, Any]) -> str:
    """The one it is for. «The next» of two flows can be different posts."""
    known = flow.next_media_id if start["post"] == g.POST_NEXT else None
    return known or start["post"]


# ---------------------------------------------------------------------------
# On and off
# ---------------------------------------------------------------------------
async def _check(session: AsyncSession, flow: Flow, graph: dict[str, Any]) -> None:
    found = await to_fix(session, flow, graph)
    if found:
        raise _refuse("to_fix", "Hay cosas para corregir antes de publicar el flujo.", to_fix=found)


async def publish(session: AsyncSession, flow: Flow, user: User, tag: str | None = None) -> Flow:
    """The draft is what customers get from now on. Whoever is half way
    through finishes the one they started.

    ``tag``: the one of the draft they are looking at, so nobody publishes
    what somebody else drew without having seen it."""
    _not_changed(flow, tag)
    graph = flow.draft
    await _check(session, flow, graph)
    post = await comments.post_to_keep(session, flow, await _live(session, flow))
    flow = await get_flow(session, flow.account_id, flow.id, lock=True)  # type: ignore[arg-type]
    last = select(func.max(FlowVersion.number)).where(FlowVersion.flow_id == flow.id)
    version = FlowVersion(
        account_id=flow.account_id,
        flow_id=flow.id,
        number=((await session.exec(last)).one() or 0) + 1,
        graph=graph,
        user_id=user.id,
    )
    session.add(version)
    flow.version, flow.status, flow.next_media_id = version.number, ACTIVE, post
    session.add(flow)
    await session.flush()
    return flow


async def pause(session: AsyncSession, flow: Flow) -> None:
    """Nobody starts it, and whoever was half way through stays there."""
    if flow.status != ACTIVE:
        raise _refuse("not_active", "Ese flujo no está activo.")
    flow.status = PAUSED
    session.add(flow)
    await session.flush()
    await session.exec(
        update(FlowRun)
        .where(col(FlowRun.flow_id) == flow.id, col(FlowRun.status) != ENDED)
        .values(status=ENDED, reason=STOPPED, resume_at=None)
        .execution_options(synchronize_session=False)
    )


async def resume(session: AsyncSession, flow: Flow) -> None:
    """On again with what it had published."""
    live = await _live(session, flow)
    if flow.status != PAUSED or live is None:
        raise _refuse("not_paused", "Ese flujo no está pausado.")
    await _check(session, flow, live.graph)
    flow.status = ACTIVE
    session.add(flow)
    await session.flush()


async def delete_flow(session: AsyncSession, flow: Flow) -> None:
    """With its versions and who went through it. The messages stay."""
    await session.delete(flow)
    await session.flush()


__all__ = [
    "create_flow",
    "delete_flow",
    "get_flow",
    "list_flows",
    "pause",
    "present",
    "publish",
    "resume",
    "to_fix",
    "update_flow",
]
