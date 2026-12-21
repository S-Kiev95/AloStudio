import type { MessageKey, Translate } from "@/lib/i18n/translate";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

export type CampaignType = "ongoing" | "one_off";
export type CampaignStatus = "active" | "completed";

export const CAMPAIGN_TYPES: { value: CampaignType; label: MessageKey }[] = [
  { value: "ongoing", label: "campaigns.typeLong.ongoing" },
  { value: "one_off", label: "campaigns.typeLong.oneOff" },
];

/** One entry in the audience array — Chatwoot scopes campaigns by labels. */
export type AudienceEntry =
  | { type: "Label" | "Contact"; id: number }
  /** Every contact of the campaign's inbox (one-off sends). */
  | { type: "Inbox"; id?: undefined };

export type Campaign = {
  id: number; // = display_id
  display_id: number;
  title: string | null;
  description: string | null;
  message: string | null;
  sender_id: number | null;
  enabled: boolean;
  account_id: number;
  inbox_id: number | null;
  trigger_rules: Record<string, unknown>;
  campaign_type: CampaignType;
  campaign_status: CampaignStatus;
  audience: AudienceEntry[];
  scheduled_at: string | null;
  trigger_only_during_business_hours: boolean | null;
  template_params: Record<string, unknown> | null;
  /** F5: how far a one-off send got; null until it starts. */
  progress?: CampaignProgress | null;
  created_at: number | null;
};

/** A big WhatsApp send goes out over hours or days, within the daily limit
 *  Meta gives the business (``waiting_limit`` until ``resumes_at``), and
 *  waits while Meta blocks the number (``blocked``). */
export type CampaignProgress = {
  total: number;
  sent: number;
  state: "sending" | "waiting_limit" | "blocked" | "done";
  limit: number | null;
  resumes_at: string | null;
  updated_at: string | null;
};

/** F5: how far a one-off send got while it goes out, in a line; null before
 *  it starts and once everyone got it. A WhatsApp send pauses when the daily
 *  limit Meta gives the business fills up or Meta blocks the number, and
 *  goes on by itself. */
export function campaignProgressText(
  campaign: Pick<Campaign, "progress" | "campaign_status" | "enabled">,
  t: Translate,
  intlTag: string,
): string | null {
  const p = campaign.progress;
  if (!p || p.state === "done" || campaign.campaign_status === "completed") return null;
  const counts = { sent: p.sent.toLocaleString(intlTag), total: p.total.toLocaleString(intlTag) };
  if (!campaign.enabled) return t("campaigns.progress.inactive", counts);
  if (p.state === "sending") return t("campaigns.progress.sending", counts);
  if (p.state === "blocked") return t("campaigns.progress.blocked", counts);
  const limit = (p.limit ?? 0).toLocaleString(intlTag);
  if (!p.resumes_at) return t("campaigns.progress.waitingSoon", { ...counts, limit });
  const when = new Date(p.resumes_at).toLocaleString(intlTag, {
    dateStyle: "short",
    timeStyle: "short",
  });
  return t("campaigns.progress.waiting", { ...counts, limit, when });
}

/** A one-off send that is due and not over: the scheduler moves it on every
 *  few minutes, so the list asks again meanwhile. */
export function sendInFlight(
  campaign: Pick<Campaign, "campaign_type" | "campaign_status" | "scheduled_at" | "enabled">,
  now: number = Date.now(),
): boolean {
  return (
    campaign.campaign_type === "one_off" &&
    campaign.campaign_status === "active" &&
    campaign.enabled &&
    campaign.scheduled_at !== null &&
    new Date(campaign.scheduled_at).getTime() <= now
  );
}

