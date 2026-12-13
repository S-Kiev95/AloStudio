"use client";

import { ExternalLink, ImagePlus, Loader2, Plus, Trash2, X } from "lucide-react";
import { useState } from "react";

import type { Message } from "@/lib/api/conversations";
import { uploadInstagramMedia } from "@/lib/api/uploads";
import { useT } from "@/lib/i18n/provider";

import { BUTTON_TITLE_MAX, INSIDE_MAX } from "./quick-replies";

/** Meta's limits for a generic template (F21, step 3). */
export const CARDS_MAX = 10;
export const CARD_TITLE_MAX = 80;
export const CARD_SUBTITLE_MAX = 80;

export type CardButton = { title: string; url: string };
export type CardDraft = {
  title: string;
  subtitle: string;
  imageUrl: string;
  url: string;
  buttons: CardButton[];
};

export type SentCard = {
  title: string;
  subtitle?: string;
  image_url?: string;
  url?: string;
  buttons?: { title: string; url?: string }[];
};

export function emptyCard(): CardDraft {
  return { title: "", subtitle: "", imageUrl: "", url: "", buttons: [] };
}

function cleanButtons(buttons: CardButton[]): { title: string; url?: string }[] {
  const out: { title: string; url?: string }[] = [];
  for (const b of buttons) {
    const title = b.title.trim();
    if (!title || out.some((o) => o.title.toLowerCase() === title.toLowerCase())) continue;
    const url = b.url.trim();
    out.push(url ? { title, url } : { title });
  }
  return out.slice(0, INSIDE_MAX);
}

/** The cards to send, skipping the empty ones; null when one is incomplete
 *  (a title plus a text, a picture or a button, as Meta asks). */
export function cardsToSend(cards: CardDraft[]): SentCard[] | null {
  const out: SentCard[] = [];
  for (const c of cards) {
    const title = c.title.trim();
    const subtitle = c.subtitle.trim();
    const image = c.imageUrl.trim();
    const url = c.url.trim();
    const buttons = cleanButtons(c.buttons);
    if (!title && !subtitle && !image && !url && buttons.length === 0) continue;
    if (!title || !(subtitle || image || buttons.length)) return null;
    out.push({
      title,
      ...(subtitle ? { subtitle } : {}),
      ...(image ? { image_url: image } : {}),
      ...(url ? { url } : {}),
      ...(buttons.length ? { buttons } : {}),
    });
  }
  return out.slice(0, CARDS_MAX);
}

const field = "h-8 w-full rounded-control border border-glass bg-field px-2 text-xs text-fg";

function CardFields({
  accountId,
  card,
  n,
  onChange,
  onRemove,
}: {
  accountId: string;
  card: CardDraft;
  n: number;
  onChange: (next: CardDraft) => void;
  onRemove: () => void;
}) {
  const t = useT();
  const [uploading, setUploading] = useState(false);
  const [uploadFailed, setUploadFailed] = useState(false);

  async function pick(file: File | undefined) {
    if (!file) return;
    setUploading(true);
    setUploadFailed(false);
    try {
      onChange({ ...card, imageUrl: await uploadInstagramMedia(accountId, file) });
    } catch {
      setUploadFailed(true);
    } finally {
      setUploading(false);
    }
  }

  return (
    <li className="w-64 shrink-0 space-y-1.5 rounded-lg border border-glass bg-field/40 p-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-fg">{t("instagram.cards.card", { n })}</span>
        <button
          type="button"
          onClick={onRemove}
          aria-label={t("instagram.cards.removeCard", { n })}
          className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
        >
          <Trash2 className="h-3 w-3" aria-hidden />
        </button>
      </div>
      {/* The preview never replaces the link field: typing a link would
          swap the field out after the first letter. */}
      {/^https?:\/\/\S+\.\S+/.test(card.imageUrl) ? (
        <div className="relative">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={card.imageUrl} alt="" className="h-28 w-full rounded object-cover" />
          <button
            type="button"
            onClick={() => onChange({ ...card, imageUrl: "" })}
            aria-label={t("instagram.cards.removeImage")}
            className="absolute right-1 top-1 rounded bg-black/60 p-1 text-white"
          >
            <X className="h-3 w-3" aria-hidden />
          </button>
        </div>
      ) : null}
      <div className="space-y-1">
        {card.imageUrl ? null : (
          <label className="flex h-8 cursor-pointer items-center justify-center gap-1 rounded-control border border-dashed border-glass text-xs text-fg-muted hover:bg-hover-glass hover:text-fg">
            {uploading ? (
              <Loader2 className="h-3 w-3 animate-spin" aria-hidden />
            ) : (
              <ImagePlus className="h-3 w-3" aria-hidden />
            )}
            {uploading ? t("instagram.cards.uploading") : t("instagram.cards.uploadImage")}
            <input
              type="file"
              accept="image/*"
              className="sr-only"
              aria-label={t("instagram.cards.uploadImageFor", { n })}
              onChange={(e) => void pick(e.target.files?.[0])}
            />
          </label>
        )}
        <input
          type="url"
          value={card.imageUrl}
          placeholder={t("instagram.cards.imageLink")}
          aria-label={t("instagram.cards.imageLinkFor", { n })}
          onChange={(e) => onChange({ ...card, imageUrl: e.target.value })}
          className={field}
        />
        {uploadFailed ? (
          <p className="text-[11px] text-danger">{t("instagram.cards.uploadFailed")}</p>
        ) : null}
      </div>
      <input
        value={card.title}
        maxLength={CARD_TITLE_MAX}
        placeholder={t("instagram.cards.cardTitle")}
        aria-label={t("instagram.cards.cardTitleFor", { n })}
        onChange={(e) => onChange({ ...card, title: e.target.value })}
        className={field}
      />
      <input
        value={card.subtitle}
        maxLength={CARD_SUBTITLE_MAX}
        placeholder={t("instagram.cards.subtitle")}
        aria-label={t("instagram.cards.subtitleFor", { n })}
        onChange={(e) => onChange({ ...card, subtitle: e.target.value })}
        className={field}
      />
      <input
        type="url"
        value={card.url}
        placeholder={t("instagram.cards.link")}
        aria-label={t("instagram.cards.linkFor", { n })}
        onChange={(e) => onChange({ ...card, url: e.target.value })}
        className={field}
      />
      {card.buttons.map((b, i) => (
        <div key={i} className="flex items-center gap-1">
          <div className="min-w-0 flex-1 space-y-1">
            <input
              value={b.title}
              maxLength={BUTTON_TITLE_MAX}
              placeholder={t("instagram.cards.buttonTitle", { n: i + 1 })}
              aria-label={t("instagram.cards.buttonTitleFor", { n, b: i + 1 })}
              onChange={(e) =>
                onChange({
                  ...card,
                  buttons: card.buttons.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)),
                })
              }
              className={field}
            />
            <input
              type="url"
              value={b.url}
              placeholder={t("instagram.buttons.link")}
              aria-label={t("instagram.cards.buttonLinkFor", { n, b: i + 1 })}
              onChange={(e) =>
                onChange({
                  ...card,
                  buttons: card.buttons.map((x, j) => (j === i ? { ...x, url: e.target.value } : x)),
                })
              }
              className={field}
            />
          </div>
          <button
            type="button"
            onClick={() => onChange({ ...card, buttons: card.buttons.filter((_, j) => j !== i) })}
            aria-label={t("instagram.buttons.remove", { option: b.title || String(i + 1) })}
            className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
          >
            <X className="h-3 w-3" aria-hidden />
          </button>
        </div>
      ))}
      {card.buttons.length < INSIDE_MAX ? (
        <button
          type="button"
          onClick={() => onChange({ ...card, buttons: [...card.buttons, { title: "", url: "" }] })}
          className="inline-flex items-center gap-1 text-xs text-fg-muted hover:text-fg"
        >
          <Plus className="h-3 w-3" aria-hidden />
          {t("instagram.buttons.add")}
        </button>
      ) : null}
    </li>
  );
}

