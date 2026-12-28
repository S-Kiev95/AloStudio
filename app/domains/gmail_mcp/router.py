"""Connecting the company's Gmail to the Agent (F24), for administrators.

Route map, under ``/api/v1/accounts/{account_id}/gmail_mcp``:
  * ``GET``                 — available, connected, the address, its access
  * ``GET /authorize_url``  — Google's consent screen (``access``: read, write)
  * ``POST``                — ``{code, state}`` from the callback: connect
  * ``DELETE``              — disconnect (and forget the chats that used it)

Errors carry ``code`` (``gmail_mcp.<code>``).
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, require_admin
from app.core.errors import ChatwootHTTPException
from app.domains.billing.service import plan_allows_gmail_mcp, plan_upgrade_required
from app.domains.gmail_mcp import service

router = APIRouter(prefix="/api/v1/accounts/{account_id}/gmail_mcp", tags=["gmail_mcp"])


class ConnectBody(BaseModel):
    code: str
    state: str


def _fail(code: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=422, detail={"message": code, "code": f"gmail_mcp.{code}"}
    )


async def _can_connect(
    ctx: AccountContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> AccountContext:
    if not service.available():
        raise _fail("unavailable")
    assert ctx.account.id is not None
    if not await plan_allows_gmail_mcp(session, ctx.account.id):
        raise plan_upgrade_required()
    return ctx


@router.get("")
async def show(
    ctx: AccountContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    assert ctx.account.id is not None
    return await service.status(session, ctx.account.id)


@router.get("/authorize_url")
async def authorize_url(
    access: Literal["read", "write"] = "read",
    ctx: AccountContext = Depends(_can_connect),
) -> dict[str, str]:
    assert ctx.account.id is not None and ctx.user.id is not None
    return {
        "url": service.authorize_url(account_id=ctx.account.id, user_id=ctx.user.id, access=access)
    }


@router.post("")
async def connect(
    body: ConnectBody,
    ctx: AccountContext = Depends(_can_connect),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    assert ctx.account.id is not None and ctx.user.id is not None
    try:
        await service.connect(
            session,
            account_id=ctx.account.id,
            user_id=ctx.user.id,
            code=body.code,
            state=body.state,
        )
    except ValueError as exc:
        raise _fail(str(exc)) from exc
    return await service.status(session, ctx.account.id)


@router.delete("")
async def disconnect(
    ctx: AccountContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    assert ctx.account.id is not None
    await service.disconnect(session, ctx.account.id)
    return await service.status(session, ctx.account.id)


__all__ = ["router"]
