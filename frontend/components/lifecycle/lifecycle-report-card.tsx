"use client";

import Link from "next/link";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { HorizontalBarList } from "@/components/ui/chart-primitives";
import { ErrorState } from "@/components/ui/error-state";
import { useLifecycleReport } from "@/lib/api/lifecycle";
import { useT } from "@/lib/i18n/provider";

/** Estadísticas: contacts per lifecycle stage, and how many entered each
 *  in the period (F17). */
export function LifecycleReportCard({
  accountId,
  days,
}: {
  accountId: string;
  days: number;
}) {
  const t = useT();
  const report = useLifecycleReport(accountId, days);
  const stages = report.data?.stages ?? [];
  const top = Math.max(1, ...stages.map((s) => s.count));

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("lifecycle.report.title")}</CardTitle>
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
            message={t("lifecycle.report.failed")}
          />
        ) : !report.data?.enabled ? (
          <div className="chart-track rounded-md px-4 py-7 text-center text-sm text-fg-muted">
            {t("lifecycle.report.off")}{" "}
            <Link
              href={`/accounts/${accountId}/settings/lifecycle`}
              className="text-lit underline-offset-2 hover:underline"
            >
              {t("lifecycle.report.turnOn")}
            </Link>
          </div>
        ) : (
          <HorizontalBarList
            items={stages.map((s) => {
              const countsLabel = t("lifecycle.report.counts", {
                count: s.count,
                entered: s.entered,
              });
              return {
                key: s.key,
                label: s.name,
                meta: countsLabel,
                percent: s.count ? (s.count / top) * 100 : 0,
                nonZero: s.count > 0,
                tone: s.kind === "lost" ? "muted" : "cobalt",
                mutedLabel: s.kind === "lost",
                tooltip: { title: s.name, detail: countsLabel },
              };
            })}
          />
        )}
      </CardContent>
    </Card>
  );
}