/** The cards (or carousel) an agent puts on the next Instagram message. */
export function CardsEditor({
  accountId,
  cards,
  onChange,
  onClose,
}: {
  accountId: string;
  cards: CardDraft[];
  onChange: (next: CardDraft[]) => void;
  onClose: () => void;
}) {
  const t = useT();
  const incomplete = cardsToSend(cards) === null;
  return (
    <div
      role="region"
      aria-label={t("instagram.cards.title")}
      className="mb-3 space-y-2 rounded-lg border border-glass bg-surface-2 p-3"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-fg">{t("instagram.cards.title")}</span>
        <button
          type="button"
          onClick={onClose}
          aria-label={t("instagram.buttons.close")}
          className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
        >
          <X className="h-3.5 w-3.5" aria-hidden />
        </button>
      </div>
      <p className="text-xs text-fg-muted">{t("instagram.cards.hint")}</p>
      <ul className="flex gap-2 overflow-x-auto pb-1">
        {cards.map((card, i) => (
          <CardFields
            key={i}
            accountId={accountId}
            card={card}
            n={i + 1}
            onChange={(next) => onChange(cards.map((c, j) => (j === i ? next : c)))}
            onRemove={() => onChange(cards.filter((_, j) => j !== i))}
          />
        ))}
        {cards.length < CARDS_MAX ? (
          <li className="shrink-0">
            <button
              type="button"
              onClick={() => onChange([...cards, emptyCard()])}
              className="inline-flex h-full min-h-16 items-center gap-1 rounded-lg border border-dashed border-glass px-3 text-xs text-fg-muted hover:bg-hover-glass hover:text-fg"
            >
              <Plus className="h-3 w-3" aria-hidden />
              {t("instagram.cards.addCard")}
            </button>
          </li>
        ) : null}
      </ul>
      {incomplete ? <p className="text-xs text-warning">{t("instagram.cards.incomplete")}</p> : null}
    </div>
  );
}

/** A sent carousel, as the contact sees it. */
export function CardsView({ message }: { message: Message }) {
  const attrs = message.content_attributes ?? {};
  const cards = Array.isArray(attrs.instagram_cards) ? (attrs.instagram_cards as SentCard[]) : [];
  if (cards.length === 0) return null;
  return (
    <ul className="mt-2 flex max-w-md gap-2 overflow-x-auto pb-1" data-testid="instagram-cards">
      {cards.map((card, i) => (
        <li key={i} className="w-48 shrink-0 overflow-hidden rounded-lg bg-black/10">
          {card.image_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={card.image_url} alt="" className="h-24 w-full object-cover" />
          ) : null}
          <div className="space-y-0.5 p-2">
            <p className="flex items-center gap-1 text-sm font-semibold">
              {card.title}
              {card.url ? <ExternalLink className="h-3 w-3" aria-label={card.url} /> : null}
            </p>
            {card.subtitle ? <p className="text-xs opacity-80">{card.subtitle}</p> : null}
          </div>
          {card.buttons?.map((b) => (
            <p
              key={b.title}
              className="flex items-center justify-center gap-1 border-t border-current/15 px-2 py-1 text-xs"
            >
              {b.title}
              {b.url ? <ExternalLink className="h-3 w-3" aria-label={b.url} /> : null}
            </p>
          ))}
        </li>
      ))}
    </ul>
  );
}
