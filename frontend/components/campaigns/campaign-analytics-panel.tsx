"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { type BarTone, KpiCard } from "@/components/ui/chart-primitives";
import {
  type CampaignAnalytics,
  useCampaignAnalytics,
} from "@/lib/api/campaigns";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

const DELIVERY_LABELS: {
  key: keyof CampaignAnalytics["delivery"];
  label: MessageKey;
  tone: BarTone;
}[] = [
  { key: "sent", label: "campaigns.analytics.sent", tone: "cobalt" },
  { key: "delivered", label: "campaigns.analytics.delivered", tone: "cobalt" },
  { key: "read", label: "campaigns.analytics.read", tone: "ok" },
  { key: "failed", label: "campaigns.analytics.failed", tone: "danger" },
];

export function CampaignAnalyticsPanel({
  accountId,
  displayId,
}: {
  accountId: string;
  displayId: number;
}) {
  const t = useT();
  const intlTag = useIntlTag();
  const { data, isLoading, isError } = useCampaignAnalytics(
    accountId,
    displayId,
  );

  const denom = Math.max(
    1,
    data ? Math.max(data.delivery.sent, data.messages_count) : 1,
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("campaigns.analytics.delivery")}</CardTitle>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div role="status" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <span className="sr-only">{t("reports.loadingMetrics")}</span>
            {Array.from({ length: 4 }).map((_, i) => (
              <KpiCard key={i} label="" value="—" loading />
            ))}
          </div>
        ) : isError || !data ? (
          <p role="alert" className="text-sm text-danger">
            {t("reports.metricsFailed")}
          </p>
        ) : (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <KpiCard
                label={t("campaigns.analytics.audience")}
                value={data.audience_count.toLocaleString(intlTag)}
              />
              <KpiCard
                label={t("overview.conversations")}
                value={data.conversations_count.toLocaleString(intlTag)}
              />
              <KpiCard
                label={t("campaigns.analytics.messages")}
                value={data.messages_count.toLocaleString(intlTag)}
              />
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {DELIVERY_LABELS.map((d) => {
                const count = data.delivery[d.key];
                const pct = (count / denom) * 100;
                return (
                  <KpiCard
                    key={d.key}
                    label={t(d.label)}
                    value={count.toLocaleString(intlTag)}
                    meterPercent={pct}
                    meterTone={count === 0 ? "muted" : d.tone}
                  />
                );
              })}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
