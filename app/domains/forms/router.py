"""WhatsApp forms (F20, WhatsApp Flows):

* ``GET    /api/v1/accounts/{id}/forms`` — the account's forms, newest first.
* ``POST   /api/v1/accounts/{id}/forms`` — create one.
* ``GET    /api/v1/accounts/{id}/forms/{form_id}`` — summary and every
  submission; administrators only, like campaigns (it names every contact
  who answered).
* ``GET    /api/v1/accounts/{id}/forms/{form_id}/export?format=csv|xlsx`` —
  the same, administrators only.
* ``GET    /api/v1/accounts/{id}/forms/{form_id}/stats`` — its statistics
  (sends, answers, timing, sources, each question) in a period (``since``
  and ``until`` in Unix seconds) and from a ``source``; administrators
  only. ``/stats/export?format=csv|xlsx`` is its breakdown table.
* ``GET    /api/v1/accounts/{id}/forms/{form_id}/crosstab?row=&column=`` —
  two option questions crossed; ``/crosstab/export`` as a spreadsheet.
* ``DELETE /api/v1/accounts/{id}/forms/{form_id}`` — administrators only;
  its submissions go with it and its Flows are retired on Meta.
* ``POST   /api/v1/accounts/{id}/forms/{form_id}/preview`` — Meta's web
  preview of the form, through a WhatsApp inbox (``inbox_id``).
* ``POST   /api/v1/accounts/{id}/conversations/{display_id}/whatsapp/form``
  — send one in a WhatsApp chat (inside the 24 h window).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context, require_admin
from app.core.errors import ChatwootHTTPException
from app.core.exporters import CSV_MEDIA_TYPE, XLSX_MEDIA_TYPE, rows_to_csv, rows_to_xlsx
from app.core.i18n import t, user_locale
from app.domains.campaigns import survey_stats
from app.domains.conversations.presenters import present_message_create
from app.domains.conversations.router import (
    _load_conversation_by_display_id,
    _whatsapp_window_open,
)
from app.domains.conversations.service import MessageBuilderParams, create_message
from app.domains.forms import service as svc
from app.domains.forms import stats as form_stats
from app.domains.inboxes.models import (
    CHANNEL_TYPE_WHATSAPP,
    WHATSAPP_PROVIDER_CLOUD,
    Inbox,
    WhatsappChannel,
)

router = APIRouter(prefix="/api/v1/accounts/{account_id}", tags=["forms"])


class CreateFormBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str
    intro: str | None = None
    message: str
    cta: str
    questions: list[dict[str, Any]]


class PreviewFormBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    inbox_id: int


class SendFormBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    form_id: int


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


async def _cloud_channel(session: AsyncSession, inbox: Inbox | None) -> WhatsappChannel:
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_WHATSAPP:
        raise _unprocessable("Los formularios se mandan solo por WhatsApp.")
    channel = await session.get(WhatsappChannel, inbox.channel_id)
    if channel is None or channel.provider != WHATSAPP_PROVIDER_CLOUD:
        raise _unprocessable("Los formularios se mandan solo por WhatsApp Cloud.")
    return channel


@router.get("/forms")
async def list_forms_endpoint(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    return {"payload": await svc.list_forms(session, ctx.account.id)}


@router.post("/forms")
async def create_form_endpoint(
    payload: CreateFormBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    form = await svc.create_form(
        session,
        account_id=ctx.account.id,
        user_id=ctx.user.id,
        title=payload.title,
        intro=payload.intro,
        message=payload.message,
        cta=payload.cta,
        questions=payload.questions,
    )
    body = svc.present_form(form)
    await session.commit()
    return body


@router.get("/forms/{form_id}")
async def form_report_endpoint(
    form_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    form = await svc.get_form(session, ctx.account.id, form_id)
    return await svc.form_report(session, form)


@router.get("/forms/{form_id}/export")
async def form_export_endpoint(
    form_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    fmt: str = Query("csv", alias="format"),
) -> Response:
    assert ctx.account.id is not None
    fmt_l = (fmt or "csv").lower()
    if fmt_l not in ("csv", "xlsx"):
        raise _unprocessable("format must be 'csv' or 'xlsx'")
    form = await svc.get_form(session, ctx.account.id, form_id)
    headers, table = await svc.responses_table(session, form, user_locale(ctx.user))
    if fmt_l == "csv":
        body = rows_to_csv(headers, table)
        media, filename = CSV_MEDIA_TYPE, f"formulario-{form_id}.csv"
    else:
        body = rows_to_xlsx(f"Formulario {form_id}", headers, table)
        media, filename = XLSX_MEDIA_TYPE, f"formulario-{form_id}.xlsx"
    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _export_format(fmt: str) -> str:
    fmt_l = (fmt or "csv").lower()
    if fmt_l not in ("csv", "xlsx"):
        raise _unprocessable("format must be 'csv' or 'xlsx'")
    return fmt_l


def _spreadsheet(
    fmt_l: str, headers: list[str], table: list[list[Any]], sheet: str, filename: str
) -> Response:
    if fmt_l == "csv":
        body, media = rows_to_csv(headers, table), CSV_MEDIA_TYPE
    else:
        body, media = rows_to_xlsx(sheet, headers, table), XLSX_MEDIA_TYPE
    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}.{fmt_l}"'},
    )


@router.get("/forms/{form_id}/stats")
async def form_stats_endpoint(
    form_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    since: str | None = Query(None),
    until: str | None = Query(None),
    source: str | None = Query(None),
    timezone_offset: str | None = Query(None),
) -> dict[str, Any]:
    assert ctx.account.id is not None
    form = await svc.get_form(session, ctx.account.id, form_id)
    filters = survey_stats.filters_from_query(since, until, source, timezone_offset)
    return await form_stats.form_stats(session, form, filters, user_locale(ctx.user))


@router.get("/forms/{form_id}/stats/export")
async def form_stats_export_endpoint(
    form_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    since: str | None = Query(None),
    until: str | None = Query(None),
    source: str | None = Query(None),
    timezone_offset: str | None = Query(None),
    fmt: str = Query("csv", alias="format"),
) -> Response:
    assert ctx.account.id is not None
    fmt_l = _export_format(fmt)
    form = await svc.get_form(session, ctx.account.id, form_id)
    filters = survey_stats.filters_from_query(since, until, source, timezone_offset)
    locale = user_locale(ctx.user)
    body = await form_stats.form_stats(session, form, filters, locale)
    headers, table = survey_stats.breakdown_table(body, locale)
    return _spreadsheet(
        fmt_l, headers, table, f"Formulario {form_id}", f"formulario-{form_id}-estadisticas"
    )


@router.get("/forms/{form_id}/crosstab")
async def form_crosstab_endpoint(
    form_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    row: str = Query(...),
    column: str = Query(...),
    since: str | None = Query(None),
    until: str | None = Query(None),
    source: str | None = Query(None),
    timezone_offset: str | None = Query(None),
) -> dict[str, Any]:
    assert ctx.account.id is not None
    form = await svc.get_form(session, ctx.account.id, form_id)
    filters = survey_stats.filters_from_query(since, until, source, timezone_offset)
    return await form_stats.form_crosstab(session, form, row, column, filters)


@router.get("/forms/{form_id}/crosstab/export")
async def form_crosstab_export_endpoint(
    form_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    row: str = Query(...),
    column: str = Query(...),
    since: str | None = Query(None),
    until: str | None = Query(None),
    source: str | None = Query(None),
    timezone_offset: str | None = Query(None),
    fmt: str = Query("csv", alias="format"),
) -> Response:
    assert ctx.account.id is not None
    fmt_l = _export_format(fmt)
    form = await svc.get_form(session, ctx.account.id, form_id)
    filters = survey_stats.filters_from_query(since, until, source, timezone_offset)
    crosstab = await form_stats.form_crosstab(session, form, row, column, filters)
    headers, table = form_stats.crosstab_table(
        crosstab, t(user_locale(ctx.user), "survey_stats.total")
    )
    return _spreadsheet(
        fmt_l, headers, table, f"Formulario {form_id}", f"formulario-{form_id}-cruce"
    )


@router.delete("/forms/{form_id}", status_code=204)
async def delete_form_endpoint(
    form_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    assert ctx.account.id is not None
    form = await svc.get_form(session, ctx.account.id, form_id)
    await svc.retire_flows(session, form)
    await session.delete(form)
    await session.commit()
    return Response(status_code=204)


@router.post("/forms/{form_id}/preview")
async def preview_form_endpoint(
    form_id: Annotated[int, Path()],
    payload: PreviewFormBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    form = await svc.get_form(session, ctx.account.id, form_id)
    inbox = await session.get(Inbox, payload.inbox_id)
    if inbox is None or inbox.account_id != ctx.account.id:
        raise _unprocessable("Elegí una bandeja de WhatsApp de esta cuenta.")
    channel = await _cloud_channel(session, inbox)
    return {"preview_url": await svc.preview_url(session, form=form, channel=channel)}


@router.post("/conversations/{display_id}/whatsapp/form")
async def send_form_endpoint(
    display_id: Annotated[int, Path()],
    payload: SendFormBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    conv = await _load_conversation_by_display_id(session, ctx=ctx, display_id=display_id)
    channel = await _cloud_channel(session, conv.inbox)
    if not await _whatsapp_window_open(session, conv):
        raise _unprocessable(
            "Pasaron 24 h desde el último mensaje del contacto: mandá una plantilla "
            "con el botón del formulario."
        )
    form = await svc.get_form(session, ctx.account.id, payload.form_id)
    flow_id = await svc.ensure_flow(session, form=form, channel=channel, publish=True)
    content, attrs = svc.form_message(form, flow_id)
    msg = await create_message(
        session,
        conversation=conv,
        params=MessageBuilderParams(
            content=content,
            message_type="outgoing",
            content_attributes=attrs,
        ),
        user_id=ctx.user.id,
    )
    body = present_message_create(msg, echo_id=None)
    await session.commit()
    return body


__all__ = ["router"]
