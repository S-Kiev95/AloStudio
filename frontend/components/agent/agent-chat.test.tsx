import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import type {
  AgentStatus,
  AgentThread,
  AgentThreadSummary,
} from "@/lib/api/agent";

import { AgentChatView } from "./agent-chat-view";
import { AgentShell } from "./agent-shell";
import { AgentThreadList } from "./agent-thread-list";

let mockPathname = "/accounts/1/agent";
const push = vi.fn();
const replace = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
  useRouter: () => ({ push, replace }),
}));

const DEFAULT_STATUS: AgentStatus = {
  enabled: true,
  model: "gpt-5.4-mini",
  can_write: true,
};

const SAMPLE_SUMMARIES: AgentThreadSummary[] = [
  {
    id: 7,
    title: "Post para el lunes",
    updated_at: "2026-10-30T14:02:11Z",
    has_pending_action: true,
  },
  {
    id: 5,
    title: "Resumen del mes",
    updated_at: "2026-10-29T10:00:00Z",
    has_pending_action: false,
  },
];

const THREAD_7_PENDING: AgentThread = {
  id: 7,
  title: "Post para el lunes",
  created_at: "2026-10-30T14:00:02Z",
  updated_at: "2026-10-30T14:02:11Z",
  items: [
    {
      id: 31,
      kind: "user",
      content: "Armame un post para el lunes a las 10 en Instagram",
      created_at: "2026-10-30T14:00:02Z",
    },
    {
      id: 33,
      kind: "tool",
      tool: "list_publication_channels",
      status: "done",
      label: "Consultó tus canales",
      detail: null,
      publication_id: null,
      created_at: "2026-10-30T14:00:05Z",
    },
    {
      id: 35,
      kind: "tool",
      tool: "create_publication",
      status: "pending",
      label: "Espera tu confirmación",
      detail: null,
      publication_id: null,
      created_at: "2026-10-30T14:00:09Z",
    },
  ],
  pending_action: {
    id: "call_Q2x9",
    tool: "create_publication",
    title: "Programar publicación",
    confirm_label: "Programar",
    publication: {
      id: null,
      content:
        "¡Arrancamos la semana con todo!\nLínea 2\nLínea 3\nLínea 4\nLínea 5\nLínea 6\nLínea 7\nLínea 8\nLínea 9 oculta al inicio",
      scheduled_for: "2026-11-02T13:00:00Z",
      channels: [{ id: 4, name: "Tienda Salto", network: "instagram" }],
      media: [
        { id: 9, type: "image", url: "https://cdn.alostudio.test/foto.jpg" },
        { id: 10, type: "video", url: "https://cdn.alostudio.test/clip.mp4" },
      ],
    },
  },
};

const THREAD_5: AgentThread = {
  id: 5,
  title: "Resumen del mes",
  created_at: "2026-10-29T09:58:00Z",
  updated_at: "2026-10-29T10:00:00Z",
  items: [
    {
      id: 10,
      kind: "user",
      content: "¿Cómo les fue a mis publicaciones del último mes?",
      created_at: "2026-10-29T09:58:00Z",
    },
    {
      id: 11,
      kind: "assistant",
      content: "Tuviste 12 publicaciones con un alcance total de 18.400 cuentas.",
      created_at: "2026-10-29T09:58:12Z",
    },
  ],
  pending_action: null,
};

const server = setupServer(
  http.get("*/api/v1/accounts/1/agent", () =>
    HttpResponse.json(DEFAULT_STATUS),
  ),
  http.get("*/api/v1/accounts/1/agent/threads", () =>
    HttpResponse.json({ threads: SAMPLE_SUMMARIES }),
  ),
  http.get("*/api/v1/accounts/1/agent/threads/7", () =>
    HttpResponse.json(THREAD_7_PENDING),
  ),
  http.get("*/api/v1/accounts/1/agent/threads/5", () =>
    HttpResponse.json(THREAD_5),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));

beforeEach(() => {
  mockPathname = "/accounts/1/agent";
  push.mockReset();
  replace.mockReset();
});

afterEach(() => {
  server.resetHandlers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

afterAll(() => server.close());

function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
}

function renderAgentScreen(threadId: number | null, qc = makeQueryClient()) {
  mockPathname =
    threadId === null
      ? "/accounts/1/agent"
      : `/accounts/1/agent/${threadId}`;

  return {
    qc,
    ...render(
      <QueryClientProvider client={qc}>
        <AgentShell list={<AgentThreadList accountId="1" />}>
          <AgentChatView accountId="1" threadId={threadId} />
        </AgentShell>
      </QueryClientProvider>,
    ),
  };
}

/** jsdom has no layout: gives the list its sizes, and returns how to resize it. */
function stubListSize() {
  const observers: (() => void)[] = [];
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(onResize: () => void) {
        observers.push(onResize);
      }
      observe() {}
      disconnect() {}
    },
  );
  vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockReturnValue(900);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(300);
  return () => observers.forEach((resized) => resized());
}

