import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import type { DataExport } from "@/lib/api/data-exports";

import { DataExportView } from "./data-export-view";

function item(over: Partial<DataExport> = {}): DataExport {
  return {
    id: 1,
    status: "ready",
    include_files: false,
    error: null,
    filename: "alostudio-ctc-2026-12-05.zip",
    size_bytes: 2_097_152,
    missing_files: 0,
    requested_by_id: 1,
    requested_by_name: "Sofía",
    downloads: 0,
    available: true,
    created_at: 1_764_900_000,
    started_at: 1_764_900_010,
    finished_at: 1_764_900_100,
    expires_at: 1_765_504_900,
    last_downloaded_at: null,
    ...over,
  };
}

let role = 1;
let exports: DataExport[] = [];
let refusal: { status: number; message: string } | null = null;
let listed = 0;
const asked: unknown[] = [];
const deleted: number[] = [];

const server = setupServer(
  http.get("*/profile", () =>
    HttpResponse.json({ data: { id: 1, name: "Sofía", accounts: [{ id: 1, name: "CTC", role }] } }),
  ),
  http.get("*/data_exports", () => {
    listed += 1;
    return HttpResponse.json({ exports, kept_days: 7, per_day: 3 });
  }),
  http.post("*/data_exports", async ({ request }) => {
    asked.push(await request.json());
    if (refusal) return HttpResponse.json({ message: refusal.message }, { status: refusal.status });
    const created = item({
      id: 9,
      status: "pending",
      available: false,
      filename: null,
      size_bytes: null,
      finished_at: null,
      expires_at: null,
    });
    exports = [created, ...exports];
    return HttpResponse.json(created);
  }),
  http.delete("*/data_exports/:id", ({ params }) => {
    const id = Number(params.id);
    deleted.push(id);
    exports = exports.map((e) => (e.id === id ? { ...e, status: "expired", available: false } : e));
    return HttpResponse.json(exports.find((e) => e.id === id));
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
beforeEach(() => {
  role = 1;
  exports = [];
  refusal = null;
  listed = 0;
  asked.length = 0;
  deleted.length = 0;
});
afterEach(() => {
  server.resetHandlers();
  vi.restoreAllMocks();
});
afterAll(() => server.close());

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <DataExportView accountId="1" />
    </QueryClientProvider>,
  );
}

describe("DataExportView", () => {
  it("lists the exports and downloads a ready one through the panel", async () => {
    exports = [
      item({ include_files: true, missing_files: 2 }),
      item({ id: 2, status: "failed", error: "too_big", available: false, include_files: true }),
      item({ id: 3, status: "expired", available: false }),
    ];
    renderView();

    expect(screen.getByRole("heading", { name: "Exportar datos" })).toBeInTheDocument();
    const list = await screen.findByRole("list", { name: "Exportaciones pedidas" });
    const [ready, failed, expired] = within(list).getAllByRole("listitem");
    expect(within(ready).getByText("Lista")).toBeInTheDocument();
    expect(within(ready).getByText("Con archivos · 2.0 MB · Pedida por Sofía")).toBeInTheDocument();
    expect(within(ready).getByText(/Archivos que no se pudieron copiar: 2/)).toBeInTheDocument();
    expect(within(ready).getByText(/Disponible hasta el/)).toBeInTheDocument();
    // A link, not a fetch: the browser streams the ZIP to disk with the
    // session cookie.
    const download = within(ready).getByRole("link", { name: "Descargar" });
    expect(download).toHaveAttribute("href", "/api/backend/api/v1/accounts/1/data_exports/1/download");
    expect(download).toHaveAttribute("download");

    expect(within(failed).getByText("Falló")).toBeInTheDocument();
    expect(within(failed).getByRole("alert")).toHaveTextContent(
      "Con los archivos pasa de 4,5 GB: pedila sin los archivos.",
    );
    expect(within(failed).queryByRole("link")).not.toBeInTheDocument();
    expect(within(expired).getByText("No disponible")).toBeInTheDocument();
    expect(within(expired).queryByRole("link")).not.toBeInTheDocument();
  });

  it("asks for one with the files and waits while it is prepared", async () => {
    renderView();
    expect(await screen.findByText("Todavía no se pidió ninguna exportación.")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Incluir los archivos (adjuntos, documentos y medios)"));
    fireEvent.click(screen.getByRole("button", { name: "Preparar exportación" }));

    expect(await screen.findByText("En cola")).toBeInTheDocument();
    expect(asked).toEqual([{ include_files: true }]);
    expect(screen.getByRole("status")).toHaveTextContent("Preparando la exportación.");
    expect(screen.getByRole("button", { name: "Preparar exportación" })).toBeDisabled();
  });

  it("says why another one cannot be asked for yet", async () => {
    refusal = { status: 429, message: "Ya se pidieron 3 exportaciones en las últimas 24 horas: probá más tarde." };
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Preparar exportación" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Ya se pidieron 3 exportaciones en las últimas 24 horas. Probá más tarde.",
    );

    refusal = { status: 409, message: "Ya hay una exportación en preparación: esperá a que termine." };
    fireEvent.click(screen.getByRole("button", { name: "Preparar exportación" }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Ya hay una exportación en preparación: esperá a que termine.",
      ),
    );
  });

  it("deletes a ready one before its days go by", async () => {
    exports = [item()];
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Borrar ahora" }));

    await waitFor(() => expect(deleted).toEqual([1]));
    expect(confirm).toHaveBeenCalledWith("¿Borrar esta exportación? El archivo deja de estar disponible.");
    expect(await screen.findByText("No disponible")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Descargar" })).not.toBeInTheDocument();
  });

  it("tells an operator that only administrators export the data", async () => {
    role = 0;
    renderView();
    expect(
      await screen.findByText("Solo los administradores de la cuenta pueden exportar sus datos."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Preparar exportación" })).not.toBeInTheDocument();
    expect(listed).toBe(0);
  });
});
