"""Audit trail of external MCP tool calls (``mcp_audit_logs``).

Records who invoked which MCP tool through which app/token, and whether it
succeeded, failed, was denied or rate-limited — never storing secrets or
message bodies.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Index, String
from sqlalchemy import text as sa_text
from sqlmodel import Field, SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.mcp.context import open_mcp_session

log = logging.getLogger(__name__)


class MCPAuditLog(SQLModel, table=True):
    __tablename__ = "mcp_audit_logs"
    __table_args__ = (
        Index("ix_mcp_audit_logs_account_created_at", "account_id", "created_at"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        )
    )
    user_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger,
            ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    auth_kind: str = Field(sa_column=Column(String, nullable=False))
    app_name: str = Field(sa_column=Column(String, nullable=False))
    tool_name: str = Field(sa_column=Column(String, nullable=False))
    status: str = Field(sa_column=Column(String, nullable=False))
    error_message: str | None = Field(
        default=None, sa_column=Column(String, nullable=True)
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(
            DateTime(timezone=True),
            nullable=False,
            server_default=sa_text("now()"),
        ),
    )


async def record_mcp_audit(
    *,
    account_id: int | None,
    user_id: int | None,
    auth_kind: str,
    app_name: str | None,
    tool_name: str,
    status: str,
    error_message: str | None = None,
) -> None:
    """Persist an audit row in an independent transaction so denied/failed
    calls are still recorded when the tool transaction rolls back."""
    if account_id is None:
        return
    clean_err = (error_message or "").strip()[:500] or None
    try:
        async with open_mcp_session() as session:
            session.add(
                MCPAuditLog(
                    account_id=account_id,
                    user_id=user_id,
                    auth_kind=auth_kind,
                    app_name=(app_name or "MCP")[:120],
                    tool_name=tool_name[:120],
                    status=status[:32],
                    error_message=clean_err,
                )
            )
    except Exception as exc:  # noqa: BLE001 — never break a tool call on audit failure
        log.warning("mcp.audit_failed err=%s", type(exc).__name__)


async def list_mcp_audit_logs(
    session: AsyncSession, *, account_id: int, limit: int = 50
) -> list[dict[str, Any]]:
    capped = max(1, min(limit, 200))
    rows = (
        await session.exec(
            select(MCPAuditLog)
            .where(MCPAuditLog.account_id == account_id)
            .order_by(MCPAuditLog.id.desc())  # type: ignore[union-attr]
            .limit(capped)
        )
    ).all()
    return [
        {
            "id": r.id,
            "account_id": r.account_id,
            "user_id": r.user_id,
            "auth_kind": r.auth_kind,
            "app_name": r.app_name,
            "tool_name": r.tool_name,
            "status": r.status,
            "error_message": r.error_message,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


__all__ = ["MCPAuditLog", "list_mcp_audit_logs", "record_mcp_audit"]
