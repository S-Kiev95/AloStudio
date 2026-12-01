import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MetricChart } from "./metric-chart";

/** The bug this covers: every bar rendered 0px tall, so a chart with real
 *  data drew an empty box. jsdom does not lay out, so the assertion is on
 *  the style the bar is given and on the row not forcing content-height
 *  columns — the two things that produced it. */
function bars(container: HTMLElement): HTMLElement[] {
  return [...container.querySelectorAll<HTMLElement>("[data-bar]")];
}

const SERIES = [
  { timestamp: 1_754_870_400, value: 2 },
  { timestamp: 1_754_956_800, value: 5 },
];

describe("MetricChart", () => {
  it("gives the tallest bar the full height", () => {
    const { container } = render(
      <MetricChart data={SERIES} formatValue={(v) => String(v)} />,
    );
    expect(bars(container).map((b) => b.style.height)).toEqual(["40%", "100%"]);
  });

  it("puts each axis date under its own bar, evenly spaced", () => {
    // A week of 8 days: rounding fractions picked days 0, 2, 4, 5, 7 and
    // spread them evenly, so "26" and "27" sat side by side, off their bars.
    const week = Array.from({ length: 8 }, (_, i) => ({
      timestamp: 1_763_769_600 + i * 86_400,
      value: i,
    }));
    const { container } = render(
      <MetricChart data={week} formatValue={(v) => String(v)} />,
    );
    const labels = [...container.querySelectorAll<HTMLElement>("[data-axis] > span")];
    expect(labels.map((l) => l.style.left)).toEqual(["0px", "31.25%", "56.25%", "100%"]);
  });

  it("does not size the columns by their content", () => {
    // `items-end` did exactly that, and a percentage height inside a
    // content-sized box resolves to nothing.
    const { container } = render(
      <MetricChart data={SERIES} formatValue={(v) => String(v)} />,
    );
    const row = container.querySelector("[data-chart-row]");
    expect(row?.className).not.toContain("items-end");
    expect(row?.className).toContain("h-48");
  });

  it("keeps a tiny non-zero value visible", () => {
    const { container } = render(
      <MetricChart
        data={[
          { timestamp: 1, value: 1 },
          { timestamp: 2, value: 400 },
        ]}
        formatValue={(v) => String(v)}
      />,
    );
    // 0.25% would be invisible; a day that had traffic must not look empty.
    expect(bars(container)[0].style.height).toBe("2%");
  });

  it("draws nothing for a day with no traffic", () => {
    const { container } = render(
      <MetricChart
        data={[
          { timestamp: 1, value: 0 },
          { timestamp: 2, value: 3 },
        ]}
        formatValue={(v) => String(v)}
      />,
    );
    expect(bars(container)[0].style.height).toBe("0%");
  });

  it("labels the ends of the range", () => {
    const { container } = render(
      <MetricChart data={SERIES} formatValue={(v) => String(v)} />,
    );
    expect(container.querySelectorAll("[data-axis] span")).toHaveLength(2);
  });

  it("says so when there is no data at all", () => {
    render(<MetricChart data={[]} formatValue={(v) => String(v)} />);
    expect(screen.getByText(/Sin datos/)).toBeInTheDocument();
  });

  it("highlights the peak bar and supports keyboard arrow navigation with tooltip", () => {
    const { container } = render(
      <MetricChart data={SERIES} formatValue={(v) => `${v} conv.`} />,
    );
    const barNodes = bars(container);
    expect(barNodes[0]).not.toHaveAttribute("data-peak");
    expect(barNodes[1]).toHaveAttribute("data-peak", "true");

    const cols = screen.getAllByRole("button");
    fireEvent.focus(cols[1]);
    expect(screen.getByRole("tooltip")).toHaveTextContent("5 conv.");

    fireEvent.keyDown(cols[1], { key: "ArrowLeft" });
    expect(screen.getByRole("tooltip")).toHaveTextContent("2 conv.");
  });
});

describe("MetricChart with a forecast (F18)", () => {
  const DAY = 86_400;
  const last = SERIES[SERIES.length - 1].timestamp;
  const FORECAST = [
    // The last real day itself: already a real bar, not drawn again.
    { timestamp: last, p10: 1, p50: 2, p90: 3 },
    { timestamp: last + DAY, p10: 2, p50: 3, p90: 6 },
    { timestamp: last + 2 * DAY, p10: 1, p50: 4, p90: 5 },
  ];

  it("draws the days after the last real one as hollow columns", () => {
    const { container } = render(
      <MetricChart data={SERIES} formatValue={(v) => String(v)} forecast={FORECAST} />,
    );
    const cols = container.querySelectorAll<HTMLElement>("[data-forecast-col]");
    expect(cols).toHaveLength(2);
    expect(cols[0].dataset.forecastFirst).toBe("true");
    // The scale grows to the highest p90 (6): the band of the first day
    // goes from 2 to 6 and its likely value sits at 3.
    const band = cols[0].querySelector<HTMLElement>(".chart-forecast-band");
    expect(parseFloat(band?.style.bottom ?? "")).toBeCloseTo((2 / 6) * 100);
    expect(parseFloat(band?.style.height ?? "")).toBeCloseTo((4 / 6) * 100);
    // The real bars are scaled by the same 6: 5 is no longer full height.
    expect(parseFloat(bars(container)[1].style.height)).toBeCloseTo((5 / 6) * 100);
    expect(screen.getByText("Próximos 2 días: ~7")).toBeInTheDocument();
  });

  it("tells the likely value and its range", () => {
    const { container } = render(
      <MetricChart data={SERIES} formatValue={(v) => String(v)} forecast={FORECAST} />,
    );
    const cols = container.querySelectorAll<HTMLElement>("[data-forecast-col]");
    fireEvent.mouseEnter(cols[1]);
    const tip = screen.getByRole("tooltip");
    expect(tip).toHaveTextContent("Previsión");
    expect(tip).toHaveTextContent("~4");
    expect(tip).toHaveTextContent("entre 1 y 5");
    expect(cols[1].getAttribute("aria-label")).toContain("Previsión ~4 (entre 1 y 5)");
  });

  it("reaches the forecast with the arrow keys", () => {
    const { container } = render(
      <MetricChart data={SERIES} formatValue={(v) => String(v)} forecast={FORECAST} />,
    );
    const cols = [...container.querySelectorAll<HTMLElement>(".chart-col")];
    expect(cols).toHaveLength(4);
    fireEvent.keyDown(cols[1], { key: "ArrowRight" });
    expect(screen.getByRole("tooltip")).toHaveTextContent("~3");
  });
});

describe("MetricChart with a forecast that doesn't follow the real days", () => {
  it("doesn't draw it after a gap", () => {
    const last = SERIES[SERIES.length - 1].timestamp;
    const { container } = render(
      <MetricChart
        data={SERIES}
        formatValue={(v) => String(v)}
        forecast={[{ timestamp: last + 30 * 86_400, p10: 1, p50: 2, p90: 3 }]}
      />,
    );
    expect(container.querySelectorAll("[data-forecast-col]")).toHaveLength(0);
  });
});
