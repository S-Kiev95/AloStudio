"use client";

import { ChevronLeft, ChevronRight, RefreshCw } from "lucide-react";
import { useMemo, useState } from "react";

import { ForecastNote } from "@/components/reports/forecast-note";
import { MetricChart } from "@/components/reports/metric-chart";
import { SpendProjection } from "@/components/reports/spend-projection";
import { PageHeader } from "@/components/shell/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/chart-primitives";
import { ApiError } from "@/lib/api/errors";
import {
  type ForecastsResponse,
  chartPoints,
  spendForecastOf,
  useForecasts,
} from "@/lib/api/forecasts";
import {
  currentMonth,
  shiftMonth,
  type UsageLimit,
  type UsageSummary,
  useSyncWhatsappCosts,
  useUsageLimits,
  useUsageSummary,
} from "@/lib/api/usage";

import { LimitEditor } from "./limit-editor";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

const CATEGORY_KEYS = new Set([
  "MARKETING",
  "UTILITY",
  "AUTHENTICATION",
  "AUTHENTICATION_INTERNATIONAL",
  "SERVICE",
  "MARKETING_LITE",
  "REFERRAL_CONVERSION",
]);
const PURPOSE_KEYS = new Set(["help_assistant", "call_summary", "agent", "instagram_autoreply", "help_center", "writing_assist"]);

function useMoney() {
  const tag = useIntlTag();
  return (amount: number, currency: string | null) =>
    currency
      ? new Intl.NumberFormat(tag, {
          style: "currency",
          currency,
          maximumFractionDigits: amount < 1 ? 4 : 2,
        }).format(amount)
      : amount.toLocaleString(tag, { maximumFractionDigits: 4 });
}

function localDayUnix(ymd: string): number {
  const [y, m, d] = ymd.split("-").map(Number);
  if (!y || !m || !d) return 0;
  return Math.floor(new Date(y, m - 1, d).getTime() / 1000);
}

function Stat({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <KpiCard
      label={label}
      value={value}
      footer={
        hint ? <p className="mt-1.5 text-xs text-fg-muted">{hint}</p> : undefined
      }
    />
  );
}

