"""Live streams (admin OR agent read; admin-only writes, like publications).

Route map:
  * ``GET    /api/v1/accounts/{account_id}/lives``
  * ``POST   /api/v1/accounts/{account_id}/lives``
  * ``GET    /api/v1/accounts/{account_id}/lives/{live_id}``: with its chat
  * ``PATCH  /api/v1/accounts/{account_id}/lives/{live_id}``
  * ``DELETE /api/v1/accounts/{account_id}/lives/{live_id}``
  * ``GET    /api/v1/accounts/{account_id}/lives/{live_id}/stream_key``
  * ``POST   /api/v1/accounts/{account_id}/lives/{live_id}/end``
  * ``POST   /api/v1/accounts/{account_id}/lives/{live_id}/chat``
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context, require_admin
from app.core.errors import ChatwootHTTPException
from app.domains.billing.service import plan_allows_network, plan_upgrade_required
from app.domains.publishing import lives as svc
from app.domains.publishing.models import LiveBroadcast

router = APIRouter(prefix="/api/v1/accounts/{account_id}/lives", tags=["publications"])


class LiveUpdate(BaseModel):
    title: str
    description: str = ""
    scheduled_for: datetime
    privacy_status: str = "private"


class LiveCreate(LiveUpdate):
    channel_id: int
    made_for_kids: bool = False
    auto_stop: bool = True
    thumbnail_media_id: int | None = None


class ChatMessageIn(BaseModel):
    text: str


async def _find(session: AsyncSession, ctx: AccountContext, live_id: int) -> LiveBroadcast:
    assert ctx.account.id is not None
    live = await svc.get_live(session, account_id=ctx.account.id, live_id=live_id)
    if live is None:
        raise ChatwootHTTPException(
            status_code=404, detail={"error": "Resource could not be found"}
        )
    return live


@router.get("")
async def index_lives(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[dict[str, Any]]:
    assert ctx.account.id is not None
    rows = await svc.list_lives(session, account_id=ctx.account.id)
    body = [svc.present_live(row) for row in rows]
    await session.commit()
    return body


@router.post("", status_code=status.HTTP_200_OK)
async def create_live_endpoint(
    payload: LiveCreate,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    if not await plan_allows_network(session, ctx.account.id, "youtube"):
        raise plan_upgrade_required()
    live, warning = await svc.create_live(
        session, account_id=ctx.account.id, user_id=ctx.user.id, **payload.model_dump()
    )
    body = {**svc.present_live(live), "warning": warning}
    await session.commit()
    return body


@router.get("/{live_id}")
async def show_live(
    live_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The live and its chat. The panel asks every few seconds while it is
    open; YouTube is only asked when what is kept got old."""
    live = await _find(session, ctx, live_id)
    problem = await svc.refresh(session, live)
    body = {**svc.present_live(live), "chat": svc.present_chat(live), "problem": problem}
    await session.commit()
    return body


@router.get("/{live_id}/stream_key")
async def show_stream_key(
    live_id: Annotated[int, Path()],
    response: Response,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Where OBS sends the video. Whoever has the key can stream on the
    channel: administrators only, and asked for on purpose."""
    live = await _find(session, ctx, live_id)
    response.headers["Cache-Control"] = "no-store"
    return {"address": live.ingest.get("address"), "key": live.ingest.get("key")}


@router.patch("/{live_id}")
async def update_live_endpoint(
    live_id: Annotated[int, Path()],
    payload: LiveUpdate,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    live = await _find(session, ctx, live_id)
    await svc.update_live(session, live, **payload.model_dump())
    body = svc.present_live(live)
    await session.commit()
    return body


@router.delete("/{live_id}", status_code=status.HTTP_200_OK)
async def delete_live_endpoint(
    live_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    live = await _find(session, ctx, live_id)
    await svc.delete_live(session, live)
    await session.commit()
    return Response(status_code=status.HTTP_200_OK)


@router.post("/{live_id}/end", status_code=status.HTTP_200_OK)
async def end_live_endpoint(
    live_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    live = await _find(session, ctx, live_id)
    await svc.end_live(session, live)
    body = svc.present_live(live)
    await session.commit()
    return body


@router.post("/{live_id}/chat", status_code=status.HTTP_200_OK)
async def send_chat_message(
    live_id: Annotated[int, Path()],
    payload: ChatMessageIn,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Write in the chat as the channel (administrators, like publishing)."""
    live = await _find(session, ctx, live_id)
    await svc.send_chat(session, live, text=payload.text)
    body = svc.present_chat(live)
    await session.commit()
    return body
