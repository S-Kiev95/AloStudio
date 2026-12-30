"use client";

import {
  Clock,
  ExternalLink,
} from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import {
  addDaysLocal,
  formatDateTimeLocal,
  formatLocalDateKey,
} from "@/components/agenda/week-utils";
import { ForecastNote } from "@/components/reports/forecast-note";
import { MetricChart } from "@/components/reports/metric-chart";
import { PageHeader } from "@/components/shell/page-header";
import { Facebook, Instagram } from "@/components/ui/brand-icons";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ChartSkeleton,
  KpiCard,
  SignedDeltaBadge,
} from "@/components/ui/chart-primitives";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { selectClassName } from "@/components/ui/select";
import {
  type ForecastsResponse,
  channelForecastOf,
  chartPoints,
  useForecasts,
} from "@/lib/api/forecasts";
import {
  type AnalyticsChannel,
  type MetricName,
  parsePublicationError,
  usePublicationAnalytics,
  usePublicationChannels,
} from "@/lib/api/publications";

import { ChannelInsights } from "./channel-insights";
import { ChannelAvatar, channelDisplayName, NetworkIcon, networkLabel } from "./network-icon";
import { formatMetricValue } from "./publication-detail-dialog";
import { PublicationErrorAlert } from "./publication-error-alert";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { Translate } from "@/lib/i18n/translate";
import type { MessageKey } from "@/lib/i18n/translate";

type PeriodOption = 7 | 30 | 90 | "custom";
type SeriesMetric = "reach" | "views" | "follows" | "accounts_engaged";

const PERIOD_OPTIONS: { value: PeriodOption; label: MessageKey }[] = [
  { value: 7, label: "reports.range.d7" },
  { value: 30, label: "reports.range.d30" },
  { value: 90, label: "reports.range.d90" },
  { value: "custom", label: "publications.analytics.custom" },
];

const TOTAL_CARDS: {
  key: "posts" | MetricName;
  label: MessageKey;
}[] = [
  { key: "posts", label: "publications.metrics.posts" },
  { key: "views", label: "publications.metrics.views" },
  { key: "reach", label: "publications.metrics.reach" },
  { key: "interactions", label: "publications.metrics.interactions" },
  { key: "likes", label: "publications.metrics.likes" },
  { key: "comments", label: "publications.metrics.comments" },
  { key: "shares", label: "publications.metrics.shares" },
  { key: "saves", label: "publications.metrics.saves" },
];

const METRIC_LABELS: { key: MetricName; label: MessageKey }[] = [
  { key: "views", label: "publications.metrics.views" },
  { key: "reach", label: "publications.metrics.reach" },
  { key: "interactions", label: "publications.metrics.interactions" },
  { key: "likes", label: "publications.metrics.likes" },
  { key: "comments", label: "publications.metrics.comments" },
  { key: "shares", label: "publications.metrics.shares" },
  { key: "saves", label: "publications.metrics.saves" },
];

/** Local midnight of a ``YYYY-MM-DD`` date, or ``null``. */
function localDay(ymd: string): Date | null {
  const [y, m, d] = ymd.split("-").map(Number);
  if (!y || !m || !d) return null;
  const date = new Date(y, m - 1, d);
  return Number.isNaN(date.getTime()) ? null : date;
}

function validateCustomRange(
  from: string,
  to: string,
  t: Translate,
): string | null {
  if (!from || !to) return t("publications.analytics.pickDates");
  const start = localDay(from);
  const end = localDay(to);
  if (!start || !end) {
    return t("publications.analytics.invalidDates");
  }
  if (end.getTime() < start.getTime()) {
    return t("publications.analytics.toBeforeFrom");
  }
  // Both ends count: the period runs through the whole "Hasta" day.
  const days =
    Math.round((end.getTime() - start.getTime()) / 86_400_000) + 1;
  if (days > 366) {
    return t("publications.analytics.maxYear");
  }
  return null;
}

