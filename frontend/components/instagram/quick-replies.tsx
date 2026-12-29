"use client";

import { ExternalLink, MousePointerClick, Plus, X } from "lucide-react";

import type { Message } from "@/lib/api/conversations";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

/** Meta's limits for Instagram buttons (F21). */
export const QUICK_REPLY_MAX = 13;
export const INSIDE_MAX = 3;
export const BUTTON_TITLE_MAX = 20;
export const INSIDE_TEXT_MAX = 640;

export type ButtonItem = { title: string; url: string };

/** What the agent is putting on the next message: quick replies under it
 *  (they vanish once tapped) or buttons inside it (they stay, and can open
 *  a link). */
export type ButtonsDraft = { inside: boolean; items: ButtonItem[] };

export function emptyButtonsDraft(): ButtonsDraft {
  return {
    inside: false,
    items: [
      { title: "", url: "" },
      { title: "", url: "" },
    ],
  };
}

/** The options to send: trimmed, without blanks or repeats. */
export function cleanQuickReplies(options: string[]): string[] {
  const out: string[] = [];
  for (const raw of options) {
    const text = raw.trim();
    if (text && !out.some((o) => o.toLowerCase() === text.toLowerCase())) out.push(text);
  }
  return out.slice(0, QUICK_REPLY_MAX);
}

/** The draft as the message's fields; nothing when it has no buttons. */
export function draftToSend(draft: ButtonsDraft): {
  quickReplies?: string[];
  instagramButtons?: { title: string; url?: string }[];
} {
  if (!draft.inside) {
    const quickReplies = cleanQuickReplies(draft.items.map((i) => i.title));
    return quickReplies.length ? { quickReplies } : {};
  }
  const seen = new Set<string>();
  const instagramButtons: { title: string; url?: string }[] = [];
  for (const item of draft.items) {
    const title = item.title.trim();
    if (!title || seen.has(title.toLowerCase())) continue;
    seen.add(title.toLowerCase());
    const url = item.url.trim();
    instagramButtons.push(url ? { title, url } : { title });
  }
  return instagramButtons.length ? { instagramButtons: instagramButtons.slice(0, INSIDE_MAX) } : {};
}