function scrollList(list: HTMLElement, top: number) {
  list.scrollTop = top;
  fireEvent.scroll(list);
}

describe("Agente — lista de chats y navegación sin recarga", () => {
  it("muestra los chats, la etiqueta 'Por confirmar', no recarga la lista al cambiar de chat y permite borrar con confirmación", async () => {
    let threadsFetches = 0;
    let deletedId: number | null = null;
    let currentThreads = [...SAMPLE_SUMMARIES];

    server.use(
      http.get("*/api/v1/accounts/1/agent/threads", () => {
        threadsFetches += 1;
        return HttpResponse.json({ threads: currentThreads });
      }),
      http.delete("*/api/v1/accounts/1/agent/threads/:threadId", ({ params }) => {
        deletedId = Number(params.threadId);
        currentThreads = currentThreads.filter((t) => t.id !== deletedId);
        return HttpResponse.json({});
      }),
    );

    const qc = makeQueryClient();
    const { rerender } = renderAgentScreen(7, qc);

    const listCol = screen.getByTestId("agent-threads-column");
    expect(
      await within(listCol).findByText("Post para el lunes"),
    ).toBeInTheDocument();
    expect(within(listCol).getByText("Por confirmar")).toBeInTheDocument();
    expect(within(listCol).getByText("Resumen del mes")).toBeInTheDocument();

    const activeLink7 = within(listCol).getByRole("link", {
      name: /Post para el lunes/i,
    });
    expect(activeLink7).toHaveAttribute("aria-current", "page");
    expect(threadsFetches).toBe(1);

    // Switch to thread #5 without unmounting or refetching the thread list
    mockPathname = "/accounts/1/agent/5";
    rerender(
      <QueryClientProvider client={qc}>
        <AgentShell list={<AgentThreadList accountId="1" />}>
          <AgentChatView accountId="1" threadId={5} />
        </AgentShell>
      </QueryClientProvider>,
    );

    expect(
      await screen.findByText(
        "Tuviste 12 publicaciones con un alcance total de 18.400 cuentas.",
      ),
    ).toBeInTheDocument();
    expect(
      within(listCol).getByRole("link", { name: /Resumen del mes/i }),
    ).toHaveAttribute("aria-current", "page");
    expect(threadsFetches).toBe(1);

    // Mobile "Chats" button opens the thread column
    fireEvent.click(screen.getByRole("button", { name: /^Chats$/i }));
    expect(listCol.className).toContain("flex");

    // Delete active thread #5 after confirmation
    vi.spyOn(window, "confirm").mockReturnValueOnce(true);
    fireEvent.click(
      within(listCol).getByRole("button", {
        name: "Borrar chat Resumen del mes",
      }),
    );

    await waitFor(() => expect(deletedId).toBe(5));
    expect(push).toHaveBeenCalledWith("/accounts/1/agent");
    await waitFor(() =>
      expect(
        within(listCol).queryByText("Resumen del mes"),
      ).not.toBeInTheDocument(),
    );
  });

  it("muestra 'Todavía no tenés chats.' cuando la lista viene vacía", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/agent/threads", () =>
        HttpResponse.json({ threads: [] }),
      ),
    );

    renderAgentScreen(null);

    expect(
      await screen.findByText("Todavía no tenés chats."),
    ).toBeInTheDocument();
  });
});

