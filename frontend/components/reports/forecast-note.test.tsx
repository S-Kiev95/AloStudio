import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Forecast } from "@/lib/api/forecasts";

import { ForecastNote } from "./forecast-note";

function forecast(over: Partial<Forecast>): Forecast {
  return {
    metric: "conversations_daily",
    status: "ready",
    step: "day",
    timezone: "UTC",
    computed_at: "2026-12-01T06:13:00Z",
    history_points: 20,
    min_history_days: 28,
    model_error: 1,
    baseline_error: 2,
    accuracy: null,
    points: [],
    ...over,
  };
}

describe("ForecastNote", () => {
  it("explains the band and, once a week is known, how it did", () => {
    const { rerender } = render(<ForecastNote forecast={forecast({})} shown />);
    expect(screen.getByText(/La banda es el rango/)).toBeInTheDocument();
    expect(screen.queryByText(/Aciertos/)).not.toBeInTheDocument();

    rerender(
      <ForecastNote
        forecast={forecast({
          accuracy: { days: 26, in_band: 23, model_error: 0.95, baseline_error: null },
        })}
        shown
      />,
    );
    expect(
      screen.getByText(
        "Aciertos del último mes: lo real cayó dentro de la banda 23 de 26 días · error medio 1 por día.",
      ),
    ).toBeInTheDocument();
  });

  it("says why a channel has no forecast yet", () => {
    render(
      <ForecastNote
        forecast={forecast({ status: "not_enough_history", history_points: 25 })}
        shown={false}
        kind="channel"
      />,
    );
    expect(
      screen.getByText("La previsión aparece con 4 semanas de datos del canal: faltan 3 días."),
    ).toBeInTheDocument();
  });

  it("stays quiet without a forecast", () => {
    const { container } = render(<ForecastNote forecast={undefined} shown={false} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("ForecastNote for a silent channel", () => {
  it("says the channel stopped reporting", () => {
    render(
      <ForecastNote
        forecast={forecast({ status: "no_recent_data" })}
        shown={false}
        kind="channel"
      />,
    );
    expect(screen.getByText(/dejó de informar sus cifras/)).toBeInTheDocument();
  });
});
