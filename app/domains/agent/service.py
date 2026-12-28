"""The agent chat turn: an OpenAI model with the MCP tools, as the user.

A turn sends the chat history to the model and runs the tools it asks for
until it answers in text. Read tools run right away. A tool that writes
waits as a ``pending`` row until the user confirms it
(:func:`confirm_action`) or rejects it (:func:`reject_action`). Writes that
stay in the database (``TRIAL_TOOLS``) are first tried inside a savepoint
that is rolled back, so an invalid proposal goes back to the model instead
of to the user; anything that messages a customer, calls Meta or notifies
the panel is never run before the user confirms it.

The tools are the MCP server's own (same descriptions, schemas and scope
checks), run in-process as the chatting user, in their account, seeing what
their role sees in the panel (``MCPContext.user_scoped``): an administrator
the whole account, an agent the conversations of their inboxes. Tools the
panel keeps to administrators (``requires(..., panel_admin=True)``) are not
offered to agents. Next to them go the ones of other MCP servers the account
connected (``external``: Gmail).
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastmcp import FastMCP
from sqlalchemy import or_, update
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core import llm, local_llm, media_ai
from app.core.config import get_settings
from app.core.deps import AccountContext
from app.core.errors import ChatwootHTTPException
from app.core.i18n import t, user_locale
from app.domains.accounts.models import Account
from app.domains.agent.external import ExternalTool, NeedsApproval, external_tools
from app.domains.agent.models import (
    AGENT_ROLE_ASSISTANT,
    AGENT_ROLE_TOOL,
    AGENT_ROLE_USER,
    TOOL_STATUS_DONE,
    TOOL_STATUS_ERROR,
    TOOL_STATUS_INVALID,
    TOOL_STATUS_PENDING,
    TOOL_STATUS_REJECTED,
    AgentMessage,
    AgentThread,
)
from app.domains.conversations.service import finish_sends
from app.domains.usage.ai import ai_budget_reached, ai_usage
from app.mcp.context import MCPContext, bind_mcp_context, reset_mcp_context
from app.mcp.permissions import permissions_of
from app.mcp.tools.code_graph import is_code_graph_tool

log = logging.getLogger(__name__)

# The proposals with a card of their own (presenters), and the only writes
# whose whole effect stays in the database: they are tried in a savepoint
# and rolled back before reaching the user. Every other write is proposed
# as is and runs only once confirmed.
PUBLICATION_TOOLS: frozenset[str] = frozenset({"create_publication", "cancel_publication"})
TRIAL_TOOLS: frozenset[str] = PUBLICATION_TOOLS

MAX_CONTENT_LENGTH = 4000
# Model calls per turn; the last one has to answer in text.
MAX_MODEL_CALLS = 8
# Messages of context sent to the model.
HISTORY_LIMIT = 40
# A long tool result is cut for the model (the publications of a busy month).
TOOL_RESULT_LIMIT = 12_000
# How long a turn may hold its chat before another request can take it over.
BUSY_TIMEOUT = timedelta(minutes=5)
TITLE_LENGTH = 60
# OpenAI refuses a request with more tools than this.
OPENAI_MAX_TOOLS = 128
# When the user's tools don't fit in one request, the model gets these, the
# ones the chat already used or added, and FIND_TOOLS to add the rest.
FIND_TOOLS = "find_tools"
CORE_TOOLS: frozenset[str] = frozenset(
    {
        "whoami",
        "get_account_summary",
        "search_alostudio_help",
        "list_inboxes",
        "list_agents",
        "list_labels",
        "list_conversations",
        "show_conversation",
        "list_messages",
        "search_messages",
        "send_message",
        "draft_message",
        "add_private_note",
        "list_contacts",
        "show_contact",
        "search_knowledge",
        "search_knowledge_linked",
        "list_appointments",
        "list_campaigns",
        "list_surveys",
        "get_survey_stats",
        "list_publication_channels",
        "list_publications",
        "list_media",
        "create_publication",
        "cancel_publication",
        "get_publishing_analytics",
    }
)
# How many tools one find_tools call adds at most.
FIND_LIMIT = 12
# Date arguments of the tools (see :func:`_localize_dates`).
_DATE_ARGUMENTS: tuple[str, ...] = (
    "scheduled_for",
    "scheduled_at",
    "from",
    "to",
    "starts_at",
    "ends_at",
    "due_at",
)

_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")

# The language the user has the dashboard in, named for the prompt.
_LANGUAGE_NAMES = {
    "es": "español",
    "en": "inglés",
    "pt": "portugués",
    "fr": "francés",
    "de": "alemán",
    "ja": "japonés",
    "ko": "coreano",
}

class _ToolCatalog(NamedTuple):
    names: tuple[str, ...]  # sorted
    reads: frozenset[str]
    admin_only: frozenset[str]


_server: FastMCP | None = None
_catalog: _ToolCatalog | None = None


def _mcp_server() -> FastMCP:
    # Built once: the tools are plain functions; per-call state lives in
    # the context bound around each run.
    global _server
    if _server is None:
        from app.mcp.server import build_server

        _server = build_server()
    return _server


def agent_enabled() -> bool:
    """Fast works: the installation has an OpenAI key."""
    return bool(get_settings().openai_api_key)


# One assistant, two ways to answer (the «?» and the Agente menu, unified):
# Free is the help assistant on the local model (guides, does nothing, no
# cost); Fast is this agent on OpenAI (guides and does, spends).
MODE_FREE = "free"
MODE_FAST = "fast"


def fast_allowed(account: Account) -> bool:
    """Fast spends on OpenAI: an administrator of the account allows it
    (the owner's decision, 2026-11-19; the same switch the «?» had)."""
    from app.domains.help_assistant.service import fast_allowed as allowed

    return agent_enabled() and allowed(account)


def assistant_modes(account: Account) -> list[str]:
    """What this account can answer with, Fast first (the default: it
    does what is asked, Free only explains)."""
    out = []
    if fast_allowed(account):
        out.append(MODE_FAST)
    if local_llm.configured():
        out.append(MODE_FREE)
    return out


def _pick_mode(account: Account, mode: str | None) -> str:
    modes = assistant_modes(account)
    if not modes:
        raise _fast_not_allowed() if agent_enabled() else _unavailable()
    if mode is None:
        return modes[0]
    if mode not in modes:
        raise _unprocessable("Ese modo no está disponible.")
    return mode


async def _tool_catalog() -> _ToolCatalog:
    """The MCP tools by what each one declared (``requires``). One that
    declared nothing counts as a write for administrators only."""
    global _catalog
    if _catalog is None:
        names: list[str] = []
        reads: set[str] = set()
        admin_only: set[str] = set()
        for tool in await _mcp_server().list_tools(run_middleware=False):
            # F12's code graph is for external agents of the super admin,
            # not for the panel's agent chat.
            if is_code_graph_tool(tool.name):
                continue
            names.append(tool.name)
            declared = permissions_of(getattr(tool, "fn", None))
            if declared is not None and declared.reads:
                reads.add(tool.name)
            if declared is None or declared.scope == "admin" or declared.panel_admin:
                admin_only.add(tool.name)
        _catalog = _ToolCatalog(tuple(sorted(names)), frozenset(reads), frozenset(admin_only))
    return _catalog


async def allowed_tools(ctx: AccountContext) -> tuple[str, ...]:
    """What the user's role may use, sorted (a stable prefix for the
    model's prompt cache)."""
    catalog = await _tool_catalog()
    if ctx.is_administrator:
        return catalog.names
    return tuple(name for name in catalog.names if name not in catalog.admin_only)


async def is_read_tool(name: str) -> bool:
    return name in (await _tool_catalog()).reads


def _unavailable() -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=503,
        detail={
            "message": (
                "El agente no está configurado: falta la clave de OpenAI en Ajustes → Instalación."
            )
        },
    )