/** The buttons an agent puts on the next Instagram message. */
export function ButtonsEditor({
  draft,
  onChange,
  onClose,
  text,
}: {
  draft: ButtonsDraft;
  onChange: (next: ButtonsDraft) => void;
  onClose: () => void;
  text: string;
}) {
  const t = useT();
  const max = draft.inside ? INSIDE_MAX : QUICK_REPLY_MAX;
  const hasButtons = Object.keys(draftToSend(draft)).length > 0;
  const setItems = (items: ButtonItem[]) => onChange({ ...draft, items });
  const setMode = (inside: boolean) =>
    onChange({ inside, items: inside ? draft.items.slice(0, INSIDE_MAX) : draft.items });

  return (
    <div
      role="region"
      aria-label={t("instagram.buttons.title")}
      className="mb-3 space-y-2 rounded-lg border border-glass bg-surface-2 p-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold text-fg">{t("instagram.buttons.title")}</span>
        <div className="flex items-center gap-2">
          <div role="radiogroup" className="flex rounded-control border border-glass p-0.5 text-xs">
            {[false, true].map((inside) => (
              <button
                key={String(inside)}
                type="button"
                role="radio"
                aria-checked={draft.inside === inside}
                onClick={() => setMode(inside)}
                className={cn(
                  "rounded px-2 py-1",
                  draft.inside === inside ? "bg-focused text-lit" : "text-fg-muted hover:text-fg",
                )}
              >
                {t(inside ? "instagram.buttons.inside" : "instagram.buttons.under")}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("instagram.buttons.close")}
            className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
          >
            <X className="h-3.5 w-3.5" aria-hidden />
          </button>
        </div>
      </div>
      <p className="text-xs text-fg-muted">
        {t(draft.inside ? "instagram.buttons.insideHint" : "instagram.buttons.hint")}
      </p>
      <ul className={cn("gap-2", draft.inside ? "space-y-2" : "flex flex-wrap")}>
        {draft.items.map((item, i) => {
          const label = t("instagram.buttons.placeholder", { n: i + 1 });
          return (
            <li key={i} className="flex flex-wrap items-center gap-1">
              <input
                value={item.title}
                maxLength={BUTTON_TITLE_MAX}
                placeholder={label}
                aria-label={label}
                onChange={(e) =>
                  setItems(draft.items.map((it, j) => (j === i ? { ...it, title: e.target.value } : it)))
                }
                className="h-8 w-40 rounded-control border border-glass bg-field px-2 text-xs text-fg"
              />
              {draft.inside ? (
                <input
                  value={item.url}
                  type="url"
                  placeholder={t("instagram.buttons.link")}
                  aria-label={t("instagram.buttons.linkFor", { option: item.title || label })}
                  onChange={(e) =>
                    setItems(draft.items.map((it, j) => (j === i ? { ...it, url: e.target.value } : it)))
                  }
                  className="h-8 min-w-0 flex-1 rounded-control border border-glass bg-field px-2 text-xs text-fg"
                />
              ) : null}
              <button
                type="button"
                onClick={() => setItems(draft.items.filter((_, j) => j !== i))}
                aria-label={t("instagram.buttons.remove", { option: item.title || label })}
                className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
              >
                <X className="h-3 w-3" aria-hidden />
              </button>
            </li>
          );
        })}
        {draft.items.length < max ? (
          <li>
            <button
              type="button"
              onClick={() => setItems([...draft.items, { title: "", url: "" }])}
              className="inline-flex h-8 items-center gap-1 rounded-control border border-dashed border-glass px-2 text-xs text-fg-muted hover:bg-hover-glass hover:text-fg"
            >
              <Plus className="h-3 w-3" aria-hidden />
              {t("instagram.buttons.add")}
            </button>
          </li>
        ) : null}
      </ul>
      {hasButtons && !text.trim() ? (
        <p className="text-xs text-warning">{t("instagram.buttons.needsText")}</p>
      ) : null}
      {hasButtons && draft.inside && text.trim().length > INSIDE_TEXT_MAX ? (
        <p className="text-xs text-warning">{t("instagram.buttons.textTooLong")}</p>
      ) : null}
    </div>
  );
}

/** Under a sent message: its buttons. On a contact's message: that it was
 *  a tap, not typed. */
export function QuickRepliesView({ message }: { message: Message }) {
  const t = useT();
  const attrs = message.content_attributes ?? {};
  // A flow's go the same way on WhatsApp (F25).
  const buttons = attrs.instagram_buttons ?? attrs.whatsapp_buttons;
  const inside = Array.isArray(buttons) ? (buttons as { title: string; url?: string }[]) : [];
  if (inside.length > 0) {
    return (
      <ul className="mt-2 space-y-1" data-testid="instagram-buttons">
        {inside.map((button) => (
          <li
            key={button.title}
            className="flex items-center justify-center gap-1 rounded-lg bg-black/10 px-3 py-1.5 text-center text-sm"
          >
            {button.title}
            {button.url ? <ExternalLink className="h-3 w-3" aria-label={button.url} /> : null}
          </li>
        ))}
      </ul>
    );
  }
  const options = Array.isArray(attrs.quick_replies) ? (attrs.quick_replies as string[]) : [];
  if (options.length > 0) {
    return (
      <ul className="mt-2 flex flex-wrap gap-1.5" data-testid="instagram-quick-replies">
        {options.map((option) => (
          <li key={option} className="rounded-pill border border-current/30 px-2.5 py-0.5 text-xs">
            {option}
          </li>
        ))}
      </ul>
    );
  }
  if (attrs.quick_reply || attrs.postback) {
    return (
      <p className="mt-1 flex items-center gap-1 text-[11px] opacity-75">
        <MousePointerClick className="h-3 w-3" aria-hidden />
        {t("instagram.buttons.tapped")}
      </p>
    );
  }
  return null;
}
