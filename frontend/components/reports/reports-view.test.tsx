import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import {
  afterAll,
  afterEach,
  beforeAll,
  describe,
  expect,
  it,
} from "vitest";

import { ReportsView } from "./reports-view";

const summary = {
  conversations_count: 120,
  incoming_messages_count: 800,
  outgoing_messages_count: 650,
  avg_first_response_time: 95, // 1m 35s
  avg_resolution_time: 7200, // 2h
  resolutions_count: 90,
  reply_time: 300, // 5m
  previous: {
    conversations_count: 100,
    incoming_messages_count: 700,
    outgoing_messages_count: 600,
    avg_first_response_time: 120,
    avg_resolution_time: 9000,
    resolutions_count: 80,
    reply_time: 360,
  },
};

const server = setupServer(
  http.get("*/live_reports/conversation_metrics", () =>
    HttpResponse.json({ open: 5, unattended: 2, unassigned: 1, pending: 3 }),
  ),
  http.get("*/reports/summary", () => HttpResponse.json(summary)),
  http.get("*/reports/conversation_traffic", () =>
    HttpResponse.json({ timezone_offset: 0, data: [] }),
  ),
  http.get("*/reports/bot_metrics", () =>
    HttpResponse.json({
      conversation_count: 31,
      message_count: 214,
      resolution_rate: 61,
      handoff_rate: 22,
    }),
  ),
  http.get("*/reports", () =>
    HttpResponse.json([
      { value: 10, timestamp: 1_700_000_000 },
      { value: 14, timestamp: 1_700_086_400 },
    ]),
  ),
  // These two cards ask on their own; one that fails adds its «Reintentar».
  http.get("*/closing_notes/report", () =>
    HttpResponse.json({ days: 30, total: 0, categories: [] }),
  ),
  http.get("*/lifecycle/report", () =>
    HttpResponse.json({ days: 30, enabled: false, stages: [] }),
  ),
  // Breakdown section (default scope = agent) + agent-name lookup.
  http.get("*/agents", () =>
    HttpResponse.json([{ id: 2, name: "Demo Admin" }]),
  ),
  http.get("*/summary_reports/agent", () =>
    HttpResponse.json([
      {
        // Values kept distinct from the summary-card fixture above so the
        // breakdown table doesn't duplicate any text the test asserts.
        id: 2,
        conversations_count: 8,
        resolved_conversations_count: 5,
        avg_resolution_time: 3600,
        avg_first_response_time: 42,
        avg_reply_time: 120,
      },
    ]),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("ReportsView", () => {
  it("renders live counters and summary metrics", async () => {
    renderWithQuery(<ReportsView accountId="1" />);

    // Summary card value (conversations_count) + duration formatting.
    expect(await screen.findByText("120")).toBeInTheDocument();
    expect(await screen.findByText("1m 35s")).toBeInTheDocument();
    // Live snapshot label is present.
    expect(screen.getByText("Sin atender")).toBeInTheDocument();
  });

  it("si fallan los contadores en vivo avisa y reintenta, sin ceros falsos", async () => {
    let fails = true;
    server.use(
      http.get("*/live_reports/conversation_metrics", () =>
        fails
          ? new HttpResponse(null, { status: 500 })
          : HttpResponse.json({ open: 57, unattended: 2, unassigned: 1, pending: 3 }),
      ),
    );
    renderWithQuery(<ReportsView accountId="1" />);

    expect(await screen.findByText("No pudimos cargar el estado actual.")).toBeInTheDocument();
    expect(screen.queryByText("Sin atender")).not.toBeInTheDocument();

    fails = false;
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("57")).toBeInTheDocument();
  });

  it("offers CSV + Excel export links for the current scope", async () => {
    renderWithQuery(<ReportsView accountId="1" />);

    const csv = await screen.findByRole("link", { name: /CSV/i });
    const excel = await screen.findByRole("link", { name: /Excel/i });
    // Default scope is agent; the BFF export path + format ride the href.
    expect(csv.getAttribute("href")).toContain(
      "/summary_reports/agent/export?",
    );
    expect(csv.getAttribute("href")).toContain("format=csv");
    expect(excel.getAttribute("href")).toContain("format=xlsx");
  });
});

describe("ReportsView forecasts (F18)", () => {
  const DAY = 86_400;
  // The chart fills the range up to the real today: forecasts come after it.
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const lastReal = today.getTime() / 1000;

  function forecastsResponse(dailyStatus: string, hourly: boolean) {
    return {
      enabled: true,
      forecasts: {
        conversations_daily: {
          metric: "conversations_daily",
          status: dailyStatus,
          step: "day",
          timezone: "UTC",
          computed_at: "2023-11-16T06:13:00Z",
          history_points: 20,
          min_history_days: 28,
          model_error: 1,
          baseline_error: 2,
          points:
            dailyStatus === "ready"
              ? [1, 2, 3].map((d) => ({ t: lastReal + d * DAY, p10: 8, p50: 12, p90: 16 }))
              : [],
        },
        conversations_hourly: {
          metric: "conversations_hourly",
          status: hourly ? "ready" : "low_volume",
          step: "hour",
          timezone: "UTC",
          computed_at: "2023-11-16T06:13:00Z",
          history_points: 1008,
          min_history_days: 28,
          model_error: 1,
          baseline_error: 2,
          points: hourly
            ? Array.from({ length: 168 }, (_, h) => ({
                t: lastReal + DAY + h * 3600,
                p10: 0,
                p50: 0.5,
                p90: 1,
              }))
            : [],
        },
      },
    };
  }

  it("adds the coming days to the conversations chart and next week by hour", async () => {
    server.use(
      http.get("*/forecasts", () => HttpResponse.json(forecastsResponse("ready", true))),
    );
    const { container } = renderWithQuery(<ReportsView accountId="1" />);
    expect(await screen.findByText("Próxima semana, hora por hora")).toBeInTheDocument();
    // The chart waits for the real series too.
    await waitFor(() =>
      expect(container.querySelector('[data-forecast-days="3"]')).not.toBeNull(),
    );
    expect(screen.getByText("Próximos 3 días: ~36")).toBeInTheDocument();
  });

  it("says why there is no forecast yet", async () => {
    server.use(
      http.get("*/forecasts", () =>
        HttpResponse.json(forecastsResponse("not_enough_history", false)),
      ),
    );
    const { container } = renderWithQuery(<ReportsView accountId="1" />);
    expect(
      await screen.findByText(
        "La previsión aparece con 4 semanas de conversaciones: faltan 8 días.",
      ),
    ).toBeInTheDocument();
    expect(container.querySelector("[data-forecast-days]")).toBeNull();
    expect(screen.queryByText("Próxima semana, hora por hora")).not.toBeInTheDocument();
  });
});
