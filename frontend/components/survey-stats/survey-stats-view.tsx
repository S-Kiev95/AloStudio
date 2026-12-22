"use client";

import { Download, Sparkles } from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";

import { requestAgent } from "@/components/agent/agent-request";
import { MetricChart } from "@/components/reports/metric-chart";
import { TrafficHeatmap } from "@/components/reports/traffic-heatmap";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { HorizontalBarList, KpiCard } from "@/components/ui/chart-primitives";
import { ErrorState } from "@/components/ui/error-state";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Select } from "@/components/ui/select";
import { useAgentStatus } from "@/lib/api/agent";
import { rangeForDays } from "@/lib/api/reports";
import type {
  SurveyQuery,
  SurveyQuestionStats,
  SurveySource,
  SurveyStats,
} from "@/lib/api/survey-stats";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { Translate } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

/** The statistics of a poll or form (F20): the period and source to look
 *  at, the funnel, how fast and when people answer, each source, each
 *  question, and the breakdown table to export. */

const PERIODS = ["all", "7", "30", "90"] as const;
type Period = (typeof PERIODS)[number];

/** The period and source picked, and the query they make. */
export function useSurveyFilters() {
  const [period, setPeriod] = useState<Period>("all");
  const [source, setSource] = useState<string | null>(null);
  const query = useMemo<SurveyQuery>(() => {
    if (period === "all") return { since: null, until: null, source };
    const range = rangeForDays(Number(period));
    return { since: range.since, until: range.until, source };
  }, [period, source]);
  return { period, setPeriod, source, setSource, query };
}

export type SurveyFilters = ReturnType<typeof useSurveyFilters>;

export function sourceName(source: Pick<SurveySource, "key" | "label">, t: Translate): string {
  if (source.key.startsWith("campaign:")) {
    return t("surveyStats.sourceCampaign", { title: source.label ?? source.key });
  }
  if (source.key === "chat") return t("surveyStats.sourceChat");
  if (source.key === "instagram") return t("surveyStats.sourceInstagram");
  return t("surveyStats.sourceOther");
}

export function usePercent() {
  const intlTag = useIntlTag();
  return (value: number | null | undefined): string =>
    value == null ? "—" : `${value.toLocaleString(intlTag, { maximumFractionDigits: 1 })} %`;
}

function useNumber() {
  const intlTag = useIntlTag();
  return (value: number | null | undefined): string =>
    value == null ? "—" : value.toLocaleString(intlTag, { maximumFractionDigits: 2 });
}

/** A ``YYYY-MM-DD`` day or ``YYYY-MM`` month as the reader writes dates. */
function useCalendarDate() {
  const intlTag = useIntlTag();
  return (value: string | null | undefined): string => {
    if (!value) return "—";
    const [y, m, d] = value.split("-").map(Number);
    if (!y || !m) return value;
    // UTC on both sides: the label is the date itself, in no time zone.
    return new Date(Date.UTC(y, m - 1, d || 1)).toLocaleDateString(intlTag, {
      timeZone: "UTC",
      day: d ? "numeric" : undefined,
      month: "short",
      year: "numeric",
    });
  };
}

/** Local midnight of a ``YYYY-MM-DD`` date, in Unix seconds. */
function localDay(ymd: string): number {
  const [y, m, d] = ymd.split("-").map(Number);
  return new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1).getTime() / 1000;
}

