import type { MessageKey } from "@/lib/i18n/translate";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/** ----------------------------------------------------------------------- */
/* Types — mirror app/domains/notifications/presenters.py                    */
/** ----------------------------------------------------------------------- */
export type NotificationType =
  | "conversation_creation"
  | "conversation_assignment"
  | "assigned_conversation_new_message"
  | "conversation_mention"
  | "participating_conversation_new_message"
  | "sla_missed_first_response"
  | "sla_missed_next_response"
  | "sla_missed_resolution"
  | "conversation_bot_handoff"
  | "crm_activity_due"
  | "usage_limit"
  | "conversation_volume"
  | "data_export"
  | "scheduled_message_failed"
  | "whatsapp_number_health"
  | "complaint_created"
  | "publication_approval"
  | "webhook_failed";

export type NotificationActor = {
  id: number;
  display_id: number | null;
  account_id: number | null;
  inbox_id: number | null;
  contact_id: number | null;
  assignee_id: number | null;
  status: string;
  priority: string | null;
  uuid: string | null;
};

export type Notification = {
  id: number;
  notification_type: NotificationType;
  primary_actor_type: string | null;
  primary_actor_id: number | null;
  secondary_actor_type: string | null;
  secondary_actor_id: number | null;
  primary_actor?: NotificationActor;
  read_at: number | null;
  snoozed_until: number | null;
  last_activity_at: number | null;
  created_at: number | null;
  account_id: number | null;
  user_id: number | null;
  meta: Record<string, unknown>;
};

export type NotificationIndex = {
  meta: { count: number; unread_count: number; current_page: number };
  payload: Notification[];
};

export type NotificationSettings = {
  id: number;
  account_id: number;
  user_id: number;
  selected_email_flags: NotificationType[];
  selected_push_flags: NotificationType[];
  selected_whatsapp_flags: NotificationType[];
  /** Digits only, with country code (e.g. 59899123456). */
  whatsapp_number: string | null;
  selected_telegram_flags: NotificationType[];
  /** The installation has a bot for the notices. */
  telegram_available: boolean;
  telegram_connected: boolean;
};

export const NOTIFICATION_TYPE_LABELS: Record<NotificationType, MessageKey> = {
  conversation_creation: "notifications.types.conversation_creation",
  conversation_assignment: "notifications.types.conversation_assignment",
  assigned_conversation_new_message: "notifications.types.assigned_conversation_new_message",
  conversation_mention: "notifications.types.conversation_mention",
  participating_conversation_new_message: "notifications.types.participating_conversation_new_message",
  sla_missed_first_response: "notifications.types.sla_missed_first_response",
  sla_missed_next_response: "notifications.types.sla_missed_next_response",
  sla_missed_resolution: "notifications.types.sla_missed_resolution",
  conversation_bot_handoff: "notifications.types.conversation_bot_handoff",
  crm_activity_due: "notifications.types.crm_activity_due",
  usage_limit: "notifications.types.usage_limit",
  conversation_volume: "notifications.types.conversation_volume",
  data_export: "notifications.types.data_export",
  scheduled_message_failed: "notifications.types.scheduled_message_failed",
  whatsapp_number_health: "notifications.types.whatsapp_number_health",
  complaint_created: "notifications.types.complaint_created",
  publication_approval: "notifications.types.publication_approval",
  webhook_failed: "notifications.types.webhook_failed",
};

/** The ones to choose from: nothing sends mentions or SLA ones yet. */
export const NOTIFICATION_TYPES: NotificationType[] = [
  "conversation_creation",
  "conversation_bot_handoff",
  "complaint_created",
  "publication_approval",
  "conversation_assignment",
  "assigned_conversation_new_message",
  "participating_conversation_new_message",
  "crm_activity_due",
  "usage_limit",
  "conversation_volume",
  "data_export",
  "scheduled_message_failed",
  "whatsapp_number_health",
  "webhook_failed",
];

/** F5: what changed on the WhatsApp number (``meta.kind``). */
const NUMBER_HEALTH_LABELS: Record<string, MessageKey> = {
  quality_down: "notifications.types.whatsapp_number_health_quality_down",
  quality_up: "notifications.types.whatsapp_number_health_quality_up",
  limit_down: "notifications.types.whatsapp_number_health_limit_down",
  limit_up: "notifications.types.whatsapp_number_health_limit_up",
  send_blocked: "notifications.types.whatsapp_number_health_send_blocked",
  send_limited: "notifications.types.whatsapp_number_health_send_limited",
  send_ok: "notifications.types.whatsapp_number_health_send_ok",
};

