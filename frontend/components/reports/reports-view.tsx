"use client";

import { Download } from "lucide-react";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/shell/page-header";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartSkeleton, KpiCard } from "@/components/ui/chart-primitives";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { selectClassName } from "@/components/ui/select";
import {
  DAILY_METRIC,
  type ForecastsResponse,
  dailyForecast,
  hourlyForecastRows,
  useForecasts,
} from "@/lib/api/forecasts";
import type { Translate } from "@/lib/i18n/translate";
import {
  type MetricKey,
  SUMMARY_SCOPES,
  type SummaryScope,
  TIMESERIES_METRICS,
  rangeForDays,
  summaryExportUrl,
  useBotMetrics,
  useConversationTraffic,
  useLiveMetrics,
  useReportSummary,
  useReportTimeseries,
} from "@/lib/api/reports";
import { formatDuration } from "@/lib/time";

import { BotMetricsCards } from "./bot-metrics-cards";
import { MetricChart } from "./metric-chart";
import { SummaryCards, SummaryCardsSkeleton } from "./summary-cards";
import { SummaryTable } from "./summary-table";
import { ClosingReportCard } from "@/components/closing/closing-report-card";
import { LifecycleReportCard } from "@/components/lifecycle/lifecycle-report-card";
import { TrafficHeatmap } from "./traffic-heatmap";
import { useIntlTag, useT } from "@/lib/i18n/provider";

const RANGES = [
  { value: 7, label: "reports.range.d7" },
  { value: 30, label: "reports.range.d30" },
  { value: 90, label: "reports.range.d90" },
] as const;

const LIVE_CARDS = [
  { key: "open", label: "overview.live.open" },
  { key: "unattended", label: "overview.live.unattended" },
  { key: "unassigned", label: "overview.live.unassigned" },
  { key: "pending", label: "overview.live.pending" },
] as const;

/** Why the conversations chart has no forecast, when the server has one. */
function forecastNote(data: ForecastsResponse | undefined, t: Translate): string | null {
  const daily = data?.enabled ? data.forecasts[DAILY_METRIC] : undefined;
  if (!daily) return null;
  switch (daily.status) {
    case "not_enough_history":
      return t("reports.forecast.notEnoughHistory", {
        days: Math.max(1, daily.min_history_days - daily.history_points),
      });
    case "low_volume":
      return t("reports.forecast.lowVolume");
    case "baseline_better":
      return t("reports.forecast.baselineBetter");
    case "stale":
      return t("reports.forecast.stale");
    default:
      return null;
  }
}

