import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { InboxReportsView } from "./inbox-reports-view";

let fails = true;
const reply = (body: object) => () =>
  fails ? new HttpResponse(null, { status: 500 }) : HttpResponse.json(body);

const server = setupServer(
  http.get("*/live_reports/conversation_metrics", reply({ open: 57, unattended: 2, unassigned: 1, pending: 3 })),
  http.get("*/reports/summary", reply({ resolutions_count: 91 })),
  http.get("*/reports", reply([{ value: 14, timestamp: 1_700_000_000 }])),
  http.get("*/contacts", reply({ meta: { count: 23, current_page: 1 }, payload: [] })),
  http.get("*/agents", reply([{ id: 2, name: "Sofía Costa", availability_status: "online" }])),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  fails = true;
  server.resetHandlers();
});
afterAll(() => server.close());

describe("InboxReportsView", () => {
  it("si falla la carga no muestra ceros ni una lista vacía, y cada aviso reintenta lo suyo", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <InboxReportsView accountId="1" />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(screen.getAllByRole("button", { name: "Reintentar" })).toHaveLength(3));
    expect(screen.getByText("No se pudieron cargar las métricas.")).toBeInTheDocument();
    expect(screen.getByText("No se pudo cargar la serie.")).toBeInTheDocument();
    expect(screen.getByText("No se pudieron cargar los operadores.")).toBeInTheDocument();
    expect(screen.queryByText("No hay operadores en esta cuenta.")).not.toBeInTheDocument();
    expect(screen.queryByText("0")).not.toBeInTheDocument();
    expect(screen.queryByText("0/0")).not.toBeInTheDocument();

    fails = false;
    for (const b of screen.getAllByRole("button", { name: "Reintentar" })) fireEvent.click(b);
    for (const text of ["57", "91", "23", "1/1", "Sofía Costa"]) {
      expect(await screen.findByText(text)).toBeInTheDocument();
    }
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
  });
});