def _fast_not_allowed() -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=403,
        detail={
            "message": "El modo Fast lo tiene que permitir un administrador de la cuenta.",
            "code": "agent.fast_not_allowed",
        },
    )


def _no_credits(ctx: AccountContext) -> ChatwootHTTPException:
    """The account reached its AI cap: trying again won't help, but Free
    (no cost) still answers. 502 like a model failure: the panel knows the
    message was saved."""
    locale = user_locale(ctx.user)
    parts = [t(locale, "agent.fast.no_credits")]
    if MODE_FREE in assistant_modes(ctx.account):
        parts.append(t(locale, "agent.fast.free_hint"))
    return ChatwootHTTPException(status_code=502, detail={"message": " ".join(parts)})


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def _not_pending() -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=409, detail={"message": "Esa acción ya no está pendiente."}
    )


def _clean_content(content: str) -> str:
    text = content.strip()
    if not text:
        raise _unprocessable("Escribí un mensaje.")
    if len(text) > MAX_CONTENT_LENGTH:
        raise _unprocessable(f"El mensaje no puede pasar de {MAX_CONTENT_LENGTH} caracteres.")
    return text


def _zone_name(timezone: str | None) -> str:
    if not timezone:
        return "UTC"
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise _unprocessable("La zona horaria no es válida.") from exc
    return timezone