/** What a notification is called: its type, except a spend cap the
 *  forecast says the month will reach (F18), which hasn't happened yet. */
export function notificationLabelKey(
  n: Pick<Notification, "notification_type" | "meta">,
): MessageKey {
  if (n.notification_type === "usage_limit" && n.meta?.source === "forecast") {
    return "notifications.types.usage_limit_forecast";
  }
  // F18: today's conversations far above or below the forecast.
  if (n.notification_type === "conversation_volume") {
    return n.meta?.direction === "drop"
      ? "notifications.types.conversation_volume_drop"
      : "notifications.types.conversation_volume_spike";
  }
  // F19: the account's data export, when it could not be prepared.
  if (n.notification_type === "data_export" && n.meta?.status === "failed") {
    return "notifications.types.data_export_failed";
  }
  // F5: the WhatsApp number got worse or recovered on Meta.
  if (n.notification_type === "whatsapp_number_health") {
    const kind = String(n.meta?.kind ?? "");
    if (kind in NUMBER_HEALTH_LABELS) return NUMBER_HEALTH_LABELS[kind];
  }
  return n.notification_type in NOTIFICATION_TYPE_LABELS
    ? NOTIFICATION_TYPE_LABELS[n.notification_type]
    : "notifications.fallback";
}

/** The line under the label for notifications without a conversation: a
 *  CRM task's title, a spend cap's figures, or today's conversations
 *  against what is usual (F18). */
export function notificationDetail(
  n: Pick<Notification, "primary_actor_type" | "meta">,
  t?: (key: MessageKey, vars?: Record<string, string | number>) => string,
): string | null {
  if (n.primary_actor_type === "Account" && t && typeof n.meta?.actual === "number") {
    return t("notifications.volumeDetail", {
      actual: n.meta.actual,
      until: String(n.meta.until ?? ""),
      low: Number(n.meta.low ?? 0),
      high: Number(n.meta.high ?? 0),
    });
  }
  // F19: the ZIP's name, once there is one.
  if (n.primary_actor_type === "DataExport") {
    return typeof n.meta?.title === "string" && n.meta.title ? n.meta.title : null;
  }
  // F5: the WhatsApp number's inbox name; a complaint's code and subject; a post's
  // title; a webhook's name.
  const shown = [
    "CrmActivity",
    "UsageLimit",
    "AccountSubscription",
    "Inbox",
    "Complaint",
    "Publication",
    "Webhook",
  ];
  return shown.includes(n.primary_actor_type ?? "") && typeof n.meta?.title === "string"
    ? n.meta.title
    : null;
}

/** Where a notification leads: its conversation, or the task list for a CRM
 *  task that fell due. */
export function notificationHref(
  n: Pick<Notification, "primary_actor" | "primary_actor_type"> &
    Partial<Pick<Notification, "primary_actor_id">>,
  accountId: string,
): string | undefined {
  if (n.primary_actor_type === "CrmActivity") return `/accounts/${accountId}/tasks`;
  if (n.primary_actor_type === "UsageLimit") {
    return `/accounts/${accountId}/costs`;
  }
  // The plan's AI cap (F2): what to do about it is in Facturación.
  if (n.primary_actor_type === "AccountSubscription") return `/accounts/${accountId}/settings/billing`;
  // F18: unusual day, the hour-by-hour forecast is in Reportes.
  if (n.primary_actor_type === "Account") return `/accounts/${accountId}/reports`;
  // F19: the account's data export, to download it or see why it failed.
  if (n.primary_actor_type === "DataExport") return `/accounts/${accountId}/settings/data_export`;
  // F5: the WhatsApp number's tab, where Meta's reason shows.
  if (n.primary_actor_type === "Inbox" && n.primary_actor_id != null) {
    return `/accounts/${accountId}/whatsapp?inbox=${n.primary_actor_id}&tab=numero`;
  }
  // A complaint the AI took, to review it in CRM → Reclamos.
  if (n.primary_actor_type === "Complaint" && n.primary_actor_id != null) {
    return `/accounts/${accountId}/complaints/${n.primary_actor_id}`;
  }
  // A post an assistant left for a person to approve, open in Calendario.
  if (n.primary_actor_type === "Publication" && n.primary_actor_id != null) {
    return `/accounts/${accountId}/publications?publication=${n.primary_actor_id}`;
  }
  // A webhook that fails, to fix its address.
  if (n.primary_actor_type === "Webhook") return `/accounts/${accountId}/settings/webhooks`;
  return n.primary_actor?.display_id != null
    ? `/accounts/${accountId}/conversations/${n.primary_actor.display_id}`
    : undefined;
}

