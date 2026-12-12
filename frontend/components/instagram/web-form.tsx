"use client";

import { CheckCircle2 } from "lucide-react";
import { type FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { useT } from "@/lib/i18n/provider";

export type PublicQuestion = {
  key: string;
  type: "text" | "long_text" | "number" | "email" | "phone" | "date" | "choice" | "multi";
  label: string;
  help: string | null;
  required: boolean;
  options: string[];
};

export type PublicForm = {
  title: string;
  intro: string | null;
  questions: PublicQuestion[];
};

const INPUT_TYPE: Record<string, string> = {
  number: "number",
  email: "email",
  phone: "tel",
  date: "date",
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";

/** An AloStudio form opened from an Instagram message (F21). Option
 *  questions send the options' positions, like WhatsApp does. */
export function WebForm({ token, form }: { token: string; form: PublicForm }) {
  const t = useT();
  const [answers, setAnswers] = useState<Record<string, string | number | number[]>>({});
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [done, setDone] = useState(false);

  function set(key: string, value: string | number | number[]) {
    setAnswers((a) => ({ ...a, [key]: value }));
  }

  function toggle(key: string, index: number) {
    const now = Array.isArray(answers[key]) ? (answers[key] as number[]) : [];
    set(key, now.includes(index) ? now.filter((i) => i !== index) : [...now, index]);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const missing = form.questions.find(
      (q) =>
        q.type === "multi" &&
        q.required &&
        !(Array.isArray(answers[q.key]) && (answers[q.key] as number[]).length),
    );
    if (missing) {
      setError(t("instagram.webForm.missing", { label: missing.label }));
      return;
    }
    setSending(true);
    try {
      const res = await fetch(`${API_BASE}/public/forms/${encodeURIComponent(token)}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ answers }),
      });
      if (!res.ok) {
        const body = (await res.json().catch(() => null)) as { message?: string } | null;
        setError(body?.message || t("instagram.webForm.failed"));
        return;
      }
      setDone(true);
    } catch {
      setError(t("instagram.webForm.failed"));
    } finally {
      setSending(false);
    }
  }

  if (done) {
    return (
      <section className="space-y-3 rounded-lg border border-glass bg-surface-2 p-6 text-center">
        <CheckCircle2 className="mx-auto h-10 w-10 text-neon" aria-hidden />
        <h1 className="text-lg font-semibold text-fg">{t("instagram.webForm.thanks")}</h1>
        <p className="text-sm text-fg-muted">{t("instagram.webForm.backToChat")}</p>
      </section>
    );
  }

  return (
    <form
      onSubmit={(e) => void submit(e)}
      aria-label={form.title}
      className="space-y-5 rounded-lg border border-glass bg-surface-2 p-5"
    >
      <header className="space-y-1">
        <h1 className="text-xl font-semibold text-fg">{form.title}</h1>
        {form.intro ? <p className="whitespace-pre-line text-sm text-fg-muted">{form.intro}</p> : null}
      </header>

      {form.questions.map((q) => {
        const id = `q-${q.key}`;
        const help = q.help ? <p className="text-xs text-fg-muted">{q.help}</p> : null;
        const label = (
          <>
            {q.label}
            {q.required ? <span className="text-danger"> *</span> : null}
          </>
        );
        if (q.type === "choice" || q.type === "multi") {
          return (
            <fieldset key={q.key} className="space-y-1.5">
              <legend className="mb-1 text-sm font-medium text-fg">{label}</legend>
              {help}
              {q.options.map((option, i) => (
                <label key={option} className="flex items-center gap-2 text-sm text-fg">
                  <input
                    type={q.type === "choice" ? "radio" : "checkbox"}
                    name={id}
                    required={q.type === "choice" && q.required}
                    checked={
                      q.type === "choice"
                        ? answers[q.key] === i
                        : Array.isArray(answers[q.key]) && (answers[q.key] as number[]).includes(i)
                    }
                    onChange={() => (q.type === "choice" ? set(q.key, i) : toggle(q.key, i))}
                  />
                  {option}
                </label>
              ))}
            </fieldset>
          );
        }
        const common = {
          id,
          required: q.required,
          value: String(answers[q.key] ?? ""),
          className:
            "w-full rounded-control border border-glass bg-field px-3 py-2 text-sm text-fg outline-none focus:border-neon",
        };
        return (
          <div key={q.key} className="space-y-1.5">
            <label htmlFor={id} className="block text-sm font-medium text-fg">
              {label}
            </label>
            {help}
            {q.type === "long_text" ? (
              <textarea {...common} rows={4} maxLength={1000} onChange={(e) => set(q.key, e.target.value)} />
            ) : (
              <input
                {...common}
                type={INPUT_TYPE[q.type] ?? "text"}
                maxLength={1000}
                onChange={(e) => set(q.key, e.target.value)}
              />
            )}
          </div>
        );
      })}

      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
      <Button type="submit" loading={sending} className="w-full">
        {t("instagram.webForm.send")}
      </Button>
    </form>
  );
}
