/**
 * Public billing plans catalog — single source of truth served by the backend
 * endpoint `GET /api/v1/billing/plans/public` (`app/domains/billing/catalog.py`).
 *
 * Plan prices, included users, AI spend caps, knowledge-base caps and AI credit
 * prices are never duplicated in frontend constants.
 */

export type KnowledgeLimits = {
  documents: number;
  mb: number;
  minutes: number;
};

export type PublicPlanItem = {
  slug: "basic" | "pro" | "max";
  name: string;
  tagline: string;
  description: string;
  price_usd_cents: number;
  currency: string;
  interval: "month";
  trial_days: number | null;
  included_users: number;
  channels_scope: "meta" | "all";
  inbox_channels: string[];
  publishing_networks: string[];
  whatsapp_calls: boolean;
  forecasts: boolean;
  writing_assist: boolean;
  ai_usage_cap_usd_cents: number;
  knowledge: KnowledgeLimits;
  highlighted: boolean;
};

export type PublicExtraUser = {
  price_usd_cents: number | null;
  currency: string;
  interval: "month";
  note: string;
};

export type PublicAiCredits = {
  minimum_usd: number;
  currency: string;
  expires: boolean;
  /** Credits USD 1 buys. */
  per_usd_paid: number;
  /** Credits in USD 1 of a plan's AI cap. */
  per_ai_usd: number;
  /** Credits a free trial includes. */
  trial: number;
};

export type PublicPlansCatalog = {
  currency: string;
  plans: PublicPlanItem[];
  extra_user: PublicExtraUser;
  ai_credits: PublicAiCredits;
  common_features: string[];
};

const FETCH_TIMEOUT_MS = 3_500;

/**
 * Fetch the public plans catalog from the backend over the internal URL.
 * Returns `null` if the backend is momentarily unreachable so public pages
 * (including anonymous Google/Meta verification reads on `/`) never 500.
 */
export async function getPublicPlans(): Promise<PublicPlansCatalog | null> {
  const backend = (
    process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000"
  ).replace(/\/+$/, "");

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    const res = await fetch(`${backend}/api/v1/billing/plans/public`, {
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal: controller.signal,
    });
    if (!res.ok) return null;
    const data = (await res.json()) as Partial<PublicPlansCatalog>;
    if (!Array.isArray(data.plans) || !data.extra_user || !data.ai_credits) {
      return null;
    }
    return data as PublicPlansCatalog;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/** Format cents as USD with the language's separators, by default Rioplatense: `1000` -> `USD 10`, `2550` -> `USD 25,50`. */
export function formatUsdFromCents(cents: number, tag = "es-UY"): string {
  const dollars = cents / 100;
  const formatted = Number.isInteger(dollars)
    ? dollars.toLocaleString(tag, { maximumFractionDigits: 0 })
    : dollars.toLocaleString(tag, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });
  return `USD ${formatted}`;
}

/** Format megabytes into human-friendly units (`200` -> `200 MB`, `1024` -> `1 GB`). */
export function formatStorageMb(mb: number, tag = "es-UY"): string {
  if (mb >= 1024 && mb % 1024 === 0) {
    return `${mb / 1024} GB`;
  }
  return `${mb.toLocaleString(tag)} MB`;
}

/** Format integer counts with the language's thousand separators (`1000` -> `1.000`). */
export function formatCount(value: number, tag = "es-UY"): string {
  return value.toLocaleString(tag);
}