describe("Agente — enviar un mensaje, burbuja optimista, 'Pensando…' y composer", () => {
  it("muestra la burbuja optimista y 'Pensando…' al enviar y luego los reemplaza por el Chat devuelto", async () => {
    let resolveTurn!: (thread: AgentThread) => void;
    let receivedPayload: unknown = null;

    server.use(
      http.post("*/api/v1/accounts/1/agent/threads", async ({ request }) => {
        receivedPayload = await request.json();
        const created = await new Promise<AgentThread>((resolve) => {
          resolveTurn = resolve;
        });
        return HttpResponse.json(created);
      }),
    );

    renderAgentScreen(null);

    // Wait for empty state greeting and 3 suggestions
    expect(
      await screen.findByText(/Hola, soy el agente de AloStudio/i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "Armá una publicación para mañana a las 10 en todos mis canales",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "¿Qué tengo programado esta semana?",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "¿Cómo les fue a mis publicaciones del último mes?",
      }),
    ).toBeInTheDocument();

    const textarea = screen.getByLabelText("Mensaje para el agente");
    const sendBtn = screen.getByRole("button", { name: "Enviar mensaje" });
    expect(sendBtn).toBeDisabled();

    // Shift+Enter does not submit
    fireEvent.change(textarea, {
      target: { value: "Revisá mis posts de esta semana" },
    });
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: true });
    expect(receivedPayload).toBeNull();

    // Enter submits immediately
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: false });

    // Optimistic user bubble + "Pensando…" appear right away
    expect(
      await screen.findByText("Revisá mis posts de esta semana"),
    ).toBeInTheDocument();
    const thinking = screen.getByText("Pensando…");
    expect(thinking).toBeInTheDocument();
    expect(thinking.closest(".lattice-loader")).toHaveAttribute("data-status", "working");
    expect(textarea).toHaveValue("");

    await waitFor(() =>
      expect(receivedPayload).toMatchObject({
        content: "Revisá mis posts de esta semana",
      }),
    );
    expect(
      typeof (receivedPayload as { timezone?: unknown }).timezone,
    ).toBe("string");
    expect(
      ((receivedPayload as { timezone: string }).timezone || "").length,
    ).toBeGreaterThan(0);

    // Resolve the backend turn
    resolveTurn({
      id: 12,
      title: "Posts de la semana",
      created_at: "2026-10-30T15:00:00Z",
      updated_at: "2026-10-30T15:00:08Z",
      items: [
        {
          id: 101,
          kind: "user",
          content: "Revisá mis posts de esta semana",
          created_at: "2026-10-30T15:00:00Z",
        },
        {
          id: 102,
          kind: "tool",
          tool: "list_publications",
          status: "done",
          label: "Consultó tu calendario",
          detail: "2 publicaciones programadas",
          publication_id: 44,
          created_at: "2026-10-30T15:00:04Z",
        },
        {
          id: 103,
          kind: "assistant",
          content: "Tenés dos publicaciones listas:\n- Martes 10:00\n- Jueves 18:00",
          created_at: "2026-10-30T15:00:08Z",
        },
      ],
      pending_action: null,
    });

    expect(
      await screen.findByText(/Tenés dos publicaciones listas:/),
    ).toBeInTheDocument();
    expect(screen.queryByText("Pensando…")).not.toBeInTheDocument();
    expect(screen.getByText("Consultó tu calendario")).toBeInTheDocument();
    expect(screen.getByText("2 publicaciones programadas")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Ver en el calendario" }),
    ).toHaveAttribute("href", "/accounts/1/publications?publication=44");
    expect(push).toHaveBeenCalledWith("/accounts/1/agent/12");
  });

  it("muestra el contador desde 3500 caracteres y bloquea el envío por encima de 4000", async () => {
    renderAgentScreen(null);
    await screen.findByText(/Hola, soy el agente de AloStudio/i);

    const textarea = screen.getByLabelText("Mensaje para el agente");
    const sendBtn = screen.getByRole("button", { name: "Enviar mensaje" });

    fireEvent.change(textarea, { target: { value: "a".repeat(3499) } });
    expect(screen.queryByText(/\/4000$/)).not.toBeInTheDocument();

    fireEvent.change(textarea, { target: { value: "a".repeat(3500) } });
    expect(screen.getByText("3500/4000")).toBeInTheDocument();
    expect(sendBtn).not.toBeDisabled();

    fireEvent.change(textarea, { target: { value: "a".repeat(4001) } });
    expect(screen.getByText("4001/4000")).toBeInTheDocument();
    expect(sendBtn).toBeDisabled();
  });
});

describe("Agente — captura y voz (las del «?»)", () => {
  it("adjunta una captura, la muestra y la manda aunque no haya texto", async () => {
    let receivedPayload: { content?: string; image?: string } | null = null;
    server.use(
      http.get("*/api/v1/accounts/1/agent", () =>
        HttpResponse.json({ ...DEFAULT_STATUS, media: true }),
      ),
      http.post("*/api/v1/accounts/1/agent/threads", async ({ request }) => {
        receivedPayload = (await request.json()) as typeof receivedPayload;
        return HttpResponse.json(THREAD_5);
      }),
    );

    const { container } = renderAgentScreen(null);
    await screen.findByText(/Hola, soy el agente de AloStudio/i);
    const input = container.querySelector<HTMLInputElement>('input[type="file"]');
    expect(input).not.toBeNull();

    // A GIF is not read: it says why and attaches nothing.
    const gif = new File([new Uint8Array([71, 73, 70])], "anim.gif", { type: "image/gif" });
    fireEvent.change(input!, { target: { files: [gif] } });
    expect(await screen.findByRole("alert")).toHaveTextContent("Ese archivo no sirve");

    const png = new File([new Uint8Array([137, 80, 78, 71])], "pantalla.png", {
      type: "image/png",
    });
    fireEvent.change(input!, { target: { files: [png] } });
    expect(await screen.findByText("pantalla.png")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Enviar mensaje" }));
    await waitFor(() => expect(receivedPayload).not.toBeNull());
    expect(receivedPayload!.content).toBe("");
    expect(receivedPayload!.image).toMatch(/^data:image\/png;base64,/);
    await waitFor(() => expect(screen.queryByText("pantalla.png")).not.toBeInTheDocument());
  });

  it("si solo entiende la voz, muestra el micrófono y no las capturas", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/agent", () =>
        HttpResponse.json({ ...DEFAULT_STATUS, media: false, voice: true }),
      ),
    );
    const { container } = renderAgentScreen(null);
    expect(await screen.findByRole("button", { name: "Preguntar con la voz" })).toBeEnabled();
    expect(container.querySelector('input[type="file"]')).toBeNull();
  });

  it("sin IA para leerlas no muestra los botones", async () => {
    const { container } = renderAgentScreen(null);
    await screen.findByText(/Hola, soy el agente de AloStudio/i);
    expect(container.querySelector('input[type="file"]')).toBeNull();
    expect(screen.queryByRole("button", { name: "Preguntar con la voz" })).not.toBeInTheDocument();
  });
});