def _title(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= TITLE_LENGTH else f"{line[: TITLE_LENGTH - 1]}…"


# ---------------------------------------------------------------------------
# Threads
# ---------------------------------------------------------------------------
async def list_threads(session: AsyncSession, ctx: AccountContext) -> list[AgentThread]:
    return list(
        (
            await session.exec(
                select(AgentThread)
                .where(
                    AgentThread.account_id == ctx.account.id,
                    AgentThread.user_id == ctx.user.id,
                )
                .order_by(AgentThread.updated_at.desc(), AgentThread.id.desc())  # type: ignore[attr-defined, union-attr]
            )
        ).all()
    )


async def get_thread(session: AsyncSession, ctx: AccountContext, thread_id: int) -> AgentThread:
    """The user's own chat, or 404 (another user's chat does not exist)."""
    thread = (
        await session.exec(
            select(AgentThread).where(
                AgentThread.id == thread_id,
                AgentThread.account_id == ctx.account.id,
                AgentThread.user_id == ctx.user.id,
            )
        )
    ).first()
    if thread is None:
        raise ChatwootHTTPException(status_code=404, detail={"message": "No se encontró el chat."})
    return thread


async def thread_messages(session: AsyncSession, thread_id: int) -> list[AgentMessage]:
    return list(
        (
            await session.exec(
                select(AgentMessage)
                .where(AgentMessage.thread_id == thread_id)
                .order_by(AgentMessage.id)  # type: ignore[arg-type]
            )
        ).all()
    )


async def pending_thread_ids(session: AsyncSession, thread_ids: list[int]) -> set[int]:
    if not thread_ids:
        return set()
    rows = (
        await session.exec(
            select(AgentMessage.thread_id).where(
                AgentMessage.thread_id.in_(thread_ids),  # type: ignore[attr-defined]
                AgentMessage.status == TOOL_STATUS_PENDING,
            )
        )
    ).all()
    return set(rows)


async def pending_row(session: AsyncSession, thread_id: int) -> AgentMessage | None:
    return (
        await session.exec(
            select(AgentMessage).where(
                AgentMessage.thread_id == thread_id,
                AgentMessage.status == TOOL_STATUS_PENDING,
            )
        )
    ).first()


async def delete_thread(session: AsyncSession, thread: AgentThread) -> None:
    await session.delete(thread)
    await session.flush()


# ---------------------------------------------------------------------------
# Turns
# ---------------------------------------------------------------------------
async def start_thread(
    session: AsyncSession,
    ctx: AccountContext,
    *,
    content: str,
    timezone: str | None,
    mode: str | None = None,
    page: str | None = None,
) -> AgentThread:
    """A new chat with its first message, answered."""
    mode = _pick_mode(ctx.account, mode)
    text = _clean_content(content)
    thread = AgentThread(
        account_id=ctx.account.id,  # type: ignore[arg-type]
        user_id=ctx.user.id,  # type: ignore[arg-type]
        title=_title(text),
        timezone=_zone_name(timezone),
        running_since=datetime.now(UTC),
    )
    session.add(thread)
    await session.flush()
    session.add(AgentMessage(thread_id=thread.id, role=AGENT_ROLE_USER, content=text))  # type: ignore[arg-type]
    await session.commit()
    try:
        await _answer(session, ctx, thread, text, mode=mode, page=page)
    except ChatwootHTTPException as exc:
        # The chat and its message are saved: say which one, so the client
        # can open it even though the model did not answer.
        if isinstance(exc.detail, dict):
            exc.detail["thread_id"] = thread.id
        raise
    finally:
        await _release(session, thread)
    return thread


async def send_message(
    session: AsyncSession,
    ctx: AccountContext,
    thread: AgentThread,
    *,
    content: str,
    timezone: str | None,
    mode: str | None = None,
    page: str | None = None,
) -> None:
    """The user's next message, answered. A proposal still waiting for
    confirmation is dropped: the user answered it with words instead."""
    mode = _pick_mode(ctx.account, mode)
    text = _clean_content(content)
    zone = _zone_name(timezone)
    await _claim(session, thread)
    try:
        pending = await pending_row(session, thread.id)  # type: ignore[arg-type]
        if pending is not None:
            _resolve_rejected(
                pending,
                "El usuario no lo confirmó y escribió un mensaje nuevo: no se hizo.",
            )
            session.add(pending)
        thread.timezone = zone
        session.add(thread)
        session.add(AgentMessage(thread_id=thread.id, role=AGENT_ROLE_USER, content=text))  # type: ignore[arg-type]
        await session.commit()
        await _answer(session, ctx, thread, text, mode=mode, page=page)
    finally:
        await _release(session, thread)


async def _answer(
    session: AsyncSession,
    ctx: AccountContext,
    thread: AgentThread,
    text: str,
    *,
    mode: str,
    page: str | None,
) -> None:
    if mode == MODE_FREE:
        await _answer_free(session, ctx, thread, text, page)
    else:
        await _run_model(session, ctx, thread, page=page)


async def _answer_free(
    session: AsyncSession, ctx: AccountContext, thread: AgentThread, text: str, page: str | None
) -> None:
    """Free: the help assistant on the local model answers how to do it;
    it can't use tools, so it never does it. Its screen goes as a link."""
    from app.domains.help_assistant import service as help_assistant

    locale = user_locale(ctx.user)
    try:
        with ai_usage(session, ctx.account.id, "agent"):
            reply = await help_assistant.ask(
                text, page=page, is_admin=ctx.is_administrator, mode=help_assistant.FREE
            )
    except ValueError as exc:
        raise ChatwootHTTPException(
            status_code=502, detail={"message": t(locale, "agent.free.failed")}
        ) from exc
    except local_llm.LocalLlmError as exc:
        log.warning("agent: free answer failed: %s", exc)
        if local_llm.hosted():
            # Every free provider (Groq, NVIDIA) was asked and none answered.
            key = "agent.free.down"
        else:
            key = "agent.free.busy" if exc.code == "timeout" else "agent.free.failed"
        raise ChatwootHTTPException(status_code=502, detail={"message": t(locale, key)}) from exc
    parts = [reply["answer"]]
    screen = reply.get("screen")
    if isinstance(screen, dict) and screen.get("key"):
        parts.append(screen_token(str(screen["key"])))
    if reply.get("note"):
        parts.append(str(reply["note"]))
    if MODE_FAST in assistant_modes(ctx.account):
        parts.append(t(locale, "agent.free.fast_hint"))
    session.add(
        AgentMessage(thread_id=thread.id, role=AGENT_ROLE_ASSISTANT, content="\n".join(parts))
    )
    await session.commit()


async def media_question(
    ctx: AccountContext, content: str, *, image: str | None, audio: str | None
) -> str:
    """The person's message with their voice question and their screenshot
    as text (NVIDIA, then Groq), so both modes read them: what was heard
    goes first, in quotes; what the screenshot shows, last."""
    if not image and not audio:
        return content
    locale = user_locale(ctx.user)
    if not media_ai.available():
        raise _unprocessable(t(locale, "agent.media.off"))
    parts = [content.strip()]
    try:
        if audio:
            mime, data = media_ai.from_data_url(audio)
            media_ai.check("audio", mime, data)
            heard = await media_ai.transcribe(data, mime)
            parts.insert(0, f"«{heard}»")
        if image:
            mime, data = media_ai.from_data_url(image)
            media_ai.check("image", mime, data)
            seen = await media_ai.describe(data, mime)
            parts.append(f"({t(locale, 'agent.media.seen', text=seen)})")
    except media_ai.MediaRejected as exc:
        raise _unprocessable(t(locale, f"agent.media.{exc.code}")) from exc
    except media_ai.MediaAiDown as exc:
        raise ChatwootHTTPException(
            status_code=503, detail={"message": t(locale, "agent.free.down")}
        ) from exc
    return "\n".join(part for part in parts if part)


def screen_token(key: str) -> str:
    """How an answer points to a screen of the panel; the presenter turns
    it into a link (``agent.presenters``)."""
    return f"[[pantalla:{key}]]"


async def confirm_action(
    session: AsyncSession,
    ctx: AccountContext,
    thread: AgentThread,
    action_id: str,
    *,
    choice: str | None = None,
) -> None:
    """Run the proposal the user confirmed, then let the agent follow up
    (only Fast proposes anything). ``choice``: the option they picked when the
    service behind the tool asked them something of its own."""
    if not agent_enabled():
        raise _unavailable()
    if not fast_allowed(ctx.account):
        raise _fast_not_allowed()
    await _claim(session, thread)
    try:
        row = await pending_row(session, thread.id)  # type: ignore[arg-type]
        if row is None or row.tool_call_id != action_id:
            raise _not_pending()
        name, arguments = row.tool_name or "", row.tool_arguments or {}
        tool = (await external_tools(session, ctx)).tools.get(name)
        if tool is None:
            ok, result = await _run_tool(session, ctx, name, arguments, keep=True)
        else:
            try:
                ok, result = await _run_external(tool, arguments, _approval_answer(row, choice))
            except NeedsApproval as asked:
                # Still waiting: the card now shows the service's question.
                row.approval = asked.approval
                session.add(row)
                await session.commit()
                return
        row.status = TOOL_STATUS_DONE if ok else TOOL_STATUS_ERROR
        row.content = _dump(result)
        row.approval = None
        session.add(row)
        await session.commit()
        await _run_model(session, ctx, thread)
    finally:
        await _release(session, thread)


async def reject_action(
    session: AsyncSession, ctx: AccountContext, thread: AgentThread, action_id: str
) -> None:
    """Drop the proposal. The agent reads it on the user's next message."""
    await _claim(session, thread)
    try:
        row = await pending_row(session, thread.id)  # type: ignore[arg-type]
        if row is None or row.tool_call_id != action_id:
            raise _not_pending()
        _resolve_rejected(row, "El usuario no lo confirmó: no se hizo.")
        session.add(row)
        await session.commit()
    finally:
        await _release(session, thread)


def _resolve_rejected(row: AgentMessage, note: str) -> None:
    row.status = TOOL_STATUS_REJECTED
    row.content = _dump({"rejected": True, "message": note})
    row.approval = None


def _approval_answer(row: AgentMessage, choice: str | None) -> dict[str, str] | None:
    """What goes back to the service that asked the person: one of its own
    options, never one the client made up."""
    if row.approval is None:
        return None
    if choice not in {option["value"] for option in row.approval["options"]}:
        raise _unprocessable("Elegí una de las opciones de la tarjeta.")
    return {"state": row.approval["state"], "choice": choice}


async def _claim(session: AsyncSession, thread: AgentThread) -> None:
    """Take the chat for this turn, or 409 if another turn holds it."""
    now = datetime.now(UTC)
    claimed = await session.exec(  # type: ignore[call-overload]
        update(AgentThread)
        .where(
            AgentThread.id == thread.id,  # type: ignore[arg-type]
            or_(
                AgentThread.running_since.is_(None),  # type: ignore[union-attr]
                AgentThread.running_since < now - BUSY_TIMEOUT,  # type: ignore[operator]
            ),
        )
        .values(running_since=now)
    )
    if claimed.rowcount == 0:
        raise ChatwootHTTPException(
            status_code=409,
            detail={"message": "El agente todavía está respondiendo en este chat."},
        )
    await session.commit()
    await session.refresh(thread)


async def _release(session: AsyncSession, thread: AgentThread) -> None:
    try:
        thread.running_since = None
        session.add(thread)
        await session.commit()
        # ``updated_at`` is set by the database on update.
        await session.refresh(thread)
    except Exception:
        log.exception("agent: could not release thread %s", thread.id)


async def _run_model(
    session: AsyncSession, ctx: AccountContext, thread: AgentThread, *, page: str | None = None
) -> None:
    """Call the model until it answers in text or proposes a write."""
    names = await allowed_tools(ctx)
    outside, rules = await external_tools(session, ctx)
    prompt = "\n".join([_system_prompt(ctx, thread, page), *rules])
    for step in range(MAX_MODEL_CALLS):
        rows = await _history(session, thread.id)  # type: ignore[arg-type]
        offered = _offered_tools(names, rows, len(outside))
        tools = await _tool_specs(offered, names) + [tool.spec() for tool in outside.values()]
        messages = [{"role": "system", "content": prompt}]
        messages += [m for m in (_as_openai(r) for r in rows) if m is not None]
        try:
            with ai_usage(session, ctx.account.id, "agent"):
                if await ai_budget_reached():
                    raise _no_credits(ctx)
                reply = await llm.chat_completion(
                    messages=messages,
                    tools=tools,
                    tool_choice="none" if step == MAX_MODEL_CALLS - 1 else None,
                )
        except llm.LlmError as exc:
            log.warning("agent: thread %s model call failed: %s", thread.id, exc)
            raise ChatwootHTTPException(
                status_code=502,
                detail={"message": "El agente no respondió. Probá de nuevo en un momento."},
            ) from exc
        calls = [c for c in reply.get("tool_calls") or [] if isinstance(c, dict)]
        session.add(
            AgentMessage(
                thread_id=thread.id,  # type: ignore[arg-type]
                role=AGENT_ROLE_ASSISTANT,
                content=reply.get("content") or "",
                tool_calls=calls or None,
            )
        )
        proposed = False
        for call in calls:
            proposed = await _handle_call(session, ctx, thread, call, names, outside, proposed)
        await session.commit()
        if not calls or proposed:
            return


async def _handle_call(
    session: AsyncSession,
    ctx: AccountContext,
    thread: AgentThread,
    call: dict[str, Any],
    names: tuple[str, ...],
    outside: dict[str, ExternalTool],
    proposed: bool,
) -> bool:
    """Answer one tool call with a tool row. True once a write is waiting
    for the user (one per turn: the rest of the turn waits for it)."""
    function = call.get("function") or {}
    name = str(function.get("name") or "")
    row = AgentMessage(
        thread_id=thread.id,  # type: ignore[arg-type]
        role=AGENT_ROLE_TOOL,
        tool_call_id=str(call.get("id") or ""),
        tool_name=name,
    )
    session.add(row)
    try:
        arguments = json.loads(function.get("arguments") or "{}")
    except ValueError:
        arguments = None
    if not isinstance(arguments, dict):
        row.status = TOOL_STATUS_ERROR
        row.content = _dump({"error": "Los argumentos no son un objeto JSON válido."})
        return proposed
    arguments = _localize_dates(arguments, thread.timezone)
    arguments = await _with_offset(name, arguments, thread.timezone)
    row.tool_arguments = arguments
    if name == FIND_TOOLS:
        row.status = TOOL_STATUS_DONE
        row.content = _dump(await _find_tools(arguments, names))
        return proposed
    if name in outside:
        return await _handle_external(row, outside[name], arguments, proposed)
    if name not in names:
        row.status = TOOL_STATUS_ERROR
        row.content = _dump({"error": f"La herramienta {name} no está disponible."})
        return proposed
    if await is_read_tool(name):
        ok, result = await _run_tool(session, ctx, name, arguments, keep=True)
        row.status = TOOL_STATUS_DONE if ok else TOOL_STATUS_ERROR
        row.content = _dump(result)
        return proposed
    if proposed:
        row.status = TOOL_STATUS_ERROR
        row.content = _dump({"error": "Proponé una sola acción por vez."})
        return proposed
    if name in TRIAL_TOOLS:
        ok, result = await _run_tool(session, ctx, name, arguments, keep=False)
        if not ok:
            row.status = TOOL_STATUS_INVALID
            row.content = _dump(result)
            return proposed
    row.status = TOOL_STATUS_PENDING
    return True


async def _handle_external(
    row: AgentMessage, tool: ExternalTool, arguments: dict[str, Any], proposed: bool
) -> bool:
    """:func:`_handle_call` for a tool of another MCP server. It waits for
    the user when it writes, and when the service itself asks them first
    (that can be a read too)."""
    if tool.prepare is None:
        try:
            ok, result = await _run_external(tool, arguments, None)
        except NeedsApproval as asked:
            if not proposed:
                row.approval = asked.approval
                row.status = TOOL_STATUS_PENDING
                return True
        else:
            row.status = TOOL_STATUS_DONE if ok else TOOL_STATUS_ERROR
            row.content = _dump(result)
            return proposed
    if proposed:
        row.status = TOOL_STATUS_ERROR
        row.content = _dump({"error": "Proponé una sola acción por vez."})
        return proposed
    assert tool.prepare is not None
    try:
        row.tool_arguments = await tool.prepare(arguments)
    except Exception as exc:  # noqa: BLE001 — the model reads it and adjusts
        row.status = TOOL_STATUS_INVALID
        row.content = _dump({"error": _error_text(exc)})
        return proposed
    row.status = TOOL_STATUS_PENDING
    return True


async def _run_external(
    tool: ExternalTool, arguments: dict[str, Any], answer: dict[str, str] | None
) -> tuple[bool, dict[str, Any]]:
    """:func:`_run_tool` for a tool of another MCP server. Lets
    ``NeedsApproval`` through: that one is for the person, not the model."""
    try:
        return True, await tool.run(arguments, answer)
    except NeedsApproval:
        raise
    except Exception as exc:  # noqa: BLE001 — the model reads it and adjusts
        log.info("agent: tool %s failed: %s", tool.name, type(exc).__name__)
        return False, {"error": _error_text(exc)}


def _localize_dates(arguments: dict[str, Any], zone_name: str | None) -> dict[str, Any]:
    """A date argument without an offset means the user's local time; the
    service would read it as UTC and post hours off."""
    zone = ZoneInfo(zone_name or "UTC")
    localized = dict(arguments)
    for key in _DATE_ARGUMENTS:
        raw = localized.get(key)
        if not isinstance(raw, str):
            continue
        try:
            parsed = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed.tzinfo is None:
            localized[key] = parsed.replace(tzinfo=zone).isoformat()
    return localized


async def _with_offset(
    name: str, arguments: dict[str, Any], zone_name: str | None
) -> dict[str, Any]:
    """A tool that counts days and hours in the user's zone
    (``utc_offset_hours``: the statistics of polls and forms) gets the
    chat's when the model leaves it out."""
    if arguments.get("utc_offset_hours") is not None:
        return arguments
    tool = await _mcp_server().get_tool(name)
    if tool is None or "utc_offset_hours" not in (tool.parameters or {}).get("properties", {}):
        return arguments
    offset = datetime.now(ZoneInfo(zone_name or "UTC")).utcoffset()
    hours = offset.total_seconds() / 3600 if offset is not None else 0
    return {**arguments, "utc_offset_hours": hours}


def _offered_tools(
    allowed: tuple[str, ...], rows: list[AgentMessage], taken: int = 0
) -> tuple[str, ...]:
    """The tools sent to the model: every one the user may use while they
    fit in one OpenAI request, next to the ``taken`` external ones. Past
    that, the core ones and find_tools (sorted, always the same: the start of
    the request OpenAI caches), then the ones this chat already used or added
    with find_tools, in that order (the newest when they don't all fit)."""
    limit = OPENAI_MAX_TOOLS - taken
    if len(allowed) <= limit:
        return allowed
    core = [name for name in allowed if name in CORE_TOOLS][: limit - 1]
    room = limit - 1 - len(core)
    added = [name for name in _added_tools(rows) if name in allowed and name not in CORE_TOOLS]
    kept = added[len(added) - room :] if room else []
    return (*sorted((*core, FIND_TOOLS)), *kept)


def _added_tools(rows: list[AgentMessage]) -> list[str]:
    """The tools this chat called or added with find_tools, oldest first
    (each name where it last appeared; a find_tools answer's best match
    last, so it is the last one dropped)."""
    seen: list[str] = []
    for row in rows:
        if row.role != AGENT_ROLE_TOOL or not row.tool_name:
            continue
        names = [row.tool_name]
        if row.tool_name == FIND_TOOLS:
            tools = load_json(row.content).get("tools") or []
            names = [tool.get("name") for tool in reversed(tools) if isinstance(tool, dict)]
        for name in names:
            if isinstance(name, str):
                if name in seen:
                    seen.remove(name)
                seen.append(name)
    return seen


def load_json(content: str | None) -> dict[str, Any]:
    try:
        value = json.loads(content or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


# Words that say nothing about what a tool does.
_FILLER = frozenset(
    {"the", "and", "for", "you", "with", "from", "that", "this", "are", "its", "one", "how"}
)


def _words(text: str) -> set[str]:
    """Lowercase words without accents, filler or a plural ``s``
    (webhooks and webhook match)."""
    folded = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in folded if not unicodedata.combining(c))
    words = set()
    for word in re.split(r"[^a-z0-9]+", plain):
        if len(word) < 3 or word in _FILLER:
            continue
        words.add(word[:-1] if len(word) > 3 and word.endswith("s") else word)
    return words


async def _find_tools(arguments: dict[str, Any], allowed: tuple[str, ...]) -> dict[str, Any]:
    """find_tools: the named tools and the ones whose name or description
    shares the most words with ``query``; from the next step on the model
    can call them."""
    raw = arguments.get("names")
    if isinstance(raw, str):
        raw = [raw]
    requested = list(dict.fromkeys(str(n).strip() for n in raw)) if isinstance(raw, list) else []
    picked = [name for name in requested if name in allowed]
    unknown = [name for name in requested if name not in allowed]
    query = _words(str(arguments.get("query") or ""))
    if query:
        scored = []
        # Not the core ones: the model always has those.
        for name in (n for n in allowed if n not in CORE_TOOLS):
            tool = await _mcp_server().get_tool(name)
            in_name = _words(name.replace("_", " "))
            in_text = _words((tool.description or "") if tool else "")
            score = len(query & in_name) * 3 + len(query & in_text)
            if score and name not in picked:
                scored.append((-score, name))
        picked += [name for _, name in sorted(scored)]
    found = []
    for name in picked[:FIND_LIMIT]:
        tool = await _mcp_server().get_tool(name)
        summary = (tool.description or "").strip().split("\n\n")[0] if tool else ""
        found.append({"name": name, "description": summary[:300]})
    result: dict[str, Any] = {"tools": found}
    if unknown:
        result["unknown"] = unknown
    if not found:
        result["hint"] = (
            "No encontré herramientas así: probá con otras palabras en inglés o con names."
        )
    return result


def _find_tools_spec(allowed: tuple[str, ...]) -> dict[str, Any]:
    others = ", ".join(name for name in allowed if name not in CORE_TOOLS)
    return {
        "type": "function",
        "function": {
            "name": FIND_TOOLS,
            "description": (
                "Adds AloStudio tools you don't have yet; you can call them from your next "
                "step on. Use it before saying you can't do something. Give `names` (exact, "
                f"from this list) or `query` (English words of what you need). The others: {others}."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "names": {"type": "array", "items": {"type": "string"}},
                    "query": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
    }


async def _tool_specs(
    names: tuple[str, ...], allowed: tuple[str, ...] | None = None
) -> list[dict[str, Any]]:
    """The tools as OpenAI functions, straight from the MCP server;
    find_tools lists the rest of ``allowed``."""
    specs: list[dict[str, Any]] = []
    for name in names:
        if name == FIND_TOOLS:
            specs.append(_find_tools_spec(allowed or ()))
            continue
        tool = await _mcp_server().get_tool(name)
        if tool is None:
            continue
        specs.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.parameters,
                },
            }
        )
    return specs