/** ----------------------------------------------------------------------- */
/* URL builders                                                              */
/** ----------------------------------------------------------------------- */
function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/notifications`;
}

function settingsBase(accountId: string): string {
  return `/api/v1/accounts/${accountId}/notification_settings`;
}

/** ----------------------------------------------------------------------- */
/* Queries                                                                   */
/** ----------------------------------------------------------------------- */
export function useNotifications(
  accountId: string,
  opts?: { status?: "unread"; page?: number; enabled?: boolean },
) {
  const params = new URLSearchParams();
  if (opts?.status) params.set("status", opts.status);
  if (opts?.page) params.set("page", String(opts.page));
  const qs = params.toString();
  return useQuery({
    queryKey: ["notifications", accountId, opts?.status ?? "all", opts?.page ?? 1],
    queryFn: () =>
      apiFetch<NotificationIndex>(`${base(accountId)}${qs ? `?${qs}` : ""}`),
    enabled: opts?.enabled ?? true,
    staleTime: 30_000,
  });
}

export function useUnreadCount(accountId: string) {
  return useQuery({
    queryKey: ["notifications", accountId, "unread_count"],
    queryFn: () => apiFetch<number>(`${base(accountId)}/unread_count`),
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}

/** ----------------------------------------------------------------------- */
/* Mutations                                                                 */
/** ----------------------------------------------------------------------- */
function invalidateAll(
  qc: ReturnType<typeof useQueryClient>,
  accountId: string,
) {
  qc.invalidateQueries({ queryKey: ["notifications", accountId] });
}

export function useMarkNotificationRead(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Notification>(`${base(accountId)}/${id}/read`, {
        method: "POST",
      }),
    onSuccess: () => invalidateAll(qc, accountId),
  });
}

export function useMarkAllNotificationsRead(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<Record<string, never>>(`${base(accountId)}/read_all`, {
        method: "POST",
      }),
    onSuccess: () => invalidateAll(qc, accountId),
  });
}

export function useDeleteNotification(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Record<string, never>>(`${base(accountId)}/${id}`, {
        method: "DELETE",
      }),
    onSuccess: () => invalidateAll(qc, accountId),
  });
}

/** ----------------------------------------------------------------------- */
/* Settings                                                                  */
/** ----------------------------------------------------------------------- */
export function useNotificationSettings(
  accountId: string,
  refetchInterval: number | false = false,
) {
  return useQuery({
    queryKey: ["notification_settings", accountId],
    queryFn: () =>
      apiFetch<NotificationSettings>(settingsBase(accountId)),
    staleTime: 5 * 60_000,
    refetchInterval,
  });
}

export function useUpdateNotificationSettings(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: {
      selected_email_flags?: NotificationType[];
      selected_push_flags?: NotificationType[];
      selected_whatsapp_flags?: NotificationType[];
      whatsapp_number?: string;
      selected_telegram_flags?: NotificationType[];
    }) =>
      apiFetch<NotificationSettings>(settingsBase(accountId), {
        method: "PATCH",
        body: JSON.stringify(patch),
      }),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["notification_settings", accountId] }),
  });
}

/** The link that connects this person's Telegram: one use, fifteen minutes. */
export function useConnectTelegram(accountId: string) {
  return useMutation({
    mutationFn: () =>
      apiFetch<{ url: string }>(`${settingsBase(accountId)}/telegram`, {
        method: "POST",
      }),
  });
}

export function useDisconnectTelegram(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<NotificationSettings>(`${settingsBase(accountId)}/telegram`, {
        method: "DELETE",
      }),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["notification_settings", accountId] }),
  });
}
