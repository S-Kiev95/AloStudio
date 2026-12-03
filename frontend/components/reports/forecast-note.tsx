"use client";

import type { Forecast } from "@/lib/api/forecasts";
import { useIntlTag, useT } from "@/lib/i18n/provider";

/**
 * What goes under a chart with a forecast (F18): how to read the band and
 * how the forecasts of the last month did; or, when there is none to show,
 * why. ``kind`` picks the words: an account's conversations, a social
 * network channel's figures or its spend.
 */
export function ForecastNote({
  forecast,
  shown,
  kind = "conversations",
}: {
  forecast: Forecast | undefined;
  /** Whether the chart drew the forecast. */
  shown: boolean;
  kind?: "conversations" | "channel" | "spend";
}) {
  const t = useT();
  const intlTag = useIntlTag();
  if (!forecast) return null;
  const number = (v: number) => v.toLocaleString(intlTag, { maximumFractionDigits: 1 });

  if (shown) {
    const accuracy = forecast.accuracy;
    return (
      <div className="mt-3 space-y-1 text-[11px] text-fg-muted">
        <p>{t("reports.forecast.legend")}</p>
        {kind === "conversations" ? <p>{t("reports.forecast.counts")}</p> : null}
        {accuracy ? (
          <p data-forecast-accuracy="">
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

  let note: string | null = null;
  switch (forecast.status) {
    case "not_enough_history":
      note = t(
        kind === "channel"
          ? "reports.forecast.notEnoughHistoryChannel"
          : kind === "spend"
            ? "reports.forecast.notEnoughHistorySpend"
            : "reports.forecast.notEnoughHistory",
        { days: Math.max(1, forecast.min_history_days - forecast.history_points) },
      );
      break;
    case "low_volume":
      note = t(
        kind === "channel"
          ? "reports.forecast.lowVolumeChannel"
          : kind === "spend"
            ? "reports.forecast.lowVolumeSpend"
            : "reports.forecast.lowVolume",
      );
      break;
    case "baseline_better":
      note = t("reports.forecast.baselineBetter");
      break;
    case "stale":
      note = t("reports.forecast.stale");
      break;
    case "no_recent_data":
      note = t("reports.forecast.noRecentData");
      break;
    default:
      note = null;
  }
  return note ? <p className="mt-3 text-xs text-fg-muted">{note}</p> : null;
}
