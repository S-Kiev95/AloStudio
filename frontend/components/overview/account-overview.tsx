"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { useContext, useEffect, useMemo, useRef } from "react";

import { MetricChart } from "@/components/reports/metric-chart";
import {
  SummaryCards,
  SummaryCardsSkeleton,
} from "@/components/reports/summary-cards";
import { ChartSkeleton } from "@/components/ui/chart-primitives";
import {
  type AppIconComponent,
  type IconAnimate,
  BarsIcon,
  ClockIcon,
  HourglassIcon,
  InboxIcon,
  InstagramNavIcon,
  MegaphoneIcon,
  MessagesIcon,
  UnassignedIcon,
} from "@/components/shell/app-icons";
import { PageSignContext } from "@/components/shell/page-header";
import { buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import {
  dailyForecast,
  dailyForecastOf,
  useForecasts,
  withForecastActuals,
} from "@/lib/api/forecasts";
import { useProfile } from "@/lib/api/profile";
import {
  type LiveMetrics,
  rangeForDays,
  useLiveMetrics,
  useReportSummary,
  useReportTimeseries,
} from "@/lib/api/reports";

import { NetworkOrbit } from "./network-orbit";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { animateCounter, animateStaggerIn } from "@/lib/motion/neon-motion";

const LIVE: {
  key: keyof LiveMetrics;
  label: MessageKey;
  icon: AppIconComponent;
  animate: IconAnimate;
  query: string;
}[] = [
  {
    key: "open",
    label: "overview.live.open",
    icon: InboxIcon,
    animate: "hover",
    query: "status=open",
  },
  {
    key: "unattended",
    label: "overview.live.unattended",
    icon: ClockIcon,
    animate: "loop",
    query: "status=open&unattended=1",
  },
  {
    key: "unassigned",
    label: "overview.live.unassigned",
    icon: UnassignedIcon,
    animate: "hover",
    query: "assignee=unassigned",
  },
  {
    key: "pending",
    label: "overview.live.pending",
    icon: HourglassIcon,
    animate: "loop",
    query: "status=pending",
  },
];

const ACTIONS: {
  label: MessageKey;
  desc: MessageKey;
  icon: AppIconComponent;
  segment: string;
}[] = [
  {
    label: "overview.shortcut.conversations",
    desc: "overview.shortcut.conversationsDesc",
    icon: MessagesIcon,
    segment: "conversations",
  },
  {
    label: "nav.instagram",
    desc: "overview.shortcut.instagramDesc",
    icon: InstagramNavIcon,
    segment: "instagram",
  },
  {
    label: "overview.shortcut.campaigns",
    desc: "overview.shortcut.campaignsDesc",
    icon: MegaphoneIcon,
    segment: "campaigns",
  },
  {
    label: "overview.shortcut.reports",
    desc: "overview.shortcut.reportsDesc",
    icon: BarsIcon,
    segment: "reports",
  },
];

function SectionLabel({ children }: { children: string }) {
  return (
    <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-fg-muted">
      {children}
    </p>
  );
}

function LiveCard({
  accountId,
  def,
  value,
  loading,
}: {
  accountId: string;
  def: (typeof LIVE)[number];
  value: number | undefined;
  loading: boolean;
}) {
  const intlTag = useIntlTag();
  const t = useT();
  const Icon = def.icon;
  const numRef = useRef<HTMLParagraphElement>(null);
  const animatedOnceRef = useRef(false);

  useEffect(() => {
    if (loading || typeof value !== "number" || animatedOnceRef.current) return;
    animatedOnceRef.current = true;
    return animateCounter(numRef.current, value, (n) => n.toLocaleString(intlTag));
  }, [loading, value, intlTag]);

  return (
    <Link
      href={`/accounts/${accountId}/conversations?${def.query}`}
      data-stagger-card=""
      className="group block rounded-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon"
    >
      <Card interactive className="flex items-center gap-3.5 p-4">
        <span
          data-live-icon={def.key}
          className="inline-flex shrink-0 items-center justify-center text-fg-muted transition-colors group-hover:text-lit"
        >
          <Icon className="h-8 w-8" animate={def.animate} aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p
            ref={numRef}
            className="font-numeric text-2xl font-semibold leading-none tabular-nums text-fg"
          >
            {loading ? "—" : (value ?? 0).toLocaleString(intlTag)}
          </p>
          <p className="mt-1.5 truncate text-xs text-fg-muted">{t(def.label)}</p>
        </div>
        <ArrowRight
          className="h-4 w-4 shrink-0 text-fg-muted opacity-0 transition-all group-hover:translate-x-0.5 group-hover:opacity-100"
          aria-hidden
        />
      </Card>
    </Link>
  );
}

function ActionRow({
  accountId,
  action,
}: {
  accountId: string;
  action: (typeof ACTIONS)[number];
}) {
  const t = useT();
  const Icon = action.icon;
  return (
    <Link
      href={`/accounts/${accountId}/${action.segment}`}
      className="group flex items-center gap-3 rounded-md border border-transparent px-2 py-2 transition-colors hover:border-glass hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon"
    >
      <span className="inline-flex shrink-0 items-center justify-center text-fg-muted transition-colors group-hover:text-lit">
        <Icon className="h-5 w-5" animate="hover" aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-fg">{t(action.label)}</p>
        <p className="truncate text-xs text-fg-muted">{t(action.desc)}</p>
      </div>
      <ArrowRight
        className="h-4 w-4 shrink-0 text-fg-muted opacity-0 transition-all group-hover:translate-x-0.5 group-hover:opacity-100"
        aria-hidden
      />
    </Link>
  );
}

/**
 * Account overview (Inicio) — the landing surface: live state, the 7-day KPI
 * set (reused from Reportes), a conversations chart, and quick links. All
 * client-side because the metrics are live queries.
 */
export function AccountOverview({ accountId }: { accountId: string }) {
  const intlTag = useIntlTag();
  const t = useT();
  const profile = useProfile();
  const shell = useContext(PageSignContext);
  useEffect(() => {
    if (!shell) return;
    shell.setSignTitle(t("nav.home"));
    return () => shell.setSignTitle(null);
  }, [shell, t]);

  const rawName = (profile.data?.available_name || profile.data?.name || "").trim();
  const firstName = rawName.split(/\s+/)[0] || "";
  const greeting = firstName
    ? t("overview.welcomeNamed", { name: firstName })
    : t("overview.welcome");

  // Memoized so the window doesn't drift every render and thrash the queries.
  const range = useMemo(() => rangeForDays(7), []);
  const live = useLiveMetrics(accountId);
  const summary = useReportSummary(accountId, range);
  const series = useReportTimeseries(accountId, "conversations_count", range);
  const forecasts = useForecasts(accountId);
  // The week ahead after the week behind (the first point is today).
  const forecast = useMemo(() => dailyForecast(forecasts.data).slice(0, 8), [forecasts.data]);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const cards = rootRef.current?.querySelectorAll<HTMLElement>("[data-stagger-card]");
    if (!cards || cards.length === 0) return;
    return animateStaggerIn(cards, { stepMs: 35, maxDelayMs: 240 });
  }, [accountId]);

  return (
    <div ref={rootRef} className="mx-auto max-w-6xl space-y-8">
      <section className="grid items-center gap-6 md:grid-cols-[minmax(0,1fr)_auto] lg:gap-8">
        <div className="min-w-0">
          <h2 className="text-2xl font-medium tracking-tight text-fg sm:text-3xl">
            {greeting}
          </h2>
          <p className="mt-2.5 max-w-xl text-sm leading-relaxed text-fg-muted">
            {t("overview.intro")}
          </p>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <Link
              href={`/accounts/${accountId}/conversations`}
              className={buttonVariants({ variant: "primary" })}
            >
              {t("overview.openInbox")}
            </Link>
            <Link
              href={`/accounts/${accountId}/publications`}
              className={buttonVariants({ variant: "secondary" })}
            >
              {t("overview.goCalendar")}
            </Link>
          </div>
        </div>

        <NetworkOrbit className="mx-auto md:mx-0" />
      </section>

      <section className="space-y-3">
        <SectionLabel>{t("overview.rightNow")}</SectionLabel>
        {live.isError ? (
          <ErrorState
            compact
            message={t("overview.liveFailed")}
            onRetry={() => void live.refetch()}
            retrying={live.isFetching}
          />
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {LIVE.map((def) => (
              <LiveCard
                key={def.key}
                accountId={accountId}
                def={def}
                value={live.data?.[def.key]}
                loading={live.isLoading}
              />
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3">
        <SectionLabel>{t("overview.last7")}</SectionLabel>
        {summary.isLoading ? (
          <SummaryCardsSkeleton />
        ) : summary.data ? (
          <SummaryCards data={summary.data} />
        ) : (
          <ErrorState
            compact
            message={t("overview.metricsFailed")}
            onRetry={() => void summary.refetch()}
            retrying={summary.isFetching}
          />
        )}
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card data-stagger-card="" className="p-5 lg:col-span-2">
          <div className="mb-4 flex items-start justify-between gap-3">
            <div>
              <p className="text-sm font-medium text-fg">{t("overview.conversations")}</p>
              <p className="text-xs text-fg-muted">{t("overview.last7")}</p>
            </div>
            <p className="font-numeric text-2xl font-semibold tabular-nums text-fg">
              {summary.data?.conversations_count?.toLocaleString(intlTag) ?? "—"}
            </p>
          </div>
          {series.isLoading ? (
            <ChartSkeleton />
          ) : series.isError ? (
            <ErrorState
              compact
              message={t("overview.chartFailed")}
              onRetry={() => void series.refetch()}
              retrying={series.isFetching}
            />
          ) : (
            <MetricChart
              data={
                forecast.length > 1
                  ? withForecastActuals(series.data ?? [], dailyForecastOf(forecasts.data))
                  : (series.data ?? [])
              }
              formatValue={(v) => v.toLocaleString(intlTag)}
              forecast={forecast}
            />
          )}
        </Card>

        <Card data-stagger-card="" className="p-5">
          <p className="mb-3 text-sm font-medium text-fg">{t("overview.shortcuts")}</p>
          <div className="flex flex-col gap-1">
            {ACTIONS.map((action) => (
              <ActionRow
                key={action.segment}
                accountId={accountId}
                action={action}
              />
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
