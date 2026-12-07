import type { Quote } from "@/lib/api/crm";
import type { Translate } from "@/lib/i18n/translate";

import { formatMoney } from "./money";

/** A quote as plain text, to paste in a chat: one line per item, then the
 *  totals. */
export function quoteText(quote: Quote, t: Translate, intlTag: string): string {
  const money = (n: number) => formatMoney(n, quote.currency, intlTag);
  const qty = new Intl.NumberFormat(intlTag, { maximumFractionDigits: 2 });
  const lines = [
    `${t("quotes.printHeading")} ${t("quotes.number", { number: quote.number })}: ${quote.title}`,
    "",
  ];
  for (const item of quote.items) {
    const discount = item.discount_percent
      ? ` (-${qty.format(item.discount_percent)} %)`
      : "";
    lines.push(
      `• ${item.description}: ${qty.format(item.quantity)} × ${money(item.unit_price)}${discount} = ${money(item.total ?? 0)}`,
    );
  }
  lines.push("");
  if (quote.tax_percent) {
    lines.push(`${t("quotes.subtotal")}: ${money(quote.subtotal)}`);
    lines.push(
      `${t("quotes.taxAmount", { percent: qty.format(quote.tax_percent) })}: ${money(quote.tax)}`,
    );
  }
  lines.push(`${t("quotes.total")}: ${money(quote.total)}`);
  if (quote.valid_until) {
    lines.push(
      `${t("quotes.validUntil")}: ${formatDate(quote.valid_until, intlTag)}`,
    );
  }
  if (quote.notes) lines.push("", quote.notes);
  return lines.join("\n");
}

function formatDate(iso: string, intlTag: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Intl.DateTimeFormat(intlTag, { dateStyle: "long" }).format(
    new Date(y, m - 1, d),
  );
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/** A standalone page for the browser's print dialog (and "Save as PDF"). */
export function quoteHtml(
  quote: Quote,
  t: Translate,
  intlTag: string,
  issuer: string | null,
): string {
  const money = (n: number) => esc(formatMoney(n, quote.currency, intlTag));
  const qty = new Intl.NumberFormat(intlTag, { maximumFractionDigits: 2 });
  const today = new Intl.DateTimeFormat(intlTag, { dateStyle: "long" }).format(
    new Date(),
  );
  const rows = quote.items
    .map(
      (i) =>
        `<tr><td>${esc(i.description)}</td><td class="n">${qty.format(i.quantity)}</td>` +
        `<td class="n">${money(i.unit_price)}</td>` +
        `<td class="n">${i.discount_percent ? `${qty.format(i.discount_percent)} %` : ""}</td>` +
        `<td class="n">${money(i.total ?? 0)}</td></tr>`,
    )
    .join("");
  const tax = quote.tax_percent
    ? `<tr><td>${esc(t("quotes.subtotal"))}</td><td class="n">${money(quote.subtotal)}</td></tr>` +
      `<tr><td>${esc(t("quotes.taxAmount", { percent: qty.format(quote.tax_percent) }))}</td>` +
      `<td class="n">${money(quote.tax)}</td></tr>`
    : "";
  return `<!DOCTYPE html><html lang="${esc(intlTag)}"><head><meta charset="utf-8">
<title>${esc(t("quotes.printHeading"))} ${esc(t("quotes.number", { number: quote.number }))}</title>
<style>
body{font-family:system-ui,sans-serif;color:#111;margin:40px;font-size:14px}
h1{font-size:22px;margin:0 0 4px}.muted{color:#555}
table{width:100%;border-collapse:collapse;margin-top:24px}
th,td{padding:8px 6px;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}
th{font-size:12px;text-transform:uppercase;color:#555}.n{text-align:right;white-space:nowrap}
.totals{width:auto;margin-left:auto}.totals tr:last-child td{font-weight:700;font-size:16px;border:0}
.notes{margin-top:24px;white-space:pre-wrap}
</style></head><body>
${issuer ? `<p class="muted">${esc(issuer)}</p>` : ""}
<h1>${esc(t("quotes.printHeading"))} ${esc(t("quotes.number", { number: quote.number }))}</h1>
<p>${esc(quote.title)}</p>
<p class="muted">${esc(t("quotes.date"))}: ${esc(today)}${
    quote.valid_until
      ? ` · ${esc(t("quotes.validUntil"))}: ${esc(formatDate(quote.valid_until, intlTag))}`
      : ""
  }</p>
${quote.contact?.name ? `<p>${esc(t("quotes.contact"))}: <strong>${esc(quote.contact.name)}</strong></p>` : ""}
<table><thead><tr><th>${esc(t("quotes.description"))}</th><th class="n">${esc(t("quotes.quantity"))}</th>
<th class="n">${esc(t("quotes.unitPrice"))}</th><th class="n">${esc(t("quotes.discount"))}</th>
<th class="n">${esc(t("quotes.lineTotal"))}</th></tr></thead><tbody>${rows}</tbody></table>
<table class="totals">${tax}<tr><td>${esc(t("quotes.total"))}</td><td class="n">${money(quote.total)}</td></tr></table>
${quote.notes ? `<div class="notes">${esc(quote.notes)}</div>` : ""}
</body></html>`;
}

/** Opens the quote in a new window and asks the browser to print it. */
export function printQuote(html: string): void {
  const w = window.open("", "_blank");
  if (!w) return;
  w.document.open();
  w.document.write(html);
  w.document.close();
  w.focus();
  w.print();
}