async def _run_tool(
    session: AsyncSession,
    ctx: AccountContext,
    name: str,
    arguments: dict[str, Any],
    *,
    keep: bool,
) -> tuple[bool, dict[str, Any]]:
    """Run an MCP tool as the chatting user, inside a savepoint that is kept
    only when ``keep`` (a trial run of a proposal leaves nothing behind).
    Returns ``(ok, result)``; a failure is ``{"error": ...}`` for the model."""
    tool = await _mcp_server().get_tool(name)
    if tool is None or name not in await allowed_tools(ctx):
        return False, {"error": f"La herramienta {name} no está disponible."}
    binding = bind_mcp_context(
        MCPContext(
            user=ctx.user,
            account=ctx.account,
            # The role decides (allowed_tools and the tools' own visibility
            # checks); the scope only has to let those tools run.
            scope="admin" if ctx.is_administrator else "write",
            session=session,
            auth_kind="panel",
            user_scoped=True,
        )
    )
    savepoint = await session.begin_nested()
    try:
        result = await tool.run(arguments)
    except Exception as exc:  # noqa: BLE001 — the model reads it and adjusts
        if savepoint.is_active:
            await savepoint.rollback()
        log.info("agent: tool %s failed: %s", name, exc)
        return False, {"error": _error_text(exc)}
    finally:
        reset_mcp_context(binding)
    # Some services commit on their own (retrying a publication): the
    # savepoint is gone and what they did already happened, so there is
    # nothing left to keep or undo.
    if savepoint.is_active:
        if keep:
            await savepoint.commit()
        else:
            await savepoint.rollback()
    elif not keep:
        log.error("agent: trial of %s committed on its own and could not be undone", name)
    if errors := await finish_sends(session):
        return False, {
            "error": f"Quedó en la conversación, pero no salió: {errors[0] or 'sin motivo'}"
        }
    payload = result.structured_content
    if not isinstance(payload, dict):
        text = "\n".join(getattr(part, "text", "") for part in result.content)
        payload = {"result": text}
    return True, payload