export function PublicationsAnalyticsView({
  accountId,
}: {
  accountId: string;
}) {
  const intlTag = useIntlTag();
  const t = useT();
  const today = useMemo(() => new Date(), []);
  const [period, setPeriod] = useState<PeriodOption>(30);
  const [customFrom, setCustomFrom] = useState<string>(() =>
    formatLocalDateKey(addDaysLocal(today, -29)),
  );
  const [customTo, setCustomTo] = useState<string>(() =>
    formatLocalDateKey(today),
  );
  const [channelIdStr, setChannelIdStr] = useState<string>("");

  const channelsQuery = usePublicationChannels(accountId);
  const channels = channelsQuery.data ?? [];
  const hasChannels = channels.length > 0;

  // The backend takes instants, ``from`` inclusive and ``to`` exclusive:
  // send the local midnights around the chosen days, so the period covers
  // them whole in the browser's time zone (today included).
  const computedRange = useMemo(() => {
    if (period === "custom") {
      const start = localDay(customFrom);
      const end = localDay(customTo);
      return start && end
        ? { from: start.toISOString(), to: addDaysLocal(end, 1).toISOString() }
        : { from: "", to: "" };
    }
    return {
      from: addDaysLocal(today, -(period - 1)).toISOString(),
      to: addDaysLocal(today, 1).toISOString(),
    };
  }, [period, customFrom, customTo, today]);

  const customError =
    period === "custom" ? validateCustomRange(customFrom, customTo, t) : null;

  const selectedChannelId = channelIdStr ? Number(channelIdStr) : undefined;
  // Forecasts (F18) follow a period that reaches today, not an old one.
  const forecasts = useForecasts(accountId);
  const reachesToday = period !== "custom" || customTo >= formatLocalDateKey(today);

  const analyticsQuery = usePublicationAnalytics(accountId, {
    from: computedRange.from,
    to: computedRange.to,
    channel_id: selectedChannelId,
    enabled: !channelsQuery.isLoading && hasChannels && customError === null,
  });

  if (channelsQuery.isLoading) {
    return (
      <div className="space-y-4">
        <PageHeader title={t("nav.analytics")} />
        <div className="rounded-md border border-glass bg-surface p-12 text-center text-sm text-fg-muted">
          {t("publications.analytics.loading")}
        </div>
      </div>
    );
  }

  // Empty state when no channels are connected (matches analytics reference).
  if (!hasChannels) {
    return (
      <div className="space-y-4">
        <PageHeader title={t("nav.analytics")} />
        <div
          data-testid="analytics-empty-state"
          className="flex min-h-[420px] flex-col items-center justify-center rounded-md border border-glass bg-surface px-6 py-16 text-center"
        >
          <h2 className="text-xl font-medium text-fg sm:text-2xl">
            {t("publications.analytics.emptyTitle")}
          </h2>
          <p className="mt-2 text-sm text-fg-muted">
            {t("publications.analytics.emptyBody")}
          </p>

          <div className="mt-5 flex flex-wrap items-center justify-center gap-2 text-xs">
            <span className="font-medium uppercase tracking-[0.08em] text-fg-muted">
              {t("publications.analytics.supported")}
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-pill border border-glass bg-field px-3 py-1 text-fg">
              <Instagram className="h-3.5 w-3.5 text-[#E1306C]" aria-hidden />
              Instagram
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-pill border border-glass bg-field px-3 py-1 text-fg">
              <Facebook className="h-3.5 w-3.5 text-[#1877F2]" aria-hidden />
              Facebook
            </span>
          </div>

          <div className="mt-6">
            <Link
              href={`/accounts/${accountId}/publications`}
              className={buttonVariants()}
            >
              {t("publications.analytics.goAddChannels")}
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const data = analyticsQuery.data;

  return (
    <div className="space-y-5">
      <PageHeader
        title={t("nav.analytics")}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label={t("publications.analytics.filterByChannel")}
              value={channelIdStr}
              onChange={(e) => setChannelIdStr(e.target.value)}
              className={selectClassName("sm")}
            >
              <option value="">{t("conversations.list.allChannels")}</option>
              {channels.map((ch) => (
                <option key={ch.id} value={String(ch.id)}>
                  {channelDisplayName(ch)}
                </option>
              ))}
            </select>

            <SegmentedControl
              ariaLabel={t("reports.period")}
              size="sm"
              value={period}
              onValueChange={setPeriod}
              options={PERIOD_OPTIONS.map((o) => ({ ...o, label: t(o.label) }))}
            />
          </div>
        }
      />

      {period === "custom" ? (
        <div className="flex flex-wrap items-end gap-3 rounded-md border border-glass bg-surface p-3">
          <div className="space-y-1">
            <Label htmlFor="analytics-from">{t("publications.analytics.from")}</Label>
            <Input
              id="analytics-from"
              type="date"
              value={customFrom}
              onChange={(e) => setCustomFrom(e.target.value)}
              className="w-auto tabular-nums"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="analytics-to">{t("publications.analytics.to")}</Label>
            <Input
              id="analytics-to"
              type="date"
              value={customTo}
              onChange={(e) => setCustomTo(e.target.value)}
              className="w-auto tabular-nums"
            />
          </div>
          {customError ? (
            <p role="alert" className="pb-2 text-xs text-danger">
              {customError}
            </p>
          ) : null}
        </div>
      ) : null}

      {/* Update cadence notice */}
      <p className="flex items-center gap-1.5 text-xs text-fg-muted">
        <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden />
        {t("publications.analytics.refreshNote")}
      </p>

      {analyticsQuery.isError ? (
        <PublicationErrorAlert
          error={parsePublicationError(
            analyticsQuery.error,
            t("publications.analytics.loadFailed"),
          )}
        />
      ) : analyticsQuery.isLoading ? (
        <div role="status" className="space-y-4">
          <span className="sr-only">{t("publications.analytics.loading")}</span>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {TOTAL_CARDS.map((card) => (
              <KpiCard key={card.key} label={t(card.label)} value="—" loading />
            ))}
          </div>
          <Card className="p-5">
            <ChartSkeleton />
          </Card>
        </div>
      ) : data ? (
        <>
          {/* Totals cards */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {TOTAL_CARDS.map((card) => {
              const rawVal =
                card.key === "posts"
                  ? data.totals.posts
                  : data.totals[card.key];
              return (
                <KpiCard
                  key={card.key}
                  testId={`total-card-${card.key}`}
                  label={t(card.label)}
                  value={formatMetricValue(rawVal, intlTag)}
                />
              );
            })}
          </div>

          {data.not_in_totals?.length ? (
            <p className="text-xs text-fg-muted">
              {t("publications.analytics.notInTotals", {
                networks: data.not_in_totals.map(networkLabel).join(", "),
              })}
            </p>
          ) : null}

          {/* Per-channel breakdown & daily series chart */}
          <section className="space-y-3">
            <h2 className="text-base font-medium text-fg">{t("publications.analytics.byChannel")}</h2>
            {data.channels.length === 0 ? (
              <Card className="p-6 text-center text-sm text-fg-muted">
                {t("publications.analytics.noChannelData")}
              </Card>
            ) : (
              <div className="space-y-4">
                {data.channels.map((chEntry) => (
                  <ChannelAnalyticsCard
                    key={chEntry.channel.id}
                    entry={chEntry}
                    forecasts={reachesToday ? forecasts.data : undefined}
                  />
                ))}
              </div>
            )}
          </section>

          {/* Top posts */}
          <Card>
            <CardHeader>
              <CardTitle>{t("publications.analytics.topPosts")}</CardTitle>
            </CardHeader>
            <CardContent>
              {data.top_posts.length === 0 ? (
                <p className="py-6 text-center text-sm text-fg-muted">
                  {t("publications.analytics.noTopPosts")}
                </p>
              ) : (
                <ul className="divide-y divide-glass">
                  {data.top_posts.map((post) => (
                    <li
                      key={`${post.publication_id}-${post.target_id}`}
                      className="space-y-2 py-3 first:pt-0 last:pb-0"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 text-xs text-fg-muted">
                          {post.channel ? (
                            <>
                              <NetworkIcon network={post.channel.network} />
                              <span className="font-medium text-fg">
                                {channelDisplayName(post.channel)}
                              </span>
                            </>
                          ) : null}
                          {post.published_at ? (
                            <span className="font-numeric tabular-nums">
                              {formatDateTimeLocal(post.published_at)}
                            </span>
                          ) : null}
                        </div>

                        {post.permalink ? (
                          <a
                            href={post.permalink}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-xs font-medium text-info hover:underline"
                          >
                            {t("publications.analytics.viewPost")}
                            <ExternalLink className="h-3 w-3" aria-hidden />
                          </a>
                        ) : null}
                      </div>

                      <p className="line-clamp-2 whitespace-pre-wrap break-words text-sm text-fg">
                        {post.content?.trim() || t("publications.noTextParen")}
                      </p>

                      <div className="flex flex-wrap gap-3 text-xs text-fg-muted">
                        {METRIC_LABELS.map((m) => (
                          <span key={m.key} className="font-numeric tabular-nums">
                            {t(m.label)}:{" "}
                            <strong className="font-semibold text-fg">
                              {formatMetricValue(post.metrics?.[m.key], intlTag)}
                            </strong>
                          </span>
                        ))}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}

function ChannelAnalyticsCard({
  entry,
  forecasts,
}: {
  entry: AnalyticsChannel;
  /** The account's forecasts (F18), when the period reaches today. */
  forecasts?: ForecastsResponse;
}) {
  const intlTag = useIntlTag();
  const t = useT();
  const [seriesMetric, setSeriesMetric] = useState<SeriesMetric>("reach");
  const name = channelDisplayName(entry.channel);
  const forecastRow = channelForecastOf(forecasts, entry.channel.id, seriesMetric);
  const forecast = useMemo(() => chartPoints(forecastRow), [forecastRow]);

  return (
    <Card className="space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <ChannelAvatar channel={entry.channel} />
          <div>
            <h3 className="text-sm font-medium text-fg">{name}</h3>
            {entry.channel.username &&
            name !== `@${entry.channel.username}` ? (
              <p className="text-xs text-fg-muted">@{entry.channel.username}</p>
            ) : null}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          <div className="text-right">
            <p className="text-[11px] uppercase tracking-[0.08em] text-fg-muted">
              {t("publications.analytics.followers")}
            </p>
            <div className="flex items-center justify-end gap-1.5">
              <span className="font-numeric text-lg font-semibold tabular-nums text-fg">
                {formatMetricValue(entry.followers, intlTag)}
              </span>
              <SignedDeltaBadge delta={entry.followers_change} />
            </div>
          </div>

          <div className="text-right">
            <p className="text-[11px] uppercase tracking-[0.08em] text-fg-muted">
              {t("publications.metrics.posts")}
            </p>
            <p className="font-numeric text-lg font-semibold tabular-nums text-fg">
              {entry.posts.toLocaleString(intlTag)}
            </p>
          </div>
        </div>
      </div>

      {/* Per-channel metric totals */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
        {METRIC_LABELS.map((m) => (
          <div
            key={m.key}
            className="rounded-sm border border-glass bg-surface-2 px-3 py-2"
          >
            <p className="text-[10px] uppercase tracking-wide text-fg-muted">
              {t(m.label)}
            </p>
            <p className="font-numeric text-sm font-semibold tabular-nums text-fg">
              {formatMetricValue(entry.metrics?.[m.key], intlTag)}
            </p>
          </div>
        ))}
      </div>

      <div className="space-y-3 border-t border-glass pt-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-medium text-fg-muted">{t("publications.analytics.dailyTrend")}</p>
          <SegmentedControl
            ariaLabel={t("publications.analytics.dailySeriesOf", { name })}
            size="sm"
            value={seriesMetric}
            onValueChange={setSeriesMetric}
            options={[
              { value: "reach" as SeriesMetric, label: t("publications.metrics.reach") },
              { value: "views" as SeriesMetric, label: t("publications.metrics.views") },
              // Only for networks that report them.
              ...(entry.series.some((pt) => pt.accounts_engaged != null)
                ? [
                    {
                      value: "accounts_engaged" as SeriesMetric,
                      label: t("publications.analytics.accountsEngaged"),
                    },
                  ]
                : []),
              ...(entry.series.some((pt) => pt.follows != null)
                ? [
                    {
                      value: "follows" as SeriesMetric,
                      label: t("publications.analytics.followsGained"),
                    },
                  ]
                : []),
            ]}
          />
        </div>

        <MetricChart
          data={entry.series.map((pt) => ({
            // Local midnight: the chart labels the timestamp in local time.
            timestamp: (localDay(pt.date)?.getTime() ?? 0) / 1000,
            value: pt[seriesMetric] ?? 0,
          }))}
          formatValue={(v) => v.toLocaleString(intlTag)}
          forecast={forecast}
        />
        {/* The first point is yesterday, which the network may not have
            reported yet: the forecast is drawn from the day after the last
            real one. */}
        <ForecastNote forecast={forecastRow} shown={forecast.length > 0} kind="channel" />
      </div>

      <ChannelInsights entry={entry} />
    </Card>
  );
}
