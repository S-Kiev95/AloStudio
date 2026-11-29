"use client";

import { type BarTone, KpiCard } from "@/components/ui/chart-primitives";
import type { BotMetrics } from "@/lib/api/reports";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

const CARDS: {
  key: keyof BotMetrics;
  label: MessageKey;
  suffix?: string;
  meterTone?: BarTone;
}[] = [
  { key: "conversation_count", label: "reports.bot.conversations" },
  { key: "message_count", label: "reports.bot.messages" },
  {
    key: "resolution_rate",
    label: "reports.bot.resolutionRate",
    suffix: "%",
    meterTone: "ok",
  },
  {
    key: "handoff_rate",
    label: "reports.bot.handoffRate",
    suffix: "%",
    meterTone: "cobalt",
  },
];

export function BotMetricsCards({ data }: { data: BotMetrics }) {
  const intlTag = useIntlTag();
  const t = useT();
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {CARDS.map((c) => {
        const val = data[c.key];
        return (
          <KpiCard
            key={c.key}
            label={t(c.label)}
            value={`${val.toLocaleString(intlTag)}${c.suffix ?? ""}`}
            meterPercent={c.suffix === "%" ? val : null}
            meterTone={c.meterTone}
          />
        );
      })}
    </div>
  );
}