export function ReportsView({ accountId }: { accountId: string }) {
  const intlTag = useIntlTag();
  const t = useT();
  const [days, setDays] = useState<number>(30);
  const [metric, setMetric] = useState<MetricKey>("conversations_count");
  const [scope, setScope] = useState<SummaryScope>("agent");
  const range = useMemo(() => rangeForDays(days), [days]);

  const live = useLiveMetrics(accountId);
  const summary = useReportSummary(accountId, range);
  const series = useReportTimeseries(accountId, metric, range);
  const traffic = useConversationTraffic(accountId, range);
  const bot = useBotMetrics(accountId, range);
  const forecasts = useForecasts(accountId);

  const isAvg =
    TIMESERIES_METRICS.find((m) => m.key === metric)?.kind === "avg";
  const formatValue = (v: number) =>
    isAvg ? formatDuration(v) : v.toLocaleString(intlTag);

  // Next 7 days on a week, 14 on longer ranges; the first point is today,
  // which the chart already shows as a real bar.
  const isConversations = metric === "conversations_count";
  const daily = useMemo(() => dailyForecast(forecasts.data), [forecasts.data]);
  const forecast = isConversations ? daily.slice(0, (days >= 30 ? 14 : 7) + 1) : undefined;
  const note = isConversations ? forecastNote(forecasts.data, t) : null;
  const nextWeek = useMemo(() => hourlyForecastRows(forecasts.data), [forecasts.data]);
  const weekday = (iso: string) =>
    new Date(`${iso}T00:00:00`).toLocaleDateString(intlTag, { weekday: "short", day: "numeric" });

  return (
    <div className="space-y-5">
      <PageHeader
        title={t("nav.reports")}
        actions={
          <SegmentedControl
            ariaLabel={t("reports.period")}
            size="sm"
            value={days}
            onValueChange={setDays}
            options={RANGES.map((o) => ({ ...o, label: t(o.label) }))}
          />
        }
      />

      {/* Live snapshot */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {LIVE_CARDS.map((c) => (
          <KpiCard
            key={c.key}
            label={t(c.label)}
            value={(live.data?.[c.key] ?? 0).toLocaleString(intlTag)}
            loading={live.isLoading}
          />
        ))}
      </div>

      {/* Summary cards */}
      {summary.isLoading ? (
        <div role="status">
          <span className="sr-only">{t("reports.loadingMetrics")}</span>
          <SummaryCardsSkeleton />
        </div>
      ) : summary.isError ? (
        <p role="alert" className="text-sm text-danger">
          {t("reports.metricsFailed")}
        </p>
      ) : summary.data ? (
        <SummaryCards data={summary.data} />
      ) : null}

      {/* Timeseries chart */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CardTitle>{t("reports.evolution")}</CardTitle>
            <select
              aria-label={t("reports.metric")}
              value={metric}
              onChange={(e) => setMetric(e.target.value as MetricKey)}
              className={selectClassName("sm")}
            >
              {TIMESERIES_METRICS.map((m) => (
                <option key={m.key} value={m.key}>
                  {t(m.label)}
                </option>
              ))}
            </select>
          </div>
        </CardHeader>
        <CardContent>
          {series.isLoading ? (
            <div role="status">
              <span className="sr-only">{t("common.loading")}</span>
              <ChartSkeleton />
            </div>
          ) : series.isError ? (
            <p role="alert" className="py-12 text-center text-sm text-danger">
              {t("reports.seriesFailed")}
            </p>
          ) : (
            <>
              <MetricChart
                data={series.data ?? []}
                formatValue={formatValue}
                forecast={forecast}
              />
              {forecast?.length ? (
                <p className="mt-3 text-[11px] text-fg-muted">{t("reports.forecast.legend")}</p>
              ) : note ? (
                <p className="mt-3 text-xs text-fg-muted">{note}</p>
              ) : null}
            </>
          )}
        </CardContent>
      </Card>

      {/* Forecast (F18): next week, hour by hour */}
      {nextWeek.length ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("reports.forecast.week")}</CardTitle>
            <p className="text-xs text-fg-muted">{t("reports.forecast.weekHint")}</p>
          </CardHeader>
          <CardContent>
            <TrafficHeatmap
              data={nextWeek}
              dateLabel={weekday}
              describe={(v) =>
                t("reports.forecast.about", {
                  count: v.toLocaleString(intlTag, { maximumFractionDigits: 1 }),
                })
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {/* Conversation-traffic heatmap */}
      <Card>
        <CardHeader>
          <CardTitle>{t("reports.traffic")}</CardTitle>
        </CardHeader>
        <CardContent>
          {traffic.isLoading ? (
            <div role="status" className="space-y-2">
              <span className="sr-only">{t("common.loading")}</span>
              <div className="h-56 animate-pulse rounded-md chart-track" />
            </div>
          ) : traffic.isError ? (
            <p role="alert" className="py-8 text-center text-sm text-danger">
              {t("reports.trafficFailed")}
            </p>
          ) : (
            <TrafficHeatmap data={traffic.data?.data ?? []} />
          )}
        </CardContent>
      </Card>

      {/* Bot performance */}
      <Card>
        <CardHeader>
          <CardTitle>{t("reports.botPerformance")}</CardTitle>
        </CardHeader>
        <CardContent>
          {bot.isLoading ? (
            <p className="py-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
          ) : bot.isError ? (
            <p role="alert" className="py-8 text-center text-sm text-danger">
              {t("reports.botFailed")}
            </p>
          ) : bot.data ? (
            <BotMetricsCards data={bot.data} />
          ) : null}
        </CardContent>
      </Card>

      {/* Why conversations closed (F17) */}
      <ClosingReportCard accountId={accountId} days={days} />

      {/* Where contacts stand (F17) */}
      <LifecycleReportCard accountId={accountId} days={days} />

      {/* Per-entity breakdown */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CardTitle>{t("reports.breakdown")}</CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              <SegmentedControl
                ariaLabel={t("reports.scope")}
                size="sm"
                value={scope}
                onValueChange={setScope}
                options={SUMMARY_SCOPES.map((s) => ({ value: s.key, label: t(s.label) }))}
              />
              <span
                className="mx-1 hidden h-6 w-px bg-glass sm:block"
                aria-hidden
              />
              <a
                href={summaryExportUrl(accountId, scope, range, "csv")}
                download
                className={buttonVariants({ variant: "simple", size: "sm" })}
              >
                <Download className="h-4 w-4" aria-hidden />
                CSV
              </a>
              <a
                href={summaryExportUrl(accountId, scope, range, "xlsx")}
                download
                className={buttonVariants({ variant: "simple", size: "sm" })}
              >
                <Download className="h-4 w-4" aria-hidden />
                Excel
              </a>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <SummaryTable accountId={accountId} scope={scope} range={range} />
        </CardContent>
      </Card>
    </div>
  );
}