export type CampaignInput = {
  title: string;
  description?: string | null;
  message?: string | null;
  inbox_id?: number | null;
  sender_id?: number | null;
  enabled?: boolean;
  campaign_type?: CampaignType;
  scheduled_at?: string | null;
  audience?: AudienceEntry[];
  trigger_rules?: Record<string, unknown>;
  trigger_only_during_business_hours?: boolean | null;
  template_params?: Record<string, unknown> | null;
};

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/campaigns`;
}

/** Who a campaign would reach: blocked contacts and the ones that asked
 *  for no campaigns stay out. */
/** F18: how many may answer, from the inbox's past campaigns. */
export type ReplyEstimate =
  | { status: "ready"; campaigns: number; percent: number; expected: number; low: number; high: number }
  | { status: "not_enough"; campaigns: number; needed: number };

export type AudienceSummary = {
  recipients: number;
  blocked: number;
  opted_out: number;
  replies?: ReplyEstimate;
  /** F5: WhatsApp Cloud only, the days the business's daily limit makes the
   *  send take; null when there is no limit to respect. */
  daily_limit?: { limit: number; available: number; days: number } | null;
};

/** F5: how many days the business's WhatsApp daily limit makes the send
 *  take, as a sentence; null when it goes out within a day. */
export function dailyLimitNote(
  summary: Pick<AudienceSummary, "daily_limit">,
  t: Translate,
  intlTag: string,
): string | null {
  const daily = summary.daily_limit;
  if (!daily || daily.days <= 1) return null;
  return t("campaigns.form.dailyLimitDays", {
    limit: daily.limit.toLocaleString(intlTag),
    days: daily.days,
  });
}

export function useAudienceSummary(
  accountId: string,
  inboxId: number | null,
  audience: AudienceEntry[],
) {
  return useQuery({
    queryKey: ["campaigns", accountId, "audience", inboxId, audience],
    queryFn: () =>
      apiFetch<AudienceSummary>(`${base(accountId)}/audience_summary`, {
        method: "POST",
        body: JSON.stringify({ inbox_id: inboxId, audience }),
      }),
    enabled: inboxId !== null && Number.isFinite(inboxId),
    staleTime: 30_000,
  });
}

/** The account's campaigns. While a one-off send is going out it asks
 *  again every minute, so «Enviando» and «En pausa» move on their own. */
export function useCampaigns(accountId: string) {
  return useQuery({
    queryKey: ["campaigns", accountId],
    queryFn: () => apiFetch<Campaign[]>(base(accountId)),
    refetchInterval: (query) =>
      query.state.data?.some((campaign) => sendInFlight(campaign)) ? 60_000 : false,
  });
}

export function useCampaign(accountId: string, displayId: number) {
  return useQuery({
    queryKey: ["campaign", accountId, displayId],
    queryFn: () => apiFetch<Campaign>(`${base(accountId)}/${displayId}`),
    enabled: Number.isFinite(displayId),
  });
}

/** Per-campaign delivery metrics (conversations + message-status breakdown). */
export type CampaignAnalytics = {
  campaign_id: number;
  audience_count: number;
  conversations_count: number;
  messages_count: number;
  delivery: {
    sent: number;
    delivered: number;
    read: number;
    failed: number;
  };
  /** F18: customers who wrote back within 72 hours of the message. */
  replies?: {
    sent: number;
    replied: number;
    percent: number;
    median_minutes: number | null;
    first_day: number;
    complete: boolean;
  };
};

export function useCampaignAnalytics(accountId: string, displayId: number) {
  return useQuery({
    queryKey: ["campaign-analytics", accountId, displayId],
    queryFn: () =>
      apiFetch<CampaignAnalytics>(
        `${base(accountId)}/${displayId}/analytics`,
      ),
    enabled: Number.isFinite(displayId),
  });
}

/** Who a campaign reached and how each delivery went. */
export type CampaignRecipient = {
  contact_id: number;
  name: string | null;
  phone_number: string | null;
  conversation_id: number;
  status: "sent" | "delivered" | "read" | "failed" | "progress";
  error: string | null;
  sent_at: number | null;
};

export function useCampaignRecipients(
  accountId: string,
  displayId: number,
  enabled = true,
) {
  return useQuery({
    queryKey: ["campaign-recipients", accountId, displayId],
    queryFn: async () =>
      (
        await apiFetch<{ recipients: CampaignRecipient[] }>(
          `${base(accountId)}/${displayId}/recipients`,
        )
      ).recipients,
    enabled: enabled && Number.isFinite(displayId),
  });
}

function invalidate(
  qc: ReturnType<typeof useQueryClient>,
  accountId: string,
) {
  qc.invalidateQueries({ queryKey: ["campaigns", accountId] });
  qc.invalidateQueries({ queryKey: ["campaign", accountId] });
}

export function useCreateCampaign(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: CampaignInput) =>
      apiFetch<Campaign>(base(accountId), {
        method: "POST",
        body: JSON.stringify({ campaign: input }),
      }),
    onSuccess: () => invalidate(qc, accountId),
  });
}

export function useUpdateCampaign(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { displayId: number; patch: CampaignInput }) =>
      apiFetch<Campaign>(`${base(accountId)}/${input.displayId}`, {
        method: "PATCH",
        body: JSON.stringify({ campaign: input.patch }),
      }),
    onSuccess: () => invalidate(qc, accountId),
  });
}

export function useDeleteCampaign(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (displayId: number) =>
      apiFetch<Record<string, never>>(`${base(accountId)}/${displayId}`, {
        method: "DELETE",
      }),
    onSuccess: () => invalidate(qc, accountId),
  });
}
