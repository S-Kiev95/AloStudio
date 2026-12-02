import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/** The month's spend of an account (F6): WhatsApp per Meta, split by
 *  number, category, pricing type, country, template and mass send; the AI
 *  calls by purpose, provider/model and day; and the previous month's totals. */

type Bucket = { volume: number; cost: number };

export type WhatsappTemplateRow = {
  template_name: string;
  category: string | null;
  messages: number;
  billable_messages: number;
  estimated_cost: number;
  complete: boolean;
};

export type AiPurposeRow = {
  purpose: string;
  requests: number;
  input_tokens: number;
  output_tokens: number;
  audio_seconds?: number;
  cost: number;
};

export type AiProviderRow = {
  provider: string;
  models: string[];
  requests: number;
  input_tokens: number;
  output_tokens: number;
  audio_seconds?: number;
  cost: number;
};

export type AiItemRow = {
  purpose: string | null;
  model: string | null;
  provider?: string;
  requests: number;
  input_tokens: number;
  output_tokens: number;
  audio_seconds?: number;
  cost: number;
};

export type UsageSummary = {
  month: string;
  whatsapp: {
    currency: string | null;
    total_cost: number;
    messages: number;
    billable_messages: number;
    by_category: Array<Bucket & { category: string }>;
    template_categories?: Array<{
      category: string;
      volume: number;
      billable_volume: number;
      free_volume: number;
      cost: number;
    }>;
    service_messages?: {
      volume: number;
      billable_volume: number;
      free_volume: number;
      cost: number;
    };
    by_pricing_type?: Array<Bucket & { pricing_type: string }>;
    by_country: Array<Bucket & { country: string }>;
    by_inbox: Array<
      Bucket & {
        inbox_id: number;
        name: string | null;
        phone_number?: string | null;
        billable_volume?: number;
      }
    >;
    by_template?: WhatsappTemplateRow[];
    by_day: Array<{ day: string; cost: number }>;
    last_synced_at: number | null;
  };
  campaigns: Array<{
    campaign_id: number | null;
    title: string | null;
    inbox_id: number | null;
    messages: number;
    billable_messages: number;
    estimated_cost: number;
    complete: boolean;
  }>;
  ai: {
    currency: string;
    total_cost: number;
    requests: number;
    input_tokens?: number;
    output_tokens?: number;
    audio_seconds?: number;
    prices_checked_on: string;
    by_day?: Array<{ day: string; requests: number; cost: number }>;
    by_purpose?: AiPurposeRow[];
    by_provider?: AiProviderRow[];
    items: AiItemRow[];
  };
  previous_month?: {
    month: string;
    whatsapp: {
      currency: string | null;
      total_cost: number;
      messages: number;
      billable_messages: number;
    };
    campaigns: {
      count: number;
      estimated_cost: number;
    };
    ai: {
      currency: string;
      total_cost: number;
      requests: number;
      input_tokens?: number;
      output_tokens?: number;
      audio_seconds?: number;
    };
  };
  sync_errors?: Array<{ inbox_id: number; name: string; message: string | null }>;
};

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/usage`;
}

export function useUsageSummary(accountId: string, month: string) {
  return useQuery({
    queryKey: ["usage", accountId, month],
    queryFn: () =>
      apiFetch<UsageSummary>(`${base(accountId)}?month=${encodeURIComponent(month)}`),
    retry: false,
  });
}

export function useSyncWhatsappCosts(accountId: string, month: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<UsageSummary>(
        `${base(accountId)}/whatsapp/sync?month=${encodeURIComponent(month)}`,
        { method: "POST" },
      ),
    onSuccess: (data) => qc.setQueryData(["usage", accountId, month], data),
  });
}

export type UsageLimitKind = "whatsapp" | "ai";

export type UsageLimit = {
  kind: UsageLimitKind;
  monthly_limit: number | null;
  spent: number;
  percent: number | null;
  reached: boolean;
};

export function useUsageLimits(accountId: string) {
  return useQuery({
    queryKey: ["usage-limits", accountId],
    queryFn: async () =>
      (await apiFetch<{ limits: UsageLimit[] }>(`${base(accountId)}/limits`)).limits,
    retry: false,
  });
}

export function useSetUsageLimit(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { kind: UsageLimitKind; monthlyLimit: number | null }) =>
      apiFetch<{ limits: UsageLimit[] }>(`${base(accountId)}/limits/${input.kind}`, {
        method: "PUT",
        body: JSON.stringify({ monthly_limit: input.monthlyLimit }),
      }),
    onSuccess: (data) => qc.setQueryData(["usage-limits", accountId], data.limits),
  });
}

/** `2026-11` → `2026-10` / `2026-12`. */
export function shiftMonth(month: string, delta: number): string {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(Date.UTC(y, m - 1 + delta, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

export function currentMonth(now = new Date()): string {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}
