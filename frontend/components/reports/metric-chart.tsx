"use client";

import {
  type CSSProperties,
  type KeyboardEvent,
  useCallback,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";

import { ChartEmptyState } from "@/components/ui/chart-primitives";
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
 */
export function MetricChart({
  data,
  formatValue,
}: {
  data: TimeseriesPoint[];
  formatValue: (v: number) => string;
}) {
  const locale = useLocale();
  const t = useT();
  const tipId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const colRefs = useRef<Array<HTMLDivElement | null>>([]);
  const [active, setActive] = useState<ActiveTip | null>(null);
  const [focusIndex, setFocusIndex] = useState<number | null>(null);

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
    return {
      rawMax,
      scaleMax: rawMax > 0 ? rawMax : 1,
      avg,
      peakIndex,
      todayIndex,
      axisIndices: pickAxisIndices(data.length),
    };
  }, [data]);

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
  const dense = data.length > 35;
  const medium = data.length > 12 && !dense;
  const allIntegers = data.every((d) => Number.isInteger(d.value));
  const midVal =
    rawMax > 0
      ? allIntegers && rawMax >= 2
        ? Math.round(rawMax / 2)
        : Number((rawMax / 2).toFixed(2))
      : 0;
  const avgFormatted =
    allIntegers && avg >= 1
      ? formatValue(Math.round(avg))
      : formatValue(Number(avg.toFixed(2)));

  const defaultTabStop =
    focusIndex !== null && focusIndex < data.length
      ? focusIndex
      : todayIndex >= 0
        ? todayIndex
        : peakIndex >= 0
          ? peakIndex
          : data.length - 1;

  function handleKeyDown(e: KeyboardEvent<HTMLDivElement>, index: number) {
    let next = index;
    if (e.key === "ArrowRight") next = Math.min(data.length - 1, index + 1);
    else if (e.key === "ArrowLeft") next = Math.max(0, index - 1);
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = data.length - 1;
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

  const activePoint = active ? data[active.index] : null;

  return (
    <div ref={rootRef} className="relative select-none">
      {/* Compact summary legend for non-zero series */}
      {rawMax > 0 ? (
        <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-muted">
          {peakIndex >= 0 ? (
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
        </div>
      ) : null}

      <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2.5">
        {/* Y-axis scale */}
        <div
          aria-hidden
          className="flex h-48 flex-col justify-between py-0.5 text-right font-numeric text-[11px] leading-none tabular-nums text-fg-muted"
        >
          <span>{rawMax > 0 ? formatValue(rawMax) : formatValue(0)}</span>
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
                  ref={(el) => {
                    colRefs.current[idx] = el;
                  }}
                  tabIndex={idx === defaultTabStop ? 0 : -1}
                  role="button"
                  aria-label={`${labelDate ? `${labelDate}: ` : ""}${formatValue(d.value)}${isToday ? ` (${t("reports.chart.today")})` : ""}${isPeak ? ` (${t("reports.chart.peak")})` : ""}`}
                  aria-describedby={isActive ? tipId : undefined}
                  data-active={isActive ? "true" : undefined}
                  data-today-col={isToday ? "true" : undefined}
                  onMouseEnter={(e) => showTipAt(idx, e.currentTarget)}
                  onMouseLeave={() => setActive(null)}
                  onFocus={(e) => {
                    setFocusIndex(idx);
                    showTipAt(idx, e.currentTarget);
                  }}
                  onBlur={() => setActive(null)}
                  onKeyDown={(e) => handleKeyDown(e, idx)}
                  className="chart-col group flex min-w-0 flex-1 cursor-pointer flex-col justify-end"
                >
                  {/* Vertical crosshair hairline on active/hover */}
                  <span
                    aria-hidden
                    className={cn(
                      "pointer-events-none absolute inset-y-0 left-1/2 w-px -translate-x-1/2 chart-guide-line transition-opacity",
                      isActive
                        ? "opacity-100"
                        : "opacity-0 group-hover:opacity-100",
                    )}
                  />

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
                    className={cn(
                      "chart-bar relative z-[1] mx-auto w-full",
                      dense
                        ? "chart-bar-compact"
                        : medium
                          ? "max-w-[24px]"
                          : "max-w-[40px]",
                    )}
                    style={barStyle}
                  />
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
              // Under the centre of its own bar: spreading the chosen dates
              // evenly put "26 nov." and "27 nov." side by side.
              const center = ((idx + 0.5) / data.length) * 100;
              const edge =
                idx === 0 ? "0%" : idx === data.length - 1 ? "-100%" : "-50%";
              return (
                <span
                  key={data[idx].timestamp}
                  style={{
                    position: "absolute",
                    left: idx === 0 ? 0 : idx === data.length - 1 ? "100%" : `${center}%`,
                    transform: `translateX(${edge})`,
                  }}
                  className={cn(
                    "whitespace-nowrap",
                    isToday && "font-medium text-lit",
                  )}
                >
                  {shortDate(data[idx].timestamp, locale)}
                </span>
              );
            })}
          </div>
        </div>
      </div>

      {/* Accessible floating glass tooltip */}
      {active && activePoint ? (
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
              {fullDateLabel(activePoint.timestamp)}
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
          </div>
          <p className="mt-0.5 font-numeric text-sm font-semibold tabular-nums text-fg">
            {formatValue(activePoint.value)}
          </p>
        </div>
      ) : null}
    </div>
  );
}
