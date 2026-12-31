import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { ConfirmDialogProvider } from "@/components/ui/confirm-dialog";
import type { FlowSummary } from "@/lib/api/flows";

import { FlowsView } from "./flows-view";
import { accountHandlers, start, testFlow } from "./test-flow";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => "/" }));

const API = "*/api/v1/accounts/1/flows";
let flows: FlowSummary[] = [];
let asked: [string, unknown?][] = [];

const server = setupServer(
  ...accountHandlers,
  http.get(API, () => HttpResponse.json({ payload: flows })),
  http.post(API, async ({ request }) => {
    asked.push(["create", await request.json()]);
    return HttpResponse.json(testFlow("instagram", { id: 8 }));
  }),
  http.get(`${API}/5`, () => HttpResponse.json(testFlow("whatsapp"))),
  http.post(`${API}/5/:what`, ({ params }) => {
    asked.push([String(params.what)]);
    const status = params.what === "pause" ? "paused" : "active";
    flows = flows.map((flow) => ({ ...flow, status }));
    return HttpResponse.json(testFlow("whatsapp", { status }));
  }),
  http.delete(`${API}/5`, () => {
    asked.push(["delete"]);
    flows = [];
    return new HttpResponse(null, { status: 204 });
  }),
);

function open() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ConfirmDialogProvider>
        <FlowsView accountId="1" />
      </ConfirmDialogProvider>
    </QueryClientProvider>,
  );
}

const active: FlowSummary = testFlow("whatsapp", {
  status: "active",
  changed: false,
  start: start.data,
  started: 12,
  answered: 7,
});

describe("FlowsView", () => {
  beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
  beforeEach(() => {
    flows = [active];
    asked = [];
    push.mockClear();
  });
  afterEach(() => server.resetHandlers());
  afterAll(() => server.close());

  it("dice de cada uno qué lo arranca, cuánto anduvo y si le falta publicar", async () => {
    flows = [
      active,
      { ...active, id: 6, name: "Precios", status: "paused", changed: true, started: 1, answered: 0 },
      { ...active, id: 7, name: "Nuevo", status: "draft", changed: true, start: null, started: 0, answered: 0 },
    ];
    open();
    const rows = (await screen.findAllByRole("listitem")).map((row) => row.textContent);
    expect(rows[0]).toContain("BienvenidaActivoEscriben «hola»Arrancó 12 veces · tocaron un botón en 7");
    expect(rows[1]).toContain("PreciosPausadoEscriben «hola»Arrancó 1 vez · Con cambios sin publicar");
    expect(rows[2]).toContain("NuevoBorradorTodavía no arrancó");
    expect(rows[2]).not.toContain("sin publicar");
    // A draft has nothing to switch on yet.
    expect(screen.getAllByRole("switch")).toHaveLength(2);
    expect(screen.getByRole("link", { name: /Bienvenida/ })).toHaveAttribute("href", "/accounts/1/flows/5");
  });

  it("crea uno en un canal que puede tenerlos y lo abre", async () => {
    flows = [];
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Nuevo flujo" }));
    const channel = screen.getByRole("combobox", { name: "Canal" });
    expect(within(channel).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "WhatsApp Uno",
      "@tienda",
    ]);
    fireEvent.change(channel, { target: { value: "3" } });
    fireEvent.change(screen.getByRole("textbox", { name: "Nombre" }), { target: { value: " Bienvenida " } });
    fireEvent.click(screen.getByRole("button", { name: "Crear flujo" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/1/flows/8"));
    expect(asked).toEqual([["create", { name: "Bienvenida", inbox_id: 3 }]]);
  });

  it("pausar pregunta; reanudar no", async () => {
    open();
    fireEvent.click(await screen.findByRole("switch", { name: "Pausar: Bienvenida" }));
    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent("no le llega lo que faltaba");
    expect(asked).toEqual([]);
    fireEvent.click(within(question).getByRole("button", { name: "Pausar" }));
    fireEvent.click(await screen.findByRole("switch", { name: "Reanudar: Bienvenida" }));
    await screen.findByRole("switch", { name: "Pausar: Bienvenida" });
    expect(asked).toEqual([["pause"], ["resume"]]);
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("dice en la fila por qué no se pudo", async () => {
    flows = [{ ...active, status: "paused" }];
    server.use(
      http.post(`${API}/5/resume`, () =>
        HttpResponse.json({ code: "to_fix", to_fix: [] }, { status: 422 }),
      ),
    );
    open();
    fireEvent.click(await screen.findByRole("switch"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Hay cosas para corregir");
    expect(screen.getByRole("switch")).not.toBeChecked();
  });

  it("duplica el borrador con otro nombre, y borrar pregunta", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Duplicar: Bienvenida" }));
    await waitFor(() => expect(asked).toHaveLength(1));
    const { draft } = testFlow("whatsapp");
    expect(asked[0]).toEqual(["create", { name: "Bienvenida (copia)", inbox_id: 2, draft }]);

    fireEvent.click(screen.getByRole("button", { name: "Borrar: Bienvenida" }));
    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent("Los mensajes que mandó quedan en las conversaciones");
    // Held, as every deletion.
    fireEvent.keyDown(within(question).getByRole("button", { name: /Confirmar/ }), { key: "Enter" });
    expect(await screen.findByText(/Todavía no hay ningún flujo/)).toBeInTheDocument();
    expect(asked.at(-1)).toEqual(["delete"]);
  });

  it("sin un canal que pueda tenerlos, primero a conectar uno", async () => {
    flows = [];
    server.use(
      http.get("*/api/v1/accounts/1/inboxes", () =>
        HttpResponse.json({ payload: [{ id: 4, name: "La web", channel_type: "Channel::WebWidget" }] }),
      ),
    );
    open();
    expect(await screen.findByRole("link", { name: "Conectar un canal" })).toHaveAttribute(
      "href",
      "/accounts/1/settings/inboxes/new",
    );
    await waitFor(() => expect(screen.queryByText("Cargando…")).toBeNull());
    expect(screen.queryByRole("button", { name: "Nuevo flujo" })).toBeNull();
    expect(screen.queryByText(/Todavía no hay ningún flujo/)).toBeNull();
  });

  it("a quien no administra le dice que no es para su rol, y nada más", async () => {
    server.use(
      http.get(API, () => HttpResponse.json({ code: "not_authorized", message: "No" }, { status: 401 })),
    );
    open();
    expect(await screen.findByText("Solo los administradores arman los flujos.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nuevo flujo" })).toBeNull();
  });
});
