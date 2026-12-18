import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import type { KnowledgeDocument } from "@/lib/api/knowledge";

import { ContactDocumentsPanel } from "./contact-documents-panel";

const contract: KnowledgeDocument = {
  id: 2,
  base_id: 1,
  title: "Contrato de Juan Pérez",
  filename: "contrato.pdf",
  size_bytes: 2048,
  status: "ready",
  error: null,
  customers: "contact",
  contact_id: 9,
  contact_name: "Juan Pérez",
  team: "all",
  user_ids: [],
  team_ids: [],
  chunks_count: 1,
  duration_seconds: null,
  created_at: 1_764_000_000,
  processed_at: 1_764_000_060,
};

let role = 1;
let listed: string | null = null;
let documents: KnowledgeDocument[] = [contract];

const server = setupServer(
  http.get("*/profile", () =>
    HttpResponse.json({ data: { id: 1, name: "Sofía", accounts: [{ id: 1, name: "CTC", role }] } }),
  ),
  http.get("*/agents", () => HttpResponse.json([{ id: 7, name: "Ana Ventas" }])),
  http.get("*/teams", () => HttpResponse.json([])),
  http.get("*/knowledge", ({ request }) => {
    listed = new URL(request.url).searchParams.get("contact_id");
    return HttpResponse.json({ documents });
  }),
  http.post("*/knowledge", () => HttpResponse.json({ ...contract, id: 4, status: "pending" })),
  http.get("*/knowledge/bases", () =>
    HttpResponse.json({
      bases: [
        { id: 1, name: "General", customers: "none", team: "all", user_ids: [], team_ids: [] },
        { id: 2, name: "Clientes", customers: "all", team: "admins", user_ids: [], team_ids: [] },
      ],
    }),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  role = 1;
  listed = null;
  documents = [contract];
  vi.restoreAllMocks();
});
afterAll(() => server.close());

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ContactDocumentsPanel accountId="1" contactId={9} contactName="Juan Pérez" />
    </QueryClientProvider>,
  );
}

describe("ContactDocumentsPanel", () => {
  it("lists only this customer's documents", async () => {
    renderPanel();
    expect(await screen.findByText("Contrato de Juan Pérez")).toBeInTheDocument();
    expect(listed).toBe("9");
  });

  it("uploads a document that is this customer's, choosing only the team", async () => {
    const sent: Record<string, FormDataEntryValue> = {};
    const append = FormData.prototype.append as (
      this: FormData,
      name: string,
      value: string | Blob,
      filename?: string,
    ) => void;
    vi.spyOn(FormData.prototype, "append").mockImplementation(function (
      this: FormData,
      name: string,
      value: string | Blob,
      filename?: string,
    ) {
      sent[name] = value as FormDataEntryValue;
      return filename === undefined ? append.call(this, name, value) : append.call(this, name, value, filename);
    });
    documents = [];
    renderPanel();
    expect(await screen.findByText("Este cliente no tiene documentos.")).toBeInTheDocument();
    // The customer is fixed: no choice of customers.
    expect(await screen.findByText("Cliente: Juan Pérez")).toBeInTheDocument();
    expect(screen.queryByLabelText("Para los clientes")).not.toBeInTheDocument();

    const file = new File(["Recibo de marzo"], "recibo.txt", { type: "text/plain" });
    fireEvent.change(screen.getByLabelText("Archivo"), { target: { files: [file] } });
    // In the base chosen, with its team part; the customer stays this one.
    fireEvent.change(screen.getByLabelText("Base"), { target: { value: "2" } });
    expect(screen.getByLabelText("Para el equipo")).toHaveValue("admins");
    expect(screen.getByText("Cliente: Juan Pérez")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Subir" }));
    expect(await screen.findByText(/Subido\. Se está leyendo/)).toBeInTheDocument();
    expect(sent.base_id).toBe("2");
    expect(sent.customers).toBe("contact");
    expect(sent.contact_id).toBe("9");
    expect(sent.team).toBe("admins");
  });

  it("someone who is not an administrator only reads them", async () => {
    role = 0;
    renderPanel();
    expect(await screen.findByText("Contrato de Juan Pérez")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Subir" })).not.toBeInTheDocument();
  });
});
