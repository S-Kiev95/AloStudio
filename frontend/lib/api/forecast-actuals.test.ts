import { describe, expect, it } from "vitest";

import { type Forecast, withForecastActuals } from "./forecasts";

function forecast(actual?: Forecast["actual"]): Forecast {
  return {
    metric: "conversations_daily",
    status: "ready",
    step: "day",
    timezone: "America/Montevideo",
    computed_at: "2026-12-03T06:13:00Z",
    history_points: 28,
    min_history_days: 28,
    model_error: 1,
    baseline_error: 2,
    points: [],
    actual,
  };
}

/** Local midnight of ``iso``, as the report's buckets start. */
const at = (iso: string) => new Date(`${iso}T00:00:00`).getTime() / 1000;

describe("withForecastActuals", () => {
  it("counts each day like the band: conversations a customer wrote in", () => {
    // CTC, 2026-12-01: 2 new conversations, 25 with a customer writing.
    const points = [
      { timestamp: at("2026-11-30"), value: 4 },
      { timestamp: at("2026-12-01"), value: 2 },
      { timestamp: at("2026-12-02"), value: 1 },
    ];
    const out = withForecastActuals(
      points,
      forecast([
        { date: "2026-12-01", value: 25 },
        { date: "2026-12-02", value: 6 },
      ]),
    );
    expect(out.map((p) => p.value)).toEqual([4, 25, 6]);
  });

  it("leaves the bars alone without the counts", () => {
    const points = [{ timestamp: at("2026-12-01"), value: 2 }];
    expect(withForecastActuals(points, forecast())).toBe(points);
    expect(withForecastActuals(points, undefined)).toBe(points);
  });
});
