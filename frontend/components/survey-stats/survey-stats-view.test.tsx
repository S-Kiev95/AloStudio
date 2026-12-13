import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import type { SurveyStats } from "@/lib/api/survey-stats";

import { type SurveyFilters, SurveyStatsView } from "./survey-stats-view";

let modes = ["free"];

const server = setupServer(
  http.get("*/api/v1/accounts/1/agent", () =>
    HttpResponse.json({ enabled: modes.length > 0, modes, model: "m", can_write: true }),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  modes = ["free"];
});
afterAll(() => server.close());

const filters: SurveyFilters = {
  period: "all",
  setPeriod: () => undefined,
  source: null,
  setSource: () => undefined,
  query: { since: null, until: null, source: null },
};

const base = {
  key: "",
  label: "",
  type: "text",
  required: false,
  answered: 0,
  skipped: 0,
  answered_rate: null,
};

const stats: SurveyStats = {
  funnel: {
    messages: 0,
    failed: 0,
    reached: 0,
    delivered: 0,
    read: 0,
    answered: 0,
    pending: 0,
    delivery_rate: null,
    read_rate: null,
    response_rate: null,
  },
  answers: { total: 4, contacts: 3, repeat_contacts: 1 },
  timing: { measured: 0, median_minutes: null, within_hour: 0, within_day: 0, later: 0 },
  by_day: [],
  by_weekday_hour: Array.from({ length: 7 }, () => Array<number>(24).fill(0)),
  sources: [],
  questions: [
    {
      ...base,
      key: "edad",
      label: "Edad",
      type: "number",
      answered: 4,
      avg: 24.5,
      median: 22,
      min: 18,
      max: 36,
      buckets: [
        { low: 18, high: 24, count: 3, percent: 75 },
        { low: 25, high: 36, count: 1, percent: 25 },
        { low: 40, high: 40, count: 0, percent: 0 },
      ],
    },
    {
      ...base,
      key: "inicio",
      label: "Inicio",
      type: "date",
      answered: 2,
      skipped: 2,
      earliest: "2027-03-01",
      latest: "2027-04-15",
      by_month: [
        { month: "2027-03", count: 1, percent: 50 },
        { month: "2027-04", count: 1, percent: 50 },
      ],
    },
    {
      ...base,
      key: "correo",
      label: "Correo",
      type: "email",
      answered: 3,
      distinct: 3,
      domains: [{ value: "gmail.com", count: 2, percent: 66.7 }],
    },
    { ...base, key: "idea", label: "Idea", type: "long_text", skipped: 4 },
  ],
  breakdown: [],
};

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <SurveyStatsView
        accountId="1"
        stats={stats}
        isLoading={false}
        isError={false}
        filters={filters}
        agentPrompt="Analizá."
        exportUrl={(format) => `/export.${format}`}
      />
    </QueryClientProvider>,
  );
}

describe("SurveyStatsView", () => {
  it("summarizes numbers, dates, emails and an unanswered question", async () => {
    renderView();
    expect(screen.getByText("Promedio").parentElement).toHaveTextContent("24,5");
    expect(screen.getByText("Máximo").parentElement).toHaveTextContent("36");
    expect(screen.getByText("De 18 a 24").closest("li")).toHaveTextContent("3 · 75 %");
    expect(screen.getByText("40").closest("li")).toHaveTextContent("0 · 0 %");
    // Dates as the reader writes them, not as stored.
    expect(screen.getByText("De 1 mar. 2027 a 15 abr. 2027")).toBeInTheDocument();
    expect(screen.getByText("mar. 2027").closest("li")).toHaveTextContent("1 · 50 %");
    // "Label: number" reads right with any count, 1 included.
    expect(screen.getByText("Respondieron: 2 · La dejaron vacía: 2")).toBeInTheDocument();
    expect(screen.getByText("Respuestas distintas: 3")).toBeInTheDocument();
    expect(
      screen.getByText(/Respuestas recibidas: 4 · Contactos que respondieron: 3 · Respondieron más de una vez: 1$/),
    ).toBeInTheDocument();
    expect(screen.getByText("gmail.com").closest("li")).toHaveTextContent("2 · 66,7 %");
    // Nobody answered it: said, not drawn.
    expect(screen.getAllByText("Todavía no hay respuestas.").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /Exportar Excel/ })).toHaveAttribute("href", "/export.xlsx");
    // Free can't read the account's data: no button to ask it.
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByRole("button", { name: /Analizar con el agente/ })).toBeNull();
  });

  it("offers the agent when Fast is on", async () => {
    modes = ["fast", "free"];
    renderView();
    expect(await screen.findByRole("button", { name: /Analizar con el agente/ })).toBeInTheDocument();
  });
});
