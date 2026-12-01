"use client";

import { AlertTriangle } from "lucide-react";

import type { SpendProjection as Projection } from "@/lib/api/forecasts";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

/**
 * Where the month's spend is heading (F18 over F6): "at this pace, the
 * month ends at ~X (between L and H)", and whether and when it reaches the
 * cap. Nothing unless the forecast beat repeating the week before.
 */
export function SpendProjection({
  projection,
  money,
  showAccuracy = false,
}: {
  projection: Projection | undefined;
  money: (amount: number) => string;
  /** For a card without a chart, where the forecast note doesn't go. */
  showAccuracy?: boolean;
}) {
  const t = useT();
  const intlTag = useIntlTag();
  if (!projection || projection.status !== "ready" || projection.projected == null) return null;
  const { projected, low = projected, high = projected, cap, cap_day: capDay } = projection;
  const reaches = cap != null && capDay != null;
  const dayLabel = (iso: string) => {
    const [y, m, d] = iso.split("-").map(Number);
    return new Date(y, m - 1, d).toLocaleDateString(intlTag, { day: "numeric", month: "short" });
  };
  const number = (v: number) => v.toLocaleString(intlTag, { maximumFractionDigits: 1 });
  const accuracy = showAccuracy ? projection.accuracy : null;

  return (
    <div
      data-spend-projection=""
      className={cn(
        "space-y-1 rounded-sm border px-3 py-2 text-xs",
        reaches ? "border-danger/40 bg-danger/10 text-fg" : "border-glass bg-surface-2 text-fg-muted",
      )}
    >
      <p>
        {t("reports.forecast.spendProjection", {
          projected: money(projected),
          low: money(low),
          high: money(high),
        })}
      </p>
      {cap != null ? (
        reaches ? (
          <p className="inline-flex items-center gap-1.5 font-medium text-danger">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden />
            {t("reports.forecast.spendCapDay", { cap: money(cap), date: dayLabel(capDay) })}
          </p>
        ) : (
          <p>{t("reports.forecast.spendUnderCap", { cap: money(cap) })}</p>
        )
      ) : null}
      {accuracy ? (
        <p className="text-[11px] text-fg-muted">
          {accuracy.baseline_error != null
            ? t("reports.forecast.accuracy", {
                inBand: accuracy.in_band,
                days: accuracy.days,
                model: number(accuracy.model_error),
                baseline: number(accuracy.baseline_error),
              })
            : t("reports.forecast.accuracyNoBaseline", {
                inBand: accuracy.in_band,
                days: accuracy.days,
                model: number(accuracy.model_error),
              })}
        </p>
      ) : null}
    </div>
  );
}
