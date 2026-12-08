"use client";

import { Copy, Plus, Printer, Send, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { selectClassName } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  type Quote,
  type QuoteInput,
  type QuoteStatus,
  useDeleteQuote,
  useSaveQuote,
  useSendQuote,
} from "@/lib/api/crm";
import { useProducts } from "@/lib/api/products";
import { useProfile } from "@/lib/api/profile";
import { useIntlTag, useLocale, useT } from "@/lib/i18n/provider";
import { animateDialogIn } from "@/lib/motion/neon-motion";

import { ContactPicker, type PickedContact } from "./contact-picker";
import { formatMoney } from "./money";
import { printQuote, quoteHtml, quoteText } from "./quote-print";

const STATUSES: QuoteStatus[] = ["draft", "sent", "accepted", "rejected"];

type Line = {
  key: number;
  product_id: number | null;
  description: string;
  quantity: string;
  unit_price: string;
  discount_percent: string;
};

const num = (s: string) => Number(s.replace(",", "."));
const cents = (n: number) => Math.round(n * 100) / 100;

function lineTotal(l: Line): number {
  const q = num(l.quantity) || 0;
  const p = num(l.unit_price) || 0;
  const d = num(l.discount_percent) || 0;
  return cents((q * p * (100 - d)) / 100);
}

let nextKey = 1;
const blank = (): Line => ({
  key: nextKey++,
  product_id: null,
  description: "",
  quantity: "1",
  unit_price: "",
  discount_percent: "",
});

/** Create or edit a quote. ``opportunity`` ties a new one to it (its contact
 *  and currency come along on the server). */
