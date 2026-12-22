import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MetricChart } from "./metric-chart";

const DAY = 86_400;
const SERIES = [
  { timestamp: 1_754_870_400, value: 2 },
  { timestamp: 1_754_956_800, value: 5 },
];
const last = SERIES[1].timestamp;
const text = (v: number) => String(v);
const chart = () => screen.getByRole("slider");
const says = () => chart().getAttribute("aria-valuetext") ?? "";
const press = (key: string) => fireEvent.keyDown(chart(), { key });

/** Where a path goes through, without the control points of its curves. */
function points(d: string | null | undefined): [number, number][] {
  return [...(d ?? "").matchAll(/[ML]([\d.e-]+) ([\d.e-]+)|C(?:[\d.e-]+ ){4}([\d.e-]+) ([\d.e-]+)/g)].map(
    (m) => [Number(m[1] ?? m[3]), Number(m[2] ?? m[4])],
  );
}
const real = (c: HTMLElement) => points(c.querySelector("[data-real]")?.getAttribute("d"));

describe("MetricChart", () => {
  it("draws each day at its height, on a round scale", () => {
    const { container } = render(<MetricChart data={SERIES} formatValue={text} />);
    expect(real(container)).toEqual([
      [0, 60],
      [1000, 0],
    ]);
  });

  it("never draws past the points of the series", () => {
    const values = [0, 9, 9, 1, 0, 7, 10, 3];
    const { container } = render(
      <MetricChart
        data={values.map((value, i) => ({ timestamp: last + i * DAY, value }))}
        formatValue={text}
      />,
    );
    const d = container.querySelector("[data-real]")?.getAttribute("d") ?? "";
    const ys = [...d.matchAll(/ (-?[\d.e-]+)(?=[C ]|$)/g)].map((m) => Number(m[1]));
    expect(ys.length).toBeGreaterThan(values.length);
    expect(real(container).map(([, y]) => Math.round(y))).toEqual([100, 10, 10, 90, 100, 30, 0, 70]);
  });

  it("puts each axis date under its own point, evenly spaced", () => {
    // A week of 8 days: rounding fractions picked days 0, 2, 4, 5, 7 and
    // spread them evenly, so "26" and "27" sat side by side.
    const week = Array.from({ length: 8 }, (_, i) => ({ timestamp: 1_763_769_600 + i * DAY, value: i }));
    const { container } = render(<MetricChart data={week} formatValue={text} />);
    const at = [...container.querySelectorAll<HTMLElement>("[data-tick]")].map((l) => Number(l.dataset.tick));
    expect(at).toEqual([0, 2 / 7, 4 / 7, 1]);
  });

  it("copes with a single day and with days at zero", () => {
    const { container, rerender } = render(<MetricChart data={[SERIES[0]]} formatValue={text} />);
    expect(says()).toContain(": 2");
    rerender(<MetricChart data={SERIES.map((p) => ({ ...p, value: 0 }))} formatValue={text} />);
    expect(real(container).map(([, y]) => y)).toEqual([100, 100]);
    expect(container.innerHTML).not.toContain("NaN");
  });

  it("says so when there is no data at all", () => {
    render(<MetricChart data={[]} formatValue={text} />);
    expect(screen.getByText(/Sin datos/)).toBeInTheDocument();
  });

  it("starts on the last day and moves with the arrow keys", () => {
    const { container } = render(<MetricChart data={SERIES} formatValue={(v) => `${v} conv.`} />);
    expect(says()).toMatch(/: 5 conv\. \(Máx\.\)$/);
    expect(container.querySelector("[data-readout]")).toHaveTextContent("+150");
    press("ArrowLeft");
    expect(says()).toMatch(/: 2 conv\.$/);
    press("ArrowLeft");
    expect(chart()).toHaveAttribute("aria-valuenow", "0");
    press("End");
    expect(chart()).toHaveAttribute("aria-valuenow", "1");
  });

  it("does not compare today, which isn't over, with a whole day", () => {
    const now = Math.floor(Date.now() / 1000);
    const { container } = render(
      <MetricChart
        data={[
          { timestamp: now - DAY, value: 40 },
          { timestamp: now, value: 3 },
        ]}
        formatValue={text}
      />,
    );
    expect(says()).toContain("3 (Hoy)");
    expect(container.querySelector("[data-readout]")).not.toHaveTextContent("%");
  });

  it("keeps the chosen day when new data comes in", () => {
    const { rerender } = render(<MetricChart data={SERIES} formatValue={text} />);
    press("Home");
    rerender(
      <MetricChart data={[{ timestamp: SERIES[0].timestamp - DAY, value: 9 }, ...SERIES]} formatValue={text} />,
    );
    expect(chart()).toHaveAttribute("aria-valuenow", "1");
    expect(says()).toContain(": 2");
  });
});

describe("MetricChart with a forecast (F18)", () => {
  const FORECAST = [
    // The last real day itself: already a real point, not drawn again.
    { timestamp: last, p10: 1, p50: 2, p90: 3 },
    { timestamp: last + DAY, p10: 2, p50: 3, p90: 6 },
    { timestamp: last + 2 * DAY, p10: 1, p50: 4, p90: 5 },
  ];

  it("goes on after the last real day, apart from the real line", () => {
    const { container } = render(<MetricChart data={SERIES} formatValue={text} forecast={FORECAST} />);
    expect(container.querySelector('[data-forecast-days="2"]')).not.toBeNull();
    // The scale grows to the highest p90 (6) and the real line ends at its
    // last day, a third of the way.
    const line = real(container);
    expect(line).toHaveLength(2);
    expect(line[1][0]).toBeCloseTo(1000 / 3);
    expect(line[1][1]).toBeCloseTo(100 - (5 / 6) * 100);
    // The band leaves from there, along p90 and back along p10.
    const band = points(container.querySelector("[data-band]")?.getAttribute("d"));
    expect(band.map(([, y]) => Math.round(6 - (y / 100) * 6))).toEqual([5, 6, 5, 1, 2, 5]);
    expect(screen.getByText("Próximos 2 días: ~7")).toBeInTheDocument();
  });

  it("tells the likely value and its range", () => {
    render(<MetricChart data={SERIES} formatValue={text} forecast={FORECAST} />);
    expect(says()).toContain(": 5");
    press("ArrowRight");
    expect(says()).toContain("~3 (entre 2 y 6) (Previsión)");
    press("End");
    expect(says()).toContain("~4 (entre 1 y 5) (Previsión)");
  });

  it("doesn't draw it after a gap", () => {
    const { container } = render(
      <MetricChart
        data={SERIES}
        formatValue={text}
        forecast={[{ timestamp: last + 30 * DAY, p10: 1, p50: 2, p90: 3 }]}
      />,
    );
    expect(container.querySelector("[data-forecast-days]")).toBeNull();
  });
});
