"""Complaints endpoints (CRM → Reclamos, Ajustes → Reclamos).

Route map, under ``/api/v1/accounts/{account_id}/complaints``:
  * ``GET    /settings``       — whether the AIs take complaints and how (anyone
    in the account)
  * ``PUT    /settings``       — ``{enabled?, id_label?, id_field?, ask_for?,
    rules?}`` (admins)
  * ``GET    ``                — filters: status (``open`` or one), via,
    identity, assessment (one or ``none``), q, contact_id, page
  * ``GET    /{id}``
  * ``PATCH  /{id}``           — ``{status?, identity_verified?, notes?}``: a
    person's review
  * ``POST   /{id}/assess``    — the AI's view, once more
  * ``DELETE /{id}``           — admins

Who sees a complaint: the administrators, and the members of the inbox it
came in through. Errors carry ``code`` (``complaints.<code>``).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context, require_admin
from app.core.errors import ChatwootHTTPException
from app.domains.complaints import service
from app.domains.complaints.models import Complaint

router = APIRouter(prefix="/api/v1/accounts/{account_id}/complaints", tags=["complaints"])

_NOT_FOUND = {"error": "Resource could not be found"}


class SettingsBody(BaseModel):
    enabled: bool | None = None
    id_label: str | None = None
    id_field: str | None = None
    ask_for: str | None = None
    rules: str | None = None


class ReviewBody(BaseModel):
    status: str | None = None
    identity_verified: bool | None = None
    notes: str | None = None


def _account_id(ctx: AccountContext) -> int:
    assert ctx.account.id is not None
    return ctx.account.id


def _user_id(ctx: AccountContext) -> int:
    assert ctx.user.id is not None
    return ctx.user.id


async def _complaint(session: AsyncSession, ctx: AccountContext, complaint_id: int) -> Complaint:
    row = await service.get_complaint(
        session, account_id=_account_id(ctx), user_id=_user_id(ctx), complaint_id=complaint_id
    )
    if row is None:
        raise ChatwootHTTPException(status_code=404, detail=_NOT_FOUND)
    return row


async def _present(session: AsyncSession, row: Complaint) -> dict[str, Any]:
    return (await service.present_many(session, [row]))[0]


@router.get("/settings")
async def show_settings(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    return service.present_settings(await service.settings_for(session, _account_id(ctx)))


@router.put("/settings")
async def update_settings(
    body: SettingsBody,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await service.save_settings(
        session, _account_id(ctx), body.model_dump(exclude_unset=True)
    )
    return service.present_settings(row)


@router.get("")
async def index(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    status: Annotated[str | None, Query()] = None,
    via: Annotated[str | None, Query()] = None,
    identity: Annotated[str | None, Query()] = None,
    assessment: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
    contact_id: Annotated[int | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
) -> dict[str, Any]:
    rows, total, by_status = await service.list_complaints(
        session,
        account_id=_account_id(ctx),
        user_id=_user_id(ctx),
        status=status,
        via=via,
        identity=identity,
        assessment=assessment,
        q=q,
        contact_id=contact_id,
        page=page,
    )
    return {
        "payload": await service.present_many(session, rows),
        "meta": {
            "count": total,
            "page": page,
            "per_page": service.PAGE_SIZE,
            "by_status": by_status,
        },
    }


@router.get("/{complaint_id}")
async def show(
    complaint_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    return await _present(session, await _complaint(session, ctx, complaint_id))


@router.patch("/{complaint_id}")
async def update(
    complaint_id: Annotated[int, Path()],
    body: ReviewBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await _complaint(session, ctx, complaint_id)
    await service.review(session, row, body.model_dump(exclude_unset=True), user_id=_user_id(ctx))
    return await _present(session, row)


@router.post("/{complaint_id}/assess")
async def assess_again(
    complaint_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    from app.domains.complaints.assessment import assess

    row = await _complaint(session, ctx, complaint_id)
    if not service.assessment_available():
        raise ChatwootHTTPException(
            status_code=422,
            detail={
                "message": "Falta la clave de OpenAI en Ajustes → Instalación.",
                "code": "complaints.assessment_unavailable",
            },
        )
    await assess(session, row, again=True)
    return await _present(session, row)


@router.delete("/{complaint_id}")
async def destroy(
    complaint_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await _complaint(session, ctx, complaint_id)
    await service.delete(session, row)
    return {"deleted": True}
