"use client";

import { Plus, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MAX_POLL_OPTIONS, type Poll, pollOptionMax, useCreatePoll } from "@/lib/api/polls";
import { useT } from "@/lib/i18n/provider";

/** Write a new poll: the question, 2 to 10 options and, optionally, the
 *  contact attribute its answers are copied to. */
export function PollForm({
  accountId,
  onCreated,
  onCancel,
}: {
  accountId: string;
  onCreated: (poll: Poll) => void;
  onCancel?: () => void;
}) {
  const t = useT();
  const create = useCreatePoll(accountId);
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState(["", ""]);
  const [attribute, setAttribute] = useState("");
  const [error, setError] = useState<string | null>(null);

  const filled = options.map((o) => o.trim()).filter(Boolean);
  // Up to 3 options go as buttons, which take fewer characters than a list.
  const limit = pollOptionMax(filled.length);
  const tooLong = filled.some((o) => o.length > limit);
  const ready = question.trim() !== "" && filled.length >= 2 && !tooLong;

  function setOption(index: number, value: string) {
    setOptions((prev) => prev.map((o, i) => (i === index ? value : o)));
  }

  async function submit() {
    setError(null);
    try {
      const poll = await create.mutateAsync({
        question,
        options: filled,
        contactAttribute: attribute.trim() || undefined,
      });
      onCreated(poll);
    } catch (err) {
      setError((err as Error).message || t("polls.saveError"));
    }
  }

  return (
    <div className="space-y-2">
      <Input
        aria-label={t("polls.question")}
        value={question}
        maxLength={1024}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder={t("polls.questionPlaceholder")}
      />
      <ul className="space-y-1.5" aria-label={t("polls.options")}>
        {options.map((option, i) => (
          <li key={i} className="flex items-center gap-1.5">
            <Input
              aria-label={t("polls.optionPlaceholder", { n: i + 1 })}
              value={option}
              maxLength={pollOptionMax(MAX_POLL_OPTIONS)}
              aria-invalid={option.trim().length > limit || undefined}
              onChange={(e) => setOption(i, e.target.value)}
              placeholder={t("polls.optionPlaceholder", { n: i + 1 })}
            />
            {options.length > 2 ? (
              <button
                type="button"
                aria-label={t("polls.removeOption", { n: i + 1 })}
                onClick={() => setOptions((prev) => prev.filter((_, j) => j !== i))}
                className="relative rounded p-1 text-fg-muted after:absolute after:-inset-2 after:content-[''] hover:bg-hover-glass hover:text-fg"
              >
                <X className="h-3.5 w-3.5" aria-hidden />
              </button>
            ) : null}
          </li>
        ))}
      </ul>
      {options.length < MAX_POLL_OPTIONS ? (
        <Button
          type="button"
          size="sm"
          variant="ghost"
          onClick={() => setOptions((prev) => [...prev, ""])}
        >
          <Plus className="h-3.5 w-3.5" aria-hidden />
          {t("polls.addOption")}
        </Button>
      ) : null}
      <p className={tooLong ? "text-xs text-danger" : "text-xs text-fg-muted"}>
        {t("polls.optionsHint")}
      </p>
      <Input
        aria-label={t("polls.attribute")}
        value={attribute}
        maxLength={64}
        onChange={(e) => setAttribute(e.target.value)}
        placeholder={t("polls.attributePlaceholder")}
      />
      <p className="text-xs text-fg-muted">{t("polls.attributeHint")}</p>
      {error ? (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        {onCancel ? (
          <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
            {t("whatsapp.common.cancel")}
          </Button>
        ) : null}
        <Button
          type="button"
          size="sm"
          loading={create.isPending}
          disabled={!ready}
          onClick={() => void submit()}
        >
          {t("polls.create")}
        </Button>
      </div>
    </div>
  );
}
