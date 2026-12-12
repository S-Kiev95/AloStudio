"""MCP tools — campaigns (one-off sends to a list of contacts).

A one-off campaign sends one message to each contact of its audience at
``scheduled_at`` (the scheduler runs every 5 minutes). On WhatsApp the
message must be an approved template: outside the 24 h window Meta refuses
free text.
"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP
from sqlmodel import col, select

from app.domains.campaigns import service as campaign_service
from app.domains.campaigns.presenters import present_campaign
from app.domains.contacts.models import Contact
from app.domains.forms import service as form_service
from app.domains.forms.models import WhatsappForm
from app.domains.inboxes.models import CHANNEL_TYPE_WHATSAPP, Inbox, WhatsappChannel
from app.domains.polls import service as poll_service
from app.domains.polls.models import Poll
from app.domains.whatsapp.template_processor import (
    FILE_HEADERS,
    find_approved_template,
    header_format,
)
from app.mcp.context import current_mcp_context
from app.mcp.permissions import requires
from app.mcp.scopes import ensure_plan_allows_inbox


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="list_campaigns")
    @requires("read", panel_admin=True)
    async def list_campaigns() -> dict[str, Any]:
        """The account's campaigns with their state (pending / completed),
        inbox, audience and schedule. ``id`` is the one the other campaign
        tools take. ``progress`` tells how far a WhatsApp send got:
        ``sending``, ``waiting_limit`` (the daily limit Meta gives the
        business is full) or ``blocked`` (Meta blocks the number; it goes
        on once the block is lifted)."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        rows = await campaign_service.list_campaigns(ctx.session, account_id=ctx.account.id)
        return {"campaigns": [present_campaign(c) for c in rows]}

    @mcp.tool(name="create_campaign")
    @requires("write", panel_admin=True)
    async def create_campaign(
        title: str,
        inbox_id: int,
        contact_ids: list[int],
        message: str,
        scheduled_at: str,
        template_name: str | None = None,
        template_language: str | None = None,
        template_params: list[str] | None = None,
        poll_id: int | None = None,
    ) -> dict[str, Any]:
        """Schedule a one-off campaign: ``message`` to each contact in
        ``contact_ids`` through ``inbox_id`` at ``scheduled_at`` (ISO 8601).

        On a WhatsApp inbox pass an approved template too
        (list_whatsapp_templates): ``template_name``, ``template_language``
        and ``template_params`` for its ``{{1}}``, ``{{2}}``… Meta charges
        each template delivered.

        ``poll_id`` (list_polls) sends the template as that poll: its
        quick-reply buttons must be the poll's options, in order, and each
        contact's tap is recorded as their answer (get_poll_results).

        A template whose ``opens_form`` is true (list_whatsapp_templates)
        has a button that opens a form; what each contact sends there comes
        back in get_form_results."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        if not contact_ids:
            raise ValueError("contact_ids can't be empty")
        inbox = await ctx.session.get(Inbox, inbox_id)
        if inbox is None or inbox.account_id != ctx.account.id:
            raise ValueError(f"inbox {inbox_id} not found in this account")
        await ensure_plan_allows_inbox(ctx.session, account_id=ctx.account.id, inbox=inbox)
        wanted = set(contact_ids)
        rows = (
            await ctx.session.exec(
                select(Contact.id).where(
                    Contact.account_id == ctx.account.id,
                    col(Contact.id).in_(wanted),
                )
            )
        ).all()
        found = {cid for cid in rows if cid is not None}
        if missing := sorted(wanted - found):
            raise ValueError(f"contacts not found in this account: {missing}")

        if poll_id is not None and inbox.channel_type != CHANNEL_TYPE_WHATSAPP:
            raise ValueError("poll_id needs a WhatsApp inbox and a template with its options")
        template: dict[str, Any] | None = None
        if inbox.channel_type == CHANNEL_TYPE_WHATSAPP:
            if not (template_name and template_language):
                raise ValueError(
                    "a WhatsApp campaign needs an approved template "
                    "(template_name and template_language)"
                )
            channel = await ctx.session.get(WhatsappChannel, inbox.channel_id)
            approved = find_approved_template(
                channel.message_templates if channel else None, template_name, template_language
            )
            if approved is not None and header_format(approved) in FILE_HEADERS:
                raise ValueError(
                    f"template {template_name!r} has a {header_format(approved)} header: "
                    "create the campaign in AloStudio, where the file is picked"
                )
            template = {
                "name": template_name,
                "language": template_language,
                "processed_params": {
                    "body": {
                        str(i): str(v) for i, v in enumerate(template_params or [], start=1)
                    }
                },
            }
            if poll_id is not None:
                template["poll_id"] = poll_id

        campaign = await campaign_service.create_campaign(
            ctx.session,
            account_id=ctx.account.id,
            payload={
                "title": title,
                "message": message,
                "inbox_id": inbox_id,
                "campaign_type": "one_off",
                "scheduled_at": scheduled_at,
                "audience": [{"type": "Contact", "id": cid} for cid in sorted(found)],
                "sender_id": ctx.user.id,
                "template_params": template,
            },
        )
        return present_campaign(campaign)

    @mcp.tool(name="get_campaign_result")
    @requires("read", panel_admin=True)
    async def get_campaign_result(campaign_id: int) -> dict[str, Any]:
        """Delivery figures of a campaign: messages sent, delivered, read,
        failed and replies."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        campaign = await campaign_service.fetch_campaign_by_display_id(
            ctx.session, account_id=ctx.account.id, display_id=campaign_id
        )
        if campaign is None:
            raise ValueError(f"campaign {campaign_id} not found in this account")
        return {
            "campaign": present_campaign(campaign),
            "result": await campaign_service.campaign_analytics(
                ctx.session, campaign=campaign
            ),
        }

    @mcp.tool(name="list_polls")
    @requires("read", panel_admin=True)
    async def list_polls() -> dict[str, Any]:
        """The account's WhatsApp polls (a question with buttons or a list,
        sent from a chat), newest first, with how many contacts answered.
        ``id`` is the one get_poll_results takes."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        return {"polls": await poll_service.list_polls(ctx.session, ctx.account.id)}

    @mcp.tool(name="get_poll_results")
    @requires("read", panel_admin=True)
    async def get_poll_results(poll_id: int) -> dict[str, Any]:
        """How many contacts chose each option of a poll, and who answered
        what (a contact who answers again replaces their answer)."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        poll = await ctx.session.get(Poll, poll_id)
        if poll is None or poll.account_id != ctx.account.id:
            raise ValueError(f"poll {poll_id} not found in this account")
        return await poll_service.poll_report(ctx.session, poll)

    @mcp.tool(name="list_forms")
    @requires("read", panel_admin=True)
    async def list_forms() -> dict[str, Any]:
        """The account's WhatsApp forms (several questions on one or more
        pages, opened from a chat message or a template button), newest
        first, with their questions and how many times they were sent back.
        ``id`` is the one get_form_results takes."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        return {"forms": await form_service.list_forms(ctx.session, ctx.account.id)}

    @mcp.tool(name="get_form_results")
    @requires("read", panel_admin=True)
    async def get_form_results(form_id: int) -> dict[str, Any]:
        """Every submission of a form (who, when and their answers by
        question ``key``), newest first, and how many chose each option of
        its option questions. A contact may send a form more than once."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        form = await ctx.session.get(WhatsappForm, form_id)
        if form is None or form.account_id != ctx.account.id:
            raise ValueError(f"form {form_id} not found in this account")
        return await form_service.form_report(ctx.session, form)


__all__ = ["register"]
