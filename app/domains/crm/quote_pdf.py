"""A quote (presupuesto, F11) as a PDF, to send in a conversation.

The PDF is built with fpdf2. Text goes in DejaVu Sans when the server has it
(any language), else Arial on Windows, else the PDF's own Helvetica, which
only knows Latin-1: characters outside it come out as ``?``.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from fpdf import FPDF

from app.core.i18n import CATALOGS, DEFAULT_LOCALE, t
from app.domains.crm.models import CrmQuote, CrmQuoteItem
from app.domains.crm.quotes import line_total, totals

_FONTS = (
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
)


def _locale(value: str | None) -> str:
    code = (value or "").split("-")[0].lower()
    return code if code in CATALOGS else DEFAULT_LOCALE


def money(value: Decimal | float, currency: str | None) -> str:
    """``1234.5`` → ``1.234,50`` (the way the Río de la Plata writes it),
    with the currency code in front."""
    text = f"{Decimal(value):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{currency} {text}" if currency else text


def _number(value: Decimal | float) -> str:
    text = f"{Decimal(value):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return text.removesuffix(",00")


def _day(value: date) -> str:
    return value.strftime("%d/%m/%Y")


class _Doc(FPDF):
    def __init__(self) -> None:
        super().__init__(format="A4")
        self.unicode = False
        for regular, bold in _FONTS:
            if Path(regular).is_file() and Path(bold).is_file():
                self.add_font("Body", "", regular)
                self.add_font("Body", "B", bold)
                self.unicode = True
                break
        self.family = "Body" if self.unicode else "Helvetica"
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(18, 18, 18)

    def text_of(self, value: str) -> str:
        if self.unicode:
            return value
        return value.encode("latin-1", "replace").decode("latin-1")

    def write_line(self, value: str, *, size: float = 10, bold: bool = False, h: float = 6) -> None:
        self.set_font(self.family, "B" if bold else "", size)
        self.multi_cell(0, h, self.text_of(value), new_x="LMARGIN", new_y="NEXT")


def filename(quote: CrmQuote, locale: str | None = None) -> str:
    return t(_locale(locale), "quotes.pdf.filename", number=quote.number)


def render(
    quote: CrmQuote,
    items: list[CrmQuoteItem],
    *,
    issuer: str | None,
    contact_name: str | None,
    locale: str | None = None,
    today: date | None = None,
) -> bytes:
    lang = _locale(locale)

    def tr(key: str, **values: Any) -> str:
        return t(lang, f"quotes.pdf.{key}", **values)

    doc = _Doc()
    doc.add_page()
    if issuer:
        doc.set_text_color(90, 90, 90)
        doc.write_line(issuer, size=10)
        doc.set_text_color(0, 0, 0)
    doc.write_line(f"{tr('heading')} {tr('number', number=quote.number)}", size=18, bold=True, h=10)
    doc.write_line(quote.title, size=12, h=7)
    dates = f"{tr('date')}: {_day(today or date.today())}"
    if quote.valid_until:
        dates += f"   ·   {tr('valid_until')}: {_day(quote.valid_until)}"
    doc.set_text_color(90, 90, 90)
    doc.write_line(dates, size=9)
    doc.set_text_color(0, 0, 0)
    if contact_name:
        doc.write_line(f"{tr('for')}: {contact_name}", size=10)
    doc.ln(4)

    widths = (78, 18, 30, 18, 30)  # 174 mm: the A4 width less the margins
    headers = (tr("description"), tr("quantity"), tr("unit_price"), tr("discount"), tr("amount"))
    doc.set_font(doc.family, "B", 9)
    doc.set_fill_color(240, 240, 240)
    for i, (w, label) in enumerate(zip(widths, headers, strict=True)):
        doc.cell(w, 8, doc.text_of(label), border="B", fill=True, align="L" if i == 0 else "R")
    doc.ln()
    doc.set_font(doc.family, "", 9)
    for item in items:
        cells = (
            item.description,
            _number(item.quantity),
            money(item.unit_price, None),
            f"{_number(item.discount_percent)} %" if item.discount_percent else "",
            money(line_total(item), None),
        )
        # The description may take several lines: the row is as tall as it.
        lines = doc.multi_cell(widths[0], 6, doc.text_of(cells[0]), dry_run=True, output="LINES")
        height = 6.0 * max(1, len(lines))
        if doc.get_y() + height > doc.page_break_trigger:
            doc.add_page()
        y = doc.get_y()
        doc.multi_cell(widths[0], 6, doc.text_of(cells[0]), align="L", new_x="RIGHT", new_y="TOP")
        doc.set_xy(doc.l_margin + widths[0], y)
        for w, value in zip(widths[1:], cells[1:], strict=True):
            doc.cell(w, 6, doc.text_of(value), align="R")
        doc.set_xy(doc.l_margin, y + height)
        doc.line(doc.l_margin, doc.get_y(), doc.l_margin + sum(widths), doc.get_y())

    sums = totals(quote, items)
    doc.ln(3)
    rows: list[tuple[str, str, bool]] = []
    if quote.tax_percent:
        rows.append((tr("subtotal"), money(sums.subtotal, quote.currency), False))
        rows.append(
            (tr("tax", percent=_number(quote.tax_percent)), money(sums.tax, quote.currency), False)
        )
    rows.append((tr("total"), money(sums.total, quote.currency), True))
    for label, value, strong in rows:
        doc.set_font(doc.family, "B" if strong else "", 12 if strong else 10)
        doc.cell(sum(widths) - 45, 7, doc.text_of(label), align="R")
        doc.cell(45, 7, doc.text_of(value), align="R", new_x="LMARGIN", new_y="NEXT")

    if quote.notes:
        doc.ln(6)
        doc.write_line(quote.notes, size=9, h=5)
    return bytes(doc.output())


__all__ = ["filename", "money", "render"]
