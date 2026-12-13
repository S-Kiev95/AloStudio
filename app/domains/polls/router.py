"""WhatsApp polls (F20):

  * ``GET    /api/v1/accounts/{id}/polls`` — the account's polls, newest first.
  * ``POST   /api/v1/accounts/{id}/polls`` — create one.
  * ``GET    /api/v1/accounts/{id}/polls/{poll_id}`` — results and answers;
    administrators only, like campaigns (it names every contact who answered).
  * ``GET    /api/v1/accounts/{id}/polls/{poll_id}/export?format=csv|xlsx`` —
    the same, administrators only.
  * ``GET    /api/v1/accounts/{id}/polls/{poll_id}/stats`` — its statistics
    (sends, answers, timing, sources, options) in a period (``since`` and
    ``until`` in Unix seconds) and from a ``source``; administrators only.
    ``/stats/export?format=csv|xlsx`` is its breakdown table.
  * ``DELETE /api/v1/accounts/{id}/polls/{poll_id}`` — administrators only;
    its answers go with it.
  * ``POST   /api/v1/accounts/{id}/conversations/{display_id}/whatsapp/poll``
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
from app.core.i18n import DEFAULT_LOCALE, user_locale
from app.domains.campaigns import survey_stats
from app.domains.conversations.presenters import present_message_create
from app.domains.conversations.router import (
    _load_conversation_by_display_id,
    _whatsapp_window_open,
)
from app.domains.conversations.service import MessageBuilderParams, create_message
from app.domains.inboxes.models import (
    CHANNEL_TYPE_WHATSAPP,
    WHATSAPP_PROVIDER_CLOUD,
    WhatsappChannel,
)
from app.domains.polls import service as svc
from app.domains.polls import stats as poll_stats

router = APIRouter(prefix="/api/v1/accounts/{account_id}", tags=["polls"])


class CreatePollBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question: str
    options: list[str]
    contact_attribute: str | None = None


class SendPollBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    poll_id: int


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


@router.get("/polls")
async def list_polls_endpoint(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    return {"payload": await svc.list_polls(session, ctx.account.id)}


@router.post("/polls")
async def create_poll_endpoint(
    payload: CreatePollBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    poll = await svc.create_poll(
        session,
        account_id=ctx.account.id,
        user_id=ctx.user.id,
        question=payload.question,
        options=payload.options,
        contact_attribute=payload.contact_attribute,
    )
    body = svc.present_poll(poll)
    await session.commit()
    return body


@router.get("/polls/{poll_id}")
async def poll_report_endpoint(
    poll_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    poll = await svc.get_poll(session, ctx.account.id, poll_id)
    return await svc.poll_report(session, poll)


@router.get("/polls/{poll_id}/export")
async def poll_export_endpoint(
    poll_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    fmt: str = Query("csv", alias="format"),
) -> Response:
    assert ctx.account.id is not None
    fmt_l = (fmt or "csv").lower()
    if fmt_l not in ("csv", "xlsx"):
        raise _unprocessable("format must be 'csv' or 'xlsx'")
    poll = await svc.get_poll(session, ctx.account.id, poll_id)
    headers, table = await svc.answers_table(session, poll, user_locale(ctx.user))
    if fmt_l == "csv":
        body = rows_to_csv(headers, table)
        media, filename = CSV_MEDIA_TYPE, f"encuesta-{poll_id}.csv"
    else:
        body = rows_to_xlsx(f"Encuesta {poll_id}", headers, table)
        media, filename = XLSX_MEDIA_TYPE, f"encuesta-{poll_id}.xlsx"
    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/polls/{poll_id}/stats")
async def poll_stats_endpoint(
    poll_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    since: str | None = Query(None),
    until: str | None = Query(None),
    source: str | None = Query(None),
    timezone_offset: str | None = Query(None),
) -> dict[str, Any]:
    assert ctx.account.id is not None
    poll = await svc.get_poll(session, ctx.account.id, poll_id)
    filters = survey_stats.filters_from_query(since, until, source, timezone_offset)
    return await poll_stats.poll_stats(session, poll, filters, user_locale(ctx.user))


@router.get("/polls/{poll_id}/stats/export")
async def poll_stats_export_endpoint(
    poll_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    since: str | None = Query(None),
    until: str | None = Query(None),
    source: str | None = Query(None),
    timezone_offset: str | None = Query(None),
    fmt: str = Query("csv", alias="format"),
) -> Response:
    assert ctx.account.id is not None
    fmt_l = (fmt or "csv").lower()
    if fmt_l not in ("csv", "xlsx"):
        raise _unprocessable("format must be 'csv' or 'xlsx'")
    poll = await svc.get_poll(session, ctx.account.id, poll_id)
    filters = survey_stats.filters_from_query(since, until, source, timezone_offset)
    locale = user_locale(ctx.user)
    body = await poll_stats.poll_stats(session, poll, filters, locale)
    headers, table = survey_stats.breakdown_table(body, locale)
    if fmt_l == "csv":
        content = rows_to_csv(headers, table)
        media, filename = CSV_MEDIA_TYPE, f"encuesta-{poll_id}-estadisticas.csv"
    else:
        content = rows_to_xlsx(f"Encuesta {poll_id}", headers, table)
        media, filename = XLSX_MEDIA_TYPE, f"encuesta-{poll_id}-estadisticas.xlsx"
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/polls/{poll_id}", status_code=204)
async def delete_poll_endpoint(
    poll_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    assert ctx.account.id is not None
    poll = await svc.get_poll(session, ctx.account.id, poll_id)
    await session.delete(poll)
    await session.commit()
    return Response(status_code=204)


@router.post("/conversations/{display_id}/whatsapp/poll")
async def send_poll_endpoint(
    display_id: Annotated[int, Path()],
    payload: SendPollBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    conv = await _load_conversation_by_display_id(session, ctx=ctx, display_id=display_id)
    inbox = conv.inbox
    if inbox is None or inbox.channel_type != CHANNEL_TYPE_WHATSAPP:
        raise _unprocessable("Las encuestas se mandan solo en conversaciones de WhatsApp.")
    channel = await session.get(WhatsappChannel, inbox.channel_id)
    if channel is None or channel.provider != WHATSAPP_PROVIDER_CLOUD:
        raise _unprocessable("Las encuestas se mandan solo por WhatsApp Cloud.")
    if not await _whatsapp_window_open(session, conv):
        raise _unprocessable(
            "Pasaron 24 h desde el último mensaje del contacto: mandá una plantilla."
        )
    poll = await svc.get_poll(session, ctx.account.id, payload.poll_id)
    # In Spanish, like everything else the business sends: an account's own
    # language code is always English.
    content, attrs = svc.poll_message(poll, DEFAULT_LOCALE)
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
