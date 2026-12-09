"""Quotes (presupuestos, F11): what a contact would pay, line by line.

A quote has lines (a catalogue product or free text, with quantity, unit
price and a discount in percent) and one tax rate on the whole. Totals are
computed, never stored. Accepting a quote tied to an open opportunity sets
that opportunity's value to the quote's total.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.domains.contacts.models import Contact
from app.domains.crm import billing as bill
from app.domains.crm.models import (
    QUOTE_ACCEPTED,
    QUOTE_DRAFT,
    QUOTE_SENT,
    QUOTE_STATUSES,
    STAGE_OPEN,
    CrmOpportunity,
    CrmQuote,
    CrmQuoteItem,
    CrmStage,
)
from app.domains.products.models import Product

CENT = Decimal("0.01")
HUNDRED = Decimal("100")
MAX_ITEMS = 100


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _percent(value: Any, field: str) -> Decimal:
    if value in (None, ""):
        return Decimal("0")
    dec = bill.to_decimal(value, field, allow_zero=True)
    if dec > HUNDRED:
        raise _unprocessable(f"{field} must be <= 100")
    return dec


def line_total(item: CrmQuoteItem) -> Decimal:
    gross = Decimal(item.quantity) * Decimal(item.unit_price)
    return _money(gross * (HUNDRED - Decimal(item.discount_percent)) / HUNDRED)


@dataclass(frozen=True)
class Totals:
    subtotal: Decimal
    tax: Decimal
    total: Decimal


def totals(quote: CrmQuote, items: list[CrmQuoteItem]) -> Totals:
    subtotal = _money(sum((line_total(i) for i in items), Decimal("0")))
    tax = _money(subtotal * Decimal(quote.tax_percent) / HUNDRED)
    return Totals(subtotal=subtotal, tax=tax, total=subtotal + tax)


async def items_for(session: AsyncSession, quote_ids: list[int]) -> dict[int, list[CrmQuoteItem]]:
    out: dict[int, list[CrmQuoteItem]] = {i: [] for i in quote_ids}
    if not quote_ids:
        return out
    rows = (
        await session.exec(
            select(CrmQuoteItem)
            .where(col(CrmQuoteItem.quote_id).in_(quote_ids))
            .order_by(col(CrmQuoteItem.position), col(CrmQuoteItem.id))
        )
    ).all()
    for row in rows:
        out[row.quote_id].append(row)
    return out


async def _in_account(session: AsyncSession, model: Any, ref: Any, account_id: int, field: str):
    if ref is None:
        return None
    if not isinstance(ref, int) or isinstance(ref, bool):
        raise _unprocessable(f"{field} is invalid")
    row = await session.get(model, ref)
    if row is None or row.account_id != account_id:
        raise _unprocessable(f"{field} is invalid")
    return row


async def _replace_items(
    session: AsyncSession, *, account_id: int, quote: CrmQuote, raw: Any
) -> None:
    if not isinstance(raw, list):
        raise _unprocessable("items is invalid")
    if len(raw) > MAX_ITEMS:
        raise _unprocessable(f"a quote has at most {MAX_ITEMS} lines")
    lines: list[CrmQuoteItem] = []
    for n, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise _unprocessable("items is invalid")
        product = await _in_account(
            session, Product, entry.get("product_id"), account_id, "product_id"
        )
        description = entry.get("description")
        if not isinstance(description, str) or not description.strip():
            if product is None:
                raise _unprocessable("Every line needs a description or a product")
            description = product.name
        price = entry.get("unit_price")
        if price in (None, "") and product is not None and product.price is not None:
            price = product.price
        lines.append(
            CrmQuoteItem(
                quote_id=quote.id,  # type: ignore[arg-type]
                product_id=product.id if product else None,
                description=description.strip(),
                quantity=bill.to_decimal(entry.get("quantity", 1), "quantity"),
                unit_price=bill.to_decimal(price, "unit_price", allow_zero=True),
                discount_percent=_percent(entry.get("discount_percent"), "discount_percent"),
                position=n,
            )
        )
    for old in (await items_for(session, [quote.id]))[quote.id]:  # type: ignore[list-item]
        await session.delete(old)
    await session.flush()
    for line in lines:
        session.add(line)
    await session.flush()


async def _next_number(session: AsyncSession, account_id: int) -> int:
    top = (
        await session.exec(
            select(func.max(CrmQuote.number)).where(CrmQuote.account_id == account_id)
        )
    ).first()
    return int(top or 0) + 1


async def save_quote(
    session: AsyncSession,
    *,
    account_id: int,
    quote: CrmQuote | None,
    payload: dict[str, Any],
    user_id: int | None = None,
) -> CrmQuote:
    creating = quote is None
    if creating or "title" in payload:
        title = payload.get("title")
        if not isinstance(title, str) or not title.strip():
            raise _unprocessable("Title can't be blank")
        if len(title) > 255:
            raise _unprocessable("title exceeds 255 chars")
    status = payload.get("status")
    if status is not None and status not in QUOTE_STATUSES:
        raise _unprocessable("status is invalid")

    opportunity: CrmOpportunity | None = None
    if "opportunity_id" in payload:
        opportunity = await _in_account(
            session, CrmOpportunity, payload["opportunity_id"], account_id, "opportunity_id"
        )
    if "contact_id" in payload:
        await _in_account(session, Contact, payload["contact_id"], account_id, "contact_id")

    if quote is None:
        quote = CrmQuote(
            account_id=account_id,
            number=await _next_number(session, account_id),
            title="",
            status=QUOTE_DRAFT,
            created_by_id=user_id,
        )
        # A quote for an opportunity is for its contact and in its currency,
        # unless told otherwise.
        if opportunity is not None:
            quote.contact_id = opportunity.contact_id
            quote.currency = opportunity.currency

    if "title" in payload:
        quote.title = payload["title"].strip()
    if "opportunity_id" in payload:
        quote.opportunity_id = opportunity.id if opportunity else None
    if "contact_id" in payload:
        quote.contact_id = payload["contact_id"]
    if "currency" in payload:
        quote.currency = bill.normalize_currency(payload["currency"])
    if "tax_percent" in payload:
        quote.tax_percent = _percent(payload["tax_percent"], "tax_percent")
    if "valid_until" in payload:
        quote.valid_until = bill.parse_date(payload["valid_until"], "valid_until")
    if "notes" in payload:
        notes = payload["notes"]
        quote.notes = notes.strip() if isinstance(notes, str) and notes.strip() else None
    accepted_now = False
    if status is not None and status != quote.status:
        quote.status = status
        quote.status_changed_at = datetime.now(UTC)
        accepted_now = status == QUOTE_ACCEPTED

    session.add(quote)
    await session.flush()
    if "items" in payload:
        await _replace_items(session, account_id=account_id, quote=quote, raw=payload["items"])
    if accepted_now:
        await _price_the_opportunity(session, quote)
    await session.refresh(quote)
    return quote


async def _price_the_opportunity(session: AsyncSession, quote: CrmQuote) -> None:
    """An accepted quote sets the value of its opportunity while that one is
    still open; a won or lost one keeps what it has (and its payments)."""
    if quote.opportunity_id is None:
        return
    from app.domains.crm import service as svc

    opportunity = await session.get(CrmOpportunity, quote.opportunity_id)
    if opportunity is None:
        return
    stage = await session.get(CrmStage, opportunity.stage_id)
    if stage is None or stage.kind != STAGE_OPEN:
        return
    assert quote.id is not None
    figure = totals(quote, (await items_for(session, [quote.id]))[quote.id]).total
    payload: dict[str, Any] = {"value": str(figure)}
    if quote.currency:
        payload["currency"] = quote.currency
    await svc.save_opportunity(
        session, account_id=quote.account_id, opportunity=opportunity, payload=payload
    )


async def list_quotes(
    session: AsyncSession,
    *,
    account_id: int,
    opportunity_id: int | None = None,
    contact_id: int | None = None,
    status: str | None = None,
    limit: int = 200,
) -> list[CrmQuote]:
    stmt = select(CrmQuote).where(CrmQuote.account_id == account_id)
    if opportunity_id is not None:
        stmt = stmt.where(CrmQuote.opportunity_id == opportunity_id)
    if contact_id is not None:
        stmt = stmt.where(CrmQuote.contact_id == contact_id)
    if status:
        stmt = stmt.where(CrmQuote.status == status)
    stmt = stmt.order_by(col(CrmQuote.number).desc())
    return list((await session.exec(stmt.limit(min(max(1, limit), 1000)))).all())


async def get_quote(session: AsyncSession, *, account_id: int, quote_id: int) -> CrmQuote | None:
    return (
        await session.exec(
            select(CrmQuote).where(CrmQuote.id == quote_id, CrmQuote.account_id == account_id)
        )
    ).first()


async def delete_quote(session: AsyncSession, *, quote: CrmQuote) -> None:
    await session.delete(quote)
    await session.flush()


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def _ts(value: datetime | None) -> int | None:
    return int(value.timestamp()) if value else None


async def _conversation_numbers(session: AsyncSession, rows: list[CrmQuote]) -> dict[int, int]:
    from app.domains.conversations.models import Conversation

    out: dict[int, int] = {}
    opportunity_ids = {r.opportunity_id for r in rows if r.opportunity_id}
    by_opportunity: dict[int, int] = {}
    if opportunity_ids:
        by_opportunity = {
            opp_id: number
            for opp_id, number in (
                await session.exec(
                    select(CrmOpportunity.id, Conversation.display_id)
                    .join(Conversation, Conversation.id == CrmOpportunity.conversation_id)  # type: ignore[arg-type]
                    .where(col(CrmOpportunity.id).in_(opportunity_ids))
                )
            ).all()
        }
    contact_ids = {r.contact_id for r in rows if r.contact_id}
    latest: dict[int, int] = {}
    if contact_ids:
        for contact_id, number in (
            await session.exec(
                select(Conversation.contact_id, Conversation.display_id)
                .where(col(Conversation.contact_id).in_(contact_ids))
                .order_by(col(Conversation.contact_id), col(Conversation.last_activity_at).desc())
                .distinct(col(Conversation.contact_id))
            )
        ).all():
            latest[int(contact_id)] = int(number)
    for r in rows:
        number = by_opportunity.get(r.opportunity_id or 0) or latest.get(r.contact_id or 0)
        if number is not None and r.id is not None:
            out[r.id] = int(number)
    return out


async def present_quotes(session: AsyncSession, rows: list[CrmQuote]) -> list[dict[str, Any]]:
    ids = [r.id for r in rows if r.id is not None]
    lines = await items_for(session, ids)
    contact_ids = {r.contact_id for r in rows if r.contact_id}
    opportunity_ids = {r.opportunity_id for r in rows if r.opportunity_id}
    contacts = (
        {
            c.id: c
            for c in (
                await session.exec(select(Contact).where(col(Contact.id).in_(contact_ids)))
            ).all()
        }
        if contact_ids
        else {}
    )
    titles = (
        dict(
            (
                await session.exec(
                    select(CrmOpportunity.id, CrmOpportunity.title).where(
                        col(CrmOpportunity.id).in_(opportunity_ids)
                    )
                )
            ).all()
        )
        if opportunity_ids
        else {}
    )
    chats = await _conversation_numbers(session, rows)
    out: list[dict[str, Any]] = []
    for r in rows:
        items = lines.get(r.id or 0, [])
        sums = totals(r, items)
        contact = contacts.get(r.contact_id) if r.contact_id else None
        out.append(
            {
                "id": r.id,
                "number": r.number,
                "title": r.title,
                "status": r.status,
                "status_changed_at": _ts(r.status_changed_at),
                "contact_id": r.contact_id,
                "contact": (
                    {"id": contact.id, "name": contact.name, "email": contact.email}
                    if contact
                    else None
                ),
                "opportunity_id": r.opportunity_id,
                # Where "send in the chat" goes: the opportunity's
                # conversation, else the contact's latest one.
                "conversation_display_id": chats.get(r.id or 0),
                "opportunity": (
                    {"id": r.opportunity_id, "title": titles[r.opportunity_id]}
                    if r.opportunity_id in titles
                    else None
                ),
                "currency": r.currency,
                "tax_percent": float(r.tax_percent),
                "valid_until": _iso(r.valid_until),
                "notes": r.notes,
                "items": [
                    {
                        "id": i.id,
                        "product_id": i.product_id,
                        "description": i.description,
                        "quantity": float(i.quantity),
                        "unit_price": float(i.unit_price),
                        "discount_percent": float(i.discount_percent),
                        "total": float(line_total(i)),
                    }
                    for i in items
                ],
                "subtotal": float(sums.subtotal),
                "tax": float(sums.tax),
                "total": float(sums.total),
                "created_at": _ts(r.created_at),
                "updated_at": _ts(r.updated_at),
            }
        )
    return out


async def _account_today(session: AsyncSession, account: Any) -> date | None:
    """Today where the account works, not where the server runs (Europe):
    a quote sent at night in Uruguay must not carry tomorrow's date."""
    if account is None:
        return None
    from zoneinfo import ZoneInfo

    from app.domains.forecasts.series import account_timezone

    return datetime.now(ZoneInfo(await account_timezone(session, account))).date()