export function SurveyStatsView({
  accountId,
  stats,
  isLoading,
  isError,
  isRefreshing = false,
  filters,
  agentPrompt,
  exportUrl,
  children,
}: {
  accountId: string;
  stats: SurveyStats | undefined;
  isLoading: boolean;
  isError: boolean;
  /** Another period or source is loading: the last numbers stay, dimmed. */
  isRefreshing?: boolean;
  filters: SurveyFilters;
  /** What the «Analizar con el agente» button leaves ready in the chat;
   *  the period and source picked are added to it. */
  agentPrompt: string;
  exportUrl: (format: "csv" | "xlsx") => string;
  /** Sections of their own (a form's crossed questions), before the table. */
  children?: ReactNode;
}) {
  const t = useT();
  const agent = useAgentStatus(accountId);
  // Every source it ever went out from, whatever the period.
  const sources = stats?.sources ?? [];

  function askAgent() {
    const parts = [agentPrompt];
    if (filters.period !== "all") {
      parts.push(t("surveyStats.agentPeriod", { days: filters.period }));
    }
    if (filters.source) {
      const picked = sources.find((s) => s.key === filters.source);
      parts.push(
        t("surveyStats.agentSource", {
          source: picked ? sourceName(picked, t) : filters.source,
          key: filters.source,
        }),
      );
    }
    requestAgent({ accountId, prompt: parts.join(" "), mode: "fast" });
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <SegmentedControl<Period>
          size="sm"
          ariaLabel={t("surveyStats.period")}
          value={filters.period}
          onValueChange={filters.setPeriod}
          options={PERIODS.map((p) => ({
            value: p,
            label: p === "all" ? t("surveyStats.periodAll") : t("surveyStats.periodDays", { days: p }),
          }))}
        />
        <Select
          size="sm"
          aria-label={t("surveyStats.source")}
          value={filters.source ?? ""}
          onChange={(e) => filters.setSource(e.target.value || null)}
          className="w-auto"
        >
          <option value="">{t("surveyStats.sourceAll")}</option>
          {sources.map((s) => (
            <option key={s.key} value={s.key}>
              {sourceName(s, t)}
            </option>
          ))}
        </Select>
        {/* Only Fast reads the account's data: Free would answer blind. */}
        {agent.data?.modes?.includes("fast") ? (
          <Button
            type="button"
            size="sm"
            variant="secondary"
            className="ml-auto"
            onClick={askAgent}
          >
            <Sparkles className="h-4 w-4" aria-hidden />
            {t("surveyStats.askAgent")}
          </Button>
        ) : null}
      </div>

      {isLoading ? (
        <p role="status" className="text-sm text-fg-muted">
          {t("surveyStats.loading")}
        </p>
      ) : isError || !stats ? (
        <ErrorState
          bare
          className="items-start"
          message={t("surveyStats.loadFailed")}
        />
      ) : (
        <div
          aria-busy={isRefreshing || undefined}
          className={cn("space-y-4 transition-opacity", isRefreshing && "opacity-60")}
        >
          <Overview stats={stats} />
          <div className="grid gap-4 lg:grid-cols-2">
            <Funnel stats={stats} />
            <Timing stats={stats} />
          </div>
          {stats.questions.map((question) => (
            <QuestionCard key={question.key} question={question} />
          ))}
          {children}
          <OverTime stats={stats} />
          <WhenTheyAnswer stats={stats} />
          <Sources stats={stats} />
          <Breakdown stats={stats} exportUrl={exportUrl} />
        </div>
      )}
    </div>
  );
}

function Overview({ stats }: { stats: SurveyStats }) {
  const t = useT();
  const intlTag = useIntlTag();
  const percent = usePercent();
  const { funnel, timing } = stats;
  const n = (v: number) => v.toLocaleString(intlTag);
  const wait = (minutes: number | null): string => {
    if (minutes == null) return "—";
    if (minutes < 60) return t("campaigns.analytics.waitMinutes", { n: n(Math.max(1, Math.round(minutes))) });
    if (minutes < 48 * 60) return t("campaigns.analytics.waitHours", { n: n(Math.round(minutes / 60)) });
    return t("campaigns.analytics.waitDays", { n: n(Math.round(minutes / 1440)) });
  };
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label={t("surveyStats.reached")} value={n(funnel.reached)} />
        <KpiCard
          label={t("surveyStats.read")}
          value={n(funnel.read)}
          meterPercent={funnel.read_rate}
          footer={<FooterNote>{t("surveyStats.ofReached", { percent: percent(funnel.read_rate) })}</FooterNote>}
        />
        <KpiCard
          label={t("surveyStats.answered")}
          value={n(funnel.answered)}
          meterPercent={funnel.response_rate}
          meterTone="ok"
          footer={
            <FooterNote>{t("surveyStats.ofReached", { percent: percent(funnel.response_rate) })}</FooterNote>
          }
        />
        <KpiCard label={t("surveyStats.medianTime")} value={wait(timing.median_minutes)} />
      </div>
      <p className="text-xs text-fg-muted">
        {t("surveyStats.facts", {
          messages: n(funnel.messages),
          failed: n(funnel.failed),
          pending: n(funnel.pending),
          answers: n(stats.answers.total),
          contacts: n(stats.answers.contacts),
        })}
        {stats.answers.repeat_contacts
          ? ` · ${t("surveyStats.repeat", { count: n(stats.answers.repeat_contacts) })}`
          : ""}
      </p>
    </div>
  );
}

