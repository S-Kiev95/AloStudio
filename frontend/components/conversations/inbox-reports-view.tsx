"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useMemo } from "react";

import { MetricChart } from "@/components/reports/metric-chart";
import { Avatar } from "@/components/ui/avatar";
import { buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ChartSkeleton, KpiCard } from "@/components/ui/chart-primitives";
import { ErrorState } from "@/components/ui/error-state";
import { useAgents } from "@/lib/api/account";
import { useContacts } from "@/lib/api/contacts";
import {
  rangeForDays,
  type TimeseriesPoint,
  useLiveMetrics,
  useReportSummary,
  useReportTimeseries,
} from "@/lib/api/reports";
import { cn } from "@/lib/utils";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

const AVAILABILITY_CHIP: Record<string, { label: MessageKey; className: string }> = {
  online: {
    label: "conversations.reports.availability.online",
    className: "border border-success bg-surface-2 text-success",
  },
  busy: {
    label: "conversations.reports.availability.busy",
    className: "border border-warning bg-surface-2 text-warning",
  },
  offline: {
    label: "conversations.reports.availability.offline",
    className: "border border-glass bg-surface-2 text-fg-muted",
  },
};

export function InboxReportsView({ accountId }: { accountId: string }) {
  const intlTag = useIntlTag();
  const t = useT();
  const range = useMemo(() => rangeForDays(7), []);
  const live = useLiveMetrics(accountId);
  const summary = useReportSummary(accountId, range);
  const incomingSeries = useReportTimeseries(
    accountId,
    "incoming_messages_count",
    range,
  );
  const outgoingSeries = useReportTimeseries(
    accountId,
    "outgoing_messages_count",
    range,
  );
  const contacts = useContacts(accountId, 1);
  const agents = useAgents(accountId);

  const messagesSeries = useMemo<TimeseriesPoint[]>(() => {
    const inc = incomingSeries.data ?? [];
    const out = outgoingSeries.data ?? [];
    if (inc.length === 0 && out.length === 0) return [];
    const byTs = new Map<number, number>();
    for (const p of inc) {
      byTs.set(p.timestamp, (byTs.get(p.timestamp) ?? 0) + p.value);
    }
    for (const p of out) {
      byTs.set(p.timestamp, (byTs.get(p.timestamp) ?? 0) + p.value);
    }
    return [...byTs.entries()]
      .sort(([a], [b]) => a - b)
      .map(([timestamp, value]) => ({ timestamp, value }));
  }, [incomingSeries.data, outgoingSeries.data]);

  const messagesToday =
    messagesSeries.length > 0
      ? messagesSeries[messagesSeries.length - 1].value
      : 0;

  const agentList = agents.data ?? [];
  const onlineAgents = agentList.filter(
    (a) => a.availability_status === "online",
  ).length;

  const seriesFailed = incomingSeries.isError || outgoingSeries.isError;
  const seriesLoading =
    !seriesFailed && (incomingSeries.isPending || outgoingSeries.isPending);
  const retrySeries = () => {
    for (const q of [incomingSeries, outgoingSeries]) if (q.isError) void q.refetch();
  };
  // A figure whose request failed reads "—", never 0.
  const figure = (failed: boolean, value: number) =>
    failed ? "—" : value.toLocaleString(intlTag);
  const failedFigures = [live, summary, contacts].filter((q) => q.isError);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-medium text-fg">
            {t("conversations.reports.title")}
          </h2>
          <p className="text-xs text-fg-muted">
            {t("conversations.reports.subtitle")}
          </p>
        </div>
        <Link
          href={`/accounts/${accountId}/reports`}
          className={buttonVariants({ variant: "secondary", size: "sm" })}
        >
          {t("conversations.reports.seeFull")}
          <ArrowRight className="h-4 w-4" aria-hidden />
        </Link>
      </div>

      {failedFigures.length > 0 ? (
        <ErrorState
          compact
          message={t("reports.metricsFailed")}
          onRetry={() => failedFigures.forEach((q) => void q.refetch())}
          retrying={failedFigures.some((q) => q.isFetching)}
        />
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <KpiCard
          label={t("conversations.reports.open")}
          value={figure(live.isError, live.data?.open ?? 0)}
          loading={live.isPending}
        />
        <KpiCard
          label={t("conversations.reports.resolved")}
          value={figure(summary.isError, summary.data?.resolutions_count ?? 0)}
          loading={summary.isPending}
        />
        <KpiCard
          label={t("conversations.reports.pending")}
          value={figure(live.isError, live.data?.pending ?? 0)}
          loading={live.isPending}
        />
        <KpiCard
          label={t("conversations.reports.messagesToday")}
          value={figure(seriesFailed, messagesToday)}
          loading={seriesLoading}
        />
        <KpiCard
          label={t("conversations.reports.contacts")}
          value={figure(contacts.isError, contacts.data?.meta.count ?? 0)}
          loading={contacts.isPending}
        />
        <KpiCard
          label={t("conversations.reports.agentsOnline")}
          value={agents.isError ? "—" : `${onlineAgents}/${agentList.length}`}
          loading={agents.isPending}
          meterPercent={
            !agents.isError && agentList.length > 0 ? (onlineAgents / agentList.length) * 100 : null
          }
          meterTone="ok"
        />
      </div>

      <Card className="p-5">
        <div className="mb-4 flex items-start justify-between gap-2">
          <h3 className="text-sm font-medium text-fg">
            {t("conversations.reports.messages7d")}
          </h3>
          <span className="font-numeric text-2xl font-semibold leading-none tabular-nums text-fg">
            {seriesLoading || seriesFailed
              ? "—"
              : messagesSeries
                  .reduce((acc, p) => acc + p.value, 0)
                  .toLocaleString(intlTag)}
          </span>
        </div>
        {seriesLoading ? (
          <ChartSkeleton />
        ) : seriesFailed ? (
          <ErrorState
            compact
            message={t("reports.seriesFailed")}
            onRetry={retrySeries}
            retrying={incomingSeries.isFetching || outgoingSeries.isFetching}
          />
        ) : (
          <MetricChart
            data={messagesSeries}
            formatValue={(v) => v.toLocaleString(intlTag)}
          />
        )}
      </Card>

      <Card className="p-5">
        <h3 className="mb-3 text-sm font-medium text-fg">{t("conversations.reports.agents")}</h3>
        {agents.isPending ? (
          <p className="text-sm text-fg-muted">{t("conversations.reports.loadingAgents")}</p>
        ) : agents.isError ? (
          <ErrorState
            compact
            message={t("conversations.reports.agentsFailed")}
            onRetry={() => void agents.refetch()}
            retrying={agents.isFetching}
          />
        ) : agentList.length === 0 ? (
          <p className="text-sm text-fg-muted">{t("conversations.reports.noAgents")}</p>
        ) : (
          <ul className="divide-y divide-glass">
            {agentList.map((agent) => {
              const chip =
                AVAILABILITY_CHIP[agent.availability_status ?? "offline"] ??
                AVAILABILITY_CHIP.offline;
              return (
                <li
                  key={agent.id}
                  className="flex items-center gap-3 py-2.5 first:pt-0 last:pb-0"
                >
                  <Avatar name={agent.name} size="sm" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-fg">
                      {agent.name}
                    </p>
                    {agent.email ? (
                      <p className="truncate text-xs text-fg-muted">
                        {agent.email}
                      </p>
                    ) : null}
                  </div>
                  <span
                    className={cn(
                      "shrink-0 rounded-pill px-2.5 py-0.5 text-xs font-medium",
                      chip.className,
                    )}
                  >
                    {t(chip.label)}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </div>
  );
}
