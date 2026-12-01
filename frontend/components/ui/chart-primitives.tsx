"use client";

import { ArrowDown, ArrowUp, Minus } from "lucide-react";
import {
  type CSSProperties,
  type ReactNode,
  useCallback,
  useId,
  useRef,
  useState,
} from "react";

import { Card } from "@/components/ui/card";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

export type BarTone = "cobalt" | "muted" | "ok" | "warn" | "danger";

/**
 * Period-over-period percentage badge (`↑ 47% vs. período previo`, `— sin cambios`,
 * or a recessed dashed badge for `sin período previo` so it never looks orphaned).
 */
export function DeltaBadge({
  pct,
  lowerIsBetter = false,
  className,
}: {
  pct: number | null;
  lowerIsBetter?: boolean;
  className?: string;
}) {
  const t = useT();

  if (pct === null || !Number.isFinite(pct)) {
    return (
      <div className={cn("mt-2 flex items-center", className)}>
        <span className="delta-pill delta-pill-empty">
          <span aria-hidden className="inline-block h-1 w-1 rounded-full bg-fg-muted" />
          <span>{t("reports.cards.noPrevious")}</span>
        </span>
      </div>
    );
  }

  const rounded = Math.round(pct);
  if (rounded === 0) {
    return (
      <div className={cn("mt-2 flex items-center gap-1.5", className)}>
        <span className="delta-pill delta-pill-neutral">
          <Minus className="h-3 w-3 shrink-0" aria-hidden />
          <span>{t("reports.cards.noChange")}</span>
        </span>
      </div>
    );
  }

  const up = pct > 0;
  const good = lowerIsBetter ? !up : up;
  const Icon = up ? ArrowUp : ArrowDown;

  return (
    <div className={cn("mt-2 flex flex-wrap items-center gap-1.5 text-xs", className)}>
      <span
        className={cn(
          "delta-pill font-numeric tabular-nums",
          good ? "delta-pill-good" : "delta-pill-bad",
        )}
      >
        <Icon className="h-3 w-3 shrink-0" aria-hidden />
        <span>{Math.abs(rounded)}%</span>
      </span>
      <span className="text-[11px] text-fg-muted">{t("reports.cards.vsPrevious")}</span>
    </div>
  );
}

/**
 * Signed count variation badge (e.g. `+135` followers) sharing the same pill geometry.
 */
export function SignedDeltaBadge({ delta }: { delta: number | null }) {
  const intlTag = useIntlTag();
  if (delta === null || !Number.isFinite(delta)) return null;
  if (delta === 0) {
    return (
      <span className="delta-pill delta-pill-neutral font-numeric tabular-nums">
        0
      </span>
    );
  }
  const up = delta > 0;
  const Icon = up ? ArrowUp : ArrowDown;
  return (
    <span
      className={cn(
        "delta-pill font-numeric tabular-nums",
        up ? "delta-pill-good" : "delta-pill-bad",
      )}
    >
      <Icon className="h-3 w-3 shrink-0" aria-hidden />
      {up ? `+${delta.toLocaleString(intlTag)}` : delta.toLocaleString(intlTag)}
    </span>
  );
}

/**
 * Unified KPI card for metrics, rates, and live snapshots across Overview,
 * Reports, Inbox, Publications, CSAT, Costs, and Campaigns.
 */
export function KpiCard({
  label,
  value,
  loading = false,
  meterPercent,
  meterTone = "cobalt",
  footer,
  testId,
  className,
}: {
  label: string;
  value: string;
  loading?: boolean;
  /** Optional 0..100 visual bar for rate/ratio KPIs (e.g. resolution rate, CSAT). */
  meterPercent?: number | null;
  meterTone?: BarTone;
  footer?: ReactNode;
  testId?: string;
  className?: string;
}) {
  const isEmptyDash = !loading && value === "—";
  const clampedMeter =
    typeof meterPercent === "number" && Number.isFinite(meterPercent)
      ? Math.max(0, Math.min(100, meterPercent))
      : null;

  return (
    <Card
      data-testid={testId}
      className={cn("flex flex-col justify-between p-4", className)}
    >
      <div>
        <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-fg-muted">
          {label}
        </p>
        {loading ? (
          <div
            aria-label={label}
            className="mt-2 h-7 w-20 animate-pulse rounded-sm chart-track"
          />
        ) : (
          <p
            className={cn(
              "mt-1.5 font-numeric text-2xl font-semibold leading-tight tabular-nums",
              isEmptyDash ? "text-fg-muted" : "text-fg",
            )}
          >
            {value}
          </p>
        )}
      </div>

      {clampedMeter !== null && !loading ? (
        <div className="mt-3">
          <div className="chart-track h-1.5 overflow-hidden rounded-pill" aria-hidden>
            <div
              data-tone={meterTone}
              className="chart-hbar h-full rounded-pill"
              style={{
                width: `${clampedMeter > 0 ? Math.max(clampedMeter, 3) : 0}%`,
              }}
            />
          </div>
        </div>
      ) : null}

      {footer ? <div>{footer}</div> : null}
    </Card>
  );
}

