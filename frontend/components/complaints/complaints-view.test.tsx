import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { ComplaintsView } from "./complaints-view";
import { complaint } from "./test-complaint";


let asked: URLSearchParams[] = [];
let enabled = true;

const server = setupServer(
  http.get("*/complaints/settings", () =>
    HttpResponse.json({
      enabled,
      id_label: "",
      default_id_label: "cédula o número de cliente",
      id_field: null,
      ask_for: "",
      rules: "",
      assessment_available: true,
    }),
  ),
  http.get("*/complaints", ({ request }) => {
    const params = new URL(request.url).searchParams;
    asked.push(params);
    const rows = params.get("status") === "resolved" ? [] : [complaint];
    return HttpResponse.json({
      payload: rows,
      meta: { count: rows.length, page: 1, per_page: 25, by_status: { new: 1, in_review: 1, resolved: 3 } },
    });
  }),
  http.get("*/profile", () =>
    HttpResponse.json({
      data: { id: 1, name: "Ana Admin", email: "a@a.com", accounts: [{ id: 1, name: "X", role: 1 }] },
    }),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  asked = [];
  enabled = true;
});
afterAll(() => server.close());

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ComplaintsView accountId="1" />
    </QueryClientProvider>,
  );
}

describe("ComplaintsView", () => {
  it("lists the open complaints with who they said they are and the AI's view", async () => {
    renderView();

    const row = await screen.findByRole("link", { name: /R-0001/ });
    expect(row).toHaveAttribute("href", "/accounts/1/complaints/7");
    expect(within(row).getByText("No me llegó el certificado")).toBeInTheDocument();
    expect(within(row).getByText(/Lucía Pereira · WhatsApp CTC/)).toBeInTheDocument();
    expect(within(row).getByText("Coincide con la ficha")).toBeInTheDocument();
    expect(within(row).getByText("Parece que corresponde")).toBeInTheDocument();
    expect(within(row).getByText("Nuevo")).toBeInTheDocument();
    expect(asked[0].get("status")).toBe("open");
    // The counts of each status, the open ones added up.
    expect(screen.getByRole("button", { name: "Abiertos · 2" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Resuelto · 3" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Todos · 5" })).toBeInTheDocument();
  });

  it("filters by status, channel and what was searched", async () => {
    renderView();
    await screen.findByRole("link", { name: /R-0001/ });

    fireEvent.click(screen.getByRole("button", { name: "Resuelto · 3" }));
    expect(await screen.findByText("No hay reclamos con estos filtros.")).toBeInTheDocument();
    expect(asked.at(-1)?.get("status")).toBe("resolved");

    fireEvent.click(screen.getByRole("button", { name: "Todos · 5" }));
    fireEvent.change(screen.getByRole("combobox", { name: "Canal" }), { target: { value: "call" } });
    fireEvent.change(screen.getByPlaceholderText("Buscar por nombre, motivo, dato o número"), {
      target: { value: "R-1" },
    });
    await screen.findByRole("link", { name: /R-0001/ });
    await waitFor(() => expect(asked.some((p) => p.get("q") === "R-1")).toBe(true));
    const last = asked.at(-1)!;
    expect(last.get("status")).toBeNull();
    expect(last.get("via")).toBe("call");
    expect(last.get("q")).toBe("R-1");
  });

  it("tells an administrator when the AI doesn't take complaints", async () => {
    enabled = false;
    renderView();
    expect(await screen.findByText("La IA todavía no toma reclamos: los pasa a una persona.")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Activalo en Ajustes → Reclamos" })).toHaveAttribute(
      "href",
      "/accounts/1/settings/complaints",
    );
  });
});
