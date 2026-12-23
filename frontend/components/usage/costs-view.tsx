"use client";

import { ChevronLeft, ChevronRight, RefreshCw } from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";

import { useAiCredits } from "@/components/billing/use-ai-credits";
import { ForecastNote } from "@/components/reports/forecast-note";
import { MetricChart } from "@/components/reports/metric-chart";
import { SpendProjection } from "@/components/reports/spend-projection";
import { PageHeader } from "@/components/shell/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/chart-primitives";
import { ErrorState } from "@/components/ui/error-state";
import { ApiError } from "@/lib/api/errors";
import {
  type ForecastsResponse,
  chartPoints,
  spendForecastOf,
  useForecasts,
} from "@/lib/api/forecasts";
import {
  type AiProviderRow,
  type AiPurposeRow,
  currentMonth,
  shiftMonth,
  type UsageLimit,
  type UsageSummary,
  useSyncWhatsappCosts,
  useUsageLimits,
  useUsageSummary,
} from "@/lib/api/usage";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

import { LimitEditor } from "./limit-editor";

const CATEGORY_KEYS = new Set([
  "MARKETING",
  "UTILITY",
  "AUTHENTICATION",
  "AUTHENTICATION_INTERNATIONAL",
  "SERVICE",
  "MARKETING_LITE",
  "REFERRAL_CONVERSION",
]);

const PRICING_TYPE_KEYS = new Set([
  "REGULAR",
  "FREE_CUSTOMER_SERVICE",
  "FREE_ENTRY_POINT",
]);

const PURPOSE_KEYS = new Set([
  "help_assistant",
  "call_summary",
  "complaint_assessment",
  "agent",
  "ai_agent",
  "voice_call",
  "instagram_autoreply",
  "help_center",
  "writing_assist",
  "email_design",
  "decisions",
  "voice_transcription",
  "knowledge_transcription",
  "knowledge_ocr",
  "image_ocr",
]);

const PROVIDER_KEYS = new Set([
  "openai",
  "gemini",
  "meta",
  "groq_nvidia",
  "local",
  "jev",
]);

function inferProvider(model: string | null | undefined, explicit?: string): string {
  if (explicit && PROVIDER_KEYS.has(explicit)) return explicit;
  if (explicit === "groq" || explicit === "nvidia") return "groq_nvidia";
  const m = (model ?? "").trim().toLowerCase();
  if (m.startsWith("gemini")) return "gemini";
  if (m.startsWith("muse")) return "meta";
  if (m.startsWith("jev") || m.startsWith("laya")) return "jev";
  if (
    m.startsWith("nvidia/") ||
    m.startsWith("groq/") ||
    m.startsWith("qwen/") ||
    m.startsWith("openai/gpt-oss") ||
    m.startsWith("whisper-large")
  ) {
    return "groq_nvidia";
  }
  if (
    m.startsWith("gpt-") ||
    m.startsWith("text-embedding-") ||
    m.startsWith("o1") ||
    m.startsWith("o3") ||
    m.startsWith("o4")
  ) {
    return "openai";
  }
  return "local";
}

function deriveAiPurposes(ai: UsageSummary["ai"]): AiPurposeRow[] {
  if (ai.by_purpose) return ai.by_purpose;
  const map = new Map<string, AiPurposeRow>();
  for (const item of ai.items) {
    const key = item.purpose ?? "other";
    const prev = map.get(key) ?? {
      purpose: key,
      requests: 0,
      input_tokens: 0,
      output_tokens: 0,
      audio_seconds: 0,
      cost: 0,
    };
    prev.requests += item.requests;
    prev.input_tokens += item.input_tokens;
    prev.output_tokens += item.output_tokens;
    prev.audio_seconds = (prev.audio_seconds ?? 0) + (item.audio_seconds ?? 0);
    prev.cost = Math.round((prev.cost + item.cost) * 10000) / 10000;
    map.set(key, prev);
  }
  return [...map.values()].sort((a, b) => b.cost - a.cost || b.requests - a.requests);
}