export type HorizontalBarItem = {
  key: string;
  label: ReactNode;
  meta: ReactNode;
  /** 0..100 width percentage */
  percent: number;
  /** True when the underlying count/value > 0 so tiny values remain visible (>=2%) */
  nonZero?: boolean;
  tone?: BarTone;
  mutedLabel?: boolean;
  /** Optional plain-text readout shown in a floating tooltip on hover or focus */
  tooltip?: { title: string; detail: string };
};

/**
 * Shared horizontal distribution bars (Closing reasons, Lifecycle stages,
 * Channel insights, Audience splits, CSAT star breakdown).
 */
export function HorizontalBarList({
  items,
  highlightPeak = true,
  compact = false,
  className,
}: {
  items: HorizontalBarItem[];
  highlightPeak?: boolean;
  compact?: boolean;
  className?: string;
}) {
  const tipId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState<{
    key: string;
    x: number;
    y: number;
    title: string;
    detail: string;
  } | null>(null);

  const maxPct = Math.max(
    0,
    ...items
      .filter((it) => (it.tone ?? "cobalt") === "cobalt")
      .map((it) => it.percent),
  );

  const openTip = useCallback(
    (el: HTMLElement, item: HorizontalBarItem) => {
      if (!item.tooltip) return;
      const r = el.getBoundingClientRect();
      const rootRect = rootRef.current?.getBoundingClientRect();
      const relLeft = rootRect ? r.left - rootRect.left : r.left;
      const relTop = rootRect ? r.top - rootRect.top : r.top;
      const rootW = rootRect?.width || 320;
      const rawX = relLeft + Math.min(r.width * 0.45, 160);
      setActive({
        key: item.key,
        x: Math.max(64, Math.min(Math.max(64, rootW - 64), rawX)),
        y: relTop,
        title: item.tooltip.title,
        detail: item.tooltip.detail,
      });
    },
    [],
  );

  return (
    <div ref={rootRef} className={cn("relative", className)}>
      <ul className={cn(compact ? "space-y-2" : "space-y-2.5")}>
        {items.map((item, index) => {
          const tone = item.tone ?? "cobalt";
          const hasValue = item.nonZero ?? item.percent > 0;
          const widthPct = hasValue
            ? Math.min(100, Math.max(item.percent, 2))
            : 0;
          const isPeak =
            highlightPeak &&
            tone === "cobalt" &&
            maxPct > 0 &&
            item.percent === maxPct;
          const delayStyle = {
            "--bar-delay": `${Math.min(index * 35, 180)}ms`,
            width: `${widthPct}%`,
          } as CSSProperties;
          const isTipOpen = active?.key === item.key;

          return (
            <li
              key={item.key}
              tabIndex={item.tooltip ? 0 : undefined}
              aria-describedby={isTipOpen ? tipId : undefined}
              onMouseEnter={
                item.tooltip
                  ? (e) => openTip(e.currentTarget, item)
                  : undefined
              }
              onMouseLeave={item.tooltip ? () => setActive(null) : undefined}
              onFocus={
                item.tooltip
                  ? (e) => openTip(e.currentTarget, item)
                  : undefined
              }
              onBlur={item.tooltip ? () => setActive(null) : undefined}
              className={cn(
                "chart-hbar-row rounded-sm px-1.5 py-1 -mx-1.5 transition-colors",
                "hover:bg-hover-glass focus-visible:bg-hover-glass",
              )}
            >
              <div
                className={cn(
                  "flex items-baseline justify-between gap-3",
                  compact ? "text-xs" : "text-sm",
                )}
              >
                <span
                  className={cn(
                    "min-w-0 truncate",
                    item.mutedLabel
                      ? "text-fg-muted"
                      : isPeak
                        ? "font-medium text-fg"
                        : "text-fg",
                  )}
                >
                  {item.label}
                </span>
                <span
                  className={cn(
                    "shrink-0 font-numeric tabular-nums",
                    compact ? "text-xs" : "text-xs sm:text-sm",
                    isPeak ? "font-medium text-lit" : "text-fg-muted",
                  )}
                >
                  {item.meta}
                </span>
              </div>
              <div
                className={cn(
                  "chart-track mt-1.5 overflow-hidden rounded-pill",
                  compact ? "h-2" : "h-2.5",
                )}
                aria-hidden
              >
                <div
                  data-hbar
                  data-tone={tone}
                  data-peak={isPeak ? "true" : undefined}
                  className="chart-hbar h-full rounded-pill"
                  style={delayStyle}
                />
              </div>
            </li>
          );
        })}
      </ul>

      {active ? (
        <div
          id={tipId}
          role="tooltip"
          style={{
            position: "absolute",
            left: active.x,
            top: active.y - 6,
            transform: "translate(-50%, -100%)",
            pointerEvents: "none",
          }}
          className="glass-dialog z-50 whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs"
        >
          <p className="font-medium text-fg">{active.title}</p>
          <p className="font-numeric tabular-nums text-lit">{active.detail}</p>
        </div>
      ) : null}
    </div>
  );
}

