"use client";

import { MessageSquareQuote } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  type BarTone,
  HorizontalBarList,
  KpiCard,
} from "@/components/ui/chart-primitives";
import { ErrorState } from "@/components/ui/error-state";
import { SegmentedControl } from "@/components/ui/segmented-control";
import {
  type CsatMetrics,
  type CsatResponse,
  useCsatMetrics,
  useCsatResponses,
} from "@/lib/api/csat";
import { relativeTime } from "@/lib/time";

import { RatingStars } from "./rating-stars";
import { useLocale, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

const RANGES = [
  { value: 7, label: "reports.range.d7" },
  { value: 30, label: "reports.range.d30" },
  { value: 90, label: "reports.range.d90" },
] as const;

const RATING_FILTERS = [
  { value: undefined, label: "helpCenter.filters.all" },
  { value: 5, label: "5" },
  { value: 4, label: "4" },
  { value: 3, label: "3" },
  { value: 2, label: "2" },
  { value: 1, label: "1" },
] as const;

export function CsatView({ accountId }: { accountId: string }) {
  const t = useT();
  const [days, setDays] = useState<number>(30);
  const [rating, setRating] = useState<number | undefined>(undefined);

  const range = useMemo(() => {
    const until = Math.floor(Date.now() / 1000);
    return { since: until - days * 86_400, until };
  }, [days]);

  const metrics = useCsatMetrics(accountId, range);
  const responses = useCsatResponses(accountId, {
    rating,
    since: range.since,
    until: range.until,
  });

  return (
    <div className="max-w-3xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-medium text-fg">{t("settings.items.csat")}</h2>
        <SegmentedControl
          size="sm"
          ariaLabel={t("reports.period")}
          value={days}
          onValueChange={setDays}
          options={RANGES.map((o) => ({ ...o, label: t(o.label) }))}
        />
      </div>

      {/* Metric cards */}
      {metrics.isLoading ? (
        <p className="text-sm text-fg-muted">{t("reports.loadingMetrics")}</p>
      ) : metrics.isError ? (
        <ErrorState
          bare
          className="items-start"
          message={t("settingsCsat.metricsFailed")}
        />
      ) : metrics.data ? (
        <>
          <MetricsCards data={metrics.data} />
          <RatingBreakdown data={metrics.data} />
        </>
      ) : null}

      {/* Rating filter */}
      <SegmentedControl
        size="sm"
        ariaLabel={t("settingsCsat.rating")}
        value={rating}
        onValueChange={setRating}
        options={RATING_FILTERS.map((o) => ({
          ...o,
          label: o.value === undefined ? t(o.label as MessageKey) : o.label,
        }))}
      />

      {/* Response list */}
      <Card>
        <CardHeader>
          <CardTitle>{t("settingsCsat.responses")}</CardTitle>
        </CardHeader>
        <CardContent>
          {responses.isLoading ? (
            <p className="py-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
          ) : responses.isError ? (
            <ErrorState
              bare
              className="items-center py-8 text-center"
              message={t("settingsCsat.responsesFailed")}
            />
          ) : (responses.data?.length ?? 0) === 0 ? (
            <p className="py-8 text-center text-sm text-fg-muted">
              {t("settingsCsat.noResponses")}
            </p>
          ) : (
            <ul className="divide-y divide-glass">
              {responses.data?.map((r) => (
                <ResponseRow key={r.id} accountId={accountId} response={r} />
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function MetricsCards({ data }: { data: CsatMetrics }) {
  const t = useT();
  const totalSent = data.total_sent_messages_count || 0;
  const responseRate =
    totalSent > 0 ? Math.round((data.total_count / totalSent) * 100) : 0;

  // Average rating from the breakdown buckets.
  let avg: number | null = null;
  if (data.total_count > 0) {
    let sum = 0;
    for (const [k, v] of Object.entries(data.ratings_count)) {
      sum += Number(k) * (Number(v) || 0);
    }
    avg = sum / data.total_count;
  }

  const avgTone: BarTone =
    avg === null ? "muted" : avg >= 4 ? "ok" : avg >= 3 ? "warn" : "danger";

  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <KpiCard
        label={t("settingsCsat.surveysSent")}
        value={String(totalSent)}
      />
      <KpiCard
        label={t("settingsCsat.responses")}
        value={String(data.total_count)}
      />
      <KpiCard
        label={t("settingsCsat.responseRate")}
        value={`${responseRate}%`}
        meterPercent={responseRate}
        meterTone="cobalt"
      />
      <KpiCard
        label={t("settingsCsat.average")}
        value={avg !== null ? `${avg.toFixed(1)} / 5` : "—"}
        meterPercent={avg !== null ? (avg / 5) * 100 : null}
        meterTone={avgTone}
      />
    </div>
  );
}

function RatingBreakdown({ data }: { data: CsatMetrics }) {
  const t = useT();
  const total = data.total_count || 0;
  const buckets = [5, 4, 3, 2, 1].map((rating) => {
    const count = Number(data.ratings_count[String(rating)] ?? 0);
    const pct = total > 0 ? Math.round((count / total) * 100) : 0;
    const tone: BarTone =
      count === 0
        ? "muted"
        : rating >= 4
          ? "cobalt"
          : rating === 3
            ? "warn"
            : "danger";
    return { rating, count, pct, tone };
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("settingsCsat.distribution")}</CardTitle>
      </CardHeader>
      <CardContent>
        <HorizontalBarList
          compact
          items={buckets.map((b) => {
            const detail = `${b.count} · ${b.pct}%`;
            return {
              key: String(b.rating),
              label: (
                <span className="font-numeric tabular-nums">{b.rating} ★</span>
              ),
              meta: detail,
              percent: b.pct,
              nonZero: b.count > 0,
              tone: b.tone,
              mutedLabel: b.count === 0,
              tooltip: { title: `${b.rating} ★`, detail },
            };
          })}
        />
      </CardContent>
    </Card>
  );
}

function ResponseRow({
  accountId,
  response,
}: {
  accountId: string;
  response: CsatResponse;
}) {
  const t = useT();
  const locale = useLocale();
  const contactName = response.contact?.name?.trim() || t("settingsCsat.anonymous");
  return (
    <li className="flex items-start gap-3 py-3">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-focused text-lit">
        <MessageSquareQuote className="h-4 w-4" aria-hidden />
      </span>
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <RatingStars rating={response.rating} />
          <span className="text-sm font-medium text-fg">{contactName}</span>
          {response.conversation_id ? (
            <Link
              href={`/accounts/${accountId}/conversations/${response.conversation_id}`}
              className="font-numeric text-xs tabular-nums text-lit hover:underline"
            >
              #{response.conversation_id}
            </Link>
          ) : null}
        </div>
        {response.feedback_message ? (
          <p className="whitespace-pre-wrap break-words text-sm text-fg">
            {response.feedback_message}
          </p>
        ) : (
          <p className="text-sm text-fg-muted">{t("settingsCsat.noComment")}</p>
        )}
        <p className="text-xs text-fg-muted">
          {response.assigned_agent
            ? `${t("settingsCsat.agent", { name: response.assigned_agent.name })} · `
            : response.voice_call
              ? `${t("settingsCsat.aiCall")} · `
              : ""}
          {relativeTime(response.created_at, locale)}
        </p>
      </div>
    </li>
  );
}
