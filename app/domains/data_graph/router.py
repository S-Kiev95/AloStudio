"""The data graph over HTTP (F12).

Route map, under ``/api/v1/accounts/{account_id}/data_graph``:
  * ``GET /related_contacts?product=3&campaign=5`` — contacts related to all
    of them (``product``, ``campaign``, ``ad``, ``label``, ``agent``,
    ``company``, ``post``, ``opportunity``, ``appointment``, ``conversation``)
  * ``GET /{kind}/{id}?depth=1`` — a node and what's around it

Agents see what their inboxes show them; administrators, the whole account.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context
from app.core.errors import ChatwootHTTPException
from app.domains.data_graph import service

router = APIRouter(prefix="/api/v1/accounts/{account_id}/data_graph", tags=["data_graph"])

_CRITERIA = (
    "product",
    "campaign",
    "ad",
    "label",
    "agent",
    "company",
    "post",
    "opportunity",
    "appointment",
    "conversation",
)


def _viewer(ctx: AccountContext) -> int | None:
    return None if ctx.is_administrator else ctx.user.id


def _fail(exc: service.GraphError) -> ChatwootHTTPException:
    status = 404 if "not found" in str(exc) else 422
    return ChatwootHTTPException(status_code=status, detail={"error": str(exc)})


@router.get("/related_contacts")
async def related_contacts(
    request: Request,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    criteria = [
        (kind, value)
        for kind in _CRITERIA
        for value in request.query_params.getlist(kind)
        if value.strip()
    ]
    assert ctx.account.id is not None
    try:
        contacts = await service.related_contacts(
            session, account_id=ctx.account.id, viewer=_viewer(ctx), criteria=criteria
        )
    except service.GraphError as exc:
        raise _fail(exc) from exc
    return {"payload": contacts, "meta": {"count": len(contacts)}}


@router.get("/{kind}/{ident}")
async def show_node(
    kind: Annotated[str, Path()],
    ident: Annotated[str, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    depth: int = Query(1, ge=1, le=2),
) -> dict[str, Any]:
    assert ctx.account.id is not None
    try:
        graph = await service.neighbors(
            session,
            account_id=ctx.account.id,
            viewer=_viewer(ctx),
            kind=kind,
            ident=ident,
            depth=depth,
        )
    except service.GraphError as exc:
        raise _fail(exc) from exc
    return graph.as_dict()