/**
 * Calibrated spend / quota gauge (`progressbar`) with an optional warning
 * threshold tick (80% default on spend caps) and accessible focus/hover readout.
 */
export function UsageMeter({
  percent,
  tone,
  threshold = 80,
  ariaLabel,
  thresholdLabel,
  className,
}: {
  percent: number;
  tone?: "ok" | "warn" | "danger" | "cobalt";
  /** Percentage tick mark shown on the glass track; pass `null` to omit. */
  threshold?: number | null;
  ariaLabel?: string;
  thresholdLabel?: string;
  className?: string;
}) {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
  const resolvedTone =
    tone ?? (clamped >= 100 ? "danger" : clamped >= 80 ? "warn" : "ok");
  const rounded = Math.round(clamped);

  return (
    <div className={cn("space-y-1", className)}>
      <div
        className="chart-track relative h-2.5 overflow-hidden rounded-pill"
        role="progressbar"
        aria-label={ariaLabel}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={rounded}
      >
        <div
          data-meter-fill
          data-tone={resolvedTone}
          className="chart-meter-fill h-full rounded-pill"
          style={{ width: `${clamped > 0 ? Math.max(clamped, 2) : 0}%` }}
        />
        {threshold !== null && threshold > 0 && threshold < 100 ? (
          <span
            aria-hidden
            title={thresholdLabel}
            style={{ left: `${threshold}%` }}
            className="pointer-events-none absolute inset-y-0 w-px bg-border-strong"
          />
        ) : null}
      </div>
    </div>
  );
}

/**
 * Loading skeleton matching the exact geometry of `MetricChart` (grid hairlines
 * + quiet unlit glass columns).
 */
export function ChartSkeleton({ className }: { className?: string }) {
  const heights = [38, 62, 48, 84, 56, 72, 44];
  return (
    <div aria-hidden className={cn("space-y-2", className)}>
      <div className="relative flex h-48 items-stretch gap-2 chart-baseline px-2 pt-3">
        <div className="pointer-events-none absolute inset-x-0 top-3 chart-grid-line" />
        <div className="pointer-events-none absolute inset-x-0 top-1/2 chart-grid-line" />
        {heights.map((h, i) => (
          <div key={i} className="flex flex-1 flex-col justify-end">
            <div
              className="mx-auto w-full max-w-[38px] animate-pulse rounded-t-[5px] chart-track"
              style={{ height: `${h}%` }}
            />
          </div>
        ))}
      </div>
      <div className="flex justify-between text-xs text-fg-muted">
        <span className="h-3 w-12 animate-pulse rounded-sm chart-track" />
        <span className="h-3 w-12 animate-pulse rounded-sm chart-track" />
      </div>
    </div>
  );
}

/**
 * Quiet cobalt-glass empty state for charts and heatmaps.
 */
export function ChartEmptyState({
  message,
  compact = false,
}: {
  message: string;
  compact?: boolean;
}) {
  return (
    <div
      className={cn(
        "chart-track flex flex-col items-center justify-center rounded-md px-4 text-center",
        compact ? "py-8" : "py-11",
      )}
    >
      <svg
        aria-hidden
        viewBox="0 0 48 32"
        className="mb-2.5 h-7 w-11 text-fg-muted opacity-55"
        fill="none"
      >
        <line
          x1="2"
          y1="29"
          x2="46"
          y2="29"
          stroke="currentColor"
          strokeWidth="1.25"
          strokeLinecap="round"
        />
        <rect
          x="7"
          y="17"
          width="6"
          height="12"
          rx="1.5"
          stroke="currentColor"
          strokeWidth="1.25"
        />
        <rect
          x="17"
          y="10"
          width="6"
          height="19"
          rx="1.5"
          stroke="currentColor"
          strokeWidth="1.25"
        />
        <rect
          x="27"
          y="14"
          width="6"
          height="15"
          rx="1.5"
          stroke="currentColor"
          strokeWidth="1.25"
        />
        <rect
          x="37"
          y="20"
          width="6"
          height="9"
          rx="1.5"
          stroke="currentColor"
          strokeWidth="1.25"
        />
      </svg>
      <p className="text-sm text-fg-muted">{message}</p>
    </div>
  );
}
