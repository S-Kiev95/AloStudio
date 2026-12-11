"""Scheduled messages of a conversation, for the composer (F5).

Route map, under
``/api/v1/accounts/{account_id}/conversations/{display_id}/scheduled_messages``.
Whoever can see the conversation can schedule a message in it, like they can
send one now; it goes out as the message of whoever last wrote it:

* ``GET    ""``      — the ones not sent yet (waiting or failed), by time;
* ``POST   ""``      — ``{content, scheduled_at, template_params?, ai_reply_id?}``;
* ``PATCH  /{id}``   — ``{content?, scheduled_at?}``: a failed one waits again,
  and whoever changes it becomes its author;
* ``DELETE /{id}``   — cancel it.

Refusals are 422 ``{"message": code, "code": "scheduled_messages.<code>"}``:
``blank``, ``in_past``, ``window_closed`` (WhatsApp free text after its
window, or a few minutes before it closes).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import lazyload
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context
from app.core.errors import ChatwootHTTPException
from app.domains.conversations.models import Conversation
from app.domains.conversations.router import _load_conversation_by_display_id
from app.domains.scheduled_messages import service as svc
from app.domains.scheduled_messages.models import ScheduledMessage

router = APIRouter(
    prefix="/api/v1/accounts/{account_id}/conversations/{display_id}/scheduled_messages",
    tags=["scheduled_messages"],
)


def present(row: ScheduledMessage) -> dict[str, Any]:
    return {
        "id": row.id,
        "content": row.content,
        "template_name": (row.template_params or {}).get("name"),
        "scheduled_at": int(row.scheduled_at.timestamp()),
        "status": row.status,
        "error": row.error,
        "user_id": row.user_id,
    }


class ScheduleBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    content: str
    scheduled_at: datetime
    template_params: dict[str, Any] | None = None
    # The AI suggestion the text came from (shadow mode), like sending it.
    ai_reply_id: int | None = None


class RescheduleBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    content: str | None = None
    scheduled_at: datetime | None = None


def _fail(code: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=422, detail={"message": code, "code": f"scheduled_messages.{code}"}
    )


def _require_content(content: str | None) -> None:
    if content is not None and not content.strip():
        raise _fail("blank")


async def _conversation(
    session: AsyncSession, ctx: AccountContext, display_id: int
) -> Conversation:
    return await _load_conversation_by_display_id(
        session, ctx=ctx, display_id=display_id, options=(lazyload("*"),)
    )


@router.get("")
async def index(
    display_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    conv = await _conversation(session, ctx, display_id)
    return {"payload": [present(row) for row in await svc.list_open(session, conv)]}


@router.post("")
async def create(
    body: ScheduleBody,
    display_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    _require_content(body.content)
    conv = await _conversation(session, ctx, display_id)
    try:
        row = await svc.schedule(
            session,
            conv,
            user_id=ctx.user.id,
            content=body.content,
            scheduled_at=body.scheduled_at,
            template_params=body.template_params,
            ai_reply_id=body.ai_reply_id,
        )
    except svc.ScheduleError as exc:
        raise _fail(exc.code) from None
    answer = present(row)
    await session.commit()
    return answer


@router.patch("/{scheduled_id}")
async def update(
    body: RescheduleBody,
    display_id: Annotated[int, Path()],
    scheduled_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    _require_content(body.content)
    conv = await _conversation(session, ctx, display_id)
    try:
        row = await svc.reschedule(
            session,
            conv,
            scheduled_id,
            user_id=ctx.user.id,
            content=body.content,
            scheduled_at=body.scheduled_at,
        )
    except svc.ScheduleError as exc:
        raise _fail(exc.code) from None
    if row is None:
        raise ChatwootHTTPException(
            status_code=404, detail={"error": "Resource could not be found"}
        )
    answer = present(row)
    await session.commit()
    return answer


@router.delete("/{scheduled_id}")
async def destroy(
    display_id: Annotated[int, Path()],
    scheduled_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    conv = await _conversation(session, ctx, display_id)
    if not await svc.cancel(session, conv, scheduled_id):
        raise ChatwootHTTPException(
            status_code=404, detail={"error": "Resource could not be found"}
        )
    await session.commit()
    return {}


__all__ = ["router"]
