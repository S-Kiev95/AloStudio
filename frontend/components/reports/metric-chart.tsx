"use client";

import {
  type CSSProperties,
  type KeyboardEvent,
  type PointerEvent,
  useId,
  useLayoutEffect,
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

import styles from "./metric-chart.module.css";
import { RollingNumber } from "./rolling-number";

// Tests use tiny made-up timestamps: they have no weekday nor today.
const YEAR_2000 = 946_684_800;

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
  if (last - picked[picked.length - 1] <= step * 0.75) picked.pop();
  picked.push(last);
  return picked;
}

/** The round number the scale ends at: 110 goes up to 120, not to 200. */
function niceTop(peak: number): number {
  if (peak <= 0) return 1;
  const order = 10 ** Math.floor(Math.log10(peak));
  const step = [1, 1.2, 1.6, 2, 2.4, 3, 4, 5, 6, 8, 10].find((s) => s * order >= peak - 1e-9);
  return Number(((step ?? 10) * order).toPrecision(3));
}

type Curve = { d: string; at: (step: number) => number };

/**
 * A smooth line through ``ys``, one per ``step`` from ``x0``, that never goes
 * past its points: a day with 5 doesn't look like 6. ``move`` is how the path
 * starts, "L" to go on from another one.
 */
function curve(ys: number[], x0: number, step: number, move = "M"): Curve {
  const last = ys.length - 1;
  const tangent = ys.map((v, i) => {
    const left = v - ys[i - 1];
    const right = ys[i + 1] - v;
    if (last === 0) return 0;
    if (i === 0) return right;
    if (i === last) return left;
    return left * right > 0 ? (2 * left * right) / (left + right) : 0;
  });
  const x = (i: number) => x0 + i * step;
  const d = ys
    .map((v, i) =>
      i === 0
        ? `${move}${x(0)} ${v}`
        : `C${x(i - 2 / 3)} ${ys[i - 1] + tangent[i - 1] / 3} ${x(i - 1 / 3)} ${v - tangent[i] / 3} ${x(i)} ${v}`,
    )
    .join("");
  return {
    d,
    at: (f) => {
      if (last < 1) return ys[0];
      const i = Math.max(0, Math.min(Math.floor(f), last - 1));
      const u = Math.max(0, Math.min(1, f - i));
      return (
        ys[i] +
        (ys[i + 1] - ys[i]) * u * u * (3 - 2 * u) +
        u * (1 - u) * ((1 - u) * tangent[i] - u * tangent[i + 1])
      );
    },
  };
}

