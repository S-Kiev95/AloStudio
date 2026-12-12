"use client";

import { Plus, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  CHOICE_TYPES,
  FORM_LIMITS,
  type WhatsappForm,
  type WhatsappFormQuestionInput,
  type WhatsappFormQuestionType,
  useCreateWhatsappForm,
} from "@/lib/api/whatsapp-forms";
import type { MessageKey } from "@/lib/i18n/translate";
import { useT } from "@/lib/i18n/provider";

const TYPES: WhatsappFormQuestionType[] = [
  "text",
  "long_text",
  "number",
  "email",
  "phone",
  "date",
  "choice",
  "multi",
];

function blankQuestion(): WhatsappFormQuestionInput {
  return {
    type: "text",
    label: "",
    help: null,
    required: false,
    options: null,
    contact_attribute: null,
    new_page: false,
  };
}

/** Write a new form: its title, the chat message and button that open it,
 *  and its questions (text, number, e-mail, phone, date, one or several
 *  options) on one or more pages. */
export function FormBuilder({
  accountId,
  onCreated,
  onCancel,
}: {
  accountId: string;
  onCreated: (form: WhatsappForm) => void;
  onCancel?: () => void;
}) {
  const t = useT();
  const create = useCreateWhatsappForm(accountId);
  const [title, setTitle] = useState("");
  const [intro, setIntro] = useState("");
  const [message, setMessage] = useState("");
  const [cta, setCta] = useState("");
  const [questions, setQuestions] = useState<WhatsappFormQuestionInput[]>([blankQuestion()]);
  const [error, setError] = useState<string | null>(null);

  const cleaned = questions.map((q) => ({
    ...q,
    label: q.label.trim(),
    help: q.help?.trim() || null,
    contact_attribute: q.contact_attribute?.trim() || null,
    options: CHOICE_TYPES.includes(q.type)
      ? (q.options ?? []).map((o) => o.trim()).filter(Boolean)
      : null,
  }));
  const ready =
    title.trim() !== "" &&
    message.trim() !== "" &&
    cta.trim() !== "" &&
    cleaned.length > 0 &&
    cleaned.every(
      (q) =>
        q.label !== "" &&
        (!CHOICE_TYPES.includes(q.type) || (q.options ?? []).length >= 2),
    );

  function update(index: number, patch: Partial<WhatsappFormQuestionInput>) {
    setQuestions((prev) => prev.map((q, i) => (i === index ? { ...q, ...patch } : q)));
  }

  function setType(index: number, type: WhatsappFormQuestionType) {
    const current = questions[index];
    update(index, {
      type,
      // Option questions start with two empty options.
      options: CHOICE_TYPES.includes(type) ? (current?.options ?? ["", ""]) : null,
    });
  }

  async function submit() {
    setError(null);
    try {
      const form = await create.mutateAsync({
        title: title.trim(),
        intro: intro.trim(),
        message: message.trim(),
        cta: cta.trim(),
        questions: cleaned.map((q, i) => ({ ...q, new_page: i > 0 && q.new_page })),
      });
      onCreated(form);
    } catch (err) {
      setError((err as Error).message || t("whatsappForms.saveError"));
    }
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor="wa-form-title">{t("whatsappForms.title")}</Label>
          <Input
            id="wa-form-title"
            value={title}
            maxLength={FORM_LIMITS.title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={t("whatsappForms.titlePlaceholder")}
          />
          <p className="text-xs text-fg-muted">{t("whatsappForms.titleHint")}</p>
        </div>
        <div className="space-y-1">
          <Label htmlFor="wa-form-cta">{t("whatsappForms.cta")}</Label>
          <Input
            id="wa-form-cta"
            value={cta}
            maxLength={FORM_LIMITS.cta}
            onChange={(e) => setCta(e.target.value)}
            placeholder={t("whatsappForms.ctaPlaceholder")}
          />
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor="wa-form-message">{t("whatsappForms.message")}</Label>
        <Textarea
          id="wa-form-message"
          rows={2}
          value={message}
          maxLength={FORM_LIMITS.message}
          onChange={(e) => setMessage(e.target.value)}
          placeholder={t("whatsappForms.messagePlaceholder")}
        />
      </div>
      <div className="space-y-1">
        <Label htmlFor="wa-form-intro">{t("whatsappForms.introField")}</Label>
        <Textarea
          id="wa-form-intro"
          rows={2}
          value={intro}
          maxLength={FORM_LIMITS.intro}
          onChange={(e) => setIntro(e.target.value)}
          placeholder={t("whatsappForms.introPlaceholder")}
        />
      </div>

      <div className="space-y-2">
        <h3 className="text-sm font-semibold text-fg">{t("whatsappForms.questions")}</h3>
        <p className="text-xs text-fg-muted">{t("whatsappForms.limitsHint")}</p>
        <ol className="space-y-3">
          {questions.map((q, i) => (
            <li
              key={i}
              aria-label={t("whatsappForms.questionN", { n: i + 1 })}
              className="space-y-2 rounded-md border border-glass bg-surface-2 p-3"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-fg">
                  {t("whatsappForms.questionN", { n: i + 1 })}
                </span>
                {questions.length > 1 ? (
                  <button
                    type="button"
                    aria-label={t("whatsappForms.removeQuestion", { n: i + 1 })}
                    onClick={() => setQuestions((prev) => prev.filter((_, j) => j !== i))}
                    className="relative rounded p-1 text-fg-muted after:absolute after:-inset-2 after:content-[''] hover:bg-hover-glass hover:text-fg"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden />
                  </button>
                ) : null}
              </div>
              <div className="grid gap-2 sm:grid-cols-[10rem_1fr]">
                <Select
                  size="sm"
                  aria-label={t("whatsappForms.type")}
                  value={q.type}
                  onChange={(e) => setType(i, e.target.value as WhatsappFormQuestionType)}
                >
                  {TYPES.map((type) => (
                    <option key={type} value={type}>
                      {t(`whatsappForms.types.${type}` as MessageKey)}
                    </option>
                  ))}
                </Select>
                <Input
                  aria-label={t("whatsappForms.label")}
                  value={q.label}
                  maxLength={FORM_LIMITS.question}
                  onChange={(e) => update(i, { label: e.target.value })}
                  placeholder={t("whatsappForms.labelPlaceholder")}
                />
              </div>
              <Input
                aria-label={t("whatsappForms.help")}
                value={q.help ?? ""}
                maxLength={FORM_LIMITS.help}
                onChange={(e) => update(i, { help: e.target.value })}
                placeholder={t("whatsappForms.helpPlaceholder")}
              />
              {CHOICE_TYPES.includes(q.type) ? (
                <OptionsEditor
                  questionIndex={i}
                  options={q.options ?? ["", ""]}
                  onChange={(options) => update(i, { options })}
                />
              ) : null}
              <Input
                aria-label={t("whatsappForms.attribute")}
                value={q.contact_attribute ?? ""}
                maxLength={64}
                onChange={(e) => update(i, { contact_attribute: e.target.value })}
                placeholder={t("whatsappForms.attributePlaceholder")}
              />
              <div className="flex flex-wrap gap-x-4 gap-y-1">
                <label className="flex items-center gap-2 text-sm text-fg">
                  <input
                    type="checkbox"
                    checked={q.required}
                    onChange={(e) => update(i, { required: e.target.checked })}
                    className="accent-neon"
                  />
                  {t("whatsappForms.required")}
                </label>
                {i > 0 ? (
                  <label className="flex items-center gap-2 text-sm text-fg">
                    <input
                      type="checkbox"
                      checked={q.new_page}
                      onChange={(e) => update(i, { new_page: e.target.checked })}
                      className="accent-neon"
                    />
                    {t("whatsappForms.newPage")}
                  </label>
                ) : null}
              </div>
            </li>
          ))}
        </ol>
        {questions.length < FORM_LIMITS.questions ? (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => setQuestions((prev) => [...prev, blankQuestion()])}
          >
            <Plus className="h-3.5 w-3.5" aria-hidden />
            {t("whatsappForms.addQuestion")}
          </Button>
        ) : null}
      </div>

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
          {t("whatsappForms.create")}
        </Button>
      </div>
    </div>
  );
}

