"use client";

import { RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import { ApiError } from "@/lib/api/errors";
import {
  type GuardianAction,
  type GuardianActionStatus,
  type GuardianFacts,
  type GuardianReport,
  type GuardianStatus,
  useGuardianActions,
  useGuardianReports,
  useRunGuardianReport,
} from "@/lib/api/guardian";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

const STATUS_STYLE: Record<GuardianStatus, string> = {
  ok: "bg-success/10 text-success",
  watch: "bg-warning/10 text-warning",
  problem: "bg-danger/10 text-danger",
};

const STATUS_LABEL: Record<GuardianStatus, MessageKey> = {
  ok: "guardian.status.ok",
  watch: "guardian.status.watch",
  problem: "guardian.status.problem",
};

const ACTION_STYLE: Record<GuardianActionStatus, string> = {
  pending: "bg-warning/10 text-warning",
  running: "bg-warning/10 text-warning",
  done: "bg-success/10 text-success",
  failed: "bg-danger/10 text-danger",
  cancelled: "bg-surface-2 text-fg-muted",
  expired: "bg-surface-2 text-fg-muted",
};

function StatusBadge({ status }: { status: GuardianStatus }) {
  const t = useT();
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium",
        STATUS_STYLE[status],
      )}
    >
      {t(STATUS_LABEL[status])}
    </span>
  );
}

