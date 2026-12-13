"""MCP tools — campaigns (one-off sends to a list of contacts).

A one-off campaign sends one message to each contact of its audience at
``scheduled_at`` (the scheduler runs every 5 minutes). On WhatsApp the
message must be an approved template: outside the 24 h window Meta refuses
free text.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from fastmcp import FastMCP
from sqlmodel import col, select

from app.core.i18n import user_locale
from app.domains.campaigns import service as campaign_service
from app.domains.campaigns import survey_stats
from app.domains.campaigns.presenters import present_campaign
from app.domains.contacts.models import Contact
from app.domains.forms import service as form_service
from app.domains.forms import stats as form_stats
from app.domains.forms.models import WhatsappForm
from app.domains.inboxes.models import CHANNEL_TYPE_WHATSAPP, Inbox, WhatsappChannel
from app.domains.polls import service as poll_service
from app.domains.polls import stats as poll_stats
from app.domains.polls.models import Poll
from app.domains.whatsapp.template_processor import (
    FILE_HEADERS,
    find_approved_template,
    header_format,
)
from app.mcp.context import current_mcp_context
from app.mcp.permissions import requires
from app.mcp.scopes import ensure_plan_allows_inbox

# The texts of a question the agent reads: enough to see the themes.
AGENT_TEXTS = 5
AGENT_TEXT_CHARS = 160
# More periods with activity than this go by week, then by month.
AGENT_PERIODS = 60


def _short(text: str) -> str:
    return text if len(text) <= AGENT_TEXT_CHARS else f"{text[:AGENT_TEXT_CHARS]}…"


def _activity(by_day: list[dict[str, Any]]) -> dict[str, Any]:
    """Sends and answers of the days that had any; by week (from Monday) or
    by month when there are too many days to read."""
    days = [(date.fromisoformat(d["date"]), d["sends"], d["answers"]) for d in by_day]
    days = [d for d in days if d[1] or d[2]]
    starts: dict[str, Callable[[date], date]] = {
        "day": lambda d: d,
        "week": lambda d: d - timedelta(days=d.weekday()),
        "month": lambda d: d.replace(day=1),
    }
    for per, start in starts.items():
        sends: Counter[date] = Counter()
        answers: Counter[date] = Counter()
        for day, sent, got in days:
            sends[start(day)] += sent
            answers[start(day)] += got
        keys = sorted(set(sends) | set(answers))
        if len(keys) <= AGENT_PERIODS or per == "month":
            break
    return {
        "per": per,
        "items": [{"from": k.isoformat(), "sends": sends[k], "answers": answers[k]} for k in keys],
    }


def _for_agent(stats: dict[str, Any], about: str) -> dict[str, Any]:
    """The statistics as the agent reads them, the most telling first (a
    long result gets cut at the end): the poll or form without its
    questions (``questions`` has them), the funnel, the answers, how fast,
    the sources, each question with a few of its texts, when people answer
    (per weekday, Monday first, and per hour) and the activity over time.
    Without the breakdown table: the same numbers again."""
    grid = stats.get("by_weekday_hour") or []
    questions = []
    for question in stats.get("questions") or []:
        question = dict(question)
        if question.get("top"):
            question["top"] = [
                {**item, "value": _short(str(item["value"]))}
                for item in question["top"][:AGENT_TEXTS]
            ]
        if question.get("recent"):
            question["recent"] = [_short(str(text)) for text in question["recent"][:AGENT_TEXTS]]
        questions.append(question)
    return {
        about: {k: v for k, v in stats[about].items() if k not in ("questions", "options")},
        "filters": stats["filters"],
        "funnel": stats["funnel"],
        "answers": stats["answers"],
        "timing": stats["timing"],
        "sources": stats["sources"],
        "questions": questions,
        "answers_by_weekday": [sum(day) for day in grid],
        "answers_by_hour": [sum(day[h] for day in grid) for h in range(24)] if grid else [],
        "activity": _activity(stats.get("by_day") or []),
    }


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
        ``id`` is the one get_poll_results and get_poll_stats take."""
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
        ``id`` is the one get_form_results, get_form_stats and
        get_form_crosstab take."""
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

    @mcp.tool(name="get_poll_stats")
    @requires("read", panel_admin=True)
    async def get_poll_stats(
        poll_id: int,
        since: str | None = None,
        until: str | None = None,
        source: str | None = None,
        utc_offset_hours: float | None = None,
    ) -> dict[str, Any]:
        """A poll's statistics, to explain how it went and recommend what to
        do next: ``funnel`` (per contact, for the sends of the period:
        reached, delivered, read, answered, still ``pending``, and the
        rates in %), ``timing`` (minutes from the send to the answer),
        ``sources`` (chat, each campaign, Instagram: their funnel; an
        answer belongs to the last send before it), ``questions`` (each
        option with its count and % of those who answered),
        ``answers_by_weekday`` (Monday first) and ``answers_by_hour`` (when
        people answer) and ``activity`` (sends and answers per day, or per
        week or month when it's long). Each contact has one answer, the last
        one.
        ``since`` / ``until`` (ISO 8601, optional; without an offset, in
        the asker's zone) limit the period;
        ``source`` (optional) keeps one origin: ``chat``, ``instagram``,
        ``campaign:<id>`` or ``other`` (answers with no send recorded), as
        ``sources`` names them. ``utc_offset_hours`` is the zone of the
        person asking (e.g. -3): days and hours are counted in it.
        """
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        poll = await ctx.session.get(Poll, poll_id)
        if poll is None or poll.account_id != ctx.account.id:
            raise ValueError(f"poll {poll_id} not found in this account")
        filters = survey_stats.filters_for_agent(since, until, source, utc_offset_hours)
        stats = await poll_stats.poll_stats(ctx.session, poll, filters, user_locale(ctx.user))
        return _for_agent(stats, "poll")

    @mcp.tool(name="get_form_stats")
    @requires("read", panel_admin=True)
    async def get_form_stats(
        form_id: int,
        since: str | None = None,
        until: str | None = None,
        source: str | None = None,
        utc_offset_hours: float | None = None,
    ) -> dict[str, Any]:
        """A form's statistics, to explain how it went and recommend what to
        do next: ``funnel``, ``timing``, ``sources``, ``answers_by_weekday``,
        ``answers_by_hour`` and ``activity`` as in get_poll_stats, and
        ``questions``: per question how many answered or left it blank, and
        by type the options with their % (``multi``: a person counts in
        each option they picked), numbers (average, median, range,
        ``buckets`` from ``low`` to ``high``), dates (first, last, per
        month) or texts (a few of the answers repeated most and of the
        latest ones: read them for the themes).
        ``since`` / ``until`` (ISO 8601, optional; without an offset, in
        the asker's zone) limit the period;
        ``source`` (optional) keeps one origin: ``chat``, ``instagram``,
        ``campaign:<id>`` or ``other`` (answers with no send recorded), as
        ``sources`` names them. ``utc_offset_hours`` is the zone of the
        person asking (e.g. -3): days and hours are counted in it.
        """
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        form = await ctx.session.get(WhatsappForm, form_id)
        if form is None or form.account_id != ctx.account.id:
            raise ValueError(f"form {form_id} not found in this account")
        filters = survey_stats.filters_for_agent(since, until, source, utc_offset_hours)
        stats = await form_stats.form_stats(ctx.session, form, filters, user_locale(ctx.user))
        return _for_agent(stats, "form")

    @mcp.tool(name="get_form_crosstab")
    @requires("read", panel_admin=True)
    async def get_form_crosstab(
        form_id: int,
        row: str,
        column: str,
        since: str | None = None,
        until: str | None = None,
        source: str | None = None,
        utc_offset_hours: float | None = None,
    ) -> dict[str, Any]:
        """Two option questions of a form crossed (``row`` and ``column`` are
        question keys, from get_form_stats): on the submissions that
        answered both, how many chose each pair of options and each cell's
        % of its row (e.g. of those who chose the morning shift, how many
        want Excel). ``since``, ``until``, ``source`` and
        ``utc_offset_hours`` as in get_form_stats."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        form = await ctx.session.get(WhatsappForm, form_id)
        if form is None or form.account_id != ctx.account.id:
            raise ValueError(f"form {form_id} not found in this account")
        filters = survey_stats.filters_for_agent(since, until, source, utc_offset_hours)
        return await form_stats.form_crosstab(ctx.session, form, row, column, filters)


__all__ = ["register"]
