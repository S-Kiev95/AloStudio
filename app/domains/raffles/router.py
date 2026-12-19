"""Instagram raffles (F20), administrators only. Under ``/api/v1/accounts/{id}``:

  * ``GET    /raffles`` and ``POST /raffles``
  * ``GET    /raffles/media?inbox_id=`` — the account's latest posts, to pick one.
  * ``GET    /raffles/{raffle_id}`` — with its winners; ``DELETE`` removes it.
  * ``GET    /raffles/{raffle_id}/export?format=csv|xlsx`` — everyone who took
    part and what's needed to compute the draw again.
  * ``POST   /raffles/{raffle_id}/draw`` — once it closed; runs in the worker.
  * ``POST   /raffles/{raffle_id}/entries/{entry_id}/notify`` and ``/discard``
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, require_admin
from app.core.exporters import CSV_MEDIA_TYPE, XLSX_MEDIA_TYPE, rows_to_csv, rows_to_xlsx
from app.core.i18n import user_locale
from app.domains.raffles import service as svc

router = APIRouter(prefix="/api/v1/accounts/{account_id}/raffles", tags=["raffles"])

Admin = Annotated[AccountContext, Depends(require_admin)]
Session = Annotated[AsyncSession, Depends(get_session)]


class CreateRaffleBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    inbox_id: int
    ig_media_id: str
    title: str
    prize: str
    terms: str
    closes_at: datetime
    keyword: str | None = None
    winners: int = 1


class NotifyBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    public_message: str | None = None
    private_message: str | None = None


class DiscardBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    reason: str


@router.get("")
async def list_raffles_endpoint(ctx: Admin, session: Session) -> dict[str, Any]:
    assert ctx.account.id is not None
    return {"payload": await svc.list_raffles(session, ctx.account.id)}


@router.post("")
async def create_raffle_endpoint(
    payload: CreateRaffleBody, ctx: Admin, session: Session
) -> dict[str, Any]:
    assert ctx.account.id is not None
    raffle = await svc.create_raffle(
        session, account_id=ctx.account.id, user_id=ctx.user.id, **payload.model_dump()
    )
    body = svc.present_raffle(raffle, 0)
    await session.commit()
    return body


@router.get("/media")
async def raffle_media_endpoint(
    ctx: Admin, session: Session, inbox_id: Annotated[int, Query()]
) -> dict[str, Any]:
    assert ctx.account.id is not None
    channel = await svc.instagram_channel(session, ctx.account.id, inbox_id)
    return {"payload": await svc.recent_media(session, channel)}


@router.get("/{raffle_id}")
async def show_raffle_endpoint(
    raffle_id: Annotated[int, Path()], ctx: Admin, session: Session
) -> dict[str, Any]:
    assert ctx.account.id is not None
    raffle = await svc.get_raffle(session, ctx.account.id, raffle_id)
    return await svc.raffle_detail(session, raffle)


@router.delete("/{raffle_id}", status_code=204)
async def delete_raffle_endpoint(
    raffle_id: Annotated[int, Path()], ctx: Admin, session: Session
) -> Response:
    assert ctx.account.id is not None
    raffle = await svc.get_raffle(session, ctx.account.id, raffle_id)
    await session.delete(raffle)
    await session.commit()
    return Response(status_code=204)


@router.get("/{raffle_id}/export")
async def raffle_export_endpoint(
    raffle_id: Annotated[int, Path()],
    ctx: Admin,
    session: Session,
    fmt: str = Query("csv", alias="format"),
) -> Response:
    assert ctx.account.id is not None
    fmt_l = (fmt or "csv").lower()
    if fmt_l not in ("csv", "xlsx"):
        raise svc.unprocessable("format must be 'csv' or 'xlsx'")
    raffle = await svc.get_raffle(session, ctx.account.id, raffle_id)
    headers, table = await svc.entries_table(session, raffle, user_locale(ctx.user))
    if fmt_l == "csv":
        content, media = rows_to_csv(headers, table), CSV_MEDIA_TYPE
    else:
        content, media = rows_to_xlsx(f"Sorteo {raffle_id}", headers, table), XLSX_MEDIA_TYPE
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="sorteo-{raffle_id}.{fmt_l}"'},
    )


@router.post("/{raffle_id}/draw")
async def draw_raffle_endpoint(
    raffle_id: Annotated[int, Path()], ctx: Admin, session: Session
) -> dict[str, Any]:
    from app.workers.raffles import enqueue_draw

    assert ctx.account.id is not None
    raffle = await svc.get_raffle(session, ctx.account.id, raffle_id, lock=True)
    await svc.start_draw(session, raffle)
    assert raffle.draw_started_at is not None
    body = await svc.raffle_detail(session, raffle)
    # Committed first: the worker may pick it up right away.
    started_at = raffle.draw_started_at
    await session.commit()
    await enqueue_draw(raffle_id, started_at)
    return body


@router.post("/{raffle_id}/entries/{entry_id}/notify")
async def notify_winner_endpoint(
    raffle_id: Annotated[int, Path()],
    entry_id: Annotated[int, Path()],
    payload: NotifyBody,
    ctx: Admin,
    session: Session,
) -> dict[str, Any]:
    assert ctx.account.id is not None
    raffle = await svc.get_raffle(session, ctx.account.id, raffle_id, lock=True)
    failed = await svc.notify(
        session,
        raffle,
        entry_id,
        public_message=payload.public_message,
        private_message=payload.private_message,
    )
    raffle = await svc.get_raffle(session, ctx.account.id, raffle_id)
    return {**await svc.raffle_detail(session, raffle), "failed": failed}


@router.post("/{raffle_id}/entries/{entry_id}/discard")
async def discard_winner_endpoint(
    raffle_id: Annotated[int, Path()],
    entry_id: Annotated[int, Path()],
    payload: DiscardBody,
    ctx: Admin,
    session: Session,
) -> dict[str, Any]:
    assert ctx.account.id is not None
    raffle = await svc.get_raffle(session, ctx.account.id, raffle_id, lock=True)
    await svc.discard(session, raffle, entry_id, payload.reason)
    body = await svc.raffle_detail(session, raffle)
    await session.commit()
    return body


__all__ = ["router"]