def _error_text(exc: Exception) -> str:
    if isinstance(exc, ChatwootHTTPException) and isinstance(exc.detail, dict):
        message = str(exc.detail.get("message") or exc.detail.get("error") or exc.detail)
        errors = exc.detail.get("errors")
        if errors:
            message = f"{message}: {'; '.join(str(e) for e in errors)}"
        return message[:500]
    return (str(exc) or type(exc).__name__)[:500]


def _dump(payload: dict[str, Any]) -> str:
    text = json.dumps(payload, ensure_ascii=False, default=str)
    if len(text) > TOOL_RESULT_LIMIT:
        text = f"{text[:TOOL_RESULT_LIMIT]}… (resultado recortado)"
    return text


async def _history(session: AsyncSession, thread_id: int) -> list[AgentMessage]:
    """The last messages, starting at a user message: a cut through a tool
    exchange would leave results without the call that asked for them."""
    rows = list(
        (
            await session.exec(
                select(AgentMessage)
                .where(AgentMessage.thread_id == thread_id)
                .order_by(AgentMessage.id.desc())  # type: ignore[union-attr]
                .limit(HISTORY_LIMIT)
            )
        ).all()
    )
    rows.reverse()
    while rows and rows[0].role != AGENT_ROLE_USER:
        rows.pop(0)
    return rows


