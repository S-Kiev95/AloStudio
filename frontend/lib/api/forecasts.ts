import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";
import type { TimeseriesPoint, TrafficRow } from "./reports";

/** Why a forecast is shown or not (F18). */
export type ForecastStatus =
  | "ready"
  | "not_enough_history"
  | "low_volume"
  | "baseline_better"
  | "stale"
  /** A social network channel that stopped reporting its figures. */
  | "no_recent_data";

export type ForecastBucket = { t: number; p10: number; p50: number; p90: number };

/** How the forecasts of the last four weeks did, once the days were known:
 *  how many fell inside the band, and the mean error per day of the
 *  forecast and of repeating the week before. */
export type ForecastAccuracy = {
  days: number;
  in_band: number;
  model_error: number;
  baseline_error: number | null;
};

export type Forecast = {
  metric: string;
  /** ``""`` for the account itself; the channel id for a network's figures. */
  subject?: string;
  status: ForecastStatus;
  step: "day" | "hour";
  timezone: string;
  computed_at: string;
  history_points: number;
  min_history_days: number;
  model_error: number | null;
  baseline_error: number | null;
  /** Null until a week of its days is known. */
  accuracy?: ForecastAccuracy | null;
  points: ForecastBucket[];
  /** Daily conversations only: what the forecast counts (conversations a
   *  customer wrote in) on each recent local day, today included. */
  actual?: { date: string; value: number }[];
};

/** A channel's daily figures the analytics chart offers. */
export type ChannelFigure = "reach" | "views" | "accounts_engaged" | "follows";

/** Where the month's spend is heading (F6): spent so far plus what the
 *  forecast expects for each day left, and the day it reaches the cap. */
export type SpendProjection = {
  status: ForecastStatus;
  spent?: number;
  projected?: number;
  low?: number;
  high?: number;
  cap?: number | null;
  /** ``YYYY-MM-DD``; null when it doesn't reach the cap this month. */
  cap_day?: string | null;
  month_end?: string;
  days_left?: number;
  accuracy?: ForecastAccuracy | null;
};

export type SpendKind = "whatsapp" | "ai";

export type ForecastsResponse = {
  /** False without the model on the server or without it in the plan. */
  enabled: boolean;
  forecasts: Record<string, Forecast>;
  /** Social network channels, by channel id and figure. */
  channels?: Record<string, Partial<Record<ChannelFigure, Forecast>>>;
  /** Administrators only, like the Costs page. */
  spend?: Partial<Record<SpendKind, SpendProjection>>;
};

/** The daily spend forecast of ``kind``, for the chart. */
export function spendForecastOf(
  data: ForecastsResponse | undefined,
  kind: SpendKind,
): Forecast | undefined {
  return data?.enabled ? data.forecasts[`spend_${kind}_daily`] : undefined;
}

/** What `MetricChart` draws after the last real day. */
export type ForecastPoint = { timestamp: number; p10: number; p50: number; p90: number };

export const DAILY_METRIC = "conversations_daily";
export const HOURLY_METRIC = "conversations_hourly";

/** ``GET /forecasts`` — computed at night, so it is fresh for a long while. */
export function useForecasts(accountId: string) {
  return useQuery({
    queryKey: ["forecasts", accountId],
    queryFn: () => apiFetch<ForecastsResponse>(`/api/v1/accounts/${accountId}/forecasts`),
    staleTime: 30 * 60_000,
    retry: false,
  });
}

/** The local midnight (of whoever looks) of the calendar day ``unixSeconds``
 *  falls on in ``timeZone``: a day predicted for "2 Dec" in the account's
 *  zone goes on the 2 Dec column, whatever the browser's zone. */
function sameCalendarDay(unixSeconds: number, timeZone: string): number {
  let parts: string[];
  try {
    parts = new Intl.DateTimeFormat("en-CA", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    })
      .format(new Date(unixSeconds * 1000))
      .split("-");
  } catch {
    return unixSeconds;
  }
  const [y, m, d] = parts.map(Number);
  return new Date(y, m - 1, d).getTime() / 1000;
}

