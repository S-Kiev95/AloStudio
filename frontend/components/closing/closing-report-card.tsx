"use client";

import Link from "next/link";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ChartEmptyState,
  HorizontalBarList,
} from "@/components/ui/chart-primitives";
import { ErrorState } from "@/components/ui/error-state";
import { useClosingReport, useClosingSettings } from "@/lib/api/closing";
import { useIntlTag, useT } from "@/lib/i18n/provider";

/** Estadísticas: how many conversations closed for each reason (F17). */
export function ClosingReportCard({
  accountId,
  days,
}: {
  accountId: string;
  days: number;
}) {
  const t = useT();
  const tag = useIntlTag();
  const settings = useClosingSettings(accountId);
  const report = useClosingReport(accountId, days);
  const percent = new Intl.NumberFormat(tag, {
    style: "percent",
    maximumFractionDigits: 0,
  });
  const total = report.data?.total ?? 0;

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <CardTitle>{t("closing.report.title")}</CardTitle>
          {total > 0 ? (
            <span className="font-numeric text-xs tabular-nums text-fg-muted">
              {t("closing.report.total", { count: total })}
            </span>
          ) : null}
        </div>
      </CardHeader>
      <CardContent>
        {report.isLoading ? (
          <div role="status" className="space-y-2.5">
            <span className="sr-only">{t("common.loading")}</span>
            {Array.from({ length: 3 }).map((_, i) => (
              <div key={i} className="h-9 animate-pulse rounded-sm chart-track" />
            ))}
          </div>
        ) : report.isError ? (
          <ErrorState
            bare
            className="items-center py-6 text-center"
            message={t("closing.report.failed")}
          />
        ) : total === 0 ? (
          settings.data && !settings.data.enabled ? (
            <div className="chart-track rounded-md px-4 py-7 text-center text-sm text-fg-muted">
              {t("closing.report.off")}{" "}
              <Link
                href={`/accounts/${accountId}/settings/closing_notes`}
                className="text-lit underline-offset-2 hover:underline"
              >
                {t("closing.report.turnOn")}
              </Link>
            </div>
          ) : (
            <ChartEmptyState compact message={t("closing.report.empty")} />
          )
        ) : (
          <HorizontalBarList
            items={(report.data?.categories ?? []).map((row) => {
              const share = row.count / total;
              const name = row.category ?? t("closing.report.none");
              const detail = `${row.count.toLocaleString(tag)} · ${percent.format(share)}`;
              return {
                key: row.category ?? "—",
                label: name,
                meta: detail,
                percent: share * 100,
                nonZero: row.count > 0,
                tone: row.category === null ? "muted" : "cobalt",
                tooltip: { title: name, detail },
              };
            })}
          />
        )}
      </CardContent>
    </Card>
  );
}
