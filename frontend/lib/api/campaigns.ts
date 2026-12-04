import type { MessageKey } from "@/lib/i18n/translate";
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
  created_at: number | null;
};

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
};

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

export function useCampaigns(accountId: string) {
  return useQuery({
    queryKey: ["campaigns", accountId],
    queryFn: () => apiFetch<Campaign[]>(base(accountId)),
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