function OptionsEditor({
  questionIndex,
  options,
  onChange,
}: {
  questionIndex: number;
  options: string[];
  onChange: (options: string[]) => void;
}) {
  const t = useT();
  return (
    <div className="space-y-1.5">
      <ul
        className="space-y-1.5"
        aria-label={t("whatsappForms.optionsOf", { n: questionIndex + 1 })}
      >
        {options.map((option, j) => (
          <li key={j} className="flex items-center gap-1.5">
            <Input
              aria-label={t("whatsappForms.optionPlaceholder", { n: j + 1 })}
              value={option}
              maxLength={FORM_LIMITS.option}
              onChange={(e) => onChange(options.map((o, k) => (k === j ? e.target.value : o)))}
              placeholder={t("whatsappForms.optionPlaceholder", { n: j + 1 })}
            />
            {options.length > 2 ? (
              <button
                type="button"
                aria-label={t("whatsappForms.removeOption", { n: j + 1 })}
                onClick={() => onChange(options.filter((_, k) => k !== j))}
                className="relative rounded p-1 text-fg-muted after:absolute after:-inset-2 after:content-[''] hover:bg-hover-glass hover:text-fg"
              >
                <X className="h-3.5 w-3.5" aria-hidden />
              </button>
            ) : null}
          </li>
        ))}
      </ul>
      {options.length < FORM_LIMITS.options ? (
        <Button type="button" size="sm" variant="ghost" onClick={() => onChange([...options, ""])}>
          <Plus className="h-3.5 w-3.5" aria-hidden />
          {t("whatsappForms.addOption")}
        </Button>
      ) : null}
    </div>
  );
}
