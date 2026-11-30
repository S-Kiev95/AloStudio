import { describe, expect, it } from "vitest";

import { type ForecastsResponse, dailyForecast, hourlyForecastRows } from "./forecasts";

function response(status: "ready" | "baseline_better"): ForecastsResponse {
  // Local midnight of 2 Dec 2026, whatever the zone the tests run in.
  const midnight = new Date(2026, 11, 2).getTime() / 1000;
  return {
    enabled: true,
    forecasts: {
      conversations_daily: {
        metric: "conversations_daily",
        status,
        step: "day",
        timezone: "UTC",
        computed_at: "2026-12-02T06:13:00Z",
        history_points: 60,
        min_history_days: 28,
        model_error: 1,
        baseline_error: 2,
        points: [{ t: midnight, p10: 1, p50: 2, p90: 3 }],
      },
      conversations_hourly: {
        metric: "conversations_hourly",
        status,
        step: "hour",
        timezone: "UTC",
        computed_at: "2026-12-02T06:13:00Z",
        history_points: 1008,
        min_history_days: 28,
        model_error: 1,
        baseline_error: 2,
        points: Array.from({ length: 48 }, (_, h) => ({
          t: midnight + h * 3600,
          p10: 0,
          p50: h === 10 ? 3.46 : 1,
          p90: 4,
        })),
      },
    },
  };
}

describe("forecast helpers", () => {
  it("gives the chart the daily buckets when the forecast is shown", () => {
    expect(dailyForecast(response("ready"))).toEqual([
      { timestamp: new Date(2026, 11, 2).getTime() / 1000, p10: 1, p50: 2, p90: 3 },
    ]);
    expect(dailyForecast(response("baseline_better"))).toEqual([]);
    expect(dailyForecast({ enabled: false, forecasts: {} })).toEqual([]);
  });

  it("turns the hours into one heatmap row per local day", () => {
    const rows = hourlyForecastRows(response("ready"));
    expect(rows.map((r) => r.date)).toEqual(["2026-12-02", "2026-12-03"]);
    expect(rows[0].hours).toHaveLength(24);
    expect(rows[0].hours[10]).toBe(3.5);
    expect(rows[1].hours[0]).toBe(1);
  });
});

describe("forecast days in the account's zone", () => {
  it("puts a UTC day on its calendar date, whatever the browser's zone", () => {
    const utcMidnight = Date.UTC(2026, 11, 2) / 1000; // 2 Dec, 00:00 UTC
    const data = response("ready");
    data.forecasts.conversations_daily.timezone = "UTC";
    data.forecasts.conversations_daily.points = [{ t: utcMidnight, p10: 1, p50: 2, p90: 3 }];
    const [point] = dailyForecast(data);
    const shown = new Date(point.timestamp * 1000);
    expect([shown.getFullYear(), shown.getMonth(), shown.getDate(), shown.getHours()]).toEqual([
      2026, 11, 2, 0,
    ]);
  });
});
