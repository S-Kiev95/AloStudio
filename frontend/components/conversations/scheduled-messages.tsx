"use client";

import { CalendarClock } from "lucide-react";
import { useState } from "react";

import { fromDatetimeLocalInput, toDatetimeLocalInput } from "@/components/agenda/week-utils";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  type ScheduledMessage,
  scheduledProblemKey,
  useCancelScheduledMessage,
  useScheduledMessages,
  useUpdateScheduledMessage,
} from "@/lib/api/scheduled-messages";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { translateOr } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

/** Where the picker starts: an hour from now on a five-minute mark, or the
 *  last five-minute mark a WhatsApp text can take (``textUntil``, unix
 *  seconds) when that comes first and hasn't passed. */
export function defaultScheduleTime(textUntil?: number | null): string {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setMinutes(Math.ceil(d.getMinutes() / 5) * 5, 0, 0);
  if (textUntil != null && d.getTime() > textUntil * 1000) {
    const last = new Date(textUntil * 1000);
    last.setMinutes(Math.floor(last.getMinutes() / 5) * 5, 0, 0);
    if (last.getTime() > Date.now()) return toDatetimeLocalInput(last);
  }
  return toDatetimeLocalInput(d);
}

function whenLabel(unixSeconds: number, tag: string): string {
  return new Date(unixSeconds * 1000).toLocaleString(tag, {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Date and time for a scheduled message (F5). ``textUntil`` (unix seconds)
 *  is for WhatsApp free text: it can't go out after the contact's 24 h
 *  window, so later times are refused here as the backend would. */
export function ScheduleForm({
  id,
  value,
  onChange,
  textUntil,
  confirmLabel,
  onConfirm,
  onCancel,
  pending,
  disabled,
  error,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  textUntil?: number | null;
  confirmLabel: string;
  /** With the chosen moment in ISO 8601. */
  onConfirm: (iso: string) => void;
  onCancel: () => void;
  pending?: boolean;
  disabled?: boolean;
  /** What the backend refused, if it did. */
  error?: unknown;
}) {
  const t = useT();
  const tag = useIntlTag();
  const iso = fromDatetimeLocalInput(value);
  const chosen = iso ? new Date(iso).getTime() : Number.NaN;
  const late = textUntil != null && chosen > textUntil * 1000;

  return (
    <div className="space-y-2">
      <div className="space-y-1">
        <Label htmlFor={id}>{t("conversations.scheduled.when")}</Label>
        <Input
          id={id}
          type="datetime-local"
          value={value}
          min={toDatetimeLocalInput(new Date())}
          max={textUntil ? toDatetimeLocalInput(new Date(textUntil * 1000)) : undefined}
          onChange={(e) => onChange(e.target.value)}
          className="tabular-nums sm:max-w-xs"
        />
      </div>
      {textUntil ? (
        <p className={cn("text-xs", late ? "text-warning" : "text-fg-muted")}>
          {t("conversations.scheduled.windowUntil", { when: whenLabel(textUntil, tag) })}
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-xs text-danger">
          {translateOr(t, scheduledProblemKey(error), t("conversations.scheduled.problems.failed"))}
        </p>
      ) : null}
      <div className="flex gap-2">
        <Button
          type="button"
          size="sm"
          loading={pending}
          disabled={disabled || !iso || chosen <= Date.now() || late}
          onClick={() => iso && onConfirm(iso)}
        >
          {confirmLabel}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          {t("actions.cancel")}
        </Button>
      </div>
    </div>
  );
}

/** The conversation's messages waiting for their time, above the composer:
 *  each can be changed or discarded. A failed one stays until someone
 *  decides (on WhatsApp, free text whose 24 h window closed). */
export function ScheduledMessages({
  accountId,
  displayId,
  textUntil,
}: {
  accountId: string;
  displayId: number;
  textUntil?: number | null;
}) {
  const t = useT();
  const scheduled = useScheduledMessages(accountId, displayId);
  if (!scheduled.data?.length) return null;

  return (
    <section
      aria-label={t("conversations.scheduled.list")}
      className="mb-2 max-h-64 space-y-2 overflow-y-auto"
    >
      {scheduled.data.map((message) => (
        <ScheduledItem
          key={message.id}
          accountId={accountId}
          displayId={displayId}
          message={message}
          textUntil={textUntil}
        />
      ))}
    </section>
  );
}

function ScheduledItem({
  accountId,
  displayId,
  message,
  textUntil,
}: {
  accountId: string;
  displayId: number;
  message: ScheduledMessage;
  textUntil?: number | null;
}) {
  const t = useT();
  const tag = useIntlTag();
  const confirm = useConfirm();
  const update = useUpdateScheduledMessage(accountId, displayId);
  const cancel = useCancelScheduledMessage(accountId, displayId);
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(message.content);
  const [when, setWhen] = useState("");
  const failed = message.status === "failed";
  const isTemplate = Boolean(message.template_name);
  const limit = isTemplate ? undefined : textUntil;

  function startEditing() {
    setText(message.content);
    // A failed one's time already went by: start from the usual suggestion.
    setWhen(
      failed
        ? defaultScheduleTime(limit)
        : toDatetimeLocalInput(new Date(message.scheduled_at * 1000)),
    );
    update.reset();
    setEditing(true);
  }

  async function discard() {
    if (!(await confirm(t("conversations.scheduled.discardConfirm")))) return;
    cancel.mutate(message.id);
  }

  return (
    <div
      className={cn(
        "space-y-2 rounded-md border bg-surface-2 p-3",
        failed ? "border-danger" : "border-glass",
      )}
    >
      <p className="flex flex-wrap items-center gap-x-1.5 text-xs font-semibold text-lit">
        <CalendarClock className="h-3.5 w-3.5" aria-hidden />
        {t(failed ? "conversations.scheduled.wasAt" : "conversations.scheduled.at", {
          when: whenLabel(message.scheduled_at, tag),
        })}
        {isTemplate ? (
          <span className="font-normal text-fg-muted">
            · {t("conversations.scheduled.template", { name: message.template_name ?? "" })}
          </span>
        ) : null}
      </p>
      {failed ? (
        <p className="text-xs text-danger">
          {message.error === "window_closed"
            ? t("conversations.scheduled.failedWindow")
            : t("conversations.scheduled.failedSend")}
        </p>
      ) : null}

      {editing ? (
        <>
          {!isTemplate ? (
            <Textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={2}
              aria-label={t("conversations.scheduled.text")}
            />
          ) : null}
          <ScheduleForm
            id={`scheduled-${message.id}-when`}
            value={when}
            onChange={setWhen}
            textUntil={limit}
            confirmLabel={t("conversations.scheduled.save")}
            pending={update.isPending}
            disabled={!isTemplate && !text.trim()}
            error={update.error}
            onCancel={() => setEditing(false)}
            onConfirm={(iso) =>
              update.mutate(
                {
                  id: message.id,
                  content: isTemplate ? undefined : text.trim(),
                  scheduledAt: iso,
                },
                { onSuccess: () => setEditing(false) },
              )
            }
          />
        </>
      ) : (
        <>
          <p className="whitespace-pre-wrap break-words text-sm text-fg">{message.content}</p>
          <div className="flex gap-2">
            <Button type="button" size="sm" variant="secondary" onClick={startEditing}>
              {t("conversations.scheduled.edit")}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="ghost"
              loading={cancel.isPending}
              onClick={discard}
            >
              {t("conversations.scheduled.discard")}
            </Button>
          </div>
        </>
      )}
      {cancel.isError ? (
        <p role="alert" className="text-xs text-danger">
          {t("conversations.scheduled.discardFailed")}
        </p>
      ) : null}
    </div>
  );
}