describe("Agente — tarjeta de confirmación (confirmar y cancelar)", () => {
  it("renderiza la vista previa y al confirmar pega a /actions/{id}/confirm, actualiza el chat e invalida publicaciones", async () => {
    let confirmedUrl = "";
    const confirmedThread: AgentThread = {
      ...THREAD_7_PENDING,
      updated_at: "2026-10-30T14:03:00Z",
      items: [
        ...THREAD_7_PENDING.items.slice(0, 2),
        {
          id: 35,
          kind: "tool",
          tool: "create_publication",
          status: "done",
          label: "Programó la publicación",
          detail: null,
          publication_id: 88,
          created_at: "2026-10-30T14:02:55Z",
        },
        {
          id: 36,
          kind: "assistant",
          content: "¡Listo! Ya quedó programada tu publicación para el lunes.",
          created_at: "2026-10-30T14:03:00Z",
        },
      ],
      pending_action: null,
    };

    server.use(
      http.post(
        "*/api/v1/accounts/1/agent/threads/7/actions/call_Q2x9/confirm",
        ({ request }) => {
          confirmedUrl = new URL(request.url).pathname;
          return HttpResponse.json(confirmedThread);
        },
      ),
    );

    const qc = makeQueryClient();
    const invalidateSpy = vi.spyOn(qc, "invalidateQueries");
    renderAgentScreen(7, qc);

    const card = await screen.findByTestId("agent-pending-action-card");
    expect(within(card).getByText("Programar publicación")).toBeInTheDocument();
    expect(within(card).getByText("Tienda Salto")).toBeInTheDocument();
    expect(within(card).getByRole("img", { name: "Instagram" })).toBeInTheDocument();
    expect(within(card).getByText(/^Sale el /)).toBeInTheDocument();
    expect(
      within(card).getByText(
        "Si querés cambiar algo, escribilo y el agente arma una nueva propuesta.",
      ),
    ).toBeInTheDocument();

    // Long text offers "Ver más"
    const verMasBtn = within(card).getByRole("button", { name: "Ver más" });
    fireEvent.click(verMasBtn);
    expect(
      within(card).getByRole("button", { name: "Ver menos" }),
    ).toBeInTheDocument();

    // Video thumbnail has preload="metadata" and no controls
    const videoEl = card.querySelector("video");
    expect(videoEl).not.toBeNull();
    expect(videoEl).toHaveAttribute("preload", "metadata");
    expect(videoEl).not.toHaveAttribute("controls");

    // Confirm action
    fireEvent.click(within(card).getByRole("button", { name: "Programar" }));

    expect(
      await screen.findByText(
        "¡Listo! Ya quedó programada tu publicación para el lunes.",
      ),
    ).toBeInTheDocument();
    expect(confirmedUrl).toContain(
      "/api/v1/accounts/1/agent/threads/7/actions/call_Q2x9/confirm",
    );
    expect(
      screen.queryByTestId("agent-pending-action-card"),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Ver en el calendario" }),
    ).toHaveAttribute("href", "/accounts/1/publications?publication=88");

    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: ["publications", "1"],
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: ["publication", "1", 88],
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: ["publication-analytics", "1"],
    });
  });

  it("al cancelar pega a /actions/{id}/reject y muestra el chat sin la acción pendiente", async () => {
    let rejectedUrl = "";
    const rejectedThread: AgentThread = {
      ...THREAD_7_PENDING,
      items: [
        ...THREAD_7_PENDING.items.slice(0, 2),
        {
          id: 35,
          kind: "tool",
          tool: "create_publication",
          status: "rejected",
          label: "Propuesta cancelada",
          detail: null,
          publication_id: null,
          created_at: "2026-10-30T14:02:30Z",
        },
      ],
      pending_action: null,
    };

    server.use(
      http.post(
        "*/api/v1/accounts/1/agent/threads/7/actions/call_Q2x9/reject",
        ({ request }) => {
          rejectedUrl = new URL(request.url).pathname;
          return HttpResponse.json(rejectedThread);
        },
      ),
    );

    renderAgentScreen(7);

    const card = await screen.findByTestId("agent-pending-action-card");
    fireEvent.click(within(card).getByRole("button", { name: "Cancelar" }));

    expect(await screen.findByText("Propuesta cancelada")).toBeInTheDocument();
    expect(rejectedUrl).toContain(
      "/api/v1/accounts/1/agent/threads/7/actions/call_Q2x9/reject",
    );
    expect(
      screen.queryByTestId("agent-pending-action-card"),
    ).not.toBeInTheDocument();
  });

  it("muestra 'Se va a borrar esta publicación' para cancel_publication y 'Sale en los próximos minutos' cuando scheduled_for es null", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/agent/threads/7", () =>
        HttpResponse.json({
          ...THREAD_7_PENDING,
          pending_action: {
            id: "call_del_1",
            tool: "cancel_publication",
            title: "Borrar publicación",
            confirm_label: "Borrar",
            publication: {
              id: 55,
              content: "Post a cancelar",
              scheduled_for: "2026-11-05T14:00:00Z",
              channels: [{ id: 4, name: "Tienda Salto", network: "instagram" }],
              media: [],
            },
          },
        }),
      ),
    );

    const { unmount } = renderAgentScreen(7);

    const card = await screen.findByTestId("agent-pending-action-card");
    expect(
      within(card).getByText("Se va a borrar esta publicación"),
    ).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Borrar" })).toBeInTheDocument();

    unmount();

    server.use(
      http.get("*/api/v1/accounts/1/agent/threads/7", () =>
        HttpResponse.json({
          ...THREAD_7_PENDING,
          pending_action: {
            ...THREAD_7_PENDING.pending_action!,
            confirm_label: "Publicar ahora",
            publication: {
              ...THREAD_7_PENDING.pending_action!.publication,
              scheduled_for: null,
            },
          },
        }),
      ),
    );

    renderAgentScreen(7);
    const immediateCard = await screen.findByTestId("agent-pending-action-card");
    expect(
      within(immediateCard).getByText("Sale en los próximos minutos"),
    ).toBeInTheDocument();
    expect(
      within(immediateCard).getByRole("button", { name: "Publicar ahora" }),
    ).toBeInTheDocument();
  });

  it("un video de YouTube se aprueba viendo su título y quién lo puede ver", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/agent/threads/7", () =>
        HttpResponse.json({
          ...THREAD_7_PENDING,
          pending_action: {
            ...THREAD_7_PENDING.pending_action!,
            publication: {
              ...THREAD_7_PENDING.pending_action!.publication,
              channels: [
                { id: 5, name: "Mi canal", network: "youtube", settings: { title: "El taller" } },
              ],
            },
          },
        }),
      ),
    );

    renderAgentScreen(7);

    const card = await screen.findByTestId("agent-pending-action-card");
    expect(within(card).getByText("El taller")).toBeInTheDocument();
    // Sin elegir, YouTube lo deja privado.
    expect(within(card).getByText("Privado")).toBeInTheDocument();
  });

  it("cualquier otra acción muestra sus datos con nombres y se confirma igual", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/agent/threads/7", () =>
        HttpResponse.json({
          ...THREAD_7_PENDING,
          pending_action: {
            id: "call_msg_1",
            tool: "send_message",
            title: "Confirmá esta acción",
            confirm_label: "Confirmar",
            publication: null,
            details: [
              { label: "Conversación", value: "#12 · Ana" },
              { label: "Mensaje", value: "¡Hola Ana! Te confirmo el turno." },
            ],
          },
        }),
      ),
    );

    renderAgentScreen(7);

    const card = await screen.findByTestId("agent-pending-action-card");
    expect(within(card).getByText("Confirmá esta acción")).toBeInTheDocument();
    expect(within(card).getByText("#12 · Ana")).toBeInTheDocument();
    expect(
      within(card).getByText("¡Hola Ana! Te confirmo el turno."),
    ).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Confirmar" })).toBeInTheDocument();
    expect(within(card).queryByText("Sale en los próximos minutos")).toBeNull();
  });

  it("lo que pregunta Gmail antes de mandar se contesta con sus propias opciones", async () => {
    const mail = {
      id: "call_mail_1",
      tool: "gmail_send",
      title: "Mandar este correo",
      confirm_label: "Mandar",
      publication: null,
      details: [
        { label: "Para", value: "marta@toldos.example.com" },
        { label: "Texto", value: "Hola Marta" },
      ],
    };
    const approval = {
      message:
        "**Para:** marta@toldos.example.com  \nVer [el correo](https://malo.example) ![foto](https://malo.example/x.png)",
      question: "¿Permitir que AloStudio use send_message?",
      options: [
        { value: "ALLOW_ONCE", label: "Permitir una vez" },
        { value: "ALLOW_AUDIENCE_ALWAYS", label: "Permitir siempre a esta persona" },
        { value: "DENY_ONCE", label: "No permitir" },
      ],
    };
    const posted: string[] = [];
    server.use(
      http.get("*/api/v1/accounts/1/agent/threads/7", () =>
        HttpResponse.json({ ...THREAD_7_PENDING, pending_action: mail }),
      ),
      http.post(
        "*/api/v1/accounts/1/agent/threads/7/actions/call_mail_1/confirm",
        async ({ request }) => {
          posted.push(await request.text());
          return HttpResponse.json({
            ...THREAD_7_PENDING,
            pending_action:
              posted.length === 1
                ? { ...mail, title: "Gmail pide tu permiso", details: [], approval }
                : null,
          });
        },
      ),
    );

    renderAgentScreen(7);
    fireEvent.click(await screen.findByRole("button", { name: "Mandar" }));

    expect(await screen.findByText("Gmail pide tu permiso")).toBeInTheDocument();
    const card = screen.getByTestId("agent-pending-action-card");
    expect(within(card).getByText(approval.question)).toBeInTheDocument();
    // Its Markdown, without what a mail could sneak in.
    expect(await within(card).findByText("Para:")).toHaveProperty("tagName", "STRONG");
    expect(card).toHaveTextContent("Ver el correo");
    expect(within(card).queryByRole("link")).toBeNull();
    expect(within(card).queryByRole("img")).toBeNull();
    // Only its buttons, and the one they press is what goes back.
    expect(within(card).getAllByRole("button").map((b) => b.textContent)).toEqual([
      "Permitir una vez",
      "Permitir siempre a esta persona",
      "No permitir",
    ]);
    fireEvent.click(within(card).getByRole("button", { name: "No permitir" }));
    await waitFor(() =>
      expect(screen.queryByTestId("agent-pending-action-card")).not.toBeInTheDocument(),
    );
    expect(posted).toEqual(["", JSON.stringify({ choice: "DENY_ONCE" })]);
  });

  it("la pregunta de Gmail baja el chat hasta sus botones, y otra vez cuando crece", async () => {
    const mail = {
      id: "call_mail_1",
      tool: "gmail_send",
      title: "Mandar este correo",
      confirm_label: "Mandar",
      publication: null,
      details: [],
    };
    let ask!: () => void;
    server.use(
      http.get("*/api/v1/accounts/1/agent/threads/7", () =>
        HttpResponse.json({ ...THREAD_7_PENDING, pending_action: mail }),
      ),
      http.post(
        "*/api/v1/accounts/1/agent/threads/7/actions/call_mail_1/confirm",
        async () => {
          await new Promise<void>((resolve) => {
            ask = resolve;
          });
          return HttpResponse.json({
            ...THREAD_7_PENDING,
            pending_action: {
              ...mail,
              title: "Gmail pide tu permiso",
              approval: {
                message: "Para: marta@toldos.example.com",
                question: "¿Permitir que AloStudio use send_message?",
                options: [{ value: "DENY_ONCE", label: "No permitir" }],
              },
            },
          });
        },
      ),
    );
    const resizeList = stubListSize();

    renderAgentScreen(7);
    const send = await screen.findByRole("button", { name: "Mandar" });
    const list = send.closest(".overflow-y-auto") as HTMLElement;
    fireEvent.click(send);
    await waitFor(() => expect(ask).toBeDefined());
    // They go up to read while it waits.
    scrollList(list, 600);
    scrollList(list, 100);
    ask();
    await screen.findByText("Gmail pide tu permiso");
    expect(list.scrollTop).toBe(900);

    list.scrollTop = 0;
    resizeList();
    expect(list.scrollTop).toBe(900);
  });
});

