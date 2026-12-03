import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ForecastSummary } from "@/lib/api/forecasts";

const state: { data: ForecastSummary | undefined } = { data: undefined };

vi.mock("@/lib/api/forecasts", () => ({
  useForecastSummary: () => ({ data: state.data }),
}));

import { SummaryInWords } from "./summary-in-words";

function summary(over: Partial<ForecastSummary>): ForecastSummary {
  return { status: "ready", days: 28, timezone: "America/Montevideo", facts: [], ...over };
}

describe("SummaryInWords", () => {
  beforeEach(() => {
    state.data = undefined;
  });

  it("says each fact as a sentence", () => {
    state.data = summary({
      facts: [
        { kind: "trend", change: -21, last: 46, prev: 58 },
        { kind: "busiest_weekday", weekday: 6, percent: 47 },
        { kind: "busiest_hours", from: 10, to: 13, percent: 35 },
        { kind: "next_week", low: 40, expected: 50, high: 62, last: 46 },
      ],
    });
    render(<SummaryInWords accountId="1" />);
    expect(screen.getByText("En pocas palabras")).toBeInTheDocument();
    expect(
      screen.getByText("Esta semana entraron 46 conversaciones, 21 % menos que la anterior (58)."),
    ).toBeInTheDocument();
    expect(screen.getByText(/^Domingo es el día con más movimiento: 47 %/)).toBeInTheDocument();
    expect(screen.getByText(/entre las 10 y las 13 h/)).toBeInTheDocument();
    expect(screen.getByText(/unas 50 conversaciones \(entre 40 y 62\)/)).toBeInTheDocument();
  });

  it("says tomorrow, with its busiest hours when they are clear, and the weekend", () => {
    state.data = summary({
      facts: [
        { kind: "tomorrow", low: 6, expected: 10, high: 15, from: 10, to: 13 },
        { kind: "weekend", low: 5, expected: 9, high: 15 },
      ],
    });
    const { rerender } = render(<SummaryInWords accountId="1" />);
    expect(
      screen.getByText(
        "Mañana se esperan unas 10 conversaciones (entre 6 y 15), con más movimiento entre las 10 y las 13 h.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Este fin de semana se esperan unas 9 conversaciones (entre 5 y 15)."),
    ).toBeInTheDocument();

    state.data = summary({ facts: [{ kind: "tomorrow", low: 3, expected: 5, high: 9 }] });
    rerender(<SummaryInWords accountId="1" />);
    expect(
      screen.getByText("Mañana se esperan unas 5 conversaciones (entre 3 y 9)."),
    ).toBeInTheDocument();
  });

  it("says how long a first reply takes, in and out of office hours", () => {
    state.data = summary({
      facts: [
        { kind: "first_reply", minutes: 410, count: 67, office: 256, after: 603, from: 9, to: 18 },
      ],
    });
    const { rerender } = render(<SummaryInWords accountId="1" />);
    expect(
      screen.getByText(
        "Lo normal es esperar unas 4 h hasta la primera respuesta de una persona si se escribe de lunes a viernes de 9 a 18 h, y unas 10 h fuera de ese horario.",
      ),
    ).toBeInTheDocument();

    state.data = summary({ facts: [{ kind: "first_reply", minutes: 35, count: 30 }] });
    rerender(<SummaryInWords accountId="1" />);
    expect(screen.getByText(/esperar unas 35 min hasta/)).toBeInTheDocument();

    state.data = summary({ facts: [{ kind: "first_reply", minutes: 4355, count: 30 }] });
    rerender(<SummaryInWords accountId="1" />);
    expect(screen.getByText(/esperar unas 3 días hasta/)).toBeInTheDocument();
  });

  it("says why there is nothing yet, and stays out of the way while loading", () => {
    const { container, rerender } = render(<SummaryInWords accountId="1" />);
    expect(container).toBeEmptyDOMElement();

    state.data = summary({ status: "not_enough_history", days: 10, min_days: 14 });
    rerender(<SummaryInWords accountId="1" />);
    expect(screen.getByText(/faltan 4 días/)).toBeInTheDocument();

    state.data = summary({ facts: [] });
    rerender(<SummaryInWords accountId="1" />);
    expect(screen.getByText(/nada que se destaque/)).toBeInTheDocument();
  });
});
