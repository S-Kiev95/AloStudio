import {
  type QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/** A voice call (F7). Today only WhatsApp carries them. */
export type CallStatus =
  | "ringing"
  | "connecting"
  | "in_progress"
  | "completed"
  | "missed"
  | "failed";

export type Call = {
  id: number;
  status: CallStatus;
  direction: "inbound" | "outbound";
  provider: string;
  inbox_id: number;
  inbox_name: string | null;
  conversation_id: number;
  conversation_display_id: number | null;
  contact: {
    id: number;
    name: string | null;
    phone_number: string | null;
    thumbnail?: string;
  } | null;
  from_number: string | null;
  answered_by: { id: number; name: string } | null;
  /** Still ringing and with the caller's offer: an agent can take it. */
  can_answer: boolean;
  /** The voice AI passes it on, live: the customer waits on hold. */
  transferred?: boolean;
  /** Whose panel rings for it: the people free, or everybody when nobody is. */
  ring_user_ids?: number[];
  created_at: string;
  answered_at: string | null;
  ended_at: string | null;
  duration_seconds: number | null;
  /** Only on GET /calls/:id, for the browser that answers. */
  sdp_offer?: string | null;
  /** Only for the agent placing a call: the customer's side of the audio. */
  sdp_answer?: string | null;
};

export const ACTIVE_CALL_STATUSES: readonly CallStatus[] = [
  "ringing",
  "connecting",
  "in_progress",
];

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/calls`;
}

export function activeCallsKey(accountId: string) {
  return ["calls", accountId, "active"] as const;
}

/** Calls ringing or under way in my inboxes. The cable keeps it current;
 *  the poll covers a missed event. */
export function useActiveCalls(accountId: string, enabled = true) {
  return useQuery({
    queryKey: activeCallsKey(accountId),
    queryFn: () =>
      apiFetch<{ payload: Call[] }>(`${base(accountId)}/active`).then(
        (r) => r.payload,
      ),
    enabled,
    refetchInterval: 15_000,
  });
}

/** A ``call.updated`` from the cable, applied at once: the request that
 *  started the call may not have committed when the event arrives, so
 *  asking the server again could miss it. */
export function upsertActiveCall(
  qc: QueryClient,
  accountId: string,
  call: Call,
): void {
  qc.setQueryData<Call[]>(activeCallsKey(accountId), (prev) => {
    const rest = (prev ?? []).filter((c) => c.id !== call.id);
    return ACTIVE_CALL_STATUSES.includes(call.status) ? [...rest, call] : rest;
  });
  qc.setQueryData<Call>(callKey(accountId, call.id), (prev) => ({ ...prev, ...call }));
}

export function callKey(accountId: string, id: number) {
  return ["calls", accountId, "one", id] as const;
}

/** One call, kept current while I am on it: the cable writes every change
 *  here, and the poll catches an end whose event got lost. */
export function useCall(accountId: string, id: number | null, fast = false) {
  return useQuery({
    queryKey: callKey(accountId, id ?? 0),
    queryFn: () => apiFetch<Call>(`${base(accountId)}/${id}`),
    enabled: id !== null,
    // While my call rings out, its answer and pickup are what I wait for.
    refetchInterval: fast ? 1_000 : 10_000,
  });
}

/** The answering steps, in order: read the offer, open the audio path with
 *  the browser's answer, confirm, and later hang up. */
export function callApi(accountId: string) {
  const post = (id: number, step: string, sdp?: string) =>
    apiFetch<Call>(`${base(accountId)}/${id}/${step}`, {
      method: "POST",
      body: sdp === undefined ? undefined : JSON.stringify({ sdp }),
    });
  return {
    get: (id: number) => apiFetch<Call>(`${base(accountId)}/${id}`),
    preAccept: (id: number, sdp: string) => post(id, "pre_accept", sdp),
    accept: (id: number, sdp: string) => post(id, "accept", sdp),
    hangup: (id: number) => post(id, "hangup"),
    /** Ring the customer of this conversation with the browser's offer. */
    place: (conversationId: number, sdp: string) =>
      apiFetch<Call>(base(accountId), {
        method: "POST",
        body: JSON.stringify({ conversation_id: conversationId, sdp }),
      }),
    /** For when the page is closing: the request outlives it. */
    hangupOnUnload: (id: number) => {
      const apiBase = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";
      void fetch(`${apiBase}${base(accountId)}/${id}/hangup`, {
        method: "POST",
        keepalive: true,
        headers: { "Content-Type": "application/json" },
      }).catch(() => undefined);
    },
  };
}

/** The number's call settings on Meta (admins). */
export type CallSettings = {
  enabled: boolean;
  call_icon_visible: boolean;
  callback_requests: boolean;
  business_hours: boolean;
  restrictions: Array<{ type?: string; reason?: string; expiration?: number }> | null;
  /** When WhatsApp's own voicemail answers the calls, in seconds (null: it doesn't).
   *  Saving with the voice AI on turns it off. */
  voicemail_seconds?: number | null;
  /** The installation's operator allows recording (Ajustes → Instalación). */
  recording_allowed: boolean;
  record: boolean;
  transcribe: boolean;
  /** What Meta reads to both sides before recording. */
  purpose: string;
  announcement_language: string;
  /** After a call nobody answered, tell the customer we call back. */
  missed_call_reply: boolean;
  /** What they read (ours until the inbox writes its own). */
  missed_call_text: string;
  /** The installation has the voice AI set up (F7 paso 3). */
  ai_available: boolean;
  /** Who answers: the people, or the voice AI always / out of hours / if nobody does. */
  ai_mode: CallAiMode;
  /** What the AI says first (it always adds that it is an AI, not binding). */
  ai_greeting: string;
  /** What the AI must know about the business. */
  ai_instructions: string;
  ai_voice: string;
  ai_voices: string[];
  /** When the customer asks for a person, pass the call live (in hours). */
  ai_transfer: boolean;
  /** The voice AI books in the Agenda (appointments of ``ai_slot_minutes``). */
  ai_can_book?: boolean;
  ai_slot_minutes?: number;
  /** The voice AI writes the caller's data, stage, labels and opportunities. */
  ai_can_update_crm?: boolean;
  /** The knowledge bases the voice AI searches; null: all of them. */
  ai_knowledge_base_ids?: number[] | null;
  /** The voice AI also reads what the number's Meta Business Agent was taught. */
  ai_meta_agent?: boolean;
  /** The number's template for asking permission after 24 hours, if any. */
  permission_template?: PermissionTemplate | null;
};

export type PermissionTemplate = {
  name: string;
  language: string | null;
  /** Meta's review: APPROVED, PENDING, REJECTED… */
  status: string | null;
};

export type CallAiMode = "off" | "always" | "after_hours" | "no_answer";
export const CALL_AI_MODES: CallAiMode[] = ["off", "no_answer", "after_hours", "always"];
export const AI_GREETING_MAX = 500;
export const AI_INSTRUCTIONS_MAX = 4000;

/** What the card sends. The recording fields are left out while the
 *  installation does not allow recording (the backend keeps them as they are). */
export type CallSettingsInput = {
  enabled: boolean;
  call_icon_visible: boolean;
  callback_requests: boolean;
  business_hours: boolean;
  record?: boolean;
  transcribe?: boolean;
  purpose?: string;
  announcement_language?: string;
  missed_call_reply?: boolean;
  missed_call_text?: string;
  ai_mode?: CallAiMode;
  ai_greeting?: string;
  ai_instructions?: string;
  ai_voice?: string;
  ai_transfer?: boolean;
  ai_can_book?: boolean;
  ai_slot_minutes?: number;
  ai_can_update_crm?: boolean;
  ai_knowledge_base_ids?: number[] | null;
};

/** Languages Meta can read the recording notice in. */
export const ANNOUNCEMENT_LANGUAGES = [
  "es",
  "es_ES",
  "en",
  "pt",
  "fr",
  "de",
  "it",
  "nl",
  "hi",
  "kn",
  "te",
  "vi",
] as const;
export const PURPOSE_MAX = 250;
export const MISSED_TEXT_MAX = 1024;

function settingsKey(accountId: string, inboxId: number) {
  return ["calls", accountId, "settings", inboxId] as const;
}

export function useCallSettings(accountId: string, inboxId: number) {
  return useQuery({
    queryKey: settingsKey(accountId, inboxId),
    queryFn: () => apiFetch<CallSettings>(`${base(accountId)}/settings/${inboxId}`),
    retry: false,
  });
}

export function useSaveCallSettings(accountId: string, inboxId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: CallSettingsInput) =>
      apiFetch<CallSettings>(`${base(accountId)}/settings/${inboxId}`, {
        method: "PUT",
        body: JSON.stringify(input),
      }),
    onSuccess: (saved) => qc.setQueryData(settingsKey(accountId, inboxId), saved),
  });
}

/** Whether a website's chat lets its visitors talk to its AI (admins, F22). */
export type WebVoice = {
  enabled: boolean;
  ai_voice: string;
  ai_voices: string[];
  /** The installation has the voice AI set up. */
  ai_available: boolean;
  /** An AI answers this chat right now. */
  ai_answers: boolean;
  /** What each visitor can talk in a day. */
  visitor_seconds: number;
  /** What all of them can together; null, no such limit. */
  daily_minutes: number | null;
};

const webVoiceKey = (accountId: string, inboxId: number) =>
  ["calls", accountId, "web-settings", inboxId] as const;

export function useWebVoice(accountId: string, inboxId: number) {
  return useQuery({
    queryKey: webVoiceKey(accountId, inboxId),
    queryFn: () => apiFetch<WebVoice>(`${base(accountId)}/web_settings/${inboxId}`),
    retry: false,
  });
}

export function useSaveWebVoice(accountId: string, inboxId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { enabled: boolean; ai_voice?: string; daily_minutes?: number | null }) =>
      apiFetch<WebVoice>(`${base(accountId)}/web_settings/${inboxId}`, {
        method: "PUT",
        body: JSON.stringify(input),
      }),
    onSuccess: (saved) => qc.setQueryData(webVoiceKey(accountId, inboxId), saved),
  });
}

/** Send Meta the template for asking permission after 24 hours. */
export function useCreatePermissionTemplate(accountId: string, inboxId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (text: string) =>
      apiFetch<{ permission_template: PermissionTemplate | null }>(
        `${base(accountId)}/settings/${inboxId}/permission_template`,
        { method: "POST", body: JSON.stringify({ text }) },
      ),
    onSuccess: (out) =>
      qc.setQueryData<CallSettings>(settingsKey(accountId, inboxId), (prev) =>
        prev ? { ...prev, permission_template: out.permission_template } : prev,
      ),
  });
}


/** Whether the customer lets the business call them (Meta keeps it). */
export type CallPermission = {
  status: "no_permission" | "temporary" | "permanent";
  /** Unix seconds; only for a temporary permission. */
  expires_at: number | null;
  can_call: boolean;
  can_request: boolean;
};

export function useCallPermission(
  accountId: string,
  conversationId: number,
  enabled: boolean,
) {
  return useQuery({
    queryKey: ["calls", accountId, "permission", conversationId] as const,
    queryFn: () =>
      apiFetch<CallPermission>(
        `${base(accountId)}/permission?conversation_id=${conversationId}`,
      ),
    enabled,
    retry: false,
    staleTime: 0,
  });
}

/** Ask the customer, in the chat, whether the business may call them. */
export function useRequestCallPermission(accountId: string, conversationId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (text?: string) =>
      apiFetch<{ message_id: number }>(`${base(accountId)}/permission_request`, {
        method: "POST",
        body: JSON.stringify({ conversation_id: conversationId, text: text || undefined }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["messages", accountId] });
      qc.invalidateQueries({ queryKey: ["calls", accountId, "permission", conversationId] });
    },
  });
}