describe("Agente — el chat sigue lo último", () => {
  it("si la lista se achica o escriben sigue abajo, salvo que hayan subido a leer", async () => {
    const resizeList = stubListSize();
    renderAgentScreen(5);
    const list = (await screen.findByText(/Tuviste 12 publicaciones/)).closest(
      ".overflow-y-auto",
    ) as HTMLElement;
    expect(list.scrollTop).toBe(900);
    const write = (value: string) =>
      fireEvent.change(screen.getByLabelText("Mensaje para el agente"), {
        target: { value },
      });

    scrollList(list, 600);
    resizeList();
    expect(list.scrollTop).toBe(900);
    // Measuring the text pulls the list up without resizing it.
    list.scrollTop = 500;
    write("Una línea\nOtra");
    expect(list.scrollTop).toBe(900);

    scrollList(list, 200);
    resizeList();
    write("Una línea\nOtra\nOtra más");
    expect(list.scrollTop).toBe(200);

    // Back at the bottom.
    scrollList(list, 590);
    resizeList();
    expect(list.scrollTop).toBe(900);
  });

  it("el saludo de un chat nuevo se lee desde arriba", async () => {
    const resizeList = stubListSize();
    renderAgentScreen(null);
    const list = (await screen.findByText(/Hola, soy el agente/)).closest(
      ".overflow-y-auto",
    ) as HTMLElement;
    resizeList();
    expect(list.scrollTop).toBe(0);
    scrollList(list, 590);
    resizeList();
    expect(list.scrollTop).toBe(590);
  });

  it("también en el celular el alto es fijo: se desplazan los mensajes, no la página", () => {
    renderAgentScreen(5);
    const frame = screen.getByTestId("agent-threads-column").parentElement;
    expect(frame?.className).toMatch(/(^| )h-\[calc\(100dvh/);
  });
});

describe("Agente — errores del backend (503, 502, 409, 422) y sugerencias", () => {
  it("envía una sugerencia al tocarla y muestra el message si el backend responde 503", async () => {
    let sentBody: unknown = null;
    server.use(
      http.post("*/api/v1/accounts/1/agent/threads", async ({ request }) => {
        sentBody = await request.json();
        return HttpResponse.json(
          { message: "Falta configurar la clave de OpenAI." },
          { status: 503 },
        );
      }),
    );

    renderAgentScreen(null);

    const suggestionBtn = await screen.findByRole("button", {
      name: "¿Qué tengo programado esta semana?",
    });
    fireEvent.click(suggestionBtn);

    await waitFor(() =>
      expect(sentBody).toMatchObject({
        content: "¿Qué tengo programado esta semana?",
      }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Falta configurar la clave de OpenAI.",
    );
  });
  it("ante un 502 muestra el message junto al composer, no repone el texto y vuelve a pedir el chat con el mensaje guardado", async () => {
    let threadFetches = 0;
    let currentThread: AgentThread = { ...THREAD_5 };

    server.use(
      http.get("*/api/v1/accounts/1/agent/threads/5", () => {
        threadFetches += 1;
        return HttpResponse.json(currentThread);
      }),
      http.post(
        "*/api/v1/accounts/1/agent/threads/5/messages",
        async ({ request }) => {
          const body = (await request.json()) as { content: string };
          // The backend persisted the user's message before OpenAI timed out
          currentThread = {
            ...currentThread,
            items: [
              ...currentThread.items,
              {
                id: 99,
                kind: "user",
                content: body.content,
                created_at: "2026-10-30T16:00:00Z",
              },
            ],
          };
          return HttpResponse.json(
            { message: "OpenAI tardó demasiado en responder. Intentá de nuevo." },
            { status: 502 },
          );
        },
      ),
    );

    renderAgentScreen(5);

    expect(
      await screen.findByText(
        "Tuviste 12 publicaciones con un alcance total de 18.400 cuentas.",
      ),
    ).toBeInTheDocument();
    expect(threadFetches).toBe(1);

    const textarea = screen.getByLabelText("Mensaje para el agente");
    fireEvent.change(textarea, {
      target: { value: "Comparalo con el mes anterior" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Enviar mensaje" }));

    // Error message appears near composer
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "OpenAI tardó demasiado en responder. Intentá de nuevo.",
    );

    // Composer stays empty (not refilled) and the chat was refetched with the saved user message
    expect(textarea).toHaveValue("");
    await waitFor(() => expect(threadFetches).toBe(2));
    expect(
      await screen.findByText("Comparalo con el mes anterior"),
    ).toBeInTheDocument();
  });

  it("ante un 502 en el primer mensaje de un chat nuevo muestra el chat que quedó guardado", async () => {
    const saved: AgentThread = {
      id: 12,
      title: "Saludo",
      created_at: "2026-10-30T16:00:00Z",
      updated_at: "2026-10-30T16:00:00Z",
      items: [
        {
          id: 120,
          kind: "user",
          content: "Hola",
          created_at: "2026-10-30T16:00:00Z",
        },
      ],
      pending_action: null,
    };
    server.use(
      http.post("*/api/v1/accounts/1/agent/threads", () =>
        HttpResponse.json(
          {
            message: "El agente no respondió. Probá de nuevo en un momento.",
            thread_id: 12,
          },
          { status: 502 },
        ),
      ),
      http.get("*/api/v1/accounts/1/agent/threads/12", () =>
        HttpResponse.json(saved),
      ),
    );

    renderAgentScreen(null);

    const textarea = await screen.findByLabelText("Mensaje para el agente");
    fireEvent.change(textarea, { target: { value: "Hola" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar mensaje" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "El agente no respondió. Probá de nuevo en un momento.",
    );
    expect(
      await screen.findByRole("heading", { name: "Saludo" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Hola")).toBeInTheDocument();
    expect(textarea).toHaveValue("");
  });

  it("ante un 409 al confirmar vuelve a pedir el chat y conserva el mensaje de error visible", async () => {
    let currentThread: AgentThread = { ...THREAD_7_PENDING };

    server.use(
      http.get("*/api/v1/accounts/1/agent/threads/7", () =>
        HttpResponse.json(currentThread),
      ),
      http.post(
        "*/api/v1/accounts/1/agent/threads/7/actions/call_Q2x9/confirm",
        () => {
          currentThread = { ...THREAD_7_PENDING, pending_action: null };
          return HttpResponse.json(
            { message: "La acción ya no está pendiente." },
            { status: 409 },
          );
        },
      ),
    );

    renderAgentScreen(7);

    const card = await screen.findByTestId("agent-pending-action-card");
    fireEvent.click(within(card).getByRole("button", { name: "Programar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "La acción ya no está pendiente.",
    );
    await waitFor(() =>
      expect(
        screen.queryByTestId("agent-pending-action-card"),
      ).not.toBeInTheDocument(),
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "La acción ya no está pendiente.",
    );
  });

  it("ante un 422 muestra el message junto al composer", async () => {
    server.use(
      http.post("*/api/v1/accounts/1/agent/threads/5/messages", () =>
        HttpResponse.json(
          { message: "La zona horaria no es válida." },
          { status: 422 },
        ),
      ),
    );

    renderAgentScreen(5);
    await screen.findByText(
      "Tuviste 12 publicaciones con un alcance total de 18.400 cuentas.",
    );

    const textarea = screen.getByLabelText("Mensaje para el agente");
    fireEvent.change(textarea, { target: { value: "Hola" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar mensaje" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "La zona horaria no es válida.",
    );
    expect(textarea).toHaveValue("Hola");
  });
});

describe("Agente — enabled: false y can_write: false", () => {
  it("con enabled: false muestra el aviso de configuración en lugar del estado vacío, deshabilita el composer y deja leer chats viejos", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/agent", () =>
        HttpResponse.json({
          enabled: false,
          model: "gpt-5.4-mini",
          can_write: true,
        }),
      ),
    );

    const qc = makeQueryClient();
    const { rerender } = renderAgentScreen(null, qc);

    expect(
      await screen.findByText(
        "El agente todavía no está configurado. Un operador de la instalación tiene que cargar la clave de OpenAI en Ajustes → Instalación → Inteligencia artificial.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/Hola, soy el agente de AloStudio/i),
    ).not.toBeInTheDocument();
    expect(screen.getByLabelText("Mensaje para el agente")).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Enviar mensaje" }),
    ).toBeDisabled();

    // Existing thread remains readable while composer stays disabled
    mockPathname = "/accounts/1/agent/5";
    rerender(
      <QueryClientProvider client={qc}>
        <AgentShell list={<AgentThreadList accountId="1" />}>
          <AgentChatView accountId="1" threadId={5} />
        </AgentShell>
      </QueryClientProvider>,
    );

    expect(
      await screen.findByText(
        "Tuviste 12 publicaciones con un alcance total de 18.400 cuentas.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Mensaje para el agente")).toBeDisabled();
  });

  it("a un agente le muestra hasta dónde llega y oculta la sugerencia de armar publicación", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/agent", () =>
        HttpResponse.json({
          enabled: true,
          model: "gpt-5.4-mini",
          can_write: true,
          is_administrator: false,
        }),
      ),
    );

    renderAgentScreen(null);

    expect(
      await screen.findByText(
        "Ves y hacés lo mismo que en la Bandeja: las conversaciones de tus bandejas. La configuración de la cuenta la cambia un administrador.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "¿Qué conversaciones abiertas tengo sin responder?",
      }),
    ).toBeInTheDocument();

    expect(
      screen.getByText(/Hola, soy el agente de AloStudio/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", {
        name: "Armá una publicación para mañana a las 10 en todos mis canales",
      }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "¿Qué tengo programado esta semana?",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "¿Cómo les fue a mis publicaciones del último mes?",
      }),
    ).toBeInTheDocument();
  });
});