async def send_quote(
    session: AsyncSession,
    *,
    quote: CrmQuote,
    conversation: Any,
    user_id: int | None,
    locale: str | None = None,
) -> Any:
    """Send the quote as a PDF in ``conversation`` (one the person may see): an outgoing
    message with the file and a short caption, which goes out on its channel
    like any reply. A draft becomes sent. Returns the message."""
    from app.core.i18n import t
    from app.domains.accounts.models import Account
    from app.domains.conversations.service import (
        MessageBuilderParams,
        _AttachmentSpec,
        create_message,
    )
    from app.domains.crm import quote_pdf
    from app.domains.uploads.service import store_upload_blob

    if conversation.account_id != quote.account_id:
        raise _unprocessable("conversation_display_id is invalid")
    assert quote.id is not None
    items = (await items_for(session, [quote.id]))[quote.id]
    if not items:
        raise _unprocessable("A quote needs at least one line to be sent")
    contact_id = quote.contact_id or conversation.contact_id
    contact = await session.get(Contact, contact_id) if contact_id else None
    account = await session.get(Account, quote.account_id)
    data = quote_pdf.render(
        quote,
        items,
        issuer=account.name if account else None,
        contact_name=contact.name if contact else None,
        locale=locale,
        today=await _account_today(session, account),
    )
    name = quote_pdf.filename(quote, locale)
    stored = await store_upload_blob(
        quote.account_id, filename=name, content_type="application/pdf", data=data
    )
    lang = quote_pdf._locale(locale)
    caption = t(lang, "quotes.pdf.caption", number=quote.number, title=quote.title)
    message = await create_message(
        session,
        conversation=conversation,
        params=MessageBuilderParams(
            content=caption,
            message_type="outgoing",
            attachments=[
                _AttachmentSpec(
                    file_type="file",
                    external_url=stored["file_url"],
                    fallback_title=name,
                    extension="pdf",
                )
            ],
            content_attributes={"crm_quote_id": quote.id},
        ),
        user_id=user_id,
    )
    if quote.contact_id is None and conversation.contact_id:
        quote.contact_id = conversation.contact_id
    if quote.status == QUOTE_DRAFT:
        quote.status = QUOTE_SENT
        quote.status_changed_at = datetime.now(UTC)
    session.add(quote)
    await session.flush()
    await session.refresh(quote)
    return message


__all__ = [
    "Totals",
    "delete_quote",
    "get_quote",
    "items_for",
    "line_total",
    "list_quotes",
    "present_quotes",
    "save_quote",
    "send_quote",
    "totals",
]
