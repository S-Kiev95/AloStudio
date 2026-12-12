"use client";

import { Plus, Send, X } from "lucide-react";
import { useState } from "react";

import { PollForm } from "@/components/polls/poll-form";
import { Button } from "@/components/ui/button";
import { usePolls, useSendPoll } from "@/lib/api/polls";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

/** Pick a poll (or write a new one) and send it in the open WhatsApp chat. */
export function PollPicker({
  accountId,
  displayId,
  onClose,
}: {
  accountId: string;
  displayId: number;
  onClose: () => void;
}) {
  const t = useT();
  const pollsQ = usePolls(accountId);
  const send = useSendPoll(accountId, displayId);
  const [selected, setSelected] = useState<number | null>(null);
  const [writing, setWriting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const polls = pollsQ.data ?? [];

  async function submit() {
    if (selected == null) return;
    setError(null);
    try {
      await send.mutateAsync(selected);
      onClose();
    } catch (err) {
      setError((err as Error).message || t("polls.sendError"));
    }
  }

  return (
    <div
      role="region"
      aria-label={t("polls.pickerTitle")}
      className="mb-3 space-y-3 rounded-lg border border-glass bg-surface-2 p-3"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-fg">{t("polls.pickerTitle")}</span>
        <button
          type="button"
          aria-label={t("polls.closeAria")}
          onClick={onClose}
          className="relative rounded p-1 text-fg-muted after:absolute after:-inset-2 after:content-[''] hover:bg-hover-glass hover:text-fg"
        >
          <X className="h-3.5 w-3.5" aria-hidden />
        </button>
      </div>

      {writing ? (
        <PollForm
          accountId={accountId}
          onCreated={(poll) => {
            setSelected(poll.id);
            setWriting(false);
          }}
          onCancel={() => setWriting(false)}
        />
      ) : pollsQ.isLoading ? (
        <p className="text-xs text-fg-muted">{t("polls.loading")}</p>
      ) : (
        <>
          {polls.length === 0 ? (
            <p className="text-xs text-fg-muted">{t("polls.empty")}</p>
          ) : (
            <ul className="max-h-56 space-y-1 overflow-y-auto" aria-label={t("polls.choose")}>
              {polls.map((p) => {
                const on = selected === p.id;
                return (
                  <li key={p.id}>
                    <label
                      className={cn(
                        "flex cursor-pointer items-start gap-2.5 rounded-md border px-2 py-1.5",
                        on ? "border-neon bg-focused" : "border-transparent hover:bg-hover-glass",
                      )}
                    >
                      <input
                        type="radio"
                        name="poll"
                        className="mt-1"
                        checked={on}
                        onChange={() => setSelected(p.id)}
                        aria-label={p.question}
                      />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm text-fg">{p.question}</span>
                        <span className="block truncate text-xs text-fg-muted">
                          {p.options.join(" · ")}
                        </span>
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
          {error ? (
            <p role="alert" className="text-xs text-danger">
              {error}
            </p>
          ) : null}
          <div className="flex items-center justify-between gap-2">
            <Button type="button" size="sm" variant="ghost" onClick={() => setWriting(true)}>
              <Plus className="h-3.5 w-3.5" aria-hidden />
              {t("polls.new")}
            </Button>
            <Button
              type="button"
              size="sm"
              loading={send.isPending}
              disabled={selected == null}
              onClick={() => void submit()}
            >
              <Send className="h-3.5 w-3.5" aria-hidden />
              {t("polls.send")}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