function FooterNote({ children }: { children: ReactNode }) {
  return <p className="mt-2 text-xs text-fg-muted">{children}</p>;
}

function Funnel({ stats }: { stats: SurveyStats }) {
  const t = useT();
  const intlTag = useIntlTag();
  const percent = usePercent();
  const { funnel } = stats;
  const steps = [
    { key: "reached", label: t("surveyStats.funnelReached"), count: funnel.reached, rate: funnel.reached ? 100 : null },
    { key: "delivered", label: t("surveyStats.funnelDelivered"), count: funnel.delivered, rate: funnel.delivery_rate },
    { key: "read", label: t("surveyStats.funnelRead"), count: funnel.read, rate: funnel.read_rate },
    { key: "answered", label: t("surveyStats.funnelAnswered"), count: funnel.answered, rate: funnel.response_rate },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("surveyStats.funnel")}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <HorizontalBarList
          highlightPeak={false}
          items={steps.map((s) => ({
            key: s.key,
            label: s.label,
            meta: `${s.count.toLocaleString(intlTag)} · ${percent(s.rate)}`,
            percent: s.rate ?? 0,
            nonZero: s.count > 0,
            tone: s.key === "answered" ? "ok" : "cobalt",
          }))}
        />
        <p className="text-xs text-fg-muted">{t("surveyStats.funnelHint")}</p>
      </CardContent>
    </Card>
  );
}

function Timing({ stats }: { stats: SurveyStats }) {
  const t = useT();
  const intlTag = useIntlTag();
  const percent = usePercent();
  const { timing } = stats;
  const share = (v: number) => (timing.measured ? Math.round((v * 1000) / timing.measured) / 10 : null);
  const rows = [
    { key: "hour", label: t("surveyStats.withinHour"), count: timing.within_hour },
    { key: "day", label: t("surveyStats.withinDay"), count: timing.within_day },
    { key: "later", label: t("surveyStats.later"), count: timing.later },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("surveyStats.timing")}</CardTitle>
      </CardHeader>
      <CardContent>
        {timing.measured === 0 ? (
          <p className="text-sm text-fg-muted">{t("surveyStats.noAnswers")}</p>
        ) : (
          <HorizontalBarList
            highlightPeak={false}
            items={rows.map((r) => ({
              key: r.key,
              label: r.label,
              meta: `${r.count.toLocaleString(intlTag)} · ${percent(share(r.count))}`,
              percent: share(r.count) ?? 0,
              nonZero: r.count > 0,
            }))}
          />
        )}
      </CardContent>
    </Card>
  );
}

