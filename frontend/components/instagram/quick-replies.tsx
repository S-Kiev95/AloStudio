"use client";

import { MousePointerClick, Plus, X } from "lucide-react";

import type { Message } from "@/lib/api/conversations";
import { useT } from "@/lib/i18n/provider";

/** Meta's limits for quick replies on Instagram (F21). */
export const QUICK_REPLY_MAX = 13;
export const QUICK_REPLY_TITLE_MAX = 20;

/** The options to send: trimmed, without blanks or repeats. */
export function cleanQuickReplies(options: string[]): string[] {
  const out: string[] = [];
  for (const raw of options) {
    const text = raw.trim();
    if (text && !out.some((o) => o.toLowerCase() === text.toLowerCase())) out.push(text);
  }
  return out.slice(0, QUICK_REPLY_MAX);
}

/** The buttons an agent puts under the next Instagram message. */
export function QuickRepliesEditor({
  options,
  onChange,
  onClose,
  missingText,
}: {
  options: string[];
  onChange: (next: string[]) => void;
  onClose: () => void;
  missingText: boolean;
}) {
  const t = useT();
  return (
    <div
      role="region"
      aria-label={t("instagram.buttons.title")}
      className="mb-3 space-y-2 rounded-lg border border-glass bg-surface-2 p-3"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-fg">{t("instagram.buttons.title")}</span>
        <button
          type="button"
          onClick={onClose}
          aria-label={t("instagram.buttons.close")}
          className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
        >
          <X className="h-3.5 w-3.5" aria-hidden />
        </button>
      </div>
      <p className="text-xs text-fg-muted">{t("instagram.buttons.hint")}</p>
      <ul className="flex flex-wrap gap-2">
        {options.map((option, i) => (
          <li key={i} className="flex items-center gap-1">
            <input
              value={option}
              maxLength={QUICK_REPLY_TITLE_MAX}
              placeholder={t("instagram.buttons.placeholder", { n: i + 1 })}
              aria-label={t("instagram.buttons.placeholder", { n: i + 1 })}
              onChange={(e) => onChange(options.map((o, j) => (j === i ? e.target.value : o)))}
              className="h-8 w-40 rounded-control border border-glass bg-field px-2 text-xs text-fg"
            />
            <button
              type="button"
              onClick={() => onChange(options.filter((_, j) => j !== i))}
              aria-label={t("instagram.buttons.remove", {
                option: option || t("instagram.buttons.placeholder", { n: i + 1 }),
              })}
              className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
            >
              <X className="h-3 w-3" aria-hidden />
            </button>
          </li>
        ))}
        {options.length < QUICK_REPLY_MAX ? (
          <li>
            <button
              type="button"
              onClick={() => onChange([...options, ""])}
              className="inline-flex h-8 items-center gap-1 rounded-control border border-dashed border-glass px-2 text-xs text-fg-muted hover:bg-hover-glass hover:text-fg"
            >
              <Plus className="h-3 w-3" aria-hidden />
              {t("instagram.buttons.add")}
            </button>
          </li>
        ) : null}
      </ul>
      {missingText ? (
        <p className="text-xs text-warning">{t("instagram.buttons.needsText")}</p>
      ) : null}
    </div>
  );
}

/** Under a sent message: its buttons. On a contact's message: that it was
 *  a tap, not typed. */
export function QuickRepliesView({ message }: { message: Message }) {
  const t = useT();
  const attrs = message.content_attributes ?? {};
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
  if (attrs.quick_reply) {
    return (
      <p className="mt-1 flex items-center gap-1 text-[11px] opacity-75">
        <MousePointerClick className="h-3 w-3" aria-hidden />
        {t("instagram.buttons.tapped")}
      </p>
    );
  }
  return null;
}
