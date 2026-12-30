import { type QueryClient, useQuery } from "@tanstack/react-query";

import type { PublicPlansCatalog } from "@/lib/billing/public-plans";
import { clientLocale } from "@/lib/i18n/client-t";

import { apiFetch } from "./fetcher";
import { usePublicInstallation } from "./installation";

/** Paid plans on a multitenant install (F2 paso 3), charged through Polar.
 *  The plans are Polar's recurring products; the subscription is written
 *  only from Polar's webhooks. */

export type SubscriptionStatus =
  | "none"
  | "incomplete"
  | "trialing"
  | "active"
  | "past_due"
  | "canceled"
  | "unpaid";

export type BillingStatus = {
  status: SubscriptionStatus | string;
  has_access: boolean;
  plan_name?: string | null;
  product_id?: string | null;
  /** Unix seconds. */
  current_period_end?: number | null;
  cancel_at_period_end?: boolean;
  /** Unix seconds: a renewal charge failed and the account stays open
   *  until then, while Polar retries the card. */
  access_until?: number | null;
  /** Multitenant: AI amounts come in USD and are shown in credits, this
   *  many a dollar (components/billing/use-ai-credits.ts). */
  credits_per_ai_usd?: number;
  /** The plan's monthly AI cap and the credit that extends it. */
  usage?: { cap: number; spent: number; currency: string; credit_balance: number };
  /** The account's people, invited ones too, and the ones its plan
   *  includes; each one more costs `extra_price` USD a month. */
  users?: { count: number; included: number; extra_price: number };
  /** What the plan includes: inbox channels and networks (null: all of
   *  them) and WhatsApp calls. The panel dims the rest. */
  allows?: {
    inbox_channels: string[] | null;
    networks: string[] | null;
    whatsapp_calls: boolean;
    /** F18 predictions (Pro/Max). */
    forecasts?: boolean;
  };
};

export type BillingPlan = {
  id: string;
  /** Which of the public plans it is (`basic`…). */
  plan?: string | null;
  name: string;
  description: string | null;
  amount: number | null;
  currency: string | null;
  interval: string | null;
  trial_days: number | null;
};

export const BILLING_KEY = ["billing"];

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/billing`;
}

export function useBillingStatus(
  accountId: string,
  { enabled = true, untilPaid = false }: { enabled?: boolean; untilPaid?: boolean } = {},
) {
  return useQuery({
    queryKey: [...BILLING_KEY, accountId],
    queryFn: () => apiFetch<BillingStatus>(base(accountId)),
    enabled,
    retry: false,
    // Back from Polar's checkout: its webhook may land a few seconds after
    // the browser does, so ask again until the plan shows up — for a
    // minute at most, in case the webhook never comes.
    refetchInterval: (query) =>
      untilPaid &&
      query.state.data?.has_access === false &&
      query.state.dataUpdateCount < POLL_ATTEMPTS
        ? 3_000
        : false,
  });
}

const POLL_ATTEMPTS = 20;

/** What the account's plan includes (F2), to dim the rest in the panel
 *  with a link to Facturación. Everything on a single-tenant install, and
 *  while it loads: the API refuses what the plan doesn't include anyway. */
export function usePlanAllows(accountId: string) {
  const multitenant = Boolean(usePublicInstallation().data?.multitenant);
  const allows = useBillingStatus(accountId, { enabled: multitenant }).data?.allows;
  return {
    channel: (type: string) => !multitenant || !allows?.inbox_channels || allows.inbox_channels.includes(type),
    network: (network: string) => !multitenant || !allows?.networks || allows.networks.includes(network),
    calls: !multitenant || allows?.whatsapp_calls !== false,
  };
}

/** After a 402: the plan ran out mid-session, so the gate has to look
 *  again. Only the account's status (not the plans), and only while it
 *  still says the account has access. */
export function refreshBillingStatus(qc: QueryClient): void {
  for (const query of qc.getQueryCache().findAll({ queryKey: BILLING_KEY })) {
    const data = query.state.data as BillingStatus | undefined;
    if (query.queryKey.length === 2 && data?.has_access !== false) {
      void qc.invalidateQueries({ queryKey: query.queryKey, exact: true });
    }
  }
}

export function useBillingPlans(accountId: string, enabled = true) {
  return useQuery({
    queryKey: [...BILLING_KEY, accountId, "plans"],
    queryFn: async () =>
      (await apiFetch<{ plans: BillingPlan[] }>(`${base(accountId)}/plans`))
        .plans,
    enabled,
    staleTime: 5 * 60_000,
    retry: false,
  });
}

/** Polar's pages open in the panel's language (it has the seven of them), if
 *  its organization has «Localized Checkout» on; in English otherwise. */
export function inOurLanguage(url: string): string {
  const page = new URL(url);
  page.searchParams.set("locale", clientLocale());
  return page.toString();
}

/** The plan picked on the landing page (`?plan=`), for who has no account yet. */
export function usePublicPlan(slug: string | null) {
  return useQuery({
    queryKey: ["public-plans"],
    queryFn: () => apiFetch<PublicPlansCatalog>("/api/v1/billing/plans/public"),
    enabled: slug !== null,
    staleTime: 5 * 60_000,
    retry: false,
    select: (catalog) => catalog.plans.find((p) => p.slug === slug) ?? null,
  });
}

/** Polar's payment page for that plan. */
export async function startCheckout(
  accountId: string,
  productId: string,
): Promise<void> {
  const { url } = await apiFetch<{ url: string }>(
    `${base(accountId)}/checkout`,
    { method: "POST", body: JSON.stringify({ product_id: productId }) },
  );
  window.location.href = inOurLanguage(url);
}

/** Polar's customer portal: card, invoices, change plan, cancel. */
export async function openBillingPortal(accountId: string): Promise<void> {
  const { url } = await apiFetch<{ url: string }>(`${base(accountId)}/portal`, {
    method: "POST",
  });
  window.location.href = inOurLanguage(url);
}

export type BillingCredits = {
  /** USD of AI, like each purchase's `credit`. */
  balance: number;
  currency: string;
  minimum: number;
  /** Part of what is paid that buys AI. */
  share: number;
  credits_per_ai_usd: number;
  purchases: Array<{ id: number; paid: number; credit: number; refunded: boolean; paid_at: number }>;
};

export function useBillingCredits(
  accountId: string,
  { enabled = true, untilPaid = false }: { enabled?: boolean; untilPaid?: boolean } = {},
) {
  return useQuery({
    queryKey: [...BILLING_KEY, accountId, "credits"],
    queryFn: () => apiFetch<BillingCredits>(`${base(accountId)}/credits`),
    enabled,
    retry: false,
    // Back from Polar: order.paid may land a few seconds after the browser.
    refetchInterval: (query) =>
      untilPaid && query.state.dataUpdateCount < POLL_ATTEMPTS ? 3_000 : false,
  });
}

/** USD of AI an amount buys. In whole cents, half a cent up, exactly as
 *  the backend credits it (`credit_for` in billing/service.py). */
export function creditFor(amount: number, share: number): number {
  return Math.round(Math.round(amount * 100) * share) / 100;
}

/** Polar's payment page for that much credit (USD, before taxes). */
export async function startCreditsCheckout(accountId: string, amount: number): Promise<void> {
  const { url } = await apiFetch<{ url: string }>(`${base(accountId)}/credits/checkout`, {
    method: "POST",
    body: JSON.stringify({ amount }),
  });
  window.location.href = inOurLanguage(url);
}
