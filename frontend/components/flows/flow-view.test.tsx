import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { ConfirmDialogProvider } from "@/components/ui/confirm-dialog";
import type { Flow, FlowChanges } from "@/lib/api/flows";

import { FlowView } from "./flow-view";
import { fakeScreen, fakeSizes } from "./test-canvas";
import { accountHandlers, graph, LIMITS, message, testFlow } from "./test-flow";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/accounts/1/flows/5",
}));

const API = "*/api/v1/accounts/1/flows";
let flow: Flow;
/** What the editor asked, in order. */
let asked: string[] = [];
let saved: FlowChanges[] = [];

const server = setupServer(
  ...accountHandlers,
  http.get(API, () => HttpResponse.json({ payload: [] })),
  http.get(`${API}/5`, () => HttpResponse.json(flow)),
  http.patch(`${API}/5`, async ({ request }) => {
    const { tag, ...changes } = (await request.json()) as FlowChanges;
    asked.push("save");
    saved.push({ tag, ...changes });
    const network = changes.inbox_id === 2 ? "whatsapp" : changes.inbox_id === 3 ? "instagram" : null;
    flow = {
      ...flow,
      ...(changes as Partial<Flow>),
      ...(network ? { network, limits: LIMITS[network] } : {}),
      ...(changes.draft ? { tag: `t${asked.length + 1}`, changed: true } : {}),
    };
    return HttpResponse.json(flow);
  }),
  http.post(`${API}/5/:what`, ({ params }) => {
    const what = String(params.what);
    asked.push(what);
    flow = {
      ...flow,
      status: what === "pause" ? "paused" : "active",
      ...(what === "publish" ? { changed: false } : {}),
    };
    return HttpResponse.json(flow);
  }),
);

function open() {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ConfirmDialogProvider>
        <FlowView accountId="1" flowId={5} />
      </ConfirmDialogProvider>
    </QueryClientProvider>,
  );
}

const block = (name: string) => screen.findByLabelText(name, { selector: ".react-flow__node" });
const button = (name: string | RegExp) => screen.findByRole("button", { name });
const write = (text: string) =>
  fireEvent.change(screen.getByRole("textbox", { name: "Texto" }), { target: { value: text } });

/** Leaving saves what is left: a test that changes something waits for it, so
 *  it doesn't reach the server of the next one. */
const allSaved = () => screen.findByText("Guardado");

/** Another tab, and back. */
function turnTabs() {
  const hidden = vi.spyOn(document, "hidden", "get");
  for (const away of [true, false]) {
    hidden.mockReturnValue(away);
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
  }
}

