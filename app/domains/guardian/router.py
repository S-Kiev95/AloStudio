"""``/api/v1/installation/guardian`` — the Guardian's reports in the panel.

Only the installation's operators (super admin) see it: it is about the
server, not about any account.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.domains.guardian import service
from app.domains.guardian.models import TRIGGER_MANUAL
from app.domains.installation.deps import require_operator
from app.domains.users.models import User

router = APIRouter(prefix="/api/v1/installation/guardian", tags=["guardian"])


@router.get("/reports")
async def index_reports(
    _operator: Annotated[User, Depends(require_operator)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The latest report with its data, and the previous ones without."""
    reports = await service.list_reports(session)
    return {
        "enabled": get_settings().guardian_enabled,
        "payload": [service.present(r, with_facts=(i == 0)) for i, r in enumerate(reports)],
    }


@router.post("/reports", status_code=status.HTTP_201_CREATED)
async def create_report(
    operator: Annotated[User, Depends(require_operator)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Read the server now. Works even with the daily report off."""
    report = await service.run_report(session, trigger=TRIGGER_MANUAL, requested_by_id=operator.id)
    return service.present(report, with_facts=True)


__all__ = ["router"]