/**
 * A value per day as a line you run along with the mouse, a finger or the
 * arrow keys: the chosen day's value is the big number on top. Adapted from
 * React Bits' ActivityRibbon.
 *
 * With a ``forecast`` (F18), the days after the last real one follow
 * see-through: the band is where the value falls 8 times out of 10, the
 * dashed line the most likely value.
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
  const gradientId = useId();
  const plotRef = useRef<HTMLDivElement>(null);
  // The chosen day, by date: new data coming in doesn't move it.
  const [picked, setPicked] = useState<number | null>(null);

  // Only the days after the last real one: today stays a real point. A
  // forecast that doesn't follow the real days (a period that ended weeks
  // ago) isn't drawn: it would sit after a gap.
  const future = useMemo(() => {
    if (!forecast?.length || !data.length) return [];
    const last = data[data.length - 1].timestamp;
    const lastDay = localDayKey(last);
    const after = forecast.filter((p) => localDayKey(p.timestamp) > lastDay);
    return after.length && after[0].timestamp - last <= 3 * 86_400 ? after : [];
  }, [forecast, data]);

  const total = data.length + future.length;
  const lastReal = data.length - 1;

  const shape = useMemo(() => {
    if (!data.length) return null;
    const values = data.map((d) => Math.max(0, d.value));
    const top = niceTop(Math.max(...values, ...future.map((p) => p.p90)));
    const y = (v: number) => 100 - (Math.max(0, v) / top) * 100;
    const step = 1000 / Math.max(1, total - 1);
    const x0 = lastReal * step;
    const real = curve(values.map(y), 0, step);
    const from = y(values[lastReal]);
    // They all leave from the last real point: the doubt opens up from there.
    const likely = curve([from, ...future.map((p) => y(p.p50))], x0, step);
    const high = curve([from, ...future.map((p) => y(p.p90))], x0, step);
    const low = curve([...future.map((p) => y(p.p10)).reverse(), from], 1000, -step, "L");
    return {
      top,
      line: total === 1 ? `M0 ${from}H1000` : real.d,
      area: total === 1 ? `M0 ${from}H1000V100H0Z` : `${real.d}V100H0Z`,
      likely: likely.d,
      band: `${high.d}${low.d}Z`,
      yAt: (f: number) => (f <= lastReal ? real.at(f) : likely.at(f - lastReal)),
    };
  }, [data, future, total, lastReal]);

  const stats = useMemo(() => {
    const today = localDayKey(Date.now() / 1000);
    let max = 0;
    let peakIndex = -1;
    let sum = 0;
    data.forEach((d, i) => {
      sum += d.value;
      if (d.value > 0 && d.value >= max) {
        max = d.value;
        peakIndex = i;
      }
    });
    return {
      max,
      peakIndex,
      avg: data.length ? sum / data.length : 0,
      todayIndex: data.findIndex(
        (d) => d.timestamp >= YEAR_2000 && localDayKey(d.timestamp) === today,
      ),
    };
  }, [data]);

  const timestampAt = (i: number) =>
    i <= lastReal ? data[i].timestamp : future[i - data.length].timestamp;
  const pickedIndex =
    picked === null
      ? -1
      : Array.from({ length: total }, (_, i) => i).findIndex((i) => timestampAt(i) === picked);
  const selected =
    pickedIndex >= 0 ? pickedIndex : stats.todayIndex >= 0 ? stats.todayIndex : lastReal;

  // The point, the hairline and the fill glide along the line. The dates
  // under the chart fade where the chosen one covers them.
  const spot = useRef(selected);
  useLayoutEffect(() => {
    const el = plotRef.current;
    if (!el || !shape) return;
    const stamp = el.querySelector<HTMLElement>("[data-stamp]");
    const ticks = [...el.querySelectorAll<HTMLElement>("[data-tick]")];
    const span = Math.max(1, total - 1);

    function place(i: number) {
      if (!el || !shape) return;
      const f = total > 1 ? i / span : 0.5;
      el.style.setProperty("--x", `${f * 100}%`);
      el.style.setProperty("--y", `${shape.yAt(i)}%`);
      const width = el.clientWidth;
      const half = (stamp?.offsetWidth ?? 0) / 2;
      const x = Math.min(width - 14, Math.max(14, width * f));
      for (const tick of ticks) {
        const left = Number(tick.dataset.tick) * (width - tick.offsetWidth);
        const gap = Math.max(left - x, x - left - tick.offsetWidth) - half;
        tick.style.opacity = String(Math.max(0, Math.min(1, (gap - 4) / 12)));
      }
    }

    const from = Math.min(spot.current, total - 1);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const duration = still ? 0 : Math.min(260, 80 + (Math.abs(from - selected) / span) * 350);
    const begin = performance.now();
    let frame = 0;
    function draw(now: number) {
      const u = duration ? Math.max(0, Math.min(1, (now - begin) / duration)) : 1;
      spot.current = selected + (from - selected) * (1 - u) ** 3;
      place(spot.current);
      if (u < 1 && from !== selected) frame = requestAnimationFrame(draw);
    }
    draw(begin);
    const observer = new ResizeObserver(() => place(spot.current));
    observer.observe(el);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [selected, shape, total]);

  if (!data.length || !shape) {
    return <ChartEmptyState message={t("reports.noData")} />;
  }

  const { max, peakIndex, avg, todayIndex } = stats;
  const allIntegers = data.every((d) => Number.isInteger(d.value));
  // Whole numbers for counts: "~3", not "~2.87".
  const roughly = (v: number) =>
    allIntegers ? formatValue(Math.round(v)) : formatValue(Number(v.toFixed(2)));
  const average = allIntegers && avg < 1 ? formatValue(Number(avg.toFixed(2))) : roughly(avg);
  const mid = shape.top / 2;

  const point = selected <= lastReal ? data[selected] : null;
  const coming = point ? null : future[selected - data.length];
  const value = point ? formatValue(point.value) : `~${roughly(coming?.p50 ?? 0)}`;
  const range = coming
    ? t("reports.forecast.range", { low: roughly(coming.p10), high: roughly(coming.p90) })
    : "";
  const widest = [
    formatValue(max),
    ...(future.length ? [`~${roughly(Math.max(...future.map((p) => p.p50)))}`] : []),
    value,
  ].reduce((a, b) => (b.length > a.length ? b : a));

  // Today isn't over: against a whole day it would always look like a fall.
  const before = point && selected !== todayIndex ? data[selected - 1]?.value : undefined;
  const change =
    point && before && before > 0
      ? ((point.value - before) / before).toLocaleString(INTL_TAGS[locale], {
          style: "percent",
          maximumFractionDigits: 1,
          signDisplay: "exceptZero",
        })
      : "";

  const ts = timestampAt(selected);
  const day =
    ts < YEAR_2000
      ? shortDate(ts, locale)
      : new Date(ts * 1000).toLocaleDateString(INTL_TAGS[locale], {
          weekday: "short",
          day: "numeric",
          month: "short",
        });
  const tags = [
    selected === todayIndex ? t("reports.chart.today") : "",
    selected === peakIndex ? t("reports.chart.peak") : "",
    coming ? t("reports.forecast.label") : "",
  ].filter(Boolean);

  function choose(i: number) {
    setPicked(timestampAt(Math.max(0, Math.min(total - 1, Math.round(i)))));
  }

  function chooseAt(e: PointerEvent<HTMLDivElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    if (box.width) choose(((total - 1) * (e.clientX - box.left)) / box.width);
  }

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    const page = Math.max(1, Math.floor(total / 10));
    const to: Record<string, number> = {
      ArrowLeft: selected - 1,
      ArrowDown: selected - 1,
      ArrowRight: selected + 1,
      ArrowUp: selected + 1,
      PageDown: selected - page,
      PageUp: selected + page,
      Home: 0,
      End: total - 1,
    };
    if (!(e.key in to)) return;
    e.preventDefault();
    choose(to[e.key]);
  }

  return (
    <div className="select-none font-numeric tabular-nums">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div aria-hidden data-readout>
          <div className="flex h-5 items-center gap-1.5 text-xs text-fg-muted">
            <span>{day}</span>
            {tags.map((tag) => (
              <span
                key={tag}
                className="rounded-sm bg-focused px-1.5 py-0.5 text-[10px] font-medium text-lit"
              >
                {tag}
              </span>
            ))}
          </div>
          <div className="flex items-center gap-2 text-fg">
            <RollingNumber text={value} index={selected} measure={widest} />
            {change ? (
              <span className="rounded-md bg-surface-2 px-2 py-0.5 text-xs font-medium text-fg">
                {change}
              </span>
            ) : null}
          </div>
          <p className="h-4 text-[11px] leading-4 text-fg-muted">
            {coming ? range : change ? t("reports.chart.vsPrevious") : ""}
          </p>
        </div>

        {max > 0 || future.length ? (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-muted">
            {peakIndex >= 0 ? (
              <span>
                {t("reports.chart.peak")}:{" "}
                <strong className="font-semibold text-lit">{formatValue(max)}</strong>
                {data[peakIndex].timestamp >= YEAR_2000
                  ? ` (${shortDate(data[peakIndex].timestamp, locale)})`
                  : null}
              </span>
            ) : null}
            <span>
              {t("reports.chart.average")}:{" "}
              <span className="font-medium text-fg">{average}</span>
            </span>
            {future.length ? (
              <span className="inline-flex items-center gap-1.5" title={t("reports.forecast.legend")}>
                <svg width="18" height="10" viewBox="0 0 18 10" fill="none" aria-hidden>
                  <path className={styles.band} d="M0 1H18V9H0Z" />
                  <path className={styles.likely} d="M0 5H18" />
                </svg>
                <span>
                  {t("reports.forecast.next", {
                    days: future.length,
                    count: roughly(future.reduce((s, p) => s + p.p50, 0)),
                  })}
                </span>
              </span>
            ) : null}
          </div>
        ) : null}
      </div>

      <div className={styles.chart}>
        <div
          ref={plotRef}
          role="slider"
          tabIndex={0}
          aria-label={t("reports.chart.byDay")}
          aria-valuemin={0}
          aria-valuemax={total - 1}
          aria-valuenow={selected}
          aria-valuetext={`${day}: ${value}${[range, ...tags].filter(Boolean).map((s) => ` (${s})`).join("")}`}
          className={styles.plot}
          onKeyDown={onKeyDown}
          onPointerMove={(e) => {
            if (e.pointerType === "mouse" || e.currentTarget.hasPointerCapture(e.pointerId)) {
              chooseAt(e);
            }
          }}
          onPointerDown={(e) => {
            if (!e.isPrimary || e.button !== 0) return;
            e.currentTarget.setPointerCapture(e.pointerId);
            chooseAt(e);
          }}
        >
          {[0, 50, 100].map((top) => (
            <span key={top} aria-hidden className={styles.guide} style={{ top: `${top}%` }} />
          ))}
          <svg
            aria-hidden
            className={`${styles.curve} ${styles.fill}`}
            viewBox="0 0 1000 100"
            preserveAspectRatio="none"
          >
            <defs>
              <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="100" gradientUnits="userSpaceOnUse">
                <stop stopColor="var(--primary)" stopOpacity="0.38" />
                <stop offset="1" stopColor="var(--primary)" stopOpacity="0.02" />
              </linearGradient>
            </defs>
            <path d={shape.area} fill={`url(#${gradientId})`} />
          </svg>
          <svg
            aria-hidden
            className={styles.curve}
            viewBox="0 0 1000 100"
            preserveAspectRatio="none"
            fill="none"
          >
            {future.length ? (
              <g data-forecast-days={future.length}>
                <path data-band className={styles.band} d={shape.band} />
                <path className={styles.likely} d={shape.likely} />
              </g>
            ) : null}
            <path data-real className={styles.real} d={shape.line} />
          </svg>
          <div aria-hidden className={styles.hairline} />
          <div aria-hidden className={styles.point} data-forecast={coming ? "" : undefined} />
          <div aria-hidden data-axis>
            {pickAxisIndices(total).map((i) => {
              // Each date under its own point; the ends stay inside.
              const at = total === 1 ? 0.5 : i / (total - 1);
              return (
                <span
                  key={timestampAt(i)}
                  data-tick={at}
                  className={styles.tick}
                  style={{ left: `${at * 100}%`, transform: `translateX(-${at * 100}%)` } as CSSProperties}
                >
                  {shortDate(timestampAt(i), locale)}
                </span>
              );
            })}
          </div>
          <span aria-hidden data-stamp className={styles.stamp}>
            {shortDate(ts, locale)}
          </span>
        </div>
        <div aria-hidden className={styles.scale}>
          <span>{formatValue(shape.top)}</span>
          <span>{allIntegers && !Number.isInteger(mid) ? "" : formatValue(mid)}</span>
          <span>{formatValue(0)}</span>
        </div>
      </div>
    </div>
  );
}