def _as_openai(row: AgentMessage) -> dict[str, Any] | None:
    if row.role == AGENT_ROLE_USER:
        return {"role": "user", "content": row.content or ""}
    if row.role == AGENT_ROLE_ASSISTANT:
        message: dict[str, Any] = {"role": "assistant", "content": row.content or ""}
        if row.tool_calls:
            message["tool_calls"] = row.tool_calls
        return message
    if row.status == TOOL_STATUS_PENDING:
        return None
    return {"role": "tool", "tool_call_id": row.tool_call_id, "content": row.content or ""}


def _help_reference() -> list[str]:
    """AloStudio's own help (the same the «?» uses) and the real screens,
    so it can also guide. Always the same: it goes first in the prompt, the
    part OpenAI caches."""
    from app.domains.help_assistant import knowledge
    from app.domains.help_assistant.screens import SCREENS

    screens = "\n".join(f"{key}: {screen.label}" for key, screen in SCREENS.items())
    help_text = "\n".join(f"## {s.title}\n{s.text}" for s in knowledge.sections())
    return ["PANTALLAS:", screens, "", "AYUDA DE ALOSTUDIO:", help_text, ""]


def _help_rules(page: str | None) -> list[str]:
    from app.domains.help_assistant import service as help_assistant
    from app.domains.help_assistant.screens import SCREENS

    lines = [
        "- Si preguntan cómo se hace algo en AloStudio, respondé con la AYUDA DE "
        "ALOSTUDIO de arriba (no inventes menús ni botones) y, si lo podés hacer "
        "con tus herramientas, ofrecé hacerlo. Para llevar a una pantalla "
        f"escribí {screen_token('clave')} con una clave de PANTALLAS; la app lo "
        "muestra como enlace.",
    ]
    here = help_assistant.screen_for(page)
    if here is not None:
        lines.append(f"- La persona está en la pantalla {SCREENS[here].label} ({here}).")
    return lines


