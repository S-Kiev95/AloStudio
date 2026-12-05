"""An account's data export in the panel (F19, multitenant paso 5).

Route map, under ``/api/v1/accounts/{account_id}/data_exports``, for
administrators only — and also without a paid plan
(:func:`~app.core.deps.require_billing_admin`): an account that stopped
paying keeps its data, so it can take it:

* ``GET    ""``              — the latest exports;
* ``POST   ""``              — ``{include_files}``: ask for one;
* ``GET    /{id}/download``  — the ZIP, while it lasts;
* ``DELETE /{id}``           — delete the ZIP before its days go by.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, require_billing_admin
from app.core.errors import ChatwootHTTPException
from app.domains.data_export import service as svc
from app.domains.data_export.models import DataExport

router = APIRouter(prefix="/api/v1/accounts/{account_id}/data_exports", tags=["data_export"])


def _unix(value: Any) -> int | None:
    return int(value.timestamp()) if value is not None else None


def present(export: DataExport, names: dict[int, str]) -> dict[str, Any]:
    return {
        "id": export.id,
        "status": export.status,
        "include_files": export.include_files,
        "error": export.error,
        "filename": export.filename,
        "size_bytes": export.size_bytes,
        "missing_files": export.missing_files,
        "requested_by_id": export.requested_by_id,
        "requested_by_name": names.get(export.requested_by_id or 0),
        "downloads": export.downloads,
        "available": svc.available(export),
        "created_at": _unix(export.created_at),
        "started_at": _unix(export.started_at),
        "finished_at": _unix(export.finished_at),
        "expires_at": _unix(export.expires_at),
        "last_downloaded_at": _unix(export.last_downloaded_at),
    }


async def _names(session: AsyncSession, exports: list[DataExport]) -> dict[int, str]:
    from app.domains.users.models import User

    ids = {e.requested_by_id for e in exports if e.requested_by_id is not None}
    if not ids:
        return {}
    rows = (await session.exec(select(User.id, User.name, User.email).where(col(User.id).in_(ids)))).all()
    return {user_id: name or email or "" for user_id, name, email in rows if user_id is not None}


@router.get("")
async def index(
    ctx: Annotated[AccountContext, Depends(require_billing_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    exports = await svc.list_exports(session, ctx.account.id)
    names = await _names(session, exports)
    return {
        "exports": [present(e, names) for e in exports],
        "kept_days": svc.KEPT.days,
        "per_day": svc.PER_DAY,
    }


class CreateBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    include_files: bool = False


@router.post("")
async def create(
    body: CreateBody,
    ctx: Annotated[AccountContext, Depends(require_billing_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    export = await svc.request_export(
        session, account_id=ctx.account.id, user_id=ctx.user.id, include_files=body.include_files
    )
    answer = present(export, await _names(session, [export]))
    await session.commit()
    from app.workers.data_export import enqueue_export

    await enqueue_export(export.id)  # type: ignore[arg-type]
    return answer


@router.get("/{export_id}/download")
async def download(
    export_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_billing_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> StreamingResponse:
    assert ctx.account.id is not None
    export = await svc.get_export(session, ctx.account.id, export_id)
    if not svc.available(export):
        raise ChatwootHTTPException(
            status_code=410, detail={"message": "Esta exportación ya no está disponible."}
        )
    # Counted once the store answered: a failed read is not a download.
    response = await svc.stream(export)
    await svc.record_download(session, export, ctx.user.id)
    await session.commit()
    return response


@router.delete("/{export_id}")
async def destroy(
    export_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_billing_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    export = await svc.get_export(session, ctx.account.id, export_id)
    url = await svc.discard(session, export)
    answer = present(export, await _names(session, [export]))
    # The file goes once the row says so for good.
    await session.commit()
    await svc.delete_stored([url])
    return answer
