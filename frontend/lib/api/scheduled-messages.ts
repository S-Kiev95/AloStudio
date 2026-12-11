import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/* Types — mirror app/domains/scheduled_messages/router.py (F5) */

/** A message someone scheduled in the conversation. It goes out at
 *  ``scheduled_at`` as the message of whoever last wrote it; until then it
 *  waits above the composer, where it can be changed or cancelled. One that
 *  ``failed`` stays there too: on WhatsApp, free text whose 24 h window
 *  closed, or one the channel refused. */
export type ScheduledMessage = {
  id: number;
  content: string;
  /** Set when it is a WhatsApp template; ``content`` is its text. */
  template_name: string | null;
  /** Unix seconds. */
  scheduled_at: number;
  status: "pending" | "failed";
  error: "window_closed" | "send_failed" | null;
  user_id: number | null;
};

export type ScheduleMessageInput = {
  content: string;
  /** ISO 8601. */
  scheduledAt: string;
  templateParams?: Record<string, unknown>;
  /** The AI suggestion the text came from (shadow mode), like sending it. */
  aiReplyId?: number;
};

/** Our wording for what the backend refused, by its code. */
export function scheduledProblemKey(err: unknown): string {
  const code = (err as { body?: { code?: unknown } })?.body?.code;
  if (typeof code === "string" && code.startsWith("scheduled_messages.")) {
    return `conversations.scheduled.problems.${code.slice(19)}`;
  }
  return "conversations.scheduled.problems.failed";
}

function url(accountId: string, displayId: number): string {
  return `/api/v1/accounts/${accountId}/conversations/${displayId}/scheduled_messages`;
}

// Under "conversation": every cable event refetches it (``use-cable``), so
// one the worker just sent leaves the list.
function key(accountId: string, displayId: number) {
  return ["conversation", accountId, displayId, "scheduled-messages"] as const;
}

export function useScheduledMessages(accountId: string, displayId: number) {
  return useQuery({
    queryKey: key(accountId, displayId),
    queryFn: () => apiFetch<{ payload: ScheduledMessage[] }>(url(accountId, displayId)),
    select: (data) => data.payload,
  });
}

export function useScheduleMessage(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: ScheduleMessageInput) =>
      apiFetch<ScheduledMessage>(url(accountId, displayId), {
        method: "POST",
        body: JSON.stringify({
          content: input.content,
          scheduled_at: input.scheduledAt,
          template_params: input.templateParams,
          ai_reply_id: input.aiReplyId,
        }),
      }),
    // The whole conversation: the AI suggestion it came from leaves too.
    onSuccess: () => qc.invalidateQueries({ queryKey: ["conversation", accountId, displayId] }),
  });
}

export function useUpdateScheduledMessage(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, content, scheduledAt }: { id: number; content?: string; scheduledAt: string }) =>
      apiFetch<ScheduledMessage>(`${url(accountId, displayId)}/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ content, scheduled_at: scheduledAt }),
      }),
    // Also when it failed: one the worker just sent leaves the list.
    onSettled: () => qc.invalidateQueries({ queryKey: key(accountId, displayId) }),
  });
}

export function useCancelScheduledMessage(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<unknown>(`${url(accountId, displayId)}/${id}`, { method: "DELETE" }),
    onSettled: () => qc.invalidateQueries({ queryKey: key(accountId, displayId) }),
  });
}