function QuestionCard({ question }: { question: SurveyQuestionStats }) {
  const t = useT();
  const intlTag = useIntlTag();
  const percent = usePercent();
  const number = useNumber();
  const calendar = useCalendarDate();
  const n = (v: number) => v.toLocaleString(intlTag);
  const bars = (items: Array<{ key: string; label: string; count: number; percent: number | null }>) => (
    <HorizontalBarList
      items={items.map((item) => ({
        key: item.key,
        label: item.label,
        meta: `${n(item.count)} · ${percent(item.percent)}`,
        percent: item.percent ?? 0,
        nonZero: item.count > 0,
      }))}
    />
  );
  let body: ReactNode = null;
  if (question.answered === 0) {
    body = <p className="text-sm text-fg-muted">{t("surveyStats.noAnswers")}</p>;
  } else if (question.options) {
    body = (
      <div className="space-y-2">
        {bars(question.options.map((o) => ({ key: o.option, label: o.option, ...o })))}
        {question.type === "multi" ? (
          <p className="text-xs text-fg-muted">
            {t("surveyStats.multiHint", { avg: number(question.avg_picked) })}
          </p>
        ) : null}
      </div>
    );
  } else if (question.type === "number") {
    body = (
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {(["avg", "median", "min", "max"] as const).map((key) => (
            <KpiCard key={key} label={t(`surveyStats.${key}`)} value={number(question[key])} />
          ))}
        </div>
        {bars(
          (question.buckets ?? []).map((b, i) => ({
            key: String(i),
            label:
              b.low === b.high
                ? number(b.low)
                : t("surveyStats.range", { low: number(b.low), high: number(b.high) }),
            count: b.count,
            percent: b.percent,
          })),
        )}
      </div>
    );
  } else if (question.type === "date") {
    body = (
      <div className="space-y-3">
        <p className="text-sm text-fg">
          {t("surveyStats.dateRange", { earliest: calendar(question.earliest), latest: calendar(question.latest) })}
        </p>
        {bars((question.by_month ?? []).map((m) => ({ key: m.month, label: calendar(m.month), ...m })))}
      </div>
    );
  } else {
    body = (
      <div className="space-y-3">
        <p className="text-sm text-fg-muted">{t("surveyStats.distinct", { count: n(question.distinct ?? 0) })}</p>
        {question.domains && question.domains.length > 0 ? (
          <div className="space-y-2">
            <h4 className="text-xs font-medium text-fg-muted">{t("surveyStats.domains")}</h4>
            {bars(question.domains.map((d) => ({ key: d.value, label: d.value, ...d })))}
          </div>
        ) : null}
        {question.top && question.top.length > 0 ? (
          <div className="space-y-2">
            <h4 className="text-xs font-medium text-fg-muted">{t("surveyStats.repeated")}</h4>
            {bars(question.top.map((x) => ({ key: x.value, label: x.value, ...x })))}
          </div>
        ) : null}
        {question.recent && question.recent.length > 0 ? (
          <div className="space-y-1">
            <h4 className="text-xs font-medium text-fg-muted">{t("surveyStats.recent")}</h4>
            <ul className="space-y-1 text-sm text-fg">
              {question.recent.map((text, i) => (
                <li key={i} className="rounded-sm bg-surface-2 px-2 py-1">
                  {text}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    );
  }
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <CardTitle>{question.label || question.key}</CardTitle>
          <span className="text-xs text-fg-muted">
            {t("surveyStats.questionAnswered", { answered: n(question.answered), skipped: n(question.skipped) })}
          </span>
        </div>
      </CardHeader>
      <CardContent>{body}</CardContent>
    </Card>
  );
}

function OverTime({ stats }: { stats: SurveyStats }) {
  const t = useT();
  const intlTag = useIntlTag();
  const [series, setSeries] = useState<"answers" | "sends">("answers");
  if (stats.by_day.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>{t("surveyStats.overTime")}</CardTitle>
          <SegmentedControl<"answers" | "sends">
            size="sm"
            ariaLabel={t("surveyStats.overTime")}
            value={series}
            onValueChange={setSeries}
            options={[
              { value: "answers", label: t("surveyStats.seriesAnswers") },
              { value: "sends", label: t("surveyStats.seriesSends") },
            ]}
          />
        </div>
      </CardHeader>
      <CardContent>
        <MetricChart
          data={stats.by_day.map((day) => ({ timestamp: localDay(day.date), value: day[series] }))}
          formatValue={(v) => v.toLocaleString(intlTag)}
        />
      </CardContent>
    </Card>
  );
}

function WhenTheyAnswer({ stats }: { stats: SurveyStats }) {
  const t = useT();
  const intlTag = useIntlTag();
  if (stats.answers.total === 0) return null;
  // 2024-01-01 was a Monday: the grid's first row.
  const weekday = (key: string) =>
    new Date(2024, 0, 1 + Number(key)).toLocaleDateString(intlTag, { weekday: "short" });
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("surveyStats.when")}</CardTitle>
      </CardHeader>
      <CardContent>
        <TrafficHeatmap
          data={stats.by_weekday_hour.map((hours, i) => ({ date: String(i), hours }))}
          dateLabel={weekday}
          describe={(v) =>
            v === 1
              ? t("surveyStats.answersOne")
              : t("surveyStats.answersCount", { count: v.toLocaleString(intlTag) })
          }
        />
      </CardContent>
    </Card>
  );
}

function Sources({ stats }: { stats: SurveyStats }) {
  const t = useT();
  const intlTag = useIntlTag();
  const percent = usePercent();
  if (stats.sources.length === 0) return null;
  const n = (v: number) => v.toLocaleString(intlTag);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("surveyStats.sources")}</CardTitle>
      </CardHeader>
      <CardContent className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-fg-muted">
            <tr>
              <th className="px-4 py-2 font-medium">{t("surveyStats.colSource")}</th>
              <th className="px-4 py-2 text-right font-medium">{t("surveyStats.colReached")}</th>
              <th className="px-4 py-2 text-right font-medium">{t("surveyStats.colRead")}</th>
              <th className="px-4 py-2 text-right font-medium">{t("surveyStats.colAnswered")}</th>
              <th className="px-4 py-2 text-right font-medium">{t("surveyStats.colRate")}</th>
              <th className="px-4 py-2 text-right font-medium">{t("surveyStats.colAnswers")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-glass">
            {stats.sources.map((s) => (
              <tr key={s.key}>
                <td className="px-4 py-2 text-fg">{sourceName(s, t)}</td>
                <td className="px-4 py-2 text-right tabular-nums text-fg">{n(s.reached)}</td>
                <td className="px-4 py-2 text-right tabular-nums text-fg">{n(s.read)}</td>
                <td className="px-4 py-2 text-right tabular-nums text-fg">{n(s.answered)}</td>
                <td className="px-4 py-2 text-right tabular-nums text-fg">{percent(s.response_rate)}</td>
                <td className="px-4 py-2 text-right tabular-nums text-fg">{n(s.answers)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

export function ExportButtons({ url }: { url: (format: "csv" | "xlsx") => string }) {
  const t = useT();
  return (
    <div className="flex flex-wrap gap-2">
      <a href={url("csv")} download className={buttonVariants({ size: "sm", variant: "secondary" })}>
        <Download className="h-4 w-4" aria-hidden />
        {t("surveyStats.exportCsv")}
      </a>
      <a href={url("xlsx")} download className={buttonVariants({ size: "sm", variant: "secondary" })}>
        <Download className="h-4 w-4" aria-hidden />
        {t("surveyStats.exportXlsx")}
      </a>
    </div>
  );
}

function Breakdown({
  stats,
  exportUrl,
}: {
  stats: SurveyStats;
  exportUrl: (format: "csv" | "xlsx") => string;
}) {
  const t = useT();
  const percent = usePercent();
  const number = useNumber();
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle>{t("surveyStats.breakdown")}</CardTitle>
            <p className="mt-1 text-xs text-fg-muted">{t("surveyStats.breakdownHint")}</p>
          </div>
          <ExportButtons url={exportUrl} />
        </div>
      </CardHeader>
      <CardContent className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-fg-muted">
            <tr>
              <th className="px-4 py-2 font-medium">{t("surveyStats.colSection")}</th>
              <th className="px-4 py-2 font-medium">{t("surveyStats.colItem")}</th>
              <th className="px-4 py-2 text-right font-medium">{t("surveyStats.colValue")}</th>
              <th className="px-4 py-2 text-right font-medium">{t("surveyStats.colPercent")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-glass">
            {stats.breakdown.map((row, i) => {
              const first = i === 0 || stats.breakdown[i - 1]?.section !== row.section;
              return (
                <tr key={i}>
                  <td className="px-4 py-2 align-top font-medium text-fg">{first ? row.section : ""}</td>
                  <td className="px-4 py-2 text-fg">{row.item}</td>
                  <td className="px-4 py-2 text-right tabular-nums text-fg">
                    {typeof row.value === "number" ? number(row.value) : (row.value ?? "—")}
                  </td>
                  <td className="px-4 py-2 text-right tabular-nums text-fg-muted">
                    {row.percent == null ? "" : percent(row.percent)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}