export function GuardianView() {
  const t = useT();
  const reports = useGuardianReports();
  const run = useRunGuardianReport();

  if (reports.isLoading) {
    return <p className="text-sm text-fg-muted">{t("common.loading")}</p>;
  }
  if (reports.isError) {
    return reports.error instanceof ApiError && reports.error.status === 401 ? (
      <p role="alert" className="text-sm text-danger">
        {t("guardian.operatorOnly")}
      </p>
    ) : (
      <ErrorState bare className="items-start" message={t("guardian.loadFailed")} />
    );
  }

  const list = reports.data?.payload ?? [];
  const [latest, ...previous] = list;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h2 className="text-xl font-medium text-fg">{t("settings.items.guardian")}</h2>
          <p className="max-w-prose text-sm text-fg-muted">{t("guardian.intro")}</p>
        </div>
        <Button onClick={() => run.mutate()} disabled={run.isPending}>
          <RefreshCw className={cn("h-4 w-4", run.isPending && "animate-spin")} aria-hidden />
          {run.isPending ? t("guardian.running") : t("guardian.runNow")}
        </Button>
      </div>

      {reports.data && !reports.data.enabled ? (
        <p className="rounded-md border border-glass bg-surface-2 px-3 py-2 text-sm text-fg-muted">
          {t("guardian.disabled")}
        </p>
      ) : null}
      {run.isError ? (
        <p role="alert" className="text-sm text-danger">
          {t("guardian.runFailed")}
        </p>
      ) : null}

      {latest ? <LatestReport report={latest} /> : (
        <p className="text-sm text-fg-muted">{t("guardian.empty")}</p>
      )}

      <ActionsCard />

      {previous.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("guardian.previous")}</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="divide-y divide-glass">
              {previous.map((report) => (
                <PreviousReport key={report.id} report={report} />
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

function useWhen() {
  const intlTag = useIntlTag();
  return (iso: string | null) =>
    iso ? new Date(iso).toLocaleString(intlTag, { dateStyle: "medium", timeStyle: "short" }) : "";
}

function LatestReport({ report }: { report: GuardianReport }) {
  const t = useT();
  const when = useWhen();
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("guardian.latest")}</CardTitle>
          <span className="flex items-center gap-2 text-xs text-fg-muted">
            <StatusBadge status={report.status} />
            {when(report.created_at)}
          </span>
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        <p className="whitespace-pre-line text-sm text-fg">{report.summary}</p>
        <p className="text-xs text-fg-muted">
          {report.model
            ? t("guardian.writtenBy", { model: report.model })
            : t("guardian.writtenWithoutAi")}
        </p>
        {/* Without AI the summary already lists the findings. */}
        {report.model && report.findings.length > 0 ? (
          <ul className="space-y-1">
            {report.findings.map((finding) => (
              <li key={finding.text} className="flex items-start gap-2 text-sm">
                <StatusBadge status={finding.level} />
                <span className="text-fg">{finding.text}</span>
              </li>
            ))}
          </ul>
        ) : null}
        {report.facts ? <Facts facts={report.facts} /> : null}
      </CardContent>
    </Card>
  );
}

function fmt(value: number | null | undefined, suffix = ""): string {
  return value === null || value === undefined ? "—" : `${Math.round(value)}${suffix}`;
}

function Facts({ facts }: { facts: GuardianFacts }) {
  const t = useT();
  const prom = facts.prometheus ?? {};
  const loki = facts.loki ?? {};
  const tracebacks = loki.tracebacks
    ? Object.values(loki.tracebacks).reduce((a, b) => a + b, 0)
    : null;
  const tiles: { label: MessageKey; value: string }[] = [
    { label: "guardian.facts.disk", value: fmt(prom.disk_pct, " %") },
    { label: "guardian.facts.memory", value: fmt(prom.mem_available_min_pct, " %") },
    { label: "guardian.facts.cpu", value: fmt(prom.cpu_max_pct, " %") },
    { label: "guardian.facts.queue", value: fmt(prom.queue_max) },
    { label: "guardian.facts.cert", value: fmt(prom.cert_days) },
    { label: "guardian.facts.http5xx", value: fmt(loki.http_5xx) },
    { label: "guardian.facts.tracebacks", value: fmt(tracebacks) },
    { label: "guardian.facts.ssh", value: fmt(loki.ssh_failed) },
  ];
  const topErrors = loki.top_errors ?? [];
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-md border border-glass px-3 py-2">
            <dt className="text-xs text-fg-muted">{t(tile.label)}</dt>
            <dd className="text-lg font-medium tabular-nums text-fg">{tile.value}</dd>
          </div>
        ))}
      </dl>
      {facts.unavailable && facts.unavailable.length > 0 ? (
        <p className="text-xs text-warning">
          {t("guardian.unavailable", { sources: facts.unavailable.join(", ") })}
        </p>
      ) : null}
      {topErrors.length > 0 ? (
        <div className="space-y-2">
          <h3 className="text-sm font-medium text-fg">{t("guardian.topErrors")}</h3>
          <ul className="space-y-1">
            {topErrors.map((error) => (
              <li
                key={`${error.service}-${error.text}`}
                className="flex items-start gap-2 text-xs"
              >
                <span className="shrink-0 tabular-nums text-fg-muted">{error.count}×</span>
                <span className="shrink-0 rounded-sm bg-surface-2 px-1 text-fg-muted">
                  {error.service}
                </span>
                <code className="break-all text-fg">{error.text}</code>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

function PreviousReport({ report }: { report: GuardianReport }) {
  const when = useWhen();
  return (
    <li className="py-2">
      <details>
        <summary className="flex cursor-pointer list-none items-center gap-3 text-sm">
          <StatusBadge status={report.status} />
          <span className="text-fg-muted">{when(report.created_at)}</span>
          <span className="truncate text-fg">{report.summary.split("\n")[0]}</span>
        </summary>
        <p className="mt-2 whitespace-pre-line text-sm text-fg">{report.summary}</p>
      </details>
    </li>
  );
}

function ActionsCard() {
  const t = useT();
  const when = useWhen();
  const query = useGuardianActions();
  if (!query.data) return null;
  const { enabled, payload } = query.data;
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("guardian.actions.title")}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {!enabled ? <p className="text-sm text-fg-muted">{t("guardian.actions.off")}</p> : null}
        {payload.length === 0 ? (
          <p className="text-sm text-fg-muted">{t("guardian.actions.empty")}</p>
        ) : (
          <ul className="divide-y divide-glass">
            {payload.map((action) => (
              <ActionRow key={action.id} action={action} when={when} />
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function ActionRow({
  action,
  when,
}: {
  action: GuardianAction;
  when: (iso: string | null) => string;
}) {
  const t = useT();
  const label = t(`guardian.actions.kind.${action.kind}` as MessageKey, {
    target: action.target,
  });
  const head = (
    <span className="flex flex-wrap items-center gap-3 text-sm">
      <span
        className={cn(
          "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium",
          ACTION_STYLE[action.status],
        )}
      >
        {t(`guardian.actions.status.${action.status}` as MessageKey)}
      </span>
      <span className="text-fg-muted">{when(action.created_at)}</span>
      <span className="text-fg">{label}</span>
    </span>
  );
  if (!action.result) return <li className="py-2">{head}</li>;
  return (
    <li className="py-2">
      <details>
        <summary className="cursor-pointer list-none">{head}</summary>
        <p className="mt-2 whitespace-pre-line text-xs text-fg">{action.result}</p>
      </details>
    </li>
  );
}
