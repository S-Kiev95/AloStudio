"""Statistics of a form (F20), by period and source
(:mod:`app.domains.campaigns.survey_stats`), and two option questions
crossed (:func:`form_crosstab`).

A form goes out in a chat (``content_attributes["whatsapp_form"]``), on
Instagram as a link (``content_attributes["instagram_form"]``, F21) or in a
template whose FLOW button opens one of its Flows: the messages of those
templates, by name, in the inboxes of every number of that WhatsApp account
(the template is matched by its name in the cache, so a template renamed or
deleted on Meta stops counting its old sends). A contact may send a form
more than once; each submission counts.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, or_
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.campaigns import survey_stats as stats
from app.domains.conversations.models import Message
from app.domains.forms.models import WhatsappForm, WhatsappFormResponse
from app.domains.forms.service import (
    CHOICE_TYPES,
    FORM_KEY,
    _flows_on_meta,
    _opens,
    _unprocessable,
    present_form,
)
from app.domains.inboxes.models import (
    CHANNEL_TYPE_WHATSAPP,
    WHATSAPP_PROVIDER_CLOUD,
    Inbox,
    WhatsappChannel,
)
from app.domains.instagram.web_form import KEY as INSTAGRAM_FORM_KEY


async def _templates(session: AsyncSession, form: WhatsappForm) -> list[Any]:
    """For each WhatsApp account the form has a Flow on: the messages of the
    templates that open it, in the inboxes of all its numbers."""
    table = WhatsappChannel.__table__  # type: ignore[attr-defined]
    match: list[Any] = []
    for waba, entry, _ in await _flows_on_meta(session, form):
        channels = (
            await session.exec(
                select(WhatsappChannel).where(
                    WhatsappChannel.account_id == form.account_id,
                    WhatsappChannel.provider == WHATSAPP_PROVIDER_CLOUD,
                    table.c.provider_config["business_account_id"].astext == waba,
                )
            )
        ).all()
        names = sorted(
            {
                str(template["name"])
                for channel in channels
                for template in channel.message_templates or []
                if _opens(template, str(entry["id"])) and template.get("name")
            }
        )
        if names:
            inboxes = select(Inbox.id).where(
                col(Inbox.channel_id).in_([c.id for c in channels]),
                Inbox.channel_type == CHANNEL_TYPE_WHATSAPP,
            )
            match.append(
                and_(
                    col(Message.inbox_id).in_(inboxes),
                    Message.additional_attributes["template_params"]["name"].astext.in_(names),
                )
            )
    return match


async def _sends(session: AsyncSession, form: WhatsappForm) -> list[stats.Send]:
    return await stats.sends_of(
        session,
        account_id=form.account_id,
        since=form.created_at,
        match=or_(
            Message.content_attributes[FORM_KEY]["form_id"].astext == str(form.id),
            Message.content_attributes[INSTAGRAM_FORM_KEY]["form_id"].astext == str(form.id),
            *await _templates(session, form),
        ),
        instagram=Message.content_attributes[INSTAGRAM_FORM_KEY].isnot(None),
    )


async def _answers(session: AsyncSession, form: WhatsappForm) -> list[stats.Answer]:
    rows = (
        await session.exec(
            select(
                WhatsappFormResponse.contact_id,
                WhatsappFormResponse.submitted_at,
                WhatsappFormResponse.answers,
            ).where(WhatsappFormResponse.form_id == form.id)
        )
    ).all()
    return [
        stats.Answer(contact_id=contact_id, at=at, values=dict(answers or {}))
        for contact_id, at, answers in rows
    ]


async def _in_period(
    session: AsyncSession, form: WhatsappForm, filters: stats.Filters
) -> tuple[dict[str, Any], list[stats.Answer], int]:
    sends = await _sends(session, form)
    answers = await _answers(session, form)
    labels = await stats.campaign_labels(session, form.account_id, sends)
    body, in_period = stats.overview(sends=sends, answers=answers, filters=filters, labels=labels)
    return body, in_period, len(answers)


def _questions(form: WhatsappForm) -> list[dict[str, Any]]:
    return [q for q in form.questions or [] if isinstance(q, dict) and q.get("key")]


async def form_stats(
    session: AsyncSession, form: WhatsappForm, filters: stats.Filters, locale: str
) -> dict[str, Any]:
    """Who got the form and who sent it back, how fast, when, from which
    source, and what each question's answers say, in the period; plus the
    rows of the breakdown table in ``locale``."""
    body, in_period, total = await _in_period(session, form, filters)
    per_contact: dict[int, int] = {}
    for answer in in_period:
        per_contact[answer.contact_id] = per_contact.get(answer.contact_id, 0) + 1
    body["answers"]["repeat_contacts"] = sum(1 for n in per_contact.values() if n > 1)
    body["questions"] = [
        stats.question_summary(q, [a.values.get(q["key"]) for a in in_period])
        for q in _questions(form)
    ]
    body["breakdown"] = stats.breakdown_rows(body, locale)
    return {"form": present_form(form, total), **body}


def _picks(value: Any, options: list[str]) -> list[int]:
    picked = value if isinstance(value, list) else [value]
    return [
        options.index(p)
        for p in dict.fromkeys(x for x in picked if isinstance(x, str))
        if p in options
    ]


async def form_crosstab(
    session: AsyncSession,
    form: WhatsappForm,
    row_key: str,
    column_key: str,
    filters: stats.Filters,
) -> dict[str, Any]:
    """Two option questions crossed, on the submissions of the period that
    answered both: how many chose each pair of options, and each cell's
    share of its row (of those who chose that row's option, how many chose
    the column's). 422 unless both are option questions of the form."""
    by_key = {str(q["key"]): q for q in _questions(form) if q.get("type") in CHOICE_TYPES}
    if row_key not in by_key or column_key not in by_key or row_key == column_key:
        raise _unprocessable("Elegí dos preguntas de opciones distintas del formulario.")
    row_q, col_q = by_key[row_key], by_key[column_key]
    row_options = [str(o) for o in row_q.get("options") or []]
    col_options = [str(o) for o in col_q.get("options") or []]
    answers = await _answers(session, form)
    # The sends only tell the answers' sources apart.
    sends = await _sends(session, form) if filters.source else []
    in_period = stats.answers_in(sends, answers, filters)
    cells = [[0] * len(col_options) for _ in row_options]
    row_totals = [0] * len(row_options)
    col_totals = [0] * len(col_options)
    total = 0
    for answer in in_period:
        rows = _picks(answer.values.get(row_key), row_options)
        cols = _picks(answer.values.get(column_key), col_options)
        if not rows or not cols:
            continue
        total += 1
        for r in rows:
            row_totals[r] += 1
            for c in cols:
                cells[r][c] += 1
        for c in cols:
            col_totals[c] += 1

    def pct(part: int, whole: int) -> float | None:
        return round(part * 100 / whole, 1) if whole else None

    return {
        "row": {"key": row_key, "label": row_q.get("label"), "options": row_options},
        "column": {"key": column_key, "label": col_q.get("label"), "options": col_options},
        "total": total,
        "rows": [
            {
                "option": option,
                "total": row_totals[i],
                "cells": [
                    {"count": cells[i][j], "percent": pct(cells[i][j], row_totals[i])}
                    for j in range(len(col_options))
                ],
            }
            for i, option in enumerate(row_options)
        ],
        "column_totals": [
            {"option": option, "count": col_totals[j], "percent": pct(col_totals[j], total)}
            for j, option in enumerate(col_options)
        ],
    }


def crosstab_table(crosstab: dict[str, Any], total_label: str) -> tuple[list[str], list[list[Any]]]:
    """The crossing as spreadsheet rows: a row per option of the first
    question, a column per option of the second, with their totals."""
    headers = [
        f"{crosstab['row']['label']} / {crosstab['column']['label']}",
        *crosstab["column"]["options"],
        total_label,
    ]
    rows: list[list[Any]] = [
        [row["option"], *(cell["count"] for cell in row["cells"]), row["total"]]
        for row in crosstab["rows"]
    ]
    rows.append([total_label, *(c["count"] for c in crosstab["column_totals"]), crosstab["total"]])
    return headers, rows


__all__ = ["crosstab_table", "form_crosstab", "form_stats"]
