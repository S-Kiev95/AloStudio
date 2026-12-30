"""Flows (F25), for administrators only:

* ``GET    /api/v1/accounts/{id}/flows`` — the account's, without their
  drafts: what starts each, and how many times it was started and answered.
* ``POST   /api/v1/accounts/{id}/flows`` — create one: ``name``, and maybe
  ``inbox_id`` and ``draft`` (:mod:`app.domains.flows.graph`).
* ``GET    /api/v1/accounts/{id}/flows/{flow_id}`` — one, with its draft,
  what to fix before publishing it and the limits of its network. Every
  route below answers the same.
* ``PATCH  /api/v1/accounts/{id}/flows/{flow_id}`` — ``name``, ``inbox_id``
  or ``draft``. With the ``tag`` of the draft it was made from, 409 when
  somebody saved another meanwhile.
* ``POST   /api/v1/accounts/{id}/flows/{flow_id}/publish`` — the draft is
  what customers get; 422 with ``to_fix`` when it can't be. It takes the
  ``tag`` too.
* ``POST   /api/v1/accounts/{id}/flows/{flow_id}/pause`` and ``/resume``.
* ``DELETE /api/v1/accounts/{id}/flows/{flow_id}``.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, ConfigDict
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, require_admin
from app.domains.flows import service as svc
from app.domains.flows.models import Flow

router = APIRouter(prefix="/api/v1/accounts/{account_id}/flows", tags=["flows"])

Admin = Annotated[AccountContext, Depends(require_admin)]
Session = Annotated[AsyncSession, Depends(get_session)]


class CreateFlowBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    inbox_id: int | None = None
    draft: dict[str, Any] | None = None


class UpdateFlowBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    inbox_id: int | None = None
    draft: dict[str, Any] | None = None
    tag: str | None = None


class PublishFlowBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tag: str | None = None


async def _flow(flow_id: Annotated[int, Path()], ctx: Admin, session: Session) -> Flow:
    assert ctx.account.id is not None
    return await svc.get_flow(session, ctx.account.id, flow_id)


TheFlow = Annotated[Flow, Depends(_flow)]


async def _saved(session: AsyncSession, flow: Flow) -> dict[str, Any]:
    await session.commit()
    await session.refresh(flow)
    return await svc.present(session, flow)


@router.get("")
async def list_flows_endpoint(ctx: Admin, session: Session) -> dict[str, Any]:
    assert ctx.account.id is not None
    return {"payload": await svc.list_flows(session, ctx.account.id)}


@router.post("")
async def create_flow_endpoint(
    payload: CreateFlowBody, ctx: Admin, session: Session
) -> dict[str, Any]:
    assert ctx.account.id is not None
    flow = await svc.create_flow(session, ctx.account.id, ctx.user, **payload.model_dump())
    return await _saved(session, flow)


@router.get("/{flow_id}")
async def show_flow_endpoint(flow: TheFlow, session: Session) -> dict[str, Any]:
    return await svc.present(session, flow)


@router.patch("/{flow_id}")
async def update_flow_endpoint(
    payload: UpdateFlowBody, flow: TheFlow, session: Session
) -> dict[str, Any]:
    await svc.update_flow(session, flow, payload.model_dump(exclude_unset=True))
    return await _saved(session, flow)


@router.post("/{flow_id}/publish")
async def publish_flow_endpoint(
    flow: TheFlow, ctx: Admin, session: Session, payload: PublishFlowBody | None = None
) -> dict[str, Any]:
    tag = payload.tag if payload else None
    return await _saved(session, await svc.publish(session, flow, ctx.user, tag))


@router.post("/{flow_id}/pause")
async def pause_flow_endpoint(flow: TheFlow, session: Session) -> dict[str, Any]:
    await svc.pause(session, flow)
    return await _saved(session, flow)


@router.post("/{flow_id}/resume")
async def resume_flow_endpoint(flow: TheFlow, session: Session) -> dict[str, Any]:
    await svc.resume(session, flow)
    return await _saved(session, flow)


@router.delete("/{flow_id}")
async def delete_flow_endpoint(flow: TheFlow, session: Session) -> dict[str, Any]:
    await svc.delete_flow(session, flow)
    await session.commit()
    return {}


__all__ = ["router"]
