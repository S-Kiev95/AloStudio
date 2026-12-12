"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { selectClassName } from "@/components/ui/select";
import { MAX_POLL_OPTIONS, pollOptionMax, useCreatePoll, usePolls } from "@/lib/api/polls";
import { useT } from "@/lib/i18n/provider";

function sameOptions(a: string[], b: string[]): boolean {
  return (
    a.length === b.length &&
    a.every((x, i) => x.trim().toLowerCase() === (b[i] ?? "").trim().toLowerCase())
  );
}

/** Send a campaign's template as a poll (F20): its quick-reply buttons are
 *  the poll's options, so each contact's tap counts as their answer. Only
 *  polls with those same options can be picked; one can be made from the
 *  buttons. */
export function TemplatePollField({
  accountId,
  quickReplies,
  question,
  value,
  onChange,
}: {
  accountId: string;
  quickReplies: string[];
  question: string;
  value: number | null;
  onChange: (pollId: number | null) => void;
}) {
  const t = useT();
  const pollsQ = usePolls(accountId);
  const create = useCreatePoll(accountId);
  const [error, setError] = useState<string | null>(null);
  const matching = (pollsQ.data ?? []).filter((p) => sameOptions(p.options, quickReplies));
  // A poll keeps Meta's limits for buttons and lists, which are shorter than
  // a template's: only offer to make one when the buttons fit.
  const fits =
    quickReplies.length <= MAX_POLL_OPTIONS &&
    quickReplies.every((o) => o.trim().length <= pollOptionMax(quickReplies.length)) &&
    new Set(quickReplies.map((o) => o.trim().toLowerCase())).size === quickReplies.length;
  // A poll picked earlier that no longer matches (deleted, or the buttons
  // changed) isn't sent.
  useEffect(() => {
    if (pollsQ.data && !pollsQ.isFetching && value != null && !matching.some((p) => p.id === value)) {
      onChange(null);
    }
  }, [pollsQ.data, pollsQ.isFetching, value, matching, onChange]);

  async function createFromButtons() {
    setError(null);
    try {
      const poll = await create.mutateAsync({ question, options: quickReplies });
      onChange(poll.id);
    } catch (err) {
      setError((err as Error).message || t("polls.saveError"));
    }
  }

  return (
    <div className="space-y-1.5">
      <Label htmlFor="c-poll">{t("polls.templateField")}</Label>
      <div className="flex flex-wrap items-center gap-2">
        <select
          id="c-poll"
          className={selectClassName()}
          value={value ?? ""}
          onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">{t("polls.templateNone")}</option>
          {matching.map((p) => (
            <option key={p.id} value={p.id}>
              {p.question}
            </option>
          ))}
        </select>
        {matching.length === 0 && !pollsQ.isLoading && fits ? (
          <Button
            type="button"
            size="sm"
            variant="secondary"
            loading={create.isPending}
            onClick={() => void createFromButtons()}
          >
            {t("polls.templateCreate")}
          </Button>
        ) : null}
      </div>
      <p className="text-xs text-fg-muted">
        {t("polls.templateHint", { options: quickReplies.join(", ") })}
      </p>
      {error ? (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}