function deriveAiProviders(ai: UsageSummary["ai"]): AiProviderRow[] {
  if (ai.by_provider) return ai.by_provider;
  const map = new Map<string, AiProviderRow & { _models: Set<string> }>();
  for (const item of ai.items) {
    const key = inferProvider(item.model, item.provider);
    const prev = map.get(key) ?? {
      provider: key,
      models: [],
      _models: new Set<string>(),
      requests: 0,
      input_tokens: 0,
      output_tokens: 0,
      audio_seconds: 0,
      cost: 0,
    };
    if (item.model) prev._models.add(item.model);
    prev.requests += item.requests;
    prev.input_tokens += item.input_tokens;
    prev.output_tokens += item.output_tokens;
    prev.audio_seconds = (prev.audio_seconds ?? 0) + (item.audio_seconds ?? 0);
    prev.cost = Math.round((prev.cost + item.cost) * 10000) / 10000;
    map.set(key, prev);
  }
  return [...map.values()]
    .map(({ _models, ...rest }) => ({ ...rest, models: [..._models].sort() }))
    .sort((a, b) => b.cost - a.cost || b.requests - a.requests);
}

function sharesFrom(costs: number[], counts?: number[]): number[] | undefined {
  const maxCost = Math.max(0, ...costs);
  if (maxCost > 0) return costs.map((c) => (c / maxCost) * 100);
  if (!counts) return undefined;
  const maxCount = Math.max(0, ...counts);
  return maxCount > 0 ? counts.map((n) => (n / maxCount) * 100) : undefined;
}

function formatAudioSeconds(seconds: number | undefined): string | null {
  const total = Math.round(seconds ?? 0);
  if (total <= 0) return null;
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  if (mins === 0) return `${secs} s`;
  return secs > 0 ? `${mins}m ${secs}s` : `${mins} min`;
}

function formatTokensAndAudio(
  tag: string,
  inputTokens: number,
  outputTokens: number,
  audioSeconds?: number,
): string {
  const tokens = inputTokens + outputTokens;
  const audio = formatAudioSeconds(audioSeconds);
  if (tokens > 0 && audio) return `${tokens.toLocaleString(tag)} · ${audio}`;
  if (audio) return audio;
  if (outputTokens > 0) {
    return `${inputTokens.toLocaleString(tag)} / ${outputTokens.toLocaleString(tag)}`;
  }
  return inputTokens.toLocaleString(tag);
}

function formatDeltaPct(current: number, previous: number): string | null {
  if (previous <= 0) return null;
  const pct = Math.round(((current - previous) / previous) * 100);
  return `${pct > 0 ? "+" : ""}${pct} %`;
}

