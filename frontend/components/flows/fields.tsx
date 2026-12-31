"use client";

import { AlertTriangle, X } from "lucide-react";
import { type ReactNode, useId, useState } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import type { FlowProblem } from "@/lib/api/flows";
import { useT } from "@/lib/i18n/provider";

import { problemText } from "./describe";
import { WORDS_MAX } from "./graph";

/** A label, its field and a line of help. `children` gets the field's ids. */
export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: ReactNode;
  children: (ids: { id: string; "aria-describedby"?: string }) => ReactNode;
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children({ id, "aria-describedby": hint ? `${id}-hint` : undefined })}
      {hint ? (
        <p id={`${id}-hint`} className="text-xs text-fg-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export type Choice = { value: string; label: string };

/** One of the account's own things (a label, a stage, somebody). What the
 *  block already has stays in the list even if it isn't there any more, so
 *  opening a flow never changes it. */
export function PickField({
  label,
  hint,
  value,
  choices,
  onChange,
  autoFocus,
}: {
  label: string;
  hint?: ReactNode;
  value: string;
  choices: Choice[];
  onChange: (value: string) => void;
  autoFocus?: boolean;
}) {
  const t = useT();
  const gone = value !== "" && !choices.some((choice) => choice.value === value);
  return (
    <Field label={label} hint={hint}>
      {(ids) => (
        <Select {...ids} value={value} autoFocus={autoFocus} onChange={(e) => onChange(e.target.value)}>
          {value === "" ? <option value="">{t("flows.action.pick")}</option> : null}
          {gone ? <option value={value}>{value}</option> : null}
          {choices.map((choice) => (
            <option key={choice.value} value={choice.value}>
              {choice.label}
            </option>
          ))}
        </Select>
      )}
    </Field>
  );
}

const WORD_MAX = 60;

/** Words, each one with its own «×». Enter, a comma or leaving the field
 *  adds the one being written. */
export function WordsField({
  label,
  hint,
  words,
  onChange,
  autoFocus,
}: {
  label: string;
  hint?: string;
  words: string[];
  onChange: (words: string[]) => void;
  autoFocus?: boolean;
}) {
  const t = useT();
  const [writing, setWriting] = useState("");

  function addWritten() {
    const fresh = writing
      .split(",")
      .map((word) => word.trim().slice(0, WORD_MAX))
      .filter((word) => word && !words.some((w) => w.toLowerCase() === word.toLowerCase()));
    setWriting("");
    if (fresh.length > 0) onChange([...words, ...new Set(fresh)].slice(0, WORDS_MAX));
  }

  return (
    <Field label={label} hint={hint}>
      {(ids) => (
        <>
          {words.length > 0 ? (
            <ul className="flex flex-wrap gap-1.5">
              {words.map((word) => (
                <li
                  key={word}
                  className="flex items-center gap-0.5 rounded-sm bg-focused py-0.5 pl-2 pr-0.5 text-xs font-medium text-lit"
                >
                  {word}
                  <button
                    type="button"
                    aria-label={t("flows.start.removeWord", { word })}
                    onClick={() => onChange(words.filter((w) => w !== word))}
                    className="rounded-sm p-1 hover:bg-hover-glass"
                  >
                    <X className="h-3 w-3" aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
          <Input
            {...ids}
            value={writing}
            autoFocus={autoFocus}
            placeholder={t("flows.start.addWord")}
            onChange={(e) => setWriting(e.target.value)}
            onBlur={addWritten}
            onKeyDown={(e) => {
              if (e.key !== "Enter" && e.key !== ",") return;
              e.preventDefault();
              addWritten();
            }}
          />
        </>
      )}
    </Field>
  );
}

export function CheckField({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-start gap-2.5">
      <input
        type="checkbox"
        className="mt-0.5 h-4 w-4 shrink-0 accent-neon"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>
        <span className="block text-sm text-fg">{label}</span>
        {hint ? <span className="block text-xs text-fg-muted">{hint}</span> : null}
      </span>
    </label>
  );
}

/** What to fix in one block. */
export function Problems({ problems }: { problems: FlowProblem[] }) {
  const t = useT();
  if (problems.length === 0) return null;
  return (
    <ul className="space-y-1.5 rounded-md border border-warning/40 bg-warning/10 px-3 py-2">
      {problems.map((problem, i) => (
        <li key={`${problem.code}-${i}`} className="flex items-start gap-2 text-xs text-fg">
          <AlertTriangle className="mt-px h-3.5 w-3.5 shrink-0 text-warning" aria-hidden />
          {problemText(t, problem)}
        </li>
      ))}
    </ul>
  );
}
