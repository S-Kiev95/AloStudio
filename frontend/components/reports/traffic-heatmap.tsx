"use client";

import {
  type KeyboardEvent,
  useCallback,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";

import { ChartEmptyState } from "@/components/ui/chart-primitives";
import type { TrafficRow } from "@/lib/api/reports";
import { useT } from "@/lib/i18n/provider";
import type { Translate } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

const HOURS = Array.from({ length: 24 }, (_, h) => h);

function shortDate(iso: string): string {
  // "2026-07-01" → "01/07"
  const [, m, d] = iso.split("-");
  return `${d}/${m}`;
}

function hourLabel(h: number): string {
  return `${String(h).padStart(2, "0")}:00`;
}

function countLabel(count: number, t: Translate): string {
  if (count === 0) return t("reports.heatmap.none");
  return count === 1
    ? t("reports.heatmap.one")
    : t("reports.heatmap.many", { count });
}

function intensityLevel(count: number, max: number): "0" | "1" | "2" | "3" | "4" {
  if (count <= 0 || max <= 0) return "0";
  const bucket = Math.min(4, Math.max(1, Math.ceil((count / max) * 4)));
  return String(bucket) as "1" | "2" | "3" | "4";
}

type Hovered = { x: number; y: number; when: string; count: number; isPeak: boolean };

/**
 * Conversations-created heatmap: rows are hours 0–23, columns are the dates
 * in range. Uses a 5-step cobalt glass scale with peak illumination, legend,
 * keyboard 2D arrow navigation, and a shared floating glass tooltip.
 *
 * ``describe`` words a cell's value (the forecast's "~3.4 conversations"
 * instead of a count) and ``dateLabel`` its column (a weekday, say).
 */
export function TrafficHeatmap({
  data,
  describe,
  dateLabel = shortDate,
}: {
  data: TrafficRow[];
  describe?: (value: number) => string;
  dateLabel?: (iso: string) => string;
}) {
  const t = useT();
  const label = (value: number) => (describe ? describe(value) : countLabel(value, t));
  const tipId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const cellRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const [hovered, setHovered] = useState<Hovered | null>(null);
  const [focusedCell, setFocusedCell] = useState<{ col: number; hour: number } | null>(
    null,
  );

  const summary = useMemo(() => {
    let rawMax = 0;
    let peakCol = 0;
    let peakHour = 9;
    data.forEach((row, colIdx) => {
      for (let h = 0; h < 24; h++) {
        const c = row.hours[h] ?? 0;
        if (c > rawMax) {
          rawMax = c;
          peakCol = colIdx;
          peakHour = h;
        }
      }
    });
    return { rawMax, peakCol, peakHour };
  }, [data]);

  const showAt = useCallback(
    (el: HTMLElement | null, when: string, count: number, isPeak: boolean) => {
      if (!el) return;
      const r = el.getBoundingClientRect();
      const rootRect = rootRef.current?.getBoundingClientRect();
      const relX = (rootRect ? r.left - rootRect.left : r.left) + r.width / 2;
      const relY = rootRect ? r.top - rootRect.top : r.top;
      const rootW = rootRect?.width || 320;
      const clampedX = Math.max(72, Math.min(Math.max(72, rootW - 72), relX));
      setHovered({
        x: clampedX,
        y: relY,
        when,
        count,
        isPeak,
      });
    },
    [],
  );

  const hide = useCallback(() => setHovered(null), []);

  if (data.length === 0) {
    return <ChartEmptyState compact message={t("reports.heatmap.empty")} />;
  }

  const { rawMax, peakCol, peakHour } = summary;
  const scaleMax = Math.max(1, rawMax);
  const colCount = data.length;
  const headerStep = colCount <= 12 ? 1 : Math.ceil(colCount / 8);

  const activeFocus =
    focusedCell && focusedCell.col < colCount
      ? focusedCell
      : { col: peakCol, hour: peakHour };

  function handleCellKey(
    e: KeyboardEvent<HTMLDivElement>,
    colIdx: number,
    hour: number,
  ) {
    let nextCol = colIdx;
    let nextHour = hour;
    if (e.key === "ArrowRight") nextCol = Math.min(colCount - 1, colIdx + 1);
    else if (e.key === "ArrowLeft") nextCol = Math.max(0, colIdx - 1);
    else if (e.key === "ArrowDown") nextHour = Math.min(23, hour + 1);
    else if (e.key === "ArrowUp") nextHour = Math.max(0, hour - 1);
    else if (e.key === "Escape") {
      hide();
      return;
    } else {
      return;
    }
    e.preventDefault();
    setFocusedCell({ col: nextCol, hour: nextHour });
    const key = `${nextCol}:${nextHour}`;
    const el = cellRefs.current.get(key) ?? null;
    el?.focus();
    const row = data[nextCol];
    if (row) {
      const c = row.hours[nextHour] ?? 0;
      showAt(
        el,
        `${dateLabel(row.date)} ${hourLabel(nextHour)}`,
        c,
        rawMax > 0 && c === rawMax,
      );
    }
  }

  const peakWhen =
    rawMax > 0
      ? `${dateLabel(data[peakCol].date)} ${hourLabel(peakHour)}`
      : null;

  return (
    <div ref={rootRef} className="relative space-y-3 select-none">
      {/* Summary & 5-tier cobalt glass legend */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-fg-muted">
        {peakWhen ? (
          <span className="inline-flex items-center gap-1.5">
            <span
              aria-hidden
              className="h-2 w-2 rounded-full bg-neon shadow-[0_0_8px_var(--neon-halo)]"
            />
            <span>{t("reports.heatmap.peakHour")}:</span>
            <strong className="font-numeric font-medium tabular-nums text-lit">
              {peakWhen}
            </strong>
            <span>· {label(rawMax)}</span>
          </span>
        ) : (
          <span />
        )}

        <div aria-hidden className="inline-flex items-center gap-1.5 text-[11px]">
          <span>{t("reports.heatmap.less")}</span>
          {(["0", "1", "2", "3", "4"] as const).map((lvl) => (
            <span
              key={lvl}
              data-level={lvl}
              className="heatmap-cell inline-block h-3 w-3"
            />
          ))}
          <span>{t("reports.heatmap.more")}</span>
        </div>
      </div>

      <div className="w-0 min-w-full overflow-x-auto pb-1">
        <table
          className={cn(
            "w-full table-fixed border-separate border-spacing-[2px] text-xs sm:border-spacing-[3px]",
            colCount > 45 && "min-w-[460px]",
          )}
        >
          <thead>
            <tr>
              <th className="w-10 p-0.5 sm:w-12" aria-hidden />
              {data.map((row, colIdx) => {
                const showLabel =
                  colIdx === 0 ||
                  colIdx === colCount - 1 ||
                  (colIdx % headerStep === 0 &&
                    colIdx <= colCount - Math.max(2, Math.floor(headerStep * 0.7)));
                const dayText = dateLabel(row.date);
                return (
                  <th
                    key={row.date}
                    scope="col"
                    aria-label={showLabel ? undefined : dayText}
                    className="p-0.5 text-center font-numeric text-[10px] font-normal normal-case tracking-normal tabular-nums text-fg-muted"
                  >
                    {showLabel ? (
                      <span className="inline-block whitespace-nowrap">{dayText}</span>
                    ) : null}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {HOURS.map((h) => {
              const showHourText = h % 2 === 0;
              return (
                <tr key={h}>
                  <th
                    scope="row"
                    className="w-10 pr-1.5 text-right font-numeric text-[10px] font-normal leading-none tabular-nums text-fg-muted sm:w-12 sm:pr-2"
                  >
                    <span className={showHourText ? undefined : "opacity-45"}>
                      {hourLabel(h)}
                    </span>
                  </th>
                  {data.map((row, colIdx) => {
                    const count = row.hours[h] ?? 0;
                    const when = `${dateLabel(row.date)} ${hourLabel(h)}`;
                    const level = intensityLevel(count, scaleMax);
                    const isPeak = rawMax > 0 && count === rawMax;
                    const isTabStop =
                      activeFocus.col === colIdx && activeFocus.hour === h;
                    const cellKey = `${colIdx}:${h}`;

                    return (
                      <td key={row.date} className="p-0">
                        <div
                          ref={(el) => {
                            if (el) cellRefs.current.set(cellKey, el);
                            else cellRefs.current.delete(cellKey);
                          }}
                          tabIndex={isTabStop ? 0 : -1}
                          aria-label={`${when} — ${label(count)}`}
                          aria-describedby={
                            hovered?.when === when ? tipId : undefined
                          }
                          data-level={level}
                          data-peak={isPeak ? "true" : undefined}
                          onMouseEnter={(e) =>
                            showAt(e.currentTarget, when, count, isPeak)
                          }
                          onMouseLeave={hide}
                          onFocus={(e) => {
                            setFocusedCell({ col: colIdx, hour: h });
                            showAt(e.currentTarget, when, count, isPeak);
                          }}
                          onBlur={hide}
                          onKeyDown={(e) => handleCellKey(e, colIdx, h)}
                          className="heatmap-cell h-4 w-full cursor-pointer"
                        />
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {hovered ? (
        <div
          id={tipId}
          role="tooltip"
          style={{
            position: "absolute",
            left: hovered.x,
            top: hovered.y - 8,
            transform: "translate(-50%, -100%)",
            pointerEvents: "none",
          }}
          className="glass-dialog z-50 whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs"
        >
          <div className="flex items-center gap-1.5 text-fg-muted">
            <span className="font-numeric tabular-nums">{hovered.when}</span>
            {hovered.isPeak ? (
              <span className="rounded-sm bg-focused px-1.5 py-0.5 text-[10px] font-medium text-lit">
                {t("reports.heatmap.peakHour")}
              </span>
            ) : null}
          </div>
          <p className="mt-0.5 font-semibold text-fg">
            {label(hovered.count)}
          </p>
        </div>
      ) : null}
    </div>
  );
}
