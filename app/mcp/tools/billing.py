"""MCP tools — CRM collections / receivables (cobranzas).

Wraps :mod:`app.domains.crm.billing` so connected assistants can inspect
overdue balances, contact statements, installment plans, payment previews
and record customer payments.
"""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from app.domains.crm import billing as billing_svc
from app.domains.crm.models import CrmOpportunity
from app.mcp.context import current_mcp_context
from app.mcp.permissions import requires


async def _find_opportunity(opportunity_id: int) -> CrmOpportunity:
    ctx = current_mcp_context()
    opp = await ctx.session.get(CrmOpportunity, opportunity_id)
    if opp is None or opp.account_id != ctx.account.id:
        raise ValueError(f"opportunity {opportunity_id} not found in this account")
    return opp


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="get_receivables_summary")
    @requires("read")
    async def get_receivables_summary(as_of: str | None = None) -> dict[str, Any]:
        """Account-wide receivables summary grouped by currency: total to
        collect, overdue, collected this month, credit balance and debtor counts."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        today = billing_svc.parse_date(as_of, "as_of")
        return await billing_svc.get_receivables_summary(
            ctx.session, account_id=ctx.account.id, as_of=today
        )

    @mcp.tool(name="list_receivables")
    @requires("read")
    async def list_receivables(
        status: Literal["overdue", "pending", "paid"] | None = None,
        owner_id: int | None = None,
        query: str | None = None,
        sort: Literal["overdue", "owed", "next_due"] = "overdue",
        order: Literal["asc", "desc"] = "desc",
        page: int = 1,
        per_page: int = 25,
        as_of: str | None = None,
    ) -> dict[str, Any]:
        """List contacts/opportunities with open or paid receivables."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        today = billing_svc.parse_date(as_of, "as_of")
        return await billing_svc.list_receivables(
            ctx.session,
            account_id=ctx.account.id,
            status=status,
            owner_id=owner_id,
            q=query,
            sort=sort,
            order=order,
            page=max(1, page),
            per_page=min(max(1, per_page), 100),
            as_of=today,
        )

    @mcp.tool(name="get_contact_statement")
    @requires("read")
    async def get_contact_statement(
        contact_id: int, as_of: str | None = None
    ) -> dict[str, Any]:
        """Full account statement of a contact: won opportunities, installments,
        payments, credit balance and net amount owed per currency."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        today = billing_svc.parse_date(as_of, "as_of")
        return await billing_svc.get_contact_statement(
            ctx.session,
            account_id=ctx.account.id,
            contact_id=contact_id,
            as_of=today,
        )

    @mcp.tool(name="get_opportunity_billing")
    @requires("read")
    async def get_opportunity_billing(
        opportunity_id: int, as_of: str | None = None
    ) -> dict[str, Any]:
        """Payment terms, installment schedule and paid/remaining amounts of an opportunity."""
        ctx = current_mcp_context()
        opp = await _find_opportunity(opportunity_id)
        today = billing_svc.parse_date(as_of, "as_of")
        return await billing_svc.get_opportunity_billing(
            ctx.session, opportunity=opp, as_of=today
        )

    @mcp.tool(name="set_opportunity_billing")
    @requires("write")
    async def set_opportunity_billing(
        opportunity_id: int,
        payment_terms: Literal["cash", "credit", "installments"] | None,
        due_on: str | None = None,
        count: int | None = None,
        first_due_on: str | None = None,
        frequency: Literal["monthly", "every_n_days"] = "monthly",
        interval_days: int | None = None,
        installments: list[dict[str, Any]] | None = None,
        register_payment: bool = False,
        payment_method: str | None = None,
        paid_on: str | None = None,
        payment_note: str | None = None,
    ) -> dict[str, Any]:
        """Configure payment terms (``cash``, ``credit`` or ``installments``)
        on a won opportunity. For automatic installments pass ``count`` and
        ``first_due_on`` (YYYY-MM-DD)."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        opp = await _find_opportunity(opportunity_id)
        payload: dict[str, Any] = {
            "payment_terms": payment_terms,
            "due_on": due_on,
            "register_payment": register_payment,
            "payment_method": payment_method,
            "paid_on": paid_on,
            "payment_note": payment_note,
        }
        if installments is not None:
            payload["installments"] = installments
        elif count is not None or first_due_on is not None:
            payload["generate"] = {
                "count": count,
                "first_due_on": first_due_on,
                "frequency": frequency,
                "interval_days": interval_days,
            }
        summary, created_payment = await billing_svc.set_opportunity_billing(
            ctx.session,
            account_id=ctx.account.id,
            opportunity=opp,
            payload=payload,
            user_id=ctx.user.id,
        )
        out: dict[str, Any] = {"billing": summary}
        if created_payment is not None:
            presented = await billing_svc.present_payments(ctx.session, [created_payment])
            out["payment"] = presented[0] if presented else None
        return out

    @mcp.tool(name="list_payments")
    @requires("read")
    async def list_payments(
        contact_id: int | None = None,
        opportunity_id: int | None = None,
        method: str | None = None,
        from_date: str | None = None,
        to_date: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """List recorded payments with their installment/opportunity allocations."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        rows = await billing_svc.list_payments(
            ctx.session,
            account_id=ctx.account.id,
            contact_id=contact_id,
            opportunity_id=opportunity_id,
            method=method,
            from_date=billing_svc.parse_date(from_date, "from_date"),
            to_date=billing_svc.parse_date(to_date, "to_date"),
            limit=min(max(1, limit), 200),
        )
        return {"payments": await billing_svc.present_payments(ctx.session, rows)}

    @mcp.tool(name="preview_payment")
    @requires("read")
    async def preview_payment(
        contact_id: int,
        amount: float | str,
        currency: str | None = None,
        allocation_mode: Literal["auto", "manual"] = "auto",
        allocations: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Preview how a payment from ``contact_id`` would be allocated across
        open installments and opportunities without saving anything."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        return await billing_svc.preview_payment(
            ctx.session,
            account_id=ctx.account.id,
            payload={
                "contact_id": contact_id,
                "amount": amount,
                "currency": currency,
                "allocation_mode": allocation_mode,
                "allocations": allocations,
            },
        )

    @mcp.tool(name="create_payment")
    @requires("write")
    async def create_payment(
        contact_id: int,
        amount: float | str,
        currency: str | None = None,
        paid_on: str | None = None,
        method: str | None = None,
        note: str | None = None,
        allocation_mode: Literal["auto", "manual"] | None = None,
        allocations: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Record a customer payment and allocate it automatically (oldest due
        installments first) or manually."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        payment = await billing_svc.create_payment(
            ctx.session,
            account_id=ctx.account.id,
            payload={
                "contact_id": contact_id,
                "amount": amount,
                "currency": currency,
                "paid_on": paid_on,
                "method": method,
                "note": note,
                "allocation_mode": allocation_mode,
                "allocations": allocations,
            },
            user_id=ctx.user.id,
        )
        presented = await billing_svc.present_payments(ctx.session, [payment])
        return presented[0]


__all__ = ["register"]