describe("FlowView", () => {
  beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
  beforeEach(() => {
    [asked, saved] = [[], []];
    flow = testFlow("whatsapp", { draft: graph([message("m", { text: "Hola" })], "start.next>m") });
    fakeScreen({ wide: true });
    fakeSizes();
  });
  afterEach(() => {
    server.resetHandlers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });
  afterAll(() => server.close());

  it("uno nuevo abre en lo que lo arranca, y lo que se cambia se guarda solo", async () => {
    flow = testFlow("whatsapp", { draft: { ...graph([]), edges: [] } });
    open();
    const words = await screen.findByRole("textbox", { name: "Palabras" });
    fireEvent.change(words, { target: { value: "precio" } });
    fireEvent.keyDown(words, { key: "Enter" });
    expect(screen.getByText("Guardando…")).toBeInTheDocument();
    await allSaved();
    expect(saved).toHaveLength(1);
    expect(saved[0]!.tag).toBe("t1");
    expect(saved[0]!.draft!.nodes[0]!.data).toMatchObject({ words: ["hola", "precio"] });
  });

  it("publica lo último que se escribió", async () => {
    open();
    fireEvent.click(await block("Mensaje: Hola"));
    write("Hola, ¿cómo va?");
    fireEvent.click(await button("Publicar"));
    expect(await screen.findByText("Publicado: ya contesta.")).toBeInTheDocument();
    expect(asked).toEqual(["save", "publish"]);
    expect(saved[0]!.draft!.nodes[1]!.data).toMatchObject({ text: "Hola, ¿cómo va?" });
    expect(screen.getByText("Activo")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Publicar/ })).toBeNull();

    // Another change, and there is something to publish again.
    write("Hola");
    expect(await button("Publicar cambios")).toBeEnabled();
    expect(screen.queryByText("Publicado: ya contesta.")).toBeNull();
    await allSaved();
  });

  it("si falta corregir algo, dice qué y lleva hasta ahí", async () => {
    server.use(
      http.post(`${API}/5/publish`, () =>
        HttpResponse.json(
          { code: "to_fix", to_fix: [{ node: "m", code: "bad_link" }, { node: null, code: "no_inbox" }] },
          { status: 422 },
        ),
      ),
    );
    open();
    fireEvent.click(await button("Publicar"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Hay cosas para corregir");
    expect(screen.getByRole("button", { name: "Elegí en qué canal contesta." })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /Falta el link/ }));
    expect(screen.getByRole("textbox", { name: "Texto" })).toHaveValue("Hola");
    // Back to the list from the top.
    fireEvent.click(await button("2 para corregir"));
    expect(screen.getByRole("button", { name: /Falta el link/ })).toBeInTheDocument();
  });

  it("si alguien más lo cambió, no guarda más y ofrece su versión", async () => {
    server.use(
      http.patch(`${API}/5`, () =>
        HttpResponse.json({ code: "changed_elsewhere", message: "x" }, { status: 409 }),
      ),
    );
    open();
    fireEvent.click(await block("Mensaje: Hola"));
    write("Lo mío");
    expect(await screen.findByRole("alert")).toHaveTextContent("Alguien más cambió este flujo");
    expect(await button("Publicar")).toBeDisabled();

    flow = { ...flow, draft: graph([message("m", { text: "Lo suyo" })], "start.next>m"), tag: "t9" };
    fireEvent.click(await button("Ver su versión"));
    expect(await block("Mensaje: Lo suyo")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("al volver a la pestaña dice si alguien más lo cambió", async () => {
    open();
    await block("Mensaje: Hola");
    flow = { ...flow, draft: graph([message("m", { text: "Lo suyo" })], "start.next>m"), tag: "t9" };
    turnTabs();
    expect(await screen.findByRole("alert")).toHaveTextContent("Alguien más cambió este flujo");
    fireEvent.click(await button("Ver su versión"));
    expect(await block("Mensaje: Lo suyo")).toBeInTheDocument();
  });

  it("al volver de Ajustes está lo que se creó ahí", async () => {
    let labels: object[] = [];
    server.use(http.get("*/accounts/1/labels", () => HttpResponse.json({ payload: labels })));
    const action = { id: "a", kind: "action", x: 0, y: 0 } as const;
    flow = testFlow("whatsapp", {
      draft: graph([{ ...action, data: { do: "add_label", value: "vip" } }], "start.next>a"),
      to_fix: [{ node: "a", code: "gone" }],
    });
    open();
    fireEvent.click(await block("Acción: Pone la etiqueta «vip»"));
    expect(await screen.findByRole("link", { name: "Ir a Ajustes" })).toHaveAttribute("target", "_blank");
    expect(screen.getByText("Lo que habías elegido ya no existe.")).toBeInTheDocument();

    labels = [{ id: 7, title: "vip" }];
    flow = { ...flow, to_fix: [] };
    turnTabs();
    // On the same block, where it was left.
    await waitFor(() => expect(screen.queryByRole("link", { name: "Ir a Ajustes" })).toBeNull());
    await waitFor(() => expect(screen.queryByText("Lo que habías elegido ya no existe.")).toBeNull());
    expect(screen.getByRole("combobox", { name: "Etiqueta" })).toHaveValue("vip");
  });

  it("sin conexión lo dice, y guarda cuando vuelve", async () => {
    let connected = false;
    server.use(
      http.patch(`${API}/5`, () => (connected ? undefined : HttpResponse.error())),
    );
    open();
    fireEvent.click(await block("Mensaje: Hola"));
    write("Sin internet");
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo guardar");
    connected = true;
    act(() => void window.dispatchEvent(new Event("online")));
    await allSaved();
    expect(saved.at(-1)!.draft!.nodes[1]!.data).toMatchObject({ text: "Sin internet" });
  });

  it("al salir guarda lo que faltaba", async () => {
    const { unmount } = open();
    fireEvent.click(await block("Mensaje: Hola"));
    write("Casi me voy");
    unmount();
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]!.draft!.nodes[1]!.data).toMatchObject({ text: "Casi me voy" });
  });

  it("borra un bloque y se puede deshacer, también con el teclado", async () => {
    open();
    fireEvent.click(await block("Mensaje: Hola"));
    fireEvent.click(await button("Borrar bloque"));
    expect(screen.queryByLabelText("Mensaje: Hola")).toBeNull();
    fireEvent.click(await button("Deshacer"));
    expect(await block("Mensaje: Hola")).toBeInTheDocument();
    fireEvent.keyDown(document.body, { key: "y", ctrlKey: true });
    expect(screen.queryByLabelText("Mensaje: Hola")).toBeNull();
    fireEvent.keyDown(document.body, { key: "z", ctrlKey: true });
    fireEvent.click(await block("Mensaje: Hola"));
    // In a field, Ctrl+Z is the field's.
    fireEvent.keyDown(screen.getByRole("textbox", { name: "Texto" }), { key: "y", ctrlKey: true });
    expect(await block("Mensaje: Hola")).toBeInTheDocument();
    await allSaved();
  });

  it("pausar pregunta antes, y pausado se puede cambiar de canal", async () => {
    flow = { ...flow, status: "active", changed: false };
    open();
    const channel = await screen.findByRole("combobox", { name: "Canal" });
    expect(channel).toBeDisabled();
    fireEvent.click(await button("Pausar"));
    fireEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Pausar" }));
    expect(await button("Reanudar")).toBeInTheDocument();
    expect(asked).toEqual(["pause"]);

    fireEvent.change(channel, { target: { value: "3" } });
    await waitFor(() => expect(saved).toEqual([{ tag: "t1", inbox_id: 3 }]));
    // The blocks follow the new network.
    fireEvent.click(await block("Arranque: Escriben «hola»"));
    expect(await screen.findByRole("radio", { name: /Comentan en Instagram/ })).toBeInTheDocument();
  });

  it("el nombre se cambia ahí mismo y nunca queda vacío", async () => {
    open();
    const name = await screen.findByRole("textbox", { name: "Nombre del flujo" });
    fireEvent.change(name, { target: { value: "  " } });
    fireEvent.blur(name);
    expect(name).toHaveValue("Bienvenida");
    fireEvent.change(name, { target: { value: "Precios " } });
    await waitFor(() => expect(saved).toEqual([{ tag: "t1", name: "Precios" }]));
  });

  it("en el celular se lee de corrido, sin cambiar nada", async () => {
    fakeScreen({ wide: false });
    flow = testFlow("whatsapp", {
      draft: graph(
        [
          message("m", { text: "Hola", buttons: [{ id: "a", title: "Precios" }, { id: "b", title: "Volver" }] }),
          message("p", { text: "Sale 10" }),
        ],
        "start.next>m",
        "m.a>p",
        "m.b>m",
      ),
      to_fix: [{ node: "p", code: "no_title" }],
    });
    open();
    expect(await screen.findByText("Para cambiarlo, abrilo en una pantalla más grande.")).toBeInTheDocument();
    const told = document.querySelector("header")!.parentElement!.textContent!;
    const order = ["Escriben «hola»", "Hola", "Precios", "Sale 10", "A un botón le falta el texto.", "Termina acá", "Volver", "Sigue en «Hola»"];
    const at = order.map((text, i) => told.indexOf(text, i > 0 ? told.indexOf(order[i - 1]!) + 1 : 0));
    expect(at).toEqual([...at].sort((a, b) => a - b));
    expect(at).not.toContain(-1);
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(document.querySelector(".react-flow")).toBeNull();
    expect(await button("Publicar")).toBeEnabled();
  });

  it.each([
    [401, "not_authorized", "Solo los administradores arman los flujos."],
    [404, "not_found", "No se pudo cargar el flujo."],
  ])("si no se puede abrir (%i), dice por qué y vuelve a la lista", async (status, code, text) => {
    server.use(http.get(`${API}/5`, () => HttpResponse.json({ code, message: "x" }, { status })));
    open();
    expect(await screen.findByText(text)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Flujos" })).toHaveAttribute("href", "/accounts/1/flows");
  });
});
