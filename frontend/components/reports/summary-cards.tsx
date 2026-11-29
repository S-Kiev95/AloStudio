"use client";

import { DeltaBadge, KpiCard } from "@/components/ui/chart-primitives";
import type { ReportSummary, ReportSummaryWithPrev } from "@/lib/api/reports";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { formatDuration } from "@/lib/time";

type CardDef = {
  key: keyof ReportSummary;
  label: MessageKey;
  kind: "count" | "duration";
  lowerIsBetter?: boolean;
};

const COUNT_CARDS: CardDef[] = [
  { key: "conversations_count", label: "reports.cards.conversations", kind: "count" },
  { key: "incoming_messages_count", label: "reports.cards.incoming", kind: "count" },
  { key: "outgoing_messages_count", label: "reports.cards.outgoing", kind: "count" },
  { key: "resolutions_count", label: "reports.cards.resolutions", kind: "count" },
];

const DURATION_CARDS: CardDef[] = [
  {
    key: "avg_first_response_time",
    label: "reports.cards.firstResponse",
    kind: "duration",
    lowerIsBetter: true,
  },
  {
    key: "avg_resolution_time",
    label: "reports.cards.resolution",
    kind: "duration",
    lowerIsBetter: true,
  },
  {
    key: "reply_time",
    label: "reports.cards.reply",
    kind: "duration",
    lowerIsBetter: true,
  },
];

export function SummaryCards({ data }: { data: ReportSummaryWithPrev }) {
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {COUNT_CARDS.map((c) => (
          <SummaryCard
            key={c.key}
            def={c}
            current={data[c.key]}
            previous={data.previous[c.key]}
          />
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {DURATION_CARDS.map((c) => (
          <SummaryCard
            key={c.key}
            def={c}
            current={data[c.key]}
            previous={data.previous[c.key]}
          />
        ))}
      </div>
    </div>
  );
}

export function SummaryCardsSkeleton() {
  return (
    <div className="space-y-3" aria-hidden>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {COUNT_CARDS.map((c) => (
          <KpiCard key={c.key} label="" value="—" loading className="h-[104px]" />
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {DURATION_CARDS.map((c) => (
          <KpiCard key={c.key} label="" value="—" loading className="h-[104px]" />
        ))}
      </div>
    </div>
  );
}

function SummaryCard({
  def,
  current,
  previous,
}: {
  def: CardDef;
  current: number;
  previous: number;
}) {
  const intlTag = useIntlTag();
  const t = useT();
  const value =
    def.kind === "duration"
      ? formatDuration(current)
      : current.toLocaleString(intlTag);

  const hasValidCurrent = !(def.kind === "duration" && current <= 0);
  const pct =
    previous > 0 && hasValidCurrent
      ? ((current - previous) / previous) * 100
      : null;

  return (
    <KpiCard
      label={t(def.label)}
      value={value}
      footer={<DeltaBadge pct={pct} lowerIsBetter={def.lowerIsBetter} />}
    />
  );
}
