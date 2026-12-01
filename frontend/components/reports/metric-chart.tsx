"use client";

import {
  type CSSProperties,
  type FocusEvent,
  type KeyboardEvent,
  type MouseEvent,
  useCallback,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";

import { ChartEmptyState } from "@/components/ui/chart-primitives";
import type { ForecastPoint } from "@/lib/api/forecasts";
import type { TimeseriesPoint } from "@/lib/api/reports";
import { INTL_TAGS } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";
import { shortDate } from "@/lib/time";
import { cn } from "@/lib/utils";

function isSameLocalDay(unixSeconds: number, ref: Date): boolean {
  // Ignore tiny synthetic test timestamps (< year 2000).
  if (unixSeconds < 946_684_800) return false;
  const d = new Date(unixSeconds * 1000);
  return (
    d.getFullYear() === ref.getFullYear() &&
    d.getMonth() === ref.getMonth() &&
    d.getDate() === ref.getDate()
  );
}

function localDayKey(unixSeconds: number): string {
  const d = new Date(unixSeconds * 1000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function pickAxisIndices(length: number): number[] {
  if (length <= 0) return [];
  if (length <= 5) return Array.from({ length }, (_, i) => i);
  // Evenly spaced dates, as on a ruler: rounding fractions of the range
  // gave 0, 2, 4, 5, 7 for a week, two neighbours glued together.
  const last = length - 1;
  const step = Math.ceil(last / 4);
  const picked: number[] = [];
  for (let i = 0; i < last; i += step) picked.push(i);
  // The last date always shows; it replaces a tick too close to it.
  if (last - picked[picked.length - 1] <= step / 2) picked.pop();
  picked.push(last);
  return picked;
}

type ActiveTip = {
  index: number;
  x: number;
  y: number;
};

/**
 * Dependency-free cobalt-glass bar chart for daily-bucketed series:
 * Y-axis reference scale, dashed glass gridlines, peak & today highlights,
 * keyboard arrow navigation, and an accessible floating tooltip.
 *
 * With a ``forecast`` (F18), the days after the last real one follow as
 * hollow columns: the band is where the value falls 8 times out of 10, the
 * bright line the most likely value.
 */
export function MetricChart({
  data,
  formatValue,
  forecast,
}: {
  data: TimeseriesPoint[];
  formatValue: (v: number) => string;
  forecast?: ForecastPoint[];
}) {
  const locale = useLocale();
  const t = useT();
  const tipId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const colRefs = useRef<Array<HTMLDivElement | null>>([]);
  const [active, setActive] = useState<ActiveTip | null>(null);
  const [focusIndex, setFocusIndex] = useState<number | null>(null);

  // Only the days after the last real one: today stays a real bar. A
  // forecast that doesn't follow the real days (a period that ended weeks
  // ago) isn't drawn: it would sit after a gap.
  const future = useMemo(() => {
    if (!forecast?.length || !data.length) return [];
    const last = data[data.length - 1].timestamp;
    const lastDay = localDayKey(last);
    const after = forecast.filter((p) => localDayKey(p.timestamp) > lastDay);
    return after.length && after[0].timestamp - last <= 3 * 86_400 ? after : [];
  }, [forecast, data]);

  const stats = useMemo(() => {
    if (!data.length) {
      return {
        rawMax: 0,
        scaleMax: 1,
        avg: 0,
        peakIndex: -1,
        todayIndex: -1,
        axisIndices: [] as number[],
      };
    }
    const now = new Date();
    let rawMax = 0;
    let peakIndex = -1;
    let todayIndex = -1;
    let sum = 0;

    data.forEach((d, idx) => {
      sum += d.value;
      if (d.value > rawMax || (d.value === rawMax && d.value > 0)) {
        rawMax = d.value;
        peakIndex = idx;
      }
      if (isSameLocalDay(d.timestamp, now)) {
        todayIndex = idx;
      }
    });

    const avg = sum / data.length;
    const forecastMax = future.reduce((m, p) => Math.max(m, p.p90), 0);
    const top = Math.max(rawMax, forecastMax);
    return {
      rawMax,
      scaleMax: top > 0 ? top : 1,
      avg,
      peakIndex,
      todayIndex,
      axisIndices: pickAxisIndices(data.length + future.length),
    };
  }, [data, future]);

  const showTipAt = useCallback((index: number, el: HTMLElement | null) => {
    if (!el) return;
    const rootRect = rootRef.current?.getBoundingClientRect();
    const colRect = el.getBoundingClientRect();
    const barEl = el.querySelector<HTMLElement>("[data-bar]");
    const barRect = barEl ? barEl.getBoundingClientRect() : colRect;
    const anchorTop = barRect.height > 2 ? barRect.top : colRect.bottom - 6;
    const relX = (rootRect ? colRect.left - rootRect.left : colRect.left) + colRect.width / 2;
    const relY = rootRect ? anchorTop - rootRect.top : anchorTop;
    const rootW = rootRect?.width || 320;
    const clampedX = Math.max(56, Math.min(Math.max(56, rootW - 56), relX));
    setActive({
      index,
      x: clampedX,
      y: relY,
    });
  }, []);

  if (!data.length) {
    return <ChartEmptyState message={t("reports.noData")} />;
  }

  const { rawMax, scaleMax, avg, peakIndex, todayIndex, axisIndices } = stats;
  const total = data.length + future.length;
  const dense = total > 35;
  const medium = total > 12 && !dense;
  const allIntegers = data.every((d) => Number.isInteger(d.value));
  const topVal = scaleMax > 1 || rawMax > 0 ? scaleMax : 0;
  const midVal =
    topVal > 0
      ? allIntegers && topVal >= 2
        ? Math.round(topVal / 2)
        : Number((topVal / 2).toFixed(2))
      : 0;
  const avgFormatted =
    allIntegers && avg >= 1
      ? formatValue(Math.round(avg))
      : formatValue(Number(avg.toFixed(2)));
  // Whole numbers for counts: "~3", not "~2.87".
  const roughly = (v: number) =>
    allIntegers ? formatValue(Math.round(v)) : formatValue(Number(v.toFixed(2)));
  const futureSum = future.reduce((s, p) => s + p.p50, 0);

  const timestampAt = (idx: number) =>
    idx < data.length ? data[idx].timestamp : future[idx - data.length].timestamp;

  const defaultTabStop =
    focusIndex !== null && focusIndex < total
      ? focusIndex
      : todayIndex >= 0
        ? todayIndex
        : peakIndex >= 0
          ? peakIndex
          : data.length - 1;

  function handleKeyDown(e: KeyboardEvent<HTMLDivElement>, index: number) {
    let next = index;
    if (e.key === "ArrowRight") next = Math.min(total - 1, index + 1);
    else if (e.key === "ArrowLeft") next = Math.max(0, index - 1);
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = total - 1;
    else if (e.key === "Escape") {
      setActive(null);
      return;
    } else {
      return;
    }
    e.preventDefault();
    setFocusIndex(next);
    const target = colRefs.current[next];
    target?.focus();
    showTipAt(next, target ?? null);
  }

  const fullDateLabel = (ts: number) => {
    if (!ts) return "";
    if (ts < 946_684_800) return shortDate(ts, locale);
    return new Date(ts * 1000).toLocaleDateString(INTL_TAGS[locale], {
      weekday: "short",
      day: "numeric",
      month: "short",
    });
  };

  const forecastRange = (p: ForecastPoint) =>
    t("reports.forecast.range", { low: roughly(p.p10), high: roughly(p.p90) });

  const activePoint = active && active.index < data.length ? data[active.index] : null;
  const activeForecast =
    active && active.index >= data.length ? future[active.index - data.length] : null;

  const colProps = (idx: number) => ({
    ref: (el: HTMLDivElement | null) => {
      colRefs.current[idx] = el;
    },
    tabIndex: idx === defaultTabStop ? 0 : -1,
    role: "button" as const,
    "aria-describedby": active?.index === idx ? tipId : undefined,
    "data-active": active?.index === idx ? "true" : undefined,
    onMouseEnter: (e: MouseEvent<HTMLDivElement>) => showTipAt(idx, e.currentTarget),
    onMouseLeave: () => setActive(null),
    onFocus: (e: FocusEvent<HTMLDivElement>) => {
      setFocusIndex(idx);
      showTipAt(idx, e.currentTarget);
    },
    onBlur: () => setActive(null),
    onKeyDown: (e: KeyboardEvent<HTMLDivElement>) => handleKeyDown(e, idx),
  });

  const crosshair = (isActive: boolean) => (
    <span
      aria-hidden
      className={cn(
        "pointer-events-none absolute inset-y-0 left-1/2 w-px -translate-x-1/2 chart-guide-line transition-opacity",
        isActive ? "opacity-100" : "opacity-0 group-hover:opacity-100",
      )}
    />
  );

  const barWidth = dense ? "chart-bar-compact" : medium ? "max-w-[24px]" : "max-w-[40px]";

  return (
    <div ref={rootRef} className="relative select-none">
      {/* Compact summary legend for non-zero series */}
      {rawMax > 0 || future.length ? (
        <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-muted">
          {rawMax > 0 && peakIndex >= 0 ? (
            <span className="inline-flex items-center gap-1.5">
              <span
                aria-hidden
                className="h-2 w-2 rounded-full bg-neon shadow-[0_0_8px_var(--neon-halo)]"
              />
              <span>{t("reports.chart.peak")}:</span>
              <strong className="font-numeric font-semibold tabular-nums text-lit">
                {formatValue(rawMax)}
              </strong>
              {data[peakIndex].timestamp >= 946_684_800 ? (
                <span>({shortDate(data[peakIndex].timestamp, locale)})</span>
              ) : null}
            </span>
          ) : null}

          <span className="inline-flex items-center gap-1.5">
            <span
              aria-hidden
              className="h-1.5 w-1.5 rounded-full bg-fg-muted opacity-70"
            />
            <span>{t("reports.chart.average")}:</span>
            <span className="font-numeric font-medium tabular-nums text-fg">
              {avgFormatted}
            </span>
          </span>

          {todayIndex >= 0 ? (
            <span className="inline-flex items-center gap-1.5">
              <span
                aria-hidden
                className="h-2 w-2 rounded-full border border-neon bg-focused"
              />
              <span>{t("reports.chart.today")}:</span>
              <span className="font-numeric font-medium tabular-nums text-fg">
                {formatValue(data[todayIndex].value)}
              </span>
            </span>
          ) : null}

          {future.length ? (
            <span
              className="inline-flex items-center gap-1.5"
              title={t("reports.forecast.legend")}
            >
              <span aria-hidden className="chart-forecast-swatch h-2.5 w-2.5 rounded-[3px]" />
              <span>
                {t("reports.forecast.next", {
                  days: future.length,
                  count: roughly(futureSum),
                })}
              </span>
            </span>
          ) : null}
        </div>
      ) : null}

      <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2.5">
        {/* Y-axis scale */}
        <div
          aria-hidden
          className="flex h-48 flex-col justify-between py-0.5 text-right font-numeric text-[11px] leading-none tabular-nums text-fg-muted"
        >
          <span>
            {future.length
              ? roughly(scaleMax)
              : rawMax > 0
                ? formatValue(rawMax)
                : formatValue(0)}
          </span>
          <span>{midVal > 0 ? formatValue(midVal) : ""}</span>
          <span>0</span>
        </div>

        {/* Plot stage — NO `items-end` on `[data-chart-row]` so columns stretch
            to `h-48` and percentage bar heights resolve properly. */}
        <div className="relative min-w-0">
          <div aria-hidden className="pointer-events-none absolute inset-0">
            <div className="absolute inset-x-0 top-0 chart-grid-line" />
            <div className="absolute inset-x-0 top-1/4 chart-grid-line opacity-45" />
            <div className="absolute inset-x-0 top-1/2 chart-grid-line" />
            <div className="absolute inset-x-0 top-3/4 chart-grid-line opacity-45" />
          </div>

          <div
            data-chart-row
            className={cn(
              "relative z-[1] flex h-48 chart-baseline",
              dense ? "gap-[2px]" : medium ? "gap-1" : "gap-1.5 sm:gap-2.5",
            )}
          >
            {data.map((d, idx) => {
              const pct = (d.value / scaleMax) * 100;
              const isPeak = rawMax > 0 && idx === peakIndex;
              const isToday = idx === todayIndex;
              const isActive = active?.index === idx;
              const labelDate = fullDateLabel(d.timestamp);
              const barStyle: CSSProperties = {
                height: `${d.value > 0 ? Math.max(pct, 2) : 0}%`,
                "--bar-delay": `${Math.min(idx * 18, 180)}ms`,
              } as CSSProperties;

              return (
                <div
                  key={d.timestamp}
                  {...colProps(idx)}
                  aria-label={`${labelDate ? `${labelDate}: ` : ""}${formatValue(d.value)}${isToday ? ` (${t("reports.chart.today")})` : ""}${isPeak ? ` (${t("reports.chart.peak")})` : ""}`}
                  data-today-col={isToday ? "true" : undefined}
                  className="chart-col group flex min-w-0 flex-1 cursor-pointer flex-col justify-end"
                >
                  {/* Vertical crosshair hairline on active/hover */}
                  {crosshair(isActive)}

                  {/* Zero-day quiet glass slot so empty days read as unlit tubes */}
                  {d.value === 0 ? (
                    <span
                      aria-hidden
                      className={cn(
                        "mx-auto mb-[1px] h-[2px] w-full rounded-full chart-track",
                        dense ? "" : medium ? "max-w-[24px]" : "max-w-[40px]",
                      )}
                    />
                  ) : null}

                  <div
                    data-bar
                    data-peak={isPeak ? "true" : undefined}
                    data-today={isToday ? "true" : undefined}
                    className={cn("chart-bar relative z-[1] mx-auto w-full", barWidth)}
                    style={barStyle}
                  />
                </div>
              );
            })}

            {future.map((p, j) => {
              const idx = data.length + j;
              const low = (p.p10 / scaleMax) * 100;
              const high = (p.p90 / scaleMax) * 100;
              const mid = (p.p50 / scaleMax) * 100;
              const isActive = active?.index === idx;
              return (
                <div
                  key={`f-${p.timestamp}`}
                  {...colProps(idx)}
                  aria-label={`${fullDateLabel(p.timestamp)}: ${t("reports.forecast.label")} ~${roughly(p.p50)} (${forecastRange(p)})`}
                  data-forecast-col=""
                  data-forecast-first={j === 0 ? "true" : undefined}
                  className="chart-col group relative flex min-w-0 flex-1 cursor-pointer flex-col justify-end"
                >
                  {crosshair(isActive)}
                  <div aria-hidden className={cn("relative mx-auto h-full w-full", barWidth)}>
                    <div
                      data-bar
                      className="chart-forecast-band absolute inset-x-0"
                      style={{
                        bottom: `${low}%`,
                        height: `${Math.max(high - low, 2)}%`,
                      }}
                    />
                    <div
                      className="chart-forecast-median absolute inset-x-0"
                      style={{ bottom: `calc(${mid}% - 1px)` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          {/* X-axis labels */}
          <div
            data-axis
            className="relative mt-2 h-4 font-numeric text-[11px] tabular-nums text-fg-muted"
          >
            {axisIndices.map((idx) => {
              const isToday = idx === todayIndex;
              const isForecast = idx >= data.length;
              // Under the centre of its own bar: spreading the chosen dates
              // evenly put "26 nov." and "27 nov." side by side.
              const center = ((idx + 0.5) / total) * 100;
              const edge = idx === 0 ? "0%" : idx === total - 1 ? "-100%" : "-50%";
              return (
                <span
                  key={timestampAt(idx)}
                  style={{
                    position: "absolute",
                    left: idx === 0 ? 0 : idx === total - 1 ? "100%" : `${center}%`,
                    transform: `translateX(${edge})`,
                  }}
                  className={cn(
                    "whitespace-nowrap",
                    isToday && "font-medium text-lit",
                    isForecast && "opacity-70",
                  )}
                >
                  {shortDate(timestampAt(idx), locale)}
                </span>
              );
            })}
          </div>
        </div>
      </div>

      {/* Accessible floating glass tooltip */}
      {active && (activePoint || activeForecast) ? (
        <div
          id={tipId}
          role="tooltip"
          style={{
            position: "absolute",
            left: active.x,
            top: active.y - 8,
            transform: "translate(-50%, -100%)",
            pointerEvents: "none",
          }}
          className="glass-dialog z-50 whitespace-nowrap rounded-md px-3 py-1.5 text-xs"
        >
          <div className="flex items-center gap-1.5 text-fg-muted">
            <span className="font-numeric tabular-nums">
              {fullDateLabel(timestampAt(active.index))}
            </span>
            {active.index === todayIndex ? (
              <span className="rounded-sm bg-focused px-1.5 py-0.5 text-[10px] font-medium text-lit">
                {t("reports.chart.today")}
              </span>
            ) : null}
            {rawMax > 0 && active.index === peakIndex ? (
              <span className="rounded-sm bg-focused px-1.5 py-0.5 text-[10px] font-medium text-lit">
                {t("reports.chart.peak")}
              </span>
            ) : null}
            {activeForecast ? (
              <span className="rounded-sm bg-focused px-1.5 py-0.5 text-[10px] font-medium text-lit">
                {t("reports.forecast.label")}
              </span>
            ) : null}
          </div>
          {activePoint ? (
            <p className="mt-0.5 font-numeric text-sm font-semibold tabular-nums text-fg">
              {formatValue(activePoint.value)}
            </p>
          ) : activeForecast ? (
            <>
              <p className="mt-0.5 font-numeric text-sm font-semibold tabular-nums text-fg">
                ~{roughly(activeForecast.p50)}
              </p>
              <p className="font-numeric text-[11px] tabular-nums text-fg-muted">
                {forecastRange(activeForecast)}
              </p>
            </>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