/** A daily forecast's buckets for the chart; none unless it is shown. */
export function chartPoints(forecast: Forecast | undefined): ForecastPoint[] {
  if (!forecast || forecast.status !== "ready") return [];
  return forecast.points.map((p) => ({
    timestamp: sameCalendarDay(p.t, forecast.timezone),
    p10: p.p10,
    p50: p.p50,
    p90: p.p90,
  }));
}

/** The account's daily conversations forecast. */
export function dailyForecastOf(data: ForecastsResponse | undefined): Forecast | undefined {
  return data?.enabled ? data.forecasts[DAILY_METRIC] : undefined;
}

/** The daily conversations forecast's buckets, for the chart. */
export function dailyForecast(data: ForecastsResponse | undefined): ForecastPoint[] {
  return chartPoints(dailyForecastOf(data));
}

/** A social network channel's forecast of one daily figure. */
export function channelForecastOf(
  data: ForecastsResponse | undefined,
  channelId: number,
  figure: ChannelFigure,
): Forecast | undefined {
  return data?.enabled ? data.channels?.[String(channelId)]?.[figure] : undefined;
}

function localDate(unixSeconds: number): string {
  const d = new Date(unixSeconds * 1000);
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

/** The chart's bars counted like the band over them (F18): conversations a
 *  customer wrote in that day, new or not, instead of only new ones. Days
 *  the forecast doesn't know keep their value. */
export function withForecastActuals(
  points: TimeseriesPoint[],
  forecast: Forecast | undefined,
): TimeseriesPoint[] {
  if (!forecast?.actual?.length) return points;
  const byDay = new Map(forecast.actual.map((a) => [a.date, a.value]));
  return points.map((p) => {
    const value = byDay.get(localDate(p.timestamp));
    return value === undefined ? p : { ...p, value };
  });
}

/** The hourly forecast as heatmap rows (one per local day, 24 hours). */
export function hourlyForecastRows(data: ForecastsResponse | undefined): TrafficRow[] {
  const hourly = data?.enabled ? data.forecasts[HOURLY_METRIC] : undefined;
  if (!hourly || hourly.status !== "ready") return [];
  const rows = new Map<string, number[]>();
  for (const p of hourly.points) {
    const day = localDate(p.t);
    const hours = rows.get(day) ?? Array.from({ length: 24 }, () => 0);
    hours[new Date(p.t * 1000).getHours()] += p.p50;
    rows.set(day, hours);
  }
  return [...rows.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, hours]) => ({ date, hours: hours.map((v) => Math.round(v * 10) / 10) }));
}

/** The last four weeks in a few facts (F18, «resumen en palabras»); the
 *  panel turns each into a sentence. ``weekday`` is 0 = Monday. */
export type SummaryFact =
  | { kind: "trend"; change: number; last: number; prev: number }
  | { kind: "busiest_weekday"; weekday: number; percent: number }
  | { kind: "quietest_weekday"; weekday: number; percent: number }
  | { kind: "busiest_hours"; from: number; to: number; percent: number }
  | { kind: "next_week"; low: number; expected: number; high: number; last: number }
  /** `from`/`to`: tomorrow's busiest three hours, when clear. */
  | { kind: "tomorrow"; low: number; expected: number; high: number; from?: number; to?: number }
  | { kind: "weekend"; low: number; expected: number; high: number }
  /** Minutes to a first reply from a person; split into office hours
   *  (Monday to Friday, `from`–`to`) and the rest when they differ. */
  | {
      kind: "first_reply";
      minutes: number;
      count: number;
      office?: number;
      after?: number;
      from?: number;
      to?: number;
    };

export type ForecastSummary = {
  status: "ready" | "not_enough_history" | "low_volume";
  days: number;
  min_days?: number;
  timezone: string;
  facts: SummaryFact[];
};

export function useForecastSummary(accountId: string) {
  return useQuery({
    queryKey: ["forecasts", accountId, "summary"],
    queryFn: () =>
      apiFetch<ForecastSummary>(`/api/v1/accounts/${accountId}/forecasts/summary`),
    staleTime: 30 * 60_000,
    retry: false,
  });
}
