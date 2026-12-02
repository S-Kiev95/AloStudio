import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import type { KnowledgeDocument } from "@/lib/api/knowledge";

import { KnowledgeSettingsView } from "./knowledge-settings-view";

const docs: KnowledgeDocument[] = [
  {
    id: 1,
    title: "Lista de precios 2027",
    filename: "precios.xlsx",
    size_bytes: 20480,
    status: "ready",
    error: null,
    customers: "all",
    contact_id: null,
    contact_name: null,
    team: "all",
    user_ids: [],
    team_ids: [],
    chunks_count: 3,
    created_at: 1_764_000_000,
    processed_at: 1_764_000_060,
  },
  {
    id: 2,
    title: "Contrato de Juan Pérez",
    filename: "contrato.pdf",
    size_bytes: 1048576,
    status: "ready",
    error: null,
    customers: "contact",
    contact_id: 9,
    contact_name: "Juan Pérez",
    team: "some",
    user_ids: [7],
    team_ids: [3],
    chunks_count: 1,
    created_at: 1_764_000_000,
    processed_at: 1_764_000_060,
  },
  {
    id: 3,
    title: "Escaneo",
    filename: "escaneo.pdf",
    size_bytes: 900,
    status: "failed",
    error: "El PDF no tiene texto (parece escaneado).",
    customers: "none",
    contact_id: null,
    contact_name: null,
    team: "admins",
    user_ids: [],
    team_ids: [],
    chunks_count: 0,
    created_at: 1_764_000_000,
    processed_at: null,
  },
];

let role = 1;
let uploads = 0;
let searched: Record<string, unknown> | null = null;

const server = setupServer(
  http.get("*/profile", () =>
    HttpResponse.json({ data: { id: 1, name: "Sofía", accounts: [{ id: 1, name: "CTC", role }] } }),
  ),
  http.get("*/agents", () => HttpResponse.json([{ id: 7, name: "Ana Ventas" }])),
  http.get("*/teams", () => HttpResponse.json([{ id: 3, name: "Ventas", description: null }])),
  http.get("*/knowledge", () => HttpResponse.json({ documents: docs })),
  http.post("*/knowledge", () => {
    uploads += 1;
    return HttpResponse.json({ ...docs[0], id: 4, status: "pending", title: "Reglamento" });
  }),
  http.post("*/knowledge/search", async ({ request }) => {
    searched = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({
      results: [
        {
          document_id: 2,
          title: "Contrato de Juan Pérez",
          source: "página 2",
          content: "Cuota mensual de 3200 pesos.",
        },
      ],
    });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  role = 1;
  uploads = 0;
  searched = null;
  vi.restoreAllMocks();
});
afterAll(() => server.close());

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <KnowledgeSettingsView accountId="1" />
    </QueryClientProvider>,
  );
}

describe("KnowledgeSettingsView", () => {
  it("lists each document with its state and who sees it", async () => {
    renderView();
    const contract = (await screen.findByText("Contrato de Juan Pérez")).closest("li")!;
    expect(within(contract).getByText("Cliente: Juan Pérez")).toBeInTheDocument();
    expect(await within(contract).findByText("Equipo: Ventas, Ana Ventas")).toBeInTheDocument();
    expect(within(contract).getByText(/contrato\.pdf · 1\.0 MB · 1 fragmentos/)).toBeInTheDocument();

    const prices = screen.getByText("Lista de precios 2027").closest("li")!;
    expect(within(prices).getByText("Clientes: todos")).toBeInTheDocument();
    expect(within(prices).getByText("Listo")).toBeInTheDocument();

    const scan = screen.getByText("Escaneo").closest("li")!;
    expect(within(scan).getByText("No se pudo leer")).toBeInTheDocument();
    expect(within(scan).getByRole("alert")).toHaveTextContent("parece escaneado");
  });

  it("uploads a file with who may see it", async () => {
    // What the form puts in the upload (the fake server can't read it back).
    const sent: Record<string, FormDataEntryValue> = {};
    const append = FormData.prototype.append;
    vi.spyOn(FormData.prototype, "append").mockImplementation(function (
      this: FormData,
      name: string,
      value: string | Blob,
      filename?: string,
    ) {
      sent[name] = value as FormDataEntryValue;
      return filename === undefined
        ? append.call(this, name, value as string)
        : append.call(this, name, value as Blob, filename);
    });
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Subir" }));
    expect(await screen.findByText("Elegí un archivo.")).toBeInTheDocument();

    const file = new File(["Reglamento interno"], "reglamento.txt", { type: "text/plain" });
    fireEvent.change(screen.getByLabelText("Archivo"), { target: { files: [file] } });
    fireEvent.change(screen.getByLabelText("Título"), { target: { value: "Reglamento" } });
    fireEvent.change(screen.getByLabelText("Para el equipo"), { target: { value: "some" } });
    fireEvent.click(screen.getByRole("button", { name: "Subir" }));
    expect(await screen.findByText("Elegí qué usuarios o equipos lo ven.")).toBeInTheDocument();

    fireEvent.click(await screen.findByRole("checkbox", { name: "Ana Ventas" }));
    fireEvent.click(screen.getByRole("button", { name: "Subir" }));
    expect(await screen.findByText(/Subido\. Se está leyendo/)).toBeInTheDocument();
    expect(uploads).toBe(1);
    expect(sent.title).toBe("Reglamento");
    expect(sent.customers).toBe("none");
    expect(sent.team).toBe("some");
    expect(sent.user_ids).toBe("7");
    expect((sent.file as File).name).toBe("reglamento.txt");
  });

  it("tries the search as another user", async () => {
    renderView();
    fireEvent.change(await screen.findByLabelText("Pregunta"), {
      target: { value: "¿cuánto es la cuota?" },
    });
    fireEvent.change(await screen.findByLabelText("Como"), { target: { value: "user" } });
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    // The warning, not the empty option of the user list.
    expect(await screen.findByText("Elegí el usuario", { selector: "p" })).toHaveAttribute("role", "alert");

    await waitFor(() => expect(screen.getAllByRole("option", { name: "Ana Ventas" }).length).toBeGreaterThan(0));
    fireEvent.change(screen.getByLabelText("Un usuario"), { target: { value: "7" } });
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    const results = await screen.findByRole("list", { name: "Resultados" });
    expect(within(results).getByText("Contrato de Juan Pérez")).toBeInTheDocument();
    expect(within(results).getByText(/página 2/)).toBeInTheDocument();
    expect(searched).toEqual({ q: "¿cuánto es la cuota?", as_user_id: 7 });
  });

  it("someone who is not an administrator only reads and searches as themselves", async () => {
    role = 0;
    renderView();
    expect(await screen.findByText("Lista de precios 2027")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("button", { name: "Subir" })).not.toBeInTheDocument());
    expect(screen.queryByLabelText("Como")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Quién lo ve" })).not.toBeInTheDocument();
  });
});