function useMoney() {
  const tag = useIntlTag();
  return (amount: number, currency: string | null) =>
    currency
      ? new Intl.NumberFormat(tag, {
          style: "currency",
          currency,
          maximumFractionDigits: amount > 0 && amount < 1 ? 4 : 2,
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
  comparison,
}: {
  label: string;
  value: string;
  hint?: string;
  comparison?: string | null;
}) {
  return (
    <KpiCard
      label={label}
      value={value}
      footer={
        hint || comparison ? (
          <div className="mt-1.5 space-y-0.5 text-xs text-fg-muted">
            {hint ? <p>{hint}</p> : null}
            {comparison ? <p className="font-numeric tabular-nums">{comparison}</p> : null}
          </div>
        ) : undefined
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
  rows: Array<Array<ReactNode>>;
  /** Optional 0..100 bar percentage per row, rendered beneath the final column. */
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
                key={`${h}-${i}`}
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
  const regionNames = useMemo(() => {
    try {
      return new Intl.DisplayNames([tag], { type: "region" });
    } catch {
      return null;
    }
  }, [tag]);
  const countryLabel = (code: string) => {
    const clean = (code || "").toUpperCase();
    if (!clean || clean === "??" || clean.length !== 2) return code;
    try {
      const full = regionNames?.of(clean);
      return full && full !== clean ? `${full} (${clean})` : clean;
    } catch {
      return clean;
    }
  };
  // The rest of this month's days, after the last one Meta reported.
  const spendRow = spendForecastOf(forecasts, "whatsapp");
  const forecast = useMemo(
    () => chartPoints(spendRow).filter((p) => monthKey(p.timestamp) === month),
    [spendRow, month],
  );
  const category = (c: string) =>
    CATEGORY_KEYS.has(c) ? t(`usage.categories.${c}` as MessageKey) : c;
  const pricingType = (pt: string) =>
    PRICING_TYPE_KEYS.has(pt) ? t(`usage.pricingTypes.${pt}` as MessageKey) : pt;

  const pricingTypes = data.by_pricing_type ?? [];
  const templates = data.by_template ?? [];
  const serviceInfo = data.service_messages;
  const empty = data.messages === 0 && templates.length === 0;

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
                    <div key={r.inbox_id}>
                      <div>{r.name ?? `#${r.inbox_id}`}</div>
                      {r.phone_number ? (
                        <div className="font-mono text-xs text-fg-muted">{r.phone_number}</div>
                      ) : null}
                    </div>,
                    r.volume.toLocaleString(tag),
                    money(r.cost, cur),
                  ])}
                  shares={sharesFrom(
                    data.by_inbox.map((r) => r.cost),
                    data.by_inbox.map((r) => r.volume),
                  )}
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
                  shares={sharesFrom(
                    data.by_category.map((r) => r.cost),
                    data.by_category.map((r) => r.volume),
                  )}
                />
              </div>
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-fg">{t("usage.byCountry")}</h3>
                <Table
                  compact
                  head={["", t("usage.messages"), t("usage.cost")]}
                  rows={data.by_country.map((r) => [
                    countryLabel(r.country),
                    r.volume.toLocaleString(tag),
                    money(r.cost, cur),
                  ])}
                  shares={sharesFrom(
                    data.by_country.map((r) => r.cost),
                    data.by_country.map((r) => r.volume),
                  )}
                />
              </div>
            </div>

            {pricingTypes.length > 0 || templates.length > 0 ? (
              <div className="grid gap-6 border-t border-glass pt-5 lg:grid-cols-2">
                {pricingTypes.length > 0 ? (
                  <div className="space-y-2">
                    <div className="space-y-0.5">
                      <h3 className="text-sm font-semibold text-fg">
                        {t("usage.byPricingType")}
                      </h3>
                      {serviceInfo && serviceInfo.volume > 0 ? (
                        <p className="text-xs text-fg-muted">
                          {t("usage.serviceSummary", {
                            total: serviceInfo.volume.toLocaleString(tag),
                            free: serviceInfo.free_volume.toLocaleString(tag),
                            billable: serviceInfo.billable_volume.toLocaleString(tag),
                          })}
                        </p>
                      ) : null}
                    </div>
                    <Table
                      compact
                      head={["", t("usage.messages"), t("usage.cost")]}
                      rows={pricingTypes.map((r) => [
                        pricingType(r.pricing_type),
                        r.volume.toLocaleString(tag),
                        money(r.cost, cur),
                      ])}
                      shares={sharesFrom(
                        pricingTypes.map((r) => r.cost),
                        pricingTypes.map((r) => r.volume),
                      )}
                    />
                  </div>
                ) : null}

                <div className="space-y-2">
                  <div className="space-y-0.5">
                    <h3 className="text-sm font-semibold text-fg">{t("usage.byTemplate")}</h3>
                    <p className="text-xs text-fg-muted">{t("usage.templateHint")}</p>
                  </div>
                  {templates.length === 0 ? (
                    <p className="text-sm text-fg-muted">{t("usage.noTemplates")}</p>
                  ) : (
                    <Table
                      compact
                      head={[
                        "",
                        t("usage.messages"),
                        t("usage.billable"),
                        t("usage.cost"),
                      ]}
                      rows={templates.map((tpl) => [
                        <div key={tpl.template_name}>
                          <div className="font-mono text-xs sm:text-sm">{tpl.template_name}</div>
                          {tpl.category ? (
                            <div className="text-xs text-fg-muted">
                              ({category(tpl.category)})
                            </div>
                          ) : null}
                        </div>,
                        tpl.messages.toLocaleString(tag),
                        tpl.billable_messages.toLocaleString(tag),
                        `${money(tpl.estimated_cost, cur ?? "USD")}${tpl.complete ? "" : ` (${t("usage.incomplete")})`}`,
                      ])}
                      shares={sharesFrom(
                        templates.map((tpl) => tpl.estimated_cost),
                        templates.map((tpl) => tpl.messages),
                      )}
                    />
                  )}
                </div>
              </div>
            ) : null}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function CostsView({ accountId }: { accountId: string }) {
  const t = useT();
  const money = useMoney();
  // Multitenant: the plan's AI is counted in credits, not dollars.
  const credits = useAiCredits(accountId);
  const tag = useIntlTag();
  const [month, setMonth] = useState(() => currentMonth());
  const q = useUsageSummary(accountId, month);
  const limitsQ = useUsageLimits(accountId);
  const limitOf = (kind: "whatsapp" | "ai") => limitsQ.data?.find((l) => l.kind === kind);
  const sync = useSyncWhatsappCosts(accountId, month);
  // F18: where this month's spend is heading (only for the current month).
  const forecasts = useForecasts(accountId);
  const data = sync.data?.month === month ? { ...q.data, ...sync.data } : q.data;
  // Only the first letter up: `capitalize` made it "Diciembre De 2026".
  const rawLabel = new Date(`${month}-15T12:00:00Z`).toLocaleDateString(tag, {
    month: "long",
    year: "numeric",
  });
  const label = rawLabel.charAt(0).toLocaleUpperCase(tag) + rawLabel.slice(1);
  const forbidden = q.error instanceof ApiError && [401, 403].includes(q.error.status);
  const isCurrent = month >= currentMonth();
  const wa = data?.whatsapp;
  const aiData = data?.ai;
  const prev = data?.previous_month;

  const purposeLabel = (p: string | null) =>
    p && PURPOSE_KEYS.has(p) ? t(`usage.purposes.${p}` as MessageKey) : (p ?? "");
  const providerLabel = (p: string) =>
    PROVIDER_KEYS.has(p) ? t(`usage.providers.${p}` as MessageKey) : p;

  const aiPurposes = useMemo(
    () => (aiData ? deriveAiPurposes(aiData) : []),
    [aiData],
  );
  const aiProviders = useMemo(
    () => (aiData ? deriveAiProviders(aiData) : []),
    [aiData],
  );
  const aiSpendForecastRow = spendForecastOf(
    isCurrent ? forecasts.data : undefined,
    "ai",
  );
  const aiForecastPoints = useMemo(
    () => chartPoints(aiSpendForecastRow).filter((p) => monthKey(p.timestamp) === month),
    [aiSpendForecastRow, month],
  );

  const aiMoney = (usd: number) => credits?.format(usd) ?? money(usd, "USD");

  const prevCompare = (
    current: number,
    previous: number | undefined,
    currency: string | null,
    format = money,
  ) => {
    if (previous === undefined || !currency) return null;
    const formatted = format(previous, currency);
    const delta = formatDeltaPct(current, previous);
    return delta
      ? t("usage.vsPrevMonth", { amount: formatted, delta })
      : t("usage.prevMonthOnly", { amount: formatted });
  };

  const campaignsCost = data
    ? data.campaigns.reduce((s, c) => s + c.estimated_cost, 0)
    : 0;
  const aiAudioHint = formatAudioSeconds(aiData?.audio_seconds);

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
            <span className="min-w-[9rem] text-center text-sm font-medium text-fg">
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
      ) : q.isError || !data || !wa || !aiData ? (
        <ErrorState
          bare
          className="items-start"
          message={t("usage.loadFailed")}
        />
      ) : (
        <>
          {(sync.data?.sync_errors ?? []).map((e) => (
            <p key={e.inbox_id} role="alert" className="text-sm text-danger">
              {t("usage.syncError", { name: e.name, message: e.message ?? "" })}
            </p>
          ))}
          <div
            className={cn("grid gap-3", credits ? "sm:grid-cols-3" : "sm:grid-cols-2 lg:grid-cols-4")}
          >
            <Stat
              label={t("usage.whatsappTitle")}
              value={
                wa.currency
                  ? money(wa.total_cost, wa.currency)
                  : wa.messages
                    ? t("usage.several")
                    : money(0, "USD")
              }
              hint={`${wa.billable_messages.toLocaleString(tag)} ${t("usage.billable").toLowerCase()} / ${wa.messages.toLocaleString(tag)}`}
              comparison={
                prev
                  ? prevCompare(
                      wa.total_cost,
                      prev.whatsapp.total_cost,
                      wa.currency ?? prev.whatsapp.currency ?? "USD",
                    )
                  : null
              }
            />
            <Stat
              label={t("usage.aiTitle")}
              value={aiMoney(aiData.total_cost)}
              hint={`${aiData.requests.toLocaleString(tag)} ${t("usage.requests").toLowerCase()}${aiAudioHint ? ` · ${aiAudioHint}` : ""}`}
              comparison={
                prev
                  ? prevCompare(aiData.total_cost, prev.ai.total_cost, aiData.currency, aiMoney)
                  : null
              }
            />
            <Stat
              label={t("usage.byCampaign")}
              value={money(campaignsCost, wa.currency ?? "USD")}
              hint={`${data.campaigns.length}`}
              comparison={
                prev
                  ? prevCompare(
                      campaignsCost,
                      prev.campaigns.estimated_cost,
                      wa.currency ?? prev.whatsapp.currency ?? "USD",
                    )
                  : null
              }
            />
            {/* Credits and Meta's bill don't add up. */}
            {credits ? null : (
              <Stat
                label={t("usage.total")}
                value={
                  (wa.currency ?? "USD") === aiData.currency
                    ? money(wa.total_cost + aiData.total_cost, aiData.currency)
                    : t("usage.several")
                }
                comparison={
                  prev &&
                  (wa.currency ?? "USD") === aiData.currency &&
                  (prev.whatsapp.currency ?? "USD") === prev.ai.currency
                    ? prevCompare(
                        wa.total_cost + aiData.total_cost,
                        prev.whatsapp.total_cost + prev.ai.total_cost,
                        aiData.currency,
                      )
                    : null
                }
              />
            )}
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
                  shares={sharesFrom(
                    data.campaigns.map((c) => c.estimated_cost),
                    data.campaigns.map((c) => c.messages),
                  )}
                />
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("usage.aiTitle")}</CardTitle>
              <p className="text-sm text-fg-muted">
                {credits
                  ? t("usage.aiHintCredits")
                  : t("usage.aiHint", { date: aiData.prices_checked_on })}
              </p>
            </CardHeader>
            <CardContent className="space-y-6">
              {isCurrent ? (
                <div className="space-y-4">
                  <LimitEditor
                    accountId={accountId}
                    kind="ai"
                    limit={limitOf("ai")}
                    currency="USD"
                  />
                  <SpendProjection
                    projection={forecasts.data?.spend?.ai}
                    money={aiMoney}
                    showAccuracy
                  />
                  {forecasts.data?.spend?.ai?.status !== "ready" ? (
                    <ForecastNote
                      forecast={aiSpendForecastRow}
                      shown={false}
                      kind="spend"
                    />
                  ) : null}
                </div>
              ) : null}

              {aiData.by_day && aiData.by_day.length > 0 ? (
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-fg">
                    {aiData.total_cost > 0 ? t("usage.byDay") : t("usage.aiDailyRequests")}
                  </h3>
                  <MetricChart
                    data={aiData.by_day.map((d) => ({
                      timestamp: localDayUnix(d.day),
                      value: aiData.total_cost > 0 ? d.cost : d.requests,
                    }))}
                    formatValue={(v) =>
                      aiData.total_cost > 0
                        ? aiMoney(v)
                        : v.toLocaleString(tag)
                    }
                    forecast={aiData.total_cost > 0 ? aiForecastPoints : undefined}
                  />
                </div>
              ) : null}

              {aiPurposes.length === 0 && aiProviders.length === 0 ? (
                <p className="text-sm text-fg-muted">{t("usage.noAi")}</p>
              ) : (
                <div className="grid gap-6 lg:grid-cols-2">
                  <div className="space-y-2">
                    <h3 className="text-sm font-semibold text-fg">{t("usage.byPurpose")}</h3>
                    <Table
                      compact
                      head={[
                        t("usage.purpose"),
                        t("usage.requests"),
                        t("usage.tokensTotal"),
                        t("usage.cost"),
                      ]}
                      rows={aiPurposes.map((row) => [
                        purposeLabel(row.purpose),
                        row.requests.toLocaleString(tag),
                        formatTokensAndAudio(
                          tag,
                          row.input_tokens,
                          row.output_tokens,
                          row.audio_seconds,
                        ),
                        row.cost === 0 && row.requests > 0
                          ? `${aiMoney(0)} (${t("usage.free")})`
                          : aiMoney(row.cost),
                      ])}
                      shares={sharesFrom(
                        aiPurposes.map((r) => r.cost),
                        aiPurposes.map((r) => r.requests),
                      )}
                    />
                  </div>

                  {aiProviders.length > 0 ? (
                    <div className="space-y-2">
                      <h3 className="text-sm font-semibold text-fg">{t("usage.byProvider")}</h3>
                      <Table
                        compact
                        head={[
                          t("usage.model"),
                          t("usage.requests"),
                          t("usage.tokensTotal"),
                          t("usage.cost"),
                        ]}
                        rows={aiProviders.map((row) => [
                          <div key={row.provider}>
                            <div>{providerLabel(row.provider)}</div>
                            {row.models.length > 0 ? (
                              <div className="flex flex-wrap gap-1 pt-0.5 font-mono text-xs text-fg-muted">
                                {row.models.map((m) => (
                                  <span key={m}>{m}</span>
                                ))}
                              </div>
                            ) : null}
                          </div>,
                          row.requests.toLocaleString(tag),
                          formatTokensAndAudio(
                            tag,
                            row.input_tokens,
                            row.output_tokens,
                            row.audio_seconds,
                          ),
                          row.cost === 0 && row.requests > 0
                            ? `${aiMoney(0)} (${t("usage.free")})`
                            : aiMoney(row.cost),
                        ])}
                        shares={sharesFrom(
                          aiProviders.map((r) => r.cost),
                          aiProviders.map((r) => r.requests),
                        )}
                      />
                    </div>
                  ) : null}
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
