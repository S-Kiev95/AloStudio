import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { Message } from "./conversations";
import { apiFetch } from "./fetcher";

/** WhatsApp polls (F20): a question with buttons or a list, and what each
 *  contact answered. */

export type Poll = {
  id: number;
  question: string;
  options: string[];
  contact_attribute: string | null;
  answers: number;
  created_at: string | null;
};

export type PollReport = Poll & {
  results: Array<{ option: string; count: number }>;
  responses: Array<{
    contact_id: number;
    contact_name: string | null;
    phone_number: string | null;
    conversation_id: number | null;
    option: string;
    answered_at: string;
  }>;
};

/** What a sent poll carries (`content_attributes.whatsapp_poll`). */
export type WhatsappPollAttrs = { poll_id: number; question: string; options: string[] };

/** What a contact's tap carries (`content_attributes.poll_answer`). */
export type PollAnswerAttrs = { poll_id: number; option_index: number; option: string };

/** Meta's limits: up to 3 options go as buttons (20 characters each),
 *  more as a list (24 characters each, 10 at most). */
export const MAX_POLL_OPTIONS = 10;
export const MAX_POLL_BUTTONS = 3;
export function pollOptionMax(count: number): number {
  return count <= MAX_POLL_BUTTONS ? 20 : 24;
}

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/polls`;
}

export function pollExportUrl(accountId: string, pollId: number, format: "csv" | "xlsx"): string {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";
  return `${apiBase}${base(accountId)}/${pollId}/export?format=${format}`;
}

export function usePolls(accountId: string, enabled = true) {
  return useQuery({
    queryKey: ["polls", accountId],
    queryFn: () => apiFetch<{ payload: Poll[] }>(base(accountId)).then((r) => r.payload),
    enabled,
  });
}

export function usePollReport(accountId: string, pollId: number | null) {
  return useQuery({
    queryKey: ["poll", accountId, pollId],
    queryFn: () => apiFetch<PollReport>(`${base(accountId)}/${pollId}`),
    enabled: pollId != null,
  });
}

export function useCreatePoll(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { question: string; options: string[]; contactAttribute?: string }) =>
      apiFetch<Poll>(base(accountId), {
        method: "POST",
        body: JSON.stringify({
          question: input.question,
          options: input.options,
          contact_attribute: input.contactAttribute || undefined,
        }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["polls", accountId] }),
  });
}

export function useDeletePoll(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (pollId: number) =>
      apiFetch<null>(`${base(accountId)}/${pollId}`, { method: "DELETE" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["polls", accountId] }),
  });
}

export function useSendPoll(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (pollId: number) =>
      apiFetch<Message>(
        `/api/v1/accounts/${accountId}/conversations/${displayId}/whatsapp/poll`,
        { method: "POST", body: JSON.stringify({ poll_id: pollId }) },
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["messages", accountId, displayId] });
      void qc.invalidateQueries({ queryKey: ["conversations", accountId] });
    },
  });
}