export function QuoteDialog({
  accountId,
  open,
  onClose,
  initial,
  opportunity,
}: {
  accountId: string;
  open: boolean;
  onClose: () => void;
  initial?: Quote | null;
  opportunity?: {
    id: number;
    title: string;
    contact: PickedContact | null;
  } | null;
}) {
  const t = useT();
  const intlTag = useIntlTag();
  const confirm = useConfirm();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const products = useProducts(accountId);
  const profile = useProfile();
  const save = useSaveQuote(accountId);
  const remove = useDeleteQuote(accountId);
  const send = useSendQuote(accountId);
  const locale = useLocale();

  const [title, setTitle] = useState("");
  const [contact, setContact] = useState<PickedContact | null>(null);
  const [status, setStatus] = useState<QuoteStatus>("draft");
  const [currency, setCurrency] = useState("");
  const [tax, setTax] = useState("");
  const [validUntil, setValidUntil] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<Line[]>([blank()]);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    if (open) {
      if (!el.open) {
        if (typeof el.showModal === "function") el.showModal();
        else el.setAttribute("open", "");
      }
      return animateDialogIn(el);
    } else if (el.open) {
      if (typeof el.close === "function") el.close();
      else el.removeAttribute("open");
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setCopied(false);
    if (initial) {
      setTitle(initial.title);
      setContact(
        initial.contact
          ? { id: initial.contact.id, name: initial.contact.name }
          : null,
      );
      setStatus(initial.status);
      setCurrency(initial.currency ?? "");
      setTax(initial.tax_percent ? String(initial.tax_percent) : "");
      setValidUntil(initial.valid_until ?? "");
      setNotes(initial.notes ?? "");
      setLines(
        initial.items.length
          ? initial.items.map((i) => ({
              key: nextKey++,
              product_id: i.product_id,
              description: i.description,
              quantity: String(i.quantity),
              unit_price: String(i.unit_price),
              discount_percent: i.discount_percent
                ? String(i.discount_percent)
                : "",
            }))
          : [blank()],
      );
    } else {
      setTitle(opportunity?.title ?? "");
      setContact(opportunity?.contact ?? null);
      setStatus("draft");
      setCurrency("");
      setTax("");
      setValidUntil("");
      setNotes("");
      setLines([blank()]);
    }
  }, [open, initial, opportunity]);

  const subtotal = cents(lines.reduce((acc, l) => acc + lineTotal(l), 0));
  const taxPercent = num(tax) || 0;
  const taxAmount = cents((subtotal * taxPercent) / 100);
  const total = cents(subtotal + taxAmount);
  const shownCurrency =
    currency.trim().toUpperCase() || initial?.currency || null;
  const money = (n: number) => formatMoney(n, shownCurrency, intlTag);

  function patchLine(key: number, patch: Partial<Line>) {
    setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  }

  function pickProduct(key: number, value: string) {
    const product = (products.data ?? []).find((p) => String(p.id) === value);
    patchLine(key, {
      product_id: product?.id ?? null,
      ...(product
        ? {
            description: product.name,
            unit_price: product.price != null ? String(product.price) : "",
          }
        : {}),
    });
    if (product?.currency && !currency.trim()) setCurrency(product.currency);
  }

  /** The quote as it is on screen, for printing or copying. */
  function current(): Quote | null {
    if (!initial) return null;
    return {
      ...initial,
      title: title.trim() || initial.title,
      currency: shownCurrency,
      tax_percent: taxPercent,
      valid_until: validUntil || null,
      notes: notes.trim() || null,
      contact: contact
        ? { id: contact.id, name: contact.name, email: null }
        : null,
      items: lines
        .filter((l) => l.description.trim())
        .map((l) => ({
          product_id: l.product_id,
          description: l.description.trim(),
          quantity: num(l.quantity) || 0,
          unit_price: num(l.unit_price) || 0,
          discount_percent: num(l.discount_percent) || 0,
          total: lineTotal(l),
        })),
      subtotal,
      tax: taxAmount,
      total,
    };
  }

  /** What the form holds, checked; ``null`` (with the error shown) if it
   *  can't be saved. */
  function buildInput(): QuoteInput | null {
    setError(null);
    if (!title.trim()) {
      setError(t("quotes.titleRequired"));
      return null;
    }
    const filled = lines.filter(
      (l) =>
        l.description.trim() || l.unit_price.trim() || l.product_id !== null,
    );
    const bad = filled.some((l) => {
      const q = num(l.quantity);
      const p = num(l.unit_price);
      const d = l.discount_percent.trim() ? num(l.discount_percent) : 0;
      return (
        !l.description.trim() ||
        !(q > 0) ||
        !l.unit_price.trim() ||
        Number.isNaN(p) ||
        p < 0 ||
        Number.isNaN(d) ||
        d < 0 ||
        d > 100
      );
    });
    if (bad || taxPercent < 0 || taxPercent > 100) {
      setError(t("quotes.linesInvalid"));
      return null;
    }
    const data: QuoteInput = {
      title: title.trim(),
      status,
      contact_id: contact?.id ?? null,
      currency: currency.trim().toUpperCase() || null,
      tax_percent: taxPercent,
      valid_until: validUntil || null,
      notes: notes.trim() || null,
      items: filled.map((l) => ({
        product_id: l.product_id,
        description: l.description.trim(),
        quantity: num(l.quantity),
        unit_price: num(l.unit_price),
        discount_percent: l.discount_percent.trim()
          ? num(l.discount_percent)
          : 0,
      })),
    };
    if (!initial && opportunity) data.opportunity_id = opportunity.id;
    return data;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    // Opened from an opportunity, React would carry the submit up to its form.
    e.stopPropagation();
    const data = buildInput();
    if (!data) return;
    try {
      await save.mutateAsync({ id: initial?.id, data });
      onClose();
    } catch (err) {
      setError(
        (err as { message?: string })?.message ?? t("quotes.saveFailed"),
      );
    }
  }

  /** Save what is on screen, then send it as a PDF in the chat. */
  async function handleSend() {
    if (!initial?.conversation_display_id) return;
    const data = buildInput();
    if (!data) return;
    if (!data.items?.length) {
      setError(t("quotes.sendEmpty"));
      return;
    }
    try {
      await save.mutateAsync({ id: initial.id, data });
      await send.mutateAsync({
        id: initial.id,
        conversation_display_id: initial.conversation_display_id,
        locale,
      });
      onClose();
    } catch (err) {
      setError(
        (err as { message?: string })?.message ?? t("quotes.sendFailed"),
      );
    }
  }

  async function handleDelete() {
    if (!initial) return;
    if (!(await confirm(t("quotes.deleteConfirm", { number: initial.number }))))
      return;
    try {
      await remove.mutateAsync(initial.id);
      onClose();
    } catch (err) {
      setError(
        (err as { message?: string })?.message ?? t("actions.deleteFailed"),
      );
    }
  }

  async function handleCopy() {
    const quote = current();
    if (!quote) return;
    await navigator.clipboard?.writeText(quoteText(quote, t, intlTag));
    setCopied(true);
  }

  function handlePrint() {
    const quote = current();
    if (!quote) return;
    const account = profile.data?.accounts?.find(
      (a) => String(a.id) === accountId,
    );
    printQuote(quoteHtml(quote, t, intlTag, account?.name ?? null));
  }

  if (!open) return null;

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-labelledby="quote-dialog-title"
      className="glass-dialog w-full max-w-3xl rounded-panel p-0 text-fg backdrop:bg-backdrop/75"
    >
      <form onSubmit={handleSubmit} className="space-y-4 p-5">
        <div className="flex items-start justify-between gap-3">
          <h2 id="quote-dialog-title" className="text-lg font-medium text-fg">
            {initial
              ? t("quotes.edit", { number: initial.number })
              : t("quotes.new")}
          </h2>
          <button
            type="button"
            aria-label={t("actions.closeDialog")}
            onClick={onClose}
            className="inline-flex h-9 w-9 items-center justify-center rounded-md text-fg-muted hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>

        {error ? (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        ) : null}

        <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
          <div className="space-y-1.5">
            <Label htmlFor="quote-title" required>
              {t("quotes.title")}
            </Label>
            <Input
              id="quote-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={255}
              placeholder={t("quotes.titlePlaceholder")}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="quote-status">{t("quotes.status")}</Label>
            <select
              id="quote-status"
              value={status}
              onChange={(e) => setStatus(e.target.value as QuoteStatus)}
              className={selectClassName()}
            >
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {t(`quotes.statuses.${s}`)}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="quote-contact-search">{t("quotes.contact")}</Label>
            <ContactPicker
              accountId={accountId}
              inputId="quote-contact-search"
              value={contact}
              onChange={setContact}
            />
          </div>
          {initial?.opportunity || opportunity ? (
            <div className="space-y-1.5">
              <span className="text-sm font-medium text-fg">
                {t("quotes.opportunity")}
              </span>
              <p className="truncate pt-2 text-sm text-fg-muted">
                {initial?.opportunity?.title ?? opportunity?.title}
              </p>
            </div>
          ) : null}
        </div>

        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-fg">
            {t("quotes.lines")}
          </legend>
          <div className="hidden grid-cols-[10rem_1fr_4.5rem_6.5rem_4.5rem_6.5rem_2.25rem] gap-2 text-xs text-fg-muted sm:grid">
            <span>{t("quotes.product")}</span>
            <span>{t("quotes.description")}</span>
            <span>{t("quotes.quantity")}</span>
            <span>{t("quotes.unitPrice")}</span>
            <span>{t("quotes.discount")}</span>
            <span className="text-right">{t("quotes.lineTotal")}</span>
            <span />
          </div>
          {lines.map((l, n) => (
            <div
              key={l.key}
              className="grid grid-cols-2 gap-2 sm:grid-cols-[10rem_1fr_4.5rem_6.5rem_4.5rem_6.5rem_2.25rem] sm:items-center"
            >
              <select
                aria-label={t("quotes.product")}
                value={l.product_id != null ? String(l.product_id) : ""}
                onChange={(e) => pickProduct(l.key, e.target.value)}
                className={selectClassName()}
              >
                <option value="">{t("quotes.freeText")}</option>
                {(products.data ?? [])
                  .filter((p) => p.enabled || p.id === l.product_id)
                  .map((p) => (
                    <option key={p.id} value={String(p.id)}>
                      {p.name}
                    </option>
                  ))}
              </select>
              <Input
                aria-label={t("quotes.description")}
                value={l.description}
                onChange={(e) =>
                  patchLine(l.key, { description: e.target.value })
                }
              />
              <Input
                aria-label={t("quotes.quantity")}
                inputMode="decimal"
                value={l.quantity}
                onChange={(e) => patchLine(l.key, { quantity: e.target.value })}
                className="tabular-nums"
              />
              <Input
                aria-label={t("quotes.unitPrice")}
                inputMode="decimal"
                value={l.unit_price}
                onChange={(e) =>
                  patchLine(l.key, { unit_price: e.target.value })
                }
                className="tabular-nums"
              />
              <Input
                aria-label={t("quotes.discount")}
                inputMode="decimal"
                value={l.discount_percent}
                onChange={(e) =>
                  patchLine(l.key, { discount_percent: e.target.value })
                }
                className="tabular-nums"
              />
              <span className="text-right font-numeric text-sm tabular-nums text-fg">
                {money(lineTotal(l))}
              </span>
              <button
                type="button"
                aria-label={t("quotes.removeLine", { n: n + 1 })}
                onClick={() =>
                  setLines((ls) =>
                    ls.length > 1
                      ? ls.filter((x) => x.key !== l.key)
                      : [blank()],
                  )
                }
                className="inline-flex h-9 w-9 items-center justify-center rounded-md text-fg-muted hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
              >
                <Trash2 className="h-4 w-4" aria-hidden />
              </button>
            </div>
          ))}
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setLines((ls) => [...ls, blank()])}
          >
            <Plus className="h-4 w-4" aria-hidden />
            {t("quotes.addLine")}
          </Button>
        </fieldset>

        <div className="grid gap-4 sm:grid-cols-[1fr_16rem]">
          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="quote-currency">{t("quotes.currency")}</Label>
              <Input
                id="quote-currency"
                value={currency}
                maxLength={8}
                onChange={(e) => setCurrency(e.target.value)}
                placeholder={initial?.currency ?? "UYU" /* i18n-ignore */}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="quote-tax">{t("quotes.taxPercent")}</Label>
              <Input
                id="quote-tax"
                inputMode="decimal"
                value={tax}
                onChange={(e) => setTax(e.target.value)}
                placeholder="0"
                className="tabular-nums"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="quote-valid">{t("quotes.validUntil")}</Label>
              <Input
                id="quote-valid"
                type="date"
                value={validUntil}
                onChange={(e) => setValidUntil(e.target.value)}
                className="tabular-nums"
              />
            </div>
          </div>
          <dl className="space-y-1 self-end text-sm">
            {taxPercent ? (
              <>
                <div className="flex justify-between gap-3 text-fg-muted">
                  <dt>{t("quotes.subtotal")}</dt>
                  <dd className="font-numeric tabular-nums">
                    {money(subtotal)}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 text-fg-muted">
                  <dt>{t("quotes.taxAmount", { percent: taxPercent })}</dt>
                  <dd className="font-numeric tabular-nums">
                    {money(taxAmount)}
                  </dd>
                </div>
              </>
            ) : null}
            <div className="flex justify-between gap-3 text-base font-medium text-fg">
              <dt>{t("quotes.total")}</dt>
              <dd
                className="font-numeric tabular-nums"
                data-testid="quote-total"
              >
                {money(total)}
              </dd>
            </div>
          </dl>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="quote-notes">{t("quotes.notes")}</Label>
          <Textarea
            id="quote-notes"
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </div>

        {status === "accepted" &&
        initial?.status !== "accepted" &&
        (initial?.opportunity || opportunity) ? (
          <p className="text-xs text-fg-muted">{t("quotes.acceptedHint")}</p>
        ) : null}

        <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
          <span className="flex flex-wrap gap-2">
            {initial ? (
              <>
                <Button
                  type="button"
                  variant="ghost"
                  onClick={handleDelete}
                  disabled={remove.isPending}
                >
                  <Trash2 className="h-4 w-4" aria-hidden />
                  {t("actions.delete")}
                </Button>
                <Button type="button" variant="ghost" onClick={handlePrint}>
                  <Printer className="h-4 w-4" aria-hidden />
                  {t("quotes.print")}
                </Button>
                <Button type="button" variant="ghost" onClick={handleCopy}>
                  <Copy className="h-4 w-4" aria-hidden />
                  {copied ? t("quotes.copied") : t("quotes.copyText")}
                </Button>
                {initial.conversation_display_id ? (
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => void handleSend()}
                    loading={send.isPending}
                    title={t("quotes.sendHint", {
                      number: initial.conversation_display_id,
                    })}
                  >
                    <Send className="h-4 w-4" aria-hidden />
                    {t("quotes.sendInChat")}
                  </Button>
                ) : null}
              </>
            ) : null}
          </span>
          <span className="flex gap-2">
            <Button
              type="button"
              variant="ghost"
              onClick={onClose}
              disabled={save.isPending}
            >
              {t("actions.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending}>
              {initial ? t("common.saveChanges") : t("quotes.create")}
            </Button>
          </span>
        </div>
      </form>
    </dialog>
  );
}
