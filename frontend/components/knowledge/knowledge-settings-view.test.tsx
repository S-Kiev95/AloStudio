import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import type { KnowledgeBase, KnowledgeDocument } from "@/lib/api/knowledge";

import { KnowledgeSettingsView } from "./knowledge-settings-view";

const docs: KnowledgeDocument[] = [
  {
    id: 1,
    base_id: 1,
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
    duration_seconds: null,
    created_at: 1_764_000_000,
    processed_at: 1_764_000_060,
  },
  {
    id: 2,
    base_id: 1,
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
    duration_seconds: null,
    created_at: 1_764_000_000,
    processed_at: 1_764_000_060,
  },
  {
    id: 3,
    base_id: 1,
    title: "Escaneo",
    filename: "escaneo.jpg",
    size_bytes: 900,
    status: "failed",
    error: "Este servidor todavía no lee texto en imágenes: falta instalar el OCR (Tesseract).",
    customers: "none",
    contact_id: null,
    contact_name: null,
    team: "admins",
    user_ids: [],
    team_ids: [],
    chunks_count: 0,
    duration_seconds: null,
    created_at: 1_764_000_000,
    processed_at: null,
  },
  {
    id: 5,
    base_id: 2,
    title: "Clase grabada",
    filename: "clase.mp3",
    size_bytes: 4194304,
    status: "ready",
    error: null,
    customers: "all",
    contact_id: null,
    contact_name: null,
    team: "all",
    user_ids: [],
    team_ids: [],
    chunks_count: 4,
    duration_seconds: 1500,
    created_at: 1_764_000_000,
    processed_at: 1_764_000_900,
  },
  {
    id: 6,
    base_id: 1,
    title: "Contrato firmado",
    filename: "firmado.pdf",
    size_bytes: 2048,
    status: "ready",
    error: "La página 3 es una imagen y no se leyó. Falta instalar el OCR (Tesseract) en el servidor.",
    customers: "none",
    contact_id: null,
    contact_name: null,
    team: "admins",
    user_ids: [],
    team_ids: [],
    chunks_count: 2,
    duration_seconds: null,
    created_at: 1_764_000_000,
    processed_at: 1_764_000_060,
  },
];

const bases: KnowledgeBase[] = [
  { id: 1, name: "General", customers: "none", team: "all", user_ids: [], team_ids: [] },
  { id: 2, name: "Clases", customers: "all", team: "all", user_ids: [], team_ids: [] },
];

let role = 1;
let uploads = 0;
let searched: Record<string, unknown> | null = null;
let baseSent: Record<string, unknown> | null = null;
let docSent: Record<string, unknown> | null = null;
let baseDeleted: string | null = null;

const server = setupServer(
  http.get("*/profile", () =>
    HttpResponse.json({ data: { id: 1, name: "Sofía", accounts: [{ id: 1, name: "CTC", role }] } }),
  ),
  http.get("*/agents", () => HttpResponse.json([{ id: 7, name: "Ana Ventas" }])),
  http.get("*/teams", () => HttpResponse.json([{ id: 3, name: "Ventas", description: null }])),
  http.get("*/knowledge", () => HttpResponse.json({ documents: docs })),
  http.get("*/knowledge/bases", () => HttpResponse.json({ bases })),
  http.post("*/knowledge/bases", async ({ request }) => {
    baseSent = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ id: 3, ...baseSent });
  }),
  http.patch("*/knowledge/bases/:id", async ({ request }) => {
    baseSent = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ ...bases[0], ...baseSent, documents_changed: 4 });
  }),
  http.delete("*/knowledge/bases/:id", ({ params }) => {
    baseDeleted = String(params.id);
    return HttpResponse.json({ deleted: Number(params.id), documents: 1 });
  }),
  http.patch("*/knowledge/:id", async ({ request }) => {
    docSent = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json(docs[0]);
  }),
  http.get("*/knowledge/2/queries", () =>
    HttpResponse.json({
      queries: [
        {
          id: 11,
          via: "chat",
          user_id: null,
          contact_id: 9,
          contact_name: "Juan Pérez",
          query: "cuota mensual",
          created_at: 1_764_000_000,
        },
        {
          id: 10,
          via: "panel",
          user_id: 7,
          contact_id: null,
          contact_name: null,
          query: "contrato de Juan",
          created_at: 1_763_990_000,
        },
      ],
    }),
  ),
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
  baseSent = null;
  docSent = null;
  baseDeleted = null;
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

