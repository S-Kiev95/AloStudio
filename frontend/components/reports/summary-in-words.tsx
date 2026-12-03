"use client";

import { Sparkles } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { type SummaryFact, useForecastSummary } from "@/lib/api/forecasts";
import { useIntlTag, useT } from "@/lib/i18n/provider";

/** A Monday in January 2024, so ``weekday`` 0 = Monday … 6 = Sunday. */
const MONDAY = Date.UTC(2024, 0, 1, 12);

function weekdayName(weekday: number, tag: string): string {
  const name = new Date(MONDAY + weekday * 86_400_000).toLocaleDateString(tag, {
    weekday: "long",
    timeZone: "UTC",
  });
  return name.charAt(0).toLocaleUpperCase(tag) + name.slice(1);
}

function useSentence() {
  const t = useT();
  const tag = useIntlTag();
  const n = (v: number) => v.toLocaleString(tag);
  /** Minutes under an hour, hours up to two days, then days. */
  const wait = (minutes: number): string => {
    if (minutes < 60) return t("reports.inWords.waitMinutes", { n: n(Math.max(minutes, 1)) });
    if (minutes < 48 * 60) return t("reports.inWords.waitHours", { n: n(Math.round(minutes / 60)) });
    return t("reports.inWords.waitDays", { n: n(Math.round(minutes / 1440)) });
  };
  return (fact: SummaryFact): string => {
    switch (fact.kind) {
      case "trend":
        return t(fact.change > 0 ? "reports.inWords.trendUp" : "reports.inWords.trendDown", {
          last: n(fact.last),
          prev: n(fact.prev),
          change: n(Math.abs(fact.change)),
        });
      case "busiest_weekday":
        return t("reports.inWords.busiestWeekday", {
          weekday: weekdayName(fact.weekday, tag),
          percent: n(fact.percent),
        });
      case "quietest_weekday":
        return t("reports.inWords.quietestWeekday", {
          weekday: weekdayName(fact.weekday, tag),
          percent: n(fact.percent),
        });
      case "busiest_hours":
        return t("reports.inWords.busiestHours", {
          from: n(fact.from),
          to: n(fact.to),
          percent: n(fact.percent),
        });
      case "next_week":
        return t("reports.inWords.nextWeek", {
          expected: n(fact.expected),
          low: n(fact.low),
          high: n(fact.high),
          last: n(fact.last),
        });
      case "tomorrow":
        return fact.from != null && fact.to != null
          ? t("reports.inWords.tomorrowPeak", {
              expected: n(fact.expected),
              low: n(fact.low),
              high: n(fact.high),
              from: n(fact.from),
              to: n(fact.to),
            })
          : t("reports.inWords.tomorrow", {
              expected: n(fact.expected),
              low: n(fact.low),
              high: n(fact.high),
            });
      case "weekend":
        return t("reports.inWords.weekend", {
          expected: n(fact.expected),
          low: n(fact.low),
          high: n(fact.high),
        });
      case "first_reply":
        return fact.office != null && fact.after != null
          ? t("reports.inWords.firstReplySplit", {
              office: wait(fact.office),
              after: wait(fact.after),
              from: n(fact.from ?? 9),
              to: n(fact.to ?? 18),
            })
          : t("reports.inWords.firstReply", { wait: wait(fact.minutes) });
    }
  };
}

/** «En pocas palabras» (F18): the last four weeks of conversations as a few
 *  sentences, at the top of Reportes. Nothing while it loads or fails. */
export function SummaryInWords({ accountId }: { accountId: string }) {
  const t = useT();
  const summary = useForecastSummary(accountId);
  const sentence = useSentence();
  const data = summary.data;
  if (!data) return null;

  let body: React.ReactNode;
  if (data.status === "not_enough_history") {
    body = (
      <p className="text-sm text-fg-muted">
        {t("reports.inWords.notEnoughHistory", {
          days: Math.max((data.min_days ?? 14) - data.days, 1),
        })}
      </p>
    );
  } else if (data.status === "low_volume") {
    body = <p className="text-sm text-fg-muted">{t("reports.inWords.lowVolume")}</p>;
  } else if (data.facts.length === 0) {
    body = <p className="text-sm text-fg-muted">{t("reports.inWords.nothing")}</p>;
  } else {
    body = (
      <ul className="space-y-1.5">
        {data.facts.map((fact) => (
          <li key={fact.kind} className="flex gap-2 text-sm text-fg">
            <span aria-hidden className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-neon" />
            <span>{sentence(fact)}</span>
          </li>
        ))}
      </ul>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-neon" aria-hidden />
          {t("reports.inWords.title")}
        </CardTitle>
      </CardHeader>
      <CardContent>{body}</CardContent>
    </Card>
  );
}
