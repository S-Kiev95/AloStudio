import { useBillingStatus } from "@/lib/api/billing";
import { usePublicInstallation } from "@/lib/api/installation";
import { useIntlTag, useT } from "@/lib/i18n/provider";

/** AI amounts (USD at cost) as credits, `"4.000 créditos"`. */
export function useCreditsText() {
  const t = useT();
  const tag = useIntlTag();
  return (usd: number, perUsd: number) => {
    const count = usd * perUsd;
    return t("billing.credits.count", {
      count: count.toLocaleString(tag, { maximumFractionDigits: count < 10 ? 1 : 0 }),
    });
  };
}

/** How the account sees its AI spend: in credits on a multitenant install,
 *  `null` where the business pays its own provider, in USD. */
export function useAiCredits(accountId: string) {
  const text = useCreditsText();
  const multitenant = Boolean(usePublicInstallation().data?.multitenant);
  const perUsd = useBillingStatus(accountId, { enabled: multitenant }).data?.credits_per_ai_usd;
  return perUsd ? { perUsd, format: (usd: number) => text(usd, perUsd) } : null;
}