function Table({
  head,
  rows,
  shares,
  compact = false,
}: {
  head: string[];
  rows: Array<Array<string | number>>;
  /** Optional 0..100 bar percentage per row, rendered beneath/next to the final column. */
  shares?: number[];
  /** Fits a narrow column (no minimum width, no sideways scroll). */
  compact?: boolean;
}) {
  const maxShare = shares && shares.length ? Math.max(0, ...shares) : 0;
  return (
    <div className={compact ? undefined : "overflow-x-auto"}>
      <table
        className={
          compact
            ? "w-full text-left text-sm"
            : "w-full min-w-[420px] text-left text-sm"
        }
      >
        <thead className="text-xs text-fg-muted">
          <tr>
            {head.map((h, i) => (
              <th
                key={h}
                className={
                  i === 0
                    ? "py-1.5 pr-3 font-medium"
                    : "py-1.5 pl-3 text-right font-medium"
                }
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-glass">
          {rows.map((row, r) => {
            const pct = shares?.[r] ?? 0;
            const hasShare = shares !== undefined;
            const isPeak = maxShare > 0 && pct === maxShare;
            return (
              <tr key={r} className="transition-colors hover:bg-hover-glass">
                {row.map((cell, i) => {
                  const isLast = i === row.length - 1;
                  return (
                    <td
                      key={i}
                      className={
                        i === 0
                          ? "py-2 pr-3 text-fg"
                          : "py-2 pl-3 text-right font-numeric tabular-nums text-fg"
                      }
                    >
                      {isLast && hasShare ? (
                        <div className="space-y-1">
                          <div>{cell}</div>
                          <div
                            aria-hidden
                            className="chart-track ml-auto h-1.5 w-20 overflow-hidden rounded-pill"
                          >
                            <div
                              data-tone={pct > 0 ? "cobalt" : "muted"}
                              data-peak={isPeak ? "true" : undefined}
                              className="chart-hbar h-full rounded-pill"
                              style={{
                                width: `${pct > 0 ? Math.max(pct, 4) : 0}%`,
                              }}
                            />
                          </div>
                        </div>
                      ) : (
                        cell
                      )}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function monthKey(unixSeconds: number): string {
  const d = new Date(unixSeconds * 1000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function WhatsappCard({
  data,
  accountId,
  limit,
  showLimit,
  month,
  forecasts,
}: {
  data: UsageSummary["whatsapp"];
  accountId: string;
  limit: UsageLimit | undefined;
  showLimit: boolean;
  month: string;
  /** The forecasts (F18), on the current month only. */
  forecasts?: ForecastsResponse;
}) {
  const t = useT();
  const money = useMoney();
  const tag = useIntlTag();
  const cur = data.currency;
  // The rest of this month's days, after the last one Meta reported.
  const spendRow = spendForecastOf(forecasts, "whatsapp");
  const forecast = useMemo(
    () => chartPoints(spendRow).filter((p) => monthKey(p.timestamp) === month),
    [spendRow, month],
  );
  const category = (c: string) =>
    CATEGORY_KEYS.has(c) ? t(`usage.categories.${c}` as MessageKey) : c;
  const empty = data.messages === 0;
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("usage.whatsappTitle")}</CardTitle>
        <p className="text-sm text-fg-muted">{t("usage.whatsappHint")}</p>
        <p className="text-xs text-fg-muted">
          {data.last_synced_at
            ? t("usage.lastSync", {
                date: new Date(data.last_synced_at * 1000).toLocaleString(tag),
              })
            : t("usage.neverSynced")}
        </p>
      </CardHeader>
      <CardContent className="space-y-6">
        {showLimit ? (
          <LimitEditor
            accountId={accountId}
            kind="whatsapp"
            limit={limit}
            currency={cur ?? "USD"}
          />
        ) : null}
        <SpendProjection
          projection={forecasts?.spend?.whatsapp}
          money={(v) => money(v, cur ?? "USD")}
        />
        {empty ? (
          <p className="text-sm text-fg-muted">{t("usage.noWhatsapp")}</p>
        ) : (
          <div className="space-y-6">
            {data.by_day.length > 0 ? (
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-fg">
                  {t("usage.byDay")}
                </h3>
                <MetricChart
                  data={data.by_day.map((d) => ({
                    timestamp: localDayUnix(d.day),
                    value: d.cost,
                  }))}
                  formatValue={(v) => money(v, cur)}
                  forecast={forecast}
                />
                <ForecastNote forecast={spendRow} shown={forecast.length > 0} kind="spend" />
              </div>
            ) : null}

            <div className="grid gap-6 lg:grid-cols-3">
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-fg">{t("usage.byNumber")}</h3>
                <Table
                  compact
                  head={["", t("usage.messages"), t("usage.cost")]}
                  rows={data.by_inbox.map((r) => [
                    r.name ?? `#${r.inbox_id}`,
                    r.volume.toLocaleString(tag),
                    money(r.cost, cur),
                  ])}
                  shares={(() => {
                    const max = Math.max(0, ...data.by_inbox.map((r) => r.cost));
                    return max > 0
                      ? data.by_inbox.map((r) => (r.cost / max) * 100)
                      : undefined;
                  })()}
                />
              </div>
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-fg">{t("usage.byCategory")}</h3>
                <Table
                  compact
                  head={["", t("usage.messages"), t("usage.cost")]}
                  rows={data.by_category.map((r) => [
                    category(r.category),
                    r.volume.toLocaleString(tag),
                    money(r.cost, cur),
                  ])}
                  shares={(() => {
                    const max = Math.max(
                      0,
                      ...data.by_category.map((r) => r.cost),
                    );
                    return max > 0
                      ? data.by_category.map((r) => (r.cost / max) * 100)
                      : undefined;
                  })()}
                />
              </div>
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-fg">{t("usage.byCountry")}</h3>
                <Table
                  compact
                  head={["", t("usage.messages"), t("usage.cost")]}
                  rows={data.by_country.map((r) => [
                    r.country,
                    r.volume.toLocaleString(tag),
                    money(r.cost, cur),
                  ])}
                  shares={(() => {
                    const max = Math.max(
                      0,
                      ...data.by_country.map((r) => r.cost),
                    );
                    return max > 0
                      ? data.by_country.map((r) => (r.cost / max) * 100)
                      : undefined;
                  })()}
                />
              </div>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function CostsView({ accountId }: { accountId: string }) {
  const t = useT();
  const money = useMoney();
  const tag = useIntlTag();
  const [month, setMonth] = useState(() => currentMonth());
  const q = useUsageSummary(accountId, month);
  const limitsQ = useUsageLimits(accountId);
  const limitOf = (kind: "whatsapp" | "ai") => limitsQ.data?.find((l) => l.kind === kind);
  const sync = useSyncWhatsappCosts(accountId, month);
  // F18: where this month's spend is heading (only for the current month).
  const forecasts = useForecasts(accountId);
  const data = sync.data?.month === month ? { ...q.data, ...sync.data } : q.data;
  const label = new Date(`${month}-15T12:00:00Z`).toLocaleDateString(tag, {
    month: "long",
    year: "numeric",
  });
  const forbidden = q.error instanceof ApiError && [401, 403].includes(q.error.status);
  const isCurrent = month >= currentMonth();
  const wa = data?.whatsapp;
  const purpose = (p: string | null) =>
    p && PURPOSE_KEYS.has(p) ? t(`usage.purposes.${p}` as MessageKey) : (p ?? "");

  return (
    <div className="mx-auto max-w-7xl space-y-4">
      <PageHeader
        title={t("usage.title")}
        description={t("usage.subtitle")}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={t("usage.prevMonth")}
              onClick={() => setMonth((m) => shiftMonth(m, -1))}
            >
              <ChevronLeft className="h-4 w-4" aria-hidden />
            </Button>
            <span className="min-w-[9rem] text-center text-sm font-medium capitalize text-fg">
              {label}
            </span>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={t("usage.nextMonth")}
              disabled={isCurrent}
              onClick={() => setMonth((m) => shiftMonth(m, 1))}
            >
              <ChevronRight className="h-4 w-4" aria-hidden />
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              loading={sync.isPending}
              disabled={forbidden}
              onClick={() => sync.mutate()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden />
              {t("usage.refresh")}
            </Button>
          </div>
        }
      />

      {forbidden ? (
        <p className="text-sm text-fg-muted">{t("usage.adminOnly")}</p>
      ) : q.isLoading ? (
        <p className="text-sm text-fg-muted">{t("common.loading")}</p>
      ) : q.isError || !data || !wa ? (
        <p role="alert" className="text-sm text-danger">
          {t("usage.loadFailed")}
        </p>
      ) : (
        <>
          {(sync.data?.sync_errors ?? []).map((e) => (
            <p key={e.inbox_id} role="alert" className="text-sm text-danger">
              {t("usage.syncError", { name: e.name, message: e.message ?? "" })}
            </p>
          ))}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat
              label={t("usage.whatsappTitle")}
              value={wa.currency ? money(wa.total_cost, wa.currency) : wa.messages ? t("usage.several") : money(0, "USD")}
              hint={`${wa.billable_messages.toLocaleString(tag)} ${t("usage.billable").toLowerCase()} / ${wa.messages.toLocaleString(tag)}`}
            />
            <Stat
              label={t("usage.aiTitle")}
              value={money(data.ai.total_cost, data.ai.currency)}
              hint={`${data.ai.requests.toLocaleString(tag)} ${t("usage.requests").toLowerCase()}`}
            />
            <Stat
              label={t("usage.byCampaign")}
              value={money(
                data.campaigns.reduce((s, c) => s + c.estimated_cost, 0),
                wa.currency ?? "USD",
              )}
              hint={`${data.campaigns.length}`}
            />
            <Stat
              label={t("usage.total")}
              value={
                (wa.currency ?? "USD") === data.ai.currency
                  ? money(wa.total_cost + data.ai.total_cost, data.ai.currency)
                  : t("usage.several")
              }
            />
          </div>

          <WhatsappCard
            data={wa}
            accountId={accountId}
            limit={limitOf("whatsapp")}
            showLimit={isCurrent}
            month={month}
            forecasts={isCurrent ? forecasts.data : undefined}
          />

          <Card>
            <CardHeader>
              <CardTitle>{t("usage.byCampaign")}</CardTitle>
              <p className="text-sm text-fg-muted">{t("usage.campaignHint")}</p>
            </CardHeader>
            <CardContent>
              {data.campaigns.length === 0 ? (
                <p className="text-sm text-fg-muted">{t("usage.noCampaigns")}</p>
              ) : (
                <Table
                  head={["", t("usage.messages"), t("usage.billable"), t("usage.cost")]}
                  rows={data.campaigns.map((c) => [
                    c.title ?? `#${c.campaign_id}`,
                    c.messages.toLocaleString(tag),
                    c.billable_messages.toLocaleString(tag),
                    `${money(c.estimated_cost, wa.currency ?? "USD")}${c.complete ? "" : ` (${t("usage.incomplete")})`}`,
                  ])}
                />
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("usage.aiTitle")}</CardTitle>
              <p className="text-sm text-fg-muted">
                {t("usage.aiHint", { date: data.ai.prices_checked_on })}
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              {isCurrent ? (
                <>
                  <LimitEditor
                    accountId={accountId}
                    kind="ai"
                    limit={limitOf("ai")}
                    currency="USD"
                  />
                  <SpendProjection
                    projection={forecasts.data?.spend?.ai}
                    money={(v) => money(v, data.ai.currency)}
                    showAccuracy
                  />
                  {forecasts.data?.spend?.ai?.status !== "ready" ? (
                    <ForecastNote
                      forecast={spendForecastOf(forecasts.data, "ai")}
                      shown={false}
                      kind="spend"
                    />
                  ) : null}
                </>
              ) : null}
              {data.ai.items.length === 0 ? (
                <p className="text-sm text-fg-muted">{t("usage.noAi")}</p>
              ) : (
                <Table
                  head={[
                    t("usage.purpose"),
                    t("usage.model"),
                    t("usage.requests"),
                    t("usage.tokensIn"),
                    t("usage.tokensOut"),
                    t("usage.cost"),
                  ]}
                  rows={data.ai.items.map((i) => [
                    purpose(i.purpose),
                    i.model ?? "",
                    i.requests.toLocaleString(tag),
                    i.input_tokens.toLocaleString(tag),
                    i.output_tokens.toLocaleString(tag),
                    money(i.cost, data.ai.currency),
                  ])}
                  shares={(() => {
                    const max = Math.max(0, ...data.ai.items.map((i) => i.cost));
                    return max > 0
                      ? data.ai.items.map((i) => (i.cost / max) * 100)
                      : undefined;
                  })()}
                />
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
