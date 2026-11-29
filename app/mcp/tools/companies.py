"""MCP tools — CRM companies, contact lifecycle stages and contact origin."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from app.domains.contacts.models import Contact
from app.domains.conversations.models import Conversation
from app.domains.crm import companies as companies_svc
from app.domains.crm import origin as origin_svc
from app.domains.crm.models import CrmCompany
from app.domains.lifecycle import service as lifecycle_svc
from app.mcp.context import current_mcp_context
from app.mcp.permissions import requires


async def _find_contact(contact_id: int) -> Contact:
    ctx = current_mcp_context()
    contact = await ctx.session.get(Contact, contact_id)
    if contact is None or contact.account_id != ctx.account.id:
        raise ValueError(f"contact {contact_id} not found in this account")
    return contact


async def _find_company(company_id: int) -> CrmCompany:
    ctx = current_mcp_context()
    assert ctx.account.id is not None
    company = await companies_svc.get_company(
        ctx.session, account_id=ctx.account.id, company_id=company_id
    )
    if company is None:
        raise ValueError(f"company {company_id} not found in this account")
    return company


def _present_company(company: CrmCompany, *, contacts_count: int = 0) -> dict[str, Any]:
    return {
        "id": company.id,
        "name": company.name,
        "website": company.website,
        "email": company.email,
        "phone": company.phone,
        "address": company.address,
        "tax_id": company.tax_id,
        "notes": company.notes,
        "contacts_count": contacts_count,
        "created_at": company.created_at.isoformat() if company.created_at else None,
    }


def register(mcp: FastMCP) -> None:
    # --- Companies ----------------------------------------------------------
    @mcp.tool(name="list_companies")
    @requires("read")
    async def list_companies(
        query: str | None = None,
        contact_id: int | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        """List CRM companies on the current account, optionally filtered by name or contact."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        rows = await companies_svc.list_companies(
            ctx.session,
            account_id=ctx.account.id,
            q=query,
            contact_id=contact_id,
            limit=limit,
        )
        counts = await companies_svc.contact_counts(
            ctx.session, [c.id for c in rows if c.id is not None]
        )
        return {
            "companies": [
                _present_company(c, contacts_count=counts.get(c.id or 0, 0))
                for c in rows
            ]
        }

    @mcp.tool(name="show_company")
    @requires("read")
    async def show_company(company_id: int) -> dict[str, Any]:
        """Show a company and the contacts linked to it."""
        ctx = current_mcp_context()
        company = await _find_company(company_id)
        contacts = await companies_svc.company_contacts(ctx.session, company)
        return {
            **_present_company(company, contacts_count=len(contacts)),
            "contacts": [
                {
                    "id": c.id,
                    "name": c.name,
                    "email": c.email,
                    "phone_number": c.phone_number,
                }
                for c in contacts
            ],
        }

    @mcp.tool(name="create_company")
    @requires("write")
    async def create_company(
        name: str,
        website: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        address: str | None = None,
        tax_id: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Create a CRM company (organization)."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        company = await companies_svc.save_company(
            ctx.session,
            account_id=ctx.account.id,
            company=None,
            payload={
                "name": name,
                "website": website,
                "email": email,
                "phone": phone,
                "address": address,
                "tax_id": tax_id,
                "notes": notes,
            },
        )
        return _present_company(company, contacts_count=0)

    @mcp.tool(name="update_company")
    @requires("write")
    async def update_company(
        company_id: int,
        name: str | None = None,
        website: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        address: str | None = None,
        tax_id: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Update fields on an existing CRM company; omitted fields stay unchanged."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        company = await _find_company(company_id)
        payload = {
            k: v
            for k, v in {
                "name": name,
                "website": website,
                "email": email,
                "phone": phone,
                "address": address,
                "tax_id": tax_id,
                "notes": notes,
            }.items()
            if v is not None
        }
        updated = await companies_svc.save_company(
            ctx.session,
            account_id=ctx.account.id,
            company=company,
            payload=payload,
        )
        counts = await companies_svc.contact_counts(
            ctx.session, [updated.id] if updated.id is not None else []
        )
        return _present_company(updated, contacts_count=counts.get(updated.id or 0, 0))

    @mcp.tool(name="delete_company")
    @requires("admin")
    async def delete_company(company_id: int) -> dict[str, Any]:
        """Delete a CRM company and unlink its contacts."""
        ctx = current_mcp_context()
        company = await _find_company(company_id)
        await companies_svc.delete_company(ctx.session, company=company)
        return {"deleted": company_id}

    @mcp.tool(name="set_contact_company")
    @requires("write")
    async def set_contact_company(
        contact_id: int, company_id: int | None = None
    ) -> dict[str, Any]:
        """Link ``contact_id`` to ``company_id`` (or pass ``null`` to unlink)."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        company = await _find_company(company_id) if company_id is not None else None
        contact = await companies_svc.set_contact_company(
            ctx.session,
            account_id=ctx.account.id,
            contact_id=contact_id,
            company=company,
        )
        return {"contact_id": contact.id, "company_id": contact.company_id}

    # --- Contact Lifecycle Stages -------------------------------------------
    @mcp.tool(name="list_contact_stages")
    @requires("read")
    async def list_contact_stages() -> dict[str, Any]:
        """Return whether contact lifecycle stages are enabled and the ordered stage list."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        return await lifecycle_svc.present_settings(ctx.session, ctx.account.id)

    @mcp.tool(name="get_contact_stage")
    @requires("read")
    async def get_contact_stage(contact_id: int) -> dict[str, Any]:
        """Return the current lifecycle stage of a contact."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        await _find_contact(contact_id)
        info = await lifecycle_svc.contact_stage(
            ctx.session, account_id=ctx.account.id, contact_id=contact_id
        )
        changed_at = info.get("changed_at")
        return {
            "contact_id": contact_id,
            "stage": info.get("stage"),
            "changed_at": changed_at.isoformat() if changed_at else None,
            "changed_by": info.get("changed_by"),
        }

    @mcp.tool(name="set_contact_stage")
    @requires("write")
    async def set_contact_stage(
        contact_id: int,
        stage_key: str | None = None,
        conversation_id: int | None = None,
    ) -> dict[str, Any]:
        """Move a contact to ``stage_key`` (see ``list_contact_stages``), or
        pass ``null`` to clear their stage."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        contact = await _find_contact(contact_id)
        conv: Conversation | None = None
        if conversation_id is not None:
            conv = await ctx.session.get(Conversation, conversation_id)
            if conv is None or conv.account_id != ctx.account.id:
                raise ValueError(f"conversation {conversation_id} not found in this account")
        actor = ctx.user if ctx.user.id is not None else None
        try:
            info = await lifecycle_svc.set_stage(
                ctx.session,
                account_id=ctx.account.id,
                contact=contact,
                stage_key=stage_key,
                user=actor,
                conversation=conv,
            )
        except ValueError as exc:
            code = str(exc)
            if code == "disabled":
                raise ValueError(
                    "Las etapas del contacto están desactivadas en esta cuenta "
                    "(Ajustes → Etapas del contacto)."
                ) from exc
            cfg = await lifecycle_svc.present_settings(ctx.session, ctx.account.id)
            valid = [s["key"] for s in cfg["stages"]]
            raise ValueError(f"stage_key inválido; opciones válidas: {valid}") from exc

        changed_at = info.get("changed_at")
        return {
            "contact_id": contact_id,
            "stage": info.get("stage"),
            "changed_at": changed_at.isoformat() if changed_at else None,
            "changed_by": info.get("changed_by"),
        }

    # --- Contact Origin -----------------------------------------------------
    @mcp.tool(name="get_contact_origin")
    @requires("read")
    async def get_contact_origin(contact_id: int) -> dict[str, Any]:
        """Return how a contact first reached the business (channel, ad, referral, etc.)."""
        contact = await _find_contact(contact_id)
        return {
            "contact_id": contact.id,
            "origin": origin_svc.present_origin(contact),
            "available_sources": list(origin_svc.SOURCES),
            "available_channels": list(origin_svc.CHANNELS),
        }

    @mcp.tool(name="set_contact_origin")
    @requires("write")
    async def set_contact_origin(
        contact_id: int,
        source: str | None = None,
        channel: str | None = None,
        detail: str | None = None,
    ) -> dict[str, Any]:
        """Set or clear (``source=null``) a contact's acquisition origin."""
        ctx = current_mcp_context()
        contact = await _find_contact(contact_id)
        try:
            origin_svc.set_origin(
                contact, source=source, channel=channel, detail=detail
            )
        except ValueError as exc:
            raise ValueError(
                f"{exc}; sources={list(origin_svc.SOURCES)}, channels={list(origin_svc.CHANNELS)}"
            ) from exc
        ctx.session.add(contact)
        await ctx.session.flush()
        return {
            "contact_id": contact.id,
            "origin": origin_svc.present_origin(contact),
        }


__all__ = ["register"]
