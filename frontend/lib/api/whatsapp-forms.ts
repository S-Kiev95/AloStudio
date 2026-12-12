import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { Translate } from "@/lib/i18n/translate";

import type { Message } from "./conversations";
import { apiFetch } from "./fetcher";

/** WhatsApp forms (F20, WhatsApp Flows): several questions on one or more
 *  pages, opened from a chat message or a template's button, and every
 *  submission. */

export type WhatsappFormQuestionType =
  | "text"
  | "long_text"
  | "number"
  | "email"
  | "phone"
  | "date"
  | "choice"
  | "multi";

export type WhatsappFormQuestion = {
  key: string;
  type: WhatsappFormQuestionType;
  label: string;
  help: string | null;
  required: boolean;
  options: string[] | null;
  contact_attribute: string | null;
  new_page: boolean;
};

export type WhatsappForm = {
  id: number;
  title: string;
  intro: string | null;
  message: string;
  cta: string;
  questions: WhatsappFormQuestion[];
  responses: number;
  created_at: string | null;
};

export type WhatsappFormReport = WhatsappForm & {
  summary: Array<{
    key: string;
    label: string;
    type: "choice" | "multi";
    results: Array<{ option: string; count: number }>;
  }>;
  submissions: Array<{
    id: number;
    contact_id: number;
    contact_name: string | null;
    phone_number: string | null;
    conversation_id: number | null;
    answers: Record<string, string | string[]>;
    submitted_at: string;
  }>;
};

/** A question as it is written, before the server names its field. */
export type WhatsappFormQuestionInput = Omit<WhatsappFormQuestion, "key">;

export type WhatsappFormInput = {
  title: string;
  intro: string;
  message: string;
  cta: string;
  questions: WhatsappFormQuestionInput[];
};

/** What a sent form carries (`content_attributes.whatsapp_form`). */
export type WhatsappFormAttrs = {
  form_id: number;
  flow_id: string;
  title: string;
  body: string;
  cta: string;
};

/** What a finished form carries (`content_attributes.form_response`). */
export type FormResponseAttrs = {
  form_id: number;
  title: string;
  answers: Record<string, string | string[]>;
  items: Array<{ label: string; value: string }>;
};

/** Meta's limits (and the server's). */
export const FORM_LIMITS = {
  title: 30,
  message: 1024,
  cta: 30,
  question: 300,
  help: 80,
  option: 30,
  options: 20,
  questions: 30,
  perPage: 20,
  pages: 10,
  intro: 1000,
} as const;

export const CHOICE_TYPES: WhatsappFormQuestionType[] = ["choice", "multi"];

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/forms`;
}

export function whatsappFormExportUrl(
  accountId: string,
  formId: number,
  format: "csv" | "xlsx",
): string {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";
  return `${apiBase}${base(accountId)}/${formId}/export?format=${format}`;
}

/** "3 preguntas" / "1 pregunta". */
export function questionsText(form: Pick<WhatsappForm, "questions">, t: Translate): string {
  const count = form.questions.length;
  return count === 1
    ? t("whatsappForms.questionsOne")
    : t("whatsappForms.questionsCount", { count });
}

/** A submission's answer as text (several options, comma separated). */
export function answerText(value: string | string[] | undefined): string {
  if (value == null) return "";
  return Array.isArray(value) ? value.join(", ") : value;
}

export function useWhatsappForms(accountId: string, enabled = true) {
  return useQuery({
    queryKey: ["whatsapp-forms", accountId],
    queryFn: () =>
      apiFetch<{ payload: WhatsappForm[] }>(base(accountId)).then((r) => r.payload),
    enabled,
  });
}

export function useWhatsappFormReport(accountId: string, formId: number | null) {
  return useQuery({
    queryKey: ["whatsapp-form", accountId, formId],
    queryFn: () => apiFetch<WhatsappFormReport>(`${base(accountId)}/${formId}`),
    enabled: formId != null,
  });
}

export function useCreateWhatsappForm(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: WhatsappFormInput) =>
      apiFetch<WhatsappForm>(base(accountId), {
        method: "POST",
        body: JSON.stringify({
          title: input.title,
          intro: input.intro || undefined,
          message: input.message,
          cta: input.cta,
          questions: input.questions,
        }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["whatsapp-forms", accountId] }),
  });
}

export function useDeleteWhatsappForm(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (formId: number) =>
      apiFetch<null>(`${base(accountId)}/${formId}`, { method: "DELETE" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["whatsapp-forms", accountId] }),
  });
}

/** Meta's web preview of the form, through one of the account's WhatsApp
 *  inboxes (the form is kept as a draft there). */
export function usePreviewWhatsappForm(accountId: string) {
  return useMutation({
    mutationFn: (input: { formId: number; inboxId: number }) =>
      apiFetch<{ preview_url: string }>(`${base(accountId)}/${input.formId}/preview`, {
        method: "POST",
        body: JSON.stringify({ inbox_id: input.inboxId }),
      }),
  });
}

/** Sends a form in the chat: a WhatsApp Flow, or on Instagram (F21) a
 *  message whose button opens the form on AloStudio. */
export function useSendWhatsappForm(
  accountId: string,
  displayId: number,
  channel: "whatsapp" | "instagram" = "whatsapp",
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (formId: number) =>
      apiFetch<Message>(
        `/api/v1/accounts/${accountId}/conversations/${displayId}/${channel}/form`,
        { method: "POST", body: JSON.stringify({ form_id: formId }) },
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["messages", accountId, displayId] });
      void qc.invalidateQueries({ queryKey: ["conversations", accountId] });
    },
  });
}