/** What the form puts in the upload (the fake server can't read it back). */
function spyOnUpload(): Record<string, FormDataEntryValue> {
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
  return sent;
}

describe("KnowledgeSettingsView", () => {
  it("lists each document with its state and who sees it", async () => {
    renderView();
    const contract = (await screen.findByText("Contrato de Juan Pérez", { selector: "li span" })).closest("li")!;
    expect(within(contract).getByText("Cliente: Juan Pérez")).toBeInTheDocument();
    expect(await within(contract).findByText("Equipo: Ventas, Ana Ventas")).toBeInTheDocument();
    expect(within(contract).getByText(/contrato\.pdf · 1\.0 MB · 1 fragmentos/)).toBeInTheDocument();

    const prices = screen.getByText("Lista de precios 2027", { selector: "li span" }).closest("li")!;
    expect(within(prices).getByText("Clientes: todos")).toBeInTheDocument();
    expect(within(prices).getByText("Listo")).toBeInTheDocument();

    const scan = screen.getByText("Escaneo", { selector: "li span" }).closest("li")!;
    expect(within(scan).getByText("No se pudo leer")).toBeInTheDocument();
    expect(within(scan).getByRole("alert")).toHaveTextContent("falta instalar el OCR");

    // Ready, with what was left out said quietly (not as an error).
    const signed = screen.getByText("Contrato firmado", { selector: "li span" }).closest("li")!;
    expect(within(signed).getByText(/La página 3 es una imagen/)).toBeInTheDocument();
    expect(within(signed).queryByRole("alert")).not.toBeInTheDocument();

    // A recording shows how long it is (it is in another base).
    fireEvent.click(screen.getByRole("button", { name: "Clases 1" }));
    const lesson = (await screen.findByText("Clase grabada", { selector: "li span" })).closest("li")!;
    expect(within(lesson).getByText(/clase\.mp3 · 4\.0 MB · 25 min · 4 fragmentos/)).toBeInTheDocument();
  });

  it("shows each base with its documents and who they are for", async () => {
    renderView();
    const general = await screen.findByRole("button", { name: "General 4" });
    expect(general).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("heading", { name: "Documentos de «General»" })).toBeInTheDocument();
    // «General» starts with the form's defaults; its documents keep their own.
    expect(screen.getByText("Algunos documentos de esta base (4) tienen otros permisos: se ven en cada uno.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Clases 1" }));
    expect(await screen.findByRole("heading", { name: "Documentos de «Clases»" })).toBeInTheDocument();
    expect(screen.getByText("Clase grabada", { selector: "li span" })).toBeInTheDocument();
    expect(screen.queryByText("Lista de precios 2027", { selector: "li span" })).not.toBeInTheDocument();
    expect(screen.queryByText(/tienen otros permisos/)).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Subir un documento a «Clases»" })).toBeInTheDocument();
  });

  it("makes a base for the customers", async () => {
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Nueva base" }));
    fireEvent.click(screen.getByRole("button", { name: "Crear la base" }));
    expect(await screen.findByText("Poné un nombre a la base.")).toBeInTheDocument();
    // One customer's document is a document's choice, not a base's.
    const customers = screen.getByLabelText("Para los clientes", { selector: "#kb-base-new-customers" });
    expect(within(customers).queryByRole("option", { name: "Un cliente" })).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Nombre de la base"), { target: { value: " Menú " } });
    fireEvent.change(customers, { target: { value: "all" } });
    fireEvent.click(screen.getByRole("button", { name: "Crear la base" }));
    await waitFor(() =>
      expect(baseSent).toEqual({ name: "Menú", customers: "all", team: "all", user_ids: [], team_ids: [] }),
    );
  });

  it("changes who a base is for, saying it goes to its documents", async () => {
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Editar la base" }));
    expect(screen.getByLabelText("Nombre de la base")).toHaveValue("General");
    expect(screen.getByText(/cambia también en sus documentos \(4\)/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Para el equipo", { selector: "#kb-base-1-team" }), {
      target: { value: "admins" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() =>
      expect(baseSent).toEqual({ name: "General", customers: "none", team: "admins", user_ids: [], team_ids: [] }),
    );
  });

  it("deletes a base saying its documents go with it", async () => {
    const asked = vi.spyOn(window, "confirm").mockReturnValue(true);
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Clases 1" }));
    fireEvent.click(screen.getByRole("button", { name: "Borrar la base «Clases»" }));
    await waitFor(() => expect(baseDeleted).toBe("2"));
    expect(asked).toHaveBeenCalledWith(
      "¿Borrar la base «Clases» con sus documentos (1)? Los agentes dejan de usarlos y no se puede deshacer.",
    );
  });

  it("moves a document to another base with that base's audience", async () => {
    renderView();
    const scan = (await screen.findByText("Escaneo", { selector: "li span" })).closest("li")!;
    fireEvent.click(within(scan).getByRole("button", { name: "Quién lo ve" }));
    fireEvent.change(within(scan).getByLabelText("Base"), { target: { value: "2" } });
    expect(within(scan).getByLabelText("Para los clientes")).toHaveValue("all");
    expect(within(scan).getByLabelText("Para el equipo")).toHaveValue("all");
    fireEvent.click(within(scan).getByRole("button", { name: "Guardar" }));
    await waitFor(() =>
      expect(docSent).toEqual({
        base_id: 2,
        customers: "all",
        contact_id: null,
        team: "all",
        user_ids: [],
        team_ids: [],
      }),
    );
  });

  it("lets audio and video be bigger than documents", async () => {
    renderView();
    const input = await screen.findByLabelText("Archivo");
    const big = (name: string) => {
      const file = new File(["..."], name);
      Object.defineProperty(file, "size", { value: 30 * 1024 * 1024 });
      return file;
    };
    fireEvent.change(input, { target: { files: [big("manual.pdf")] } });
    fireEvent.click(screen.getByRole("button", { name: "Subir" }));
    expect(await screen.findByText("El archivo supera los 20 MB.")).toBeInTheDocument();

    fireEvent.change(input, { target: { files: [big("clase.mp4")] } });
    fireEvent.click(screen.getByRole("button", { name: "Subir" }));
    expect(await screen.findByText(/Subido\. Se está leyendo/)).toBeInTheDocument();
    expect(uploads).toBe(1);
  });

  it("uploads a file with who may see it", async () => {
    const sent = spyOnUpload();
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
    expect(sent.base_id).toBe("1");
    expect((sent.file as File).name).toBe("reglamento.txt");
  });

  it("uploads files dropped on the folder into its base, with its audience", async () => {
    const sent = spyOnUpload();
    renderView();
    const folder = await screen.findByRole("button", { name: "Carpeta con los documentos más nuevos" });
    const desk = folder.closest(".knowledge-desk")!;
    const drop = (file: File) =>
      fireEvent.drop(desk, { dataTransfer: { files: [file], types: ["Files"], dropEffect: "copy" } });

    drop(new File(["x"], "programa.exe"));
    expect(await screen.findByText("Ese tipo de archivo no se puede subir: programa.exe")).toBeInTheDocument();
    expect(uploads).toBe(0);

    drop(new File(["Horarios de atención"], "horarios.txt", { type: "text/plain" }));
    await waitFor(() => expect(uploads).toBe(1));
    expect(sent.title).toBe("");
    expect(sent.base_id).toBe("1");
    expect(sent.customers).toBe("none");
    expect(sent.team).toBe("all");
    expect((sent.file as File).name).toBe("horarios.txt");
  });

  it("with no base yet, says the first upload makes «General» and sends no base", async () => {
    server.use(
      http.get("*/knowledge", () => HttpResponse.json({ documents: [] })),
      http.get("*/knowledge/bases", () => HttpResponse.json({ bases: [] })),
    );
    const sent = spyOnUpload();
    renderView();
    expect(
      await screen.findByText("Todavía no hay bases: el primer documento que subas crea «General»."),
    ).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Nueva base" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Editar la base" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Subir un documento" })).toBeInTheDocument();
    expect(await screen.findByText("Todavía no hay documentos.")).toBeInTheDocument();

    const file = new File(["Reglamento interno"], "reglamento.txt", { type: "text/plain" });
    fireEvent.change(screen.getByLabelText("Archivo"), { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Subir" }));
    expect(await screen.findByText(/Subido\. Se está leyendo/)).toBeInTheDocument();
    expect(sent.base_id).toBeUndefined();
    expect(sent.customers).toBe("none");
    expect(sent.team).toBe("all");
  });

  it("still says it was uploaded once the first upload made «General»", async () => {
    let made: KnowledgeBase[] = [];
    server.use(
      http.get("*/knowledge", () => HttpResponse.json({ documents: [] })),
      http.get("*/knowledge/bases", () => HttpResponse.json({ bases: made })),
      http.post("*/knowledge", () => {
        made = [{ id: 1, name: "General", customers: "none", team: "all", user_ids: [], team_ids: [] }];
        return HttpResponse.json({ ...docs[0], id: 4, status: "pending", title: "Reglamento" });
      }),
    );
    renderView();
    await screen.findByText("Todavía no hay bases: el primer documento que subas crea «General».");
    const file = new File(["Reglamento interno"], "reglamento.txt", { type: "text/plain" });
    fireEvent.change(await screen.findByLabelText("Archivo"), { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Subir" }));
    expect(await screen.findByRole("button", { name: "General 0" })).toBeInTheDocument();
    expect(await screen.findByText(/Subido\. Se está leyendo/)).toBeInTheDocument();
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

    // In one base: what a bot that searches only it would find.
    fireEvent.change(screen.getByLabelText("Base", { selector: "#kb-search-base" }), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    await waitFor(() => expect(searched).toEqual({ q: "¿cuánto es la cuota?", as_user_id: 7, base_id: 2 }));
  });

  it("shows an administrator who looked a document up", async () => {
    renderView();
    const contract = (await screen.findByText("Contrato de Juan Pérez", { selector: "li span" })).closest("li")!;
    fireEvent.click(within(contract).getByRole("button", { name: "Quién lo consultó" }));
    const list = await within(contract).findByRole("list", { name: "Quién lo consultó" });
    expect(within(list).getByText("«cuota mensual»")).toBeInTheDocument();
    expect(within(list).getByText(/IA de chat · para Juan Pérez/)).toBeInTheDocument();
    expect(await within(list).findByText(/Prueba en el panel · Ana Ventas/)).toBeInTheDocument();
  });

  it("someone who is not an administrator only reads and searches as themselves", async () => {
    role = 0;
    renderView();
    expect(await screen.findByText("Lista de precios 2027", { selector: "li span" })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("button", { name: "Subir" })).not.toBeInTheDocument());
    expect(screen.queryByLabelText("Como")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "General 4" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nueva base" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Editar la base" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Quién lo ve" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Quién lo consultó" })).not.toBeInTheDocument();
  });
});
