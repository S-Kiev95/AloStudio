import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { GuardianView } from "./guardian-view";

const REPORTS = "*/api/v1/installation/guardian/reports";

const latest = {
  id: 2,
  created_at: "2026-12-10T11:07:00Z",
  period_start: "2026-12-09T11:07:00Z",
  period_end: "2026-12-10T11:07:00Z",
  status: "watch",
  findings: [{ level: "watch", text: "AloStudio no respondió unos 2 min." }],
  summary: "Todo anduvo, salvo un corte corto del backend.",
  model: "gemini-flash",
  trigger: "schedule",
  facts: {
    prometheus: { disk_pct: 42.7, mem_available_min_pct: 25.3 },
    loki: {
      http_5xx: 0,
      tracebacks: {},
      ssh_failed: 0,
      top_errors: [{ service: "worker", text: "imap TimeoutError", count: 13 }],
    },
  },
};

const older = { ...latest, id: 1, status: "ok", summary: "Todo bien.", facts: undefined };

const server = setupServer(
  http.get(REPORTS, () => HttpResponse.json({ enabled: false, payload: [latest, older] })),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <GuardianView />
    </QueryClientProvider>,
  );
}

describe("Vigilante", () => {
  it("muestra el último informe, sus datos y los anteriores", async () => {
    renderView();
    expect(
      await screen.findByText("Todo anduvo, salvo un corte corto del backend."),
    ).toBeInTheDocument();
    expect(screen.getByText("AloStudio no respondió unos 2 min.")).toBeInTheDocument();
    expect(screen.getByText("43 %")).toBeInTheDocument();
    expect(screen.getByText("imap TimeoutError")).toBeInTheDocument();
    expect(screen.getByText(/gemini-flash/)).toBeInTheDocument();
    expect(screen.getByText("Informes anteriores")).toBeInTheDocument();
    expect(screen.getByText(/GUARDIAN_ENABLED/)).toBeInTheDocument();
  });

  it("genera un informe a pedido", async () => {
    let posted = false;
    server.use(
      http.post(REPORTS, () => {
        posted = true;
        return HttpResponse.json(latest, { status: 201 });
      }),
    );
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: /Generar ahora/ }));
    await waitFor(() => expect(posted).toBe(true));
  });

  it("explica que es solo para el operador", async () => {
    server.use(http.get(REPORTS, () => HttpResponse.json({ error: "no" }, { status: 401 })));
    renderView();
    expect(await screen.findByRole("alert")).toHaveTextContent("operador");
  });
});