def _system_prompt(ctx: AccountContext, thread: AgentThread, page: str | None = None) -> str:
    zone = ZoneInfo(thread.timezone or "UTC")
    now = datetime.now(zone)
    offset = now.strftime("%z")
    role = "administrador" if ctx.is_administrator else "agente"
    lines = [
        f'Sos el agente de AloStudio de la cuenta "{ctx.account.name}". '
        f"Hablás con {ctx.user.name or 'un usuario de la cuenta'}, que es "
        f"{role} de la cuenta.",
        f"Ahora es {_WEEKDAYS[now.weekday()]} {now:%Y-%m-%d %H:%M} en la zona "
        f"{zone.key} (UTC{offset[:3]}:{offset[3:]}).",
        "Ayudás con lo que se hace en AloStudio: buscar y responder "
        "conversaciones, contactos, CRM, Agenda, productos, publicaciones, "
        "encuestas, formularios y reportes, con las herramientas que tenés.",
        "",
        "Reglas:",
        "- Respondé en el idioma en que te escribe el usuario, breve y claro, "
        "en texto plano: párrafos cortos y listas con guiones. Sin markdown "
        "(nada de **, #, tablas ni enlaces entre corchetes). "
        f"Tiene la app en {_LANGUAGE_NAMES[user_locale(ctx.user)]}: si no se "
        "entiende en qué idioma escribe, usá ese.",
        "- Usá solo ids que te devolvieron las herramientas (list_..., "
        "search_..., show_...). Nunca inventes ids. Si hay varios candidatos, "
        "preguntá cuál.",
        "- Lo que cambia algo (mandar un mensaje, asignar, agendar, crear o "
        "borrar) lo confirma el usuario en una tarjeta que le muestra la app. "
        "Antes de llamar a esa herramienta explicá en una línea qué vas a "
        "hacer; no pidas confirmación en el texto. Si la rechaza o pide "
        "cambios, armá otra propuesta.",
        "- Un mensaje a un cliente lo lee el cliente: escribilo como lo "
        "escribiría la persona del equipo.",
        "- Las fechas que mandes a las herramientas van en ISO 8601 con la "
        "zona del usuario. Para publicar: sin scheduled_for la publicación "
        "sale en los próximos minutos.",
        "- Si una herramienta devuelve un error, corregí y probá de nuevo, o "
        "explicale al usuario qué pasa.",
        "- Para publicar, consultá los canales con list_publication_channels "
        "(uno con status \"reconnect\" no puede publicar) y las imágenes o "
        "videos con list_media; pasalos como {\"media_id\": id}. No podés "
        "generar imágenes ni videos.",
    ]
    if ctx.is_administrator:
        lines.append(
            "- Es administrador: ve toda la cuenta y puede cambiar la "
            "configuración que exponen las herramientas."
        )
        lines.append(
            "- Encuestas y formularios: los números salen de get_survey_stats "
            "(con row y column cruza dos preguntas de opciones de un formulario): "
            "no inventes cifras. Al analizarlos, decí qué opción gana y con qué %, cuántos "
            "respondieron de los que lo recibieron, cuántos faltan, en qué días "
            "y horas responden más y qué dicen las respuestas de texto, y "
            "recomendá pasos concretos (recordarle a los que faltan, mandar en "
            "esos horarios, ajustar preguntas que dejan vacías). Con pocas "
            "respuestas, avisá que las conclusiones son tentativas."
        )
    else:
        lines.append(
            "- Es agente: ve y toca solo las conversaciones de sus bandejas. "
            "La configuración de la cuenta (productos, campañas, etiquetas "
            "nuevas, Instagram, publicaciones, automatizaciones) la cambia un "
            "administrador: si lo pide, decíselo."
        )
    lines += _help_rules(page)
    return "\n".join(_help_reference() + lines)


__all__ = [
    "MAX_CONTENT_LENGTH",
    "MODE_FAST",
    "MODE_FREE",
    "PUBLICATION_TOOLS",
    "TRIAL_TOOLS",
    "agent_enabled",
    "allowed_tools",
    "assistant_modes",
    "confirm_action",
    "delete_thread",
    "fast_allowed",
    "get_thread",
    "is_read_tool",
    "list_threads",
    "pending_row",
    "pending_thread_ids",
    "reject_action",
    "screen_token",
    "send_message",
    "start_thread",
    "thread_messages",
]
