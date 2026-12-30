import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

import { useLiveToasts } from "@/components/shell/live-toasts";
import { PHONE_SCREEN } from "@/lib/phone";
import { ConversationView } from "./conversation-view";

let mockViewParams = new URLSearchParams();
const mockReplace = vi.fn();
vi.mock("next/navigation", () => ({
  useSearchParams: () => mockViewParams,
  useRouter: () => ({ push: vi.fn(), replace: mockReplace }),
  usePathname: () => "/accounts/1/conversations/18",
}));
import { INBOX_DETAILS_COLLAPSED_KEY } from "./inbox-shell";

const baseConversation = {
  id: 18,
  status: "open",
  priority: "medium",
  unread_count: 0,
  inbox_id: 2,
  labels: ["soporte"],
  meta: {
    sender: { id: 55, name: "Lucía Fernández" },
    channel: "Channel::Whatsapp",
    assignee: { id: 4, name: "Sofía Costa" },
    team: null,
  },
  messages: [],
  timestamp: 1_700_000_000,
  last_activity_at: 1_700_000_000,
  created_at: 1_700_000_000,
  additional_attributes: {},
};

const server = setupServer(
  http.get("*/api/v1/accounts/:accountId/conversations/18", () =>
    HttpResponse.json(baseConversation),
  ),
  http.get("*/api/v1/accounts/:accountId/conversations/18/messages", () =>
    HttpResponse.json({
      meta: {},
      payload: [
        {
          id: 300,
          content: "Buen día, quería consultar el estado del pedido",
          message_type: 0,
          content_type: "text",
          status: "sent",
          created_at: 1_700_000_000,
          private: false,
          sender: { id: 55, name: "Lucía Fernández", type: "contact" },
        },
      ],
    }),
  ),
  http.get("*/api/v1/accounts/:accountId/conversations/18/participants", () =>
    HttpResponse.json([{ id: 8, name: "Mateo Ruiz", email: "mateo@test.com" }]),
  ),
  http.get("*/api/v1/accounts/:accountId/contacts/55", () =>
    HttpResponse.json({
      payload: {
        id: 55,
        name: "Lucía Fernández",
        email: "lucia@ejemplo.com",
        phone_number: "+5491144556677",
        custom_attributes: {},
      },
    }),
  ),
  http.get("*/api/v1/accounts/:accountId/contacts/55/notes", () =>
    HttpResponse.json([]),
  ),
  http.get("*/api/v1/accounts/:accountId/conversations", () =>
    HttpResponse.json({
      data: {
        meta: {
          mine_count: 0,
          assigned_count: 0,
          unassigned_count: 0,
          all_count: 0,
        },
        payload: [],
      },
    }),
  ),
  http.get("*/api/v1/accounts/:accountId/custom_attribute_definitions", () =>
    HttpResponse.json([]),
  ),
  http.get("*/api/v1/accounts/:accountId/agents", () =>
    HttpResponse.json([
      {
        id: 4,
        name: "Sofía Costa",
        email: "sofia@test.com",
        availability_status: "online",
      },
    ]),
  ),
  http.get("*/api/v1/accounts/:accountId/teams", () => HttpResponse.json([])),
  http.get("*/api/v1/accounts/:accountId/labels", () =>
    HttpResponse.json({ payload: [{ id: 1, title: "soporte" }] }),
  ),
  http.get("*/api/v1/accounts/:accountId/macros", () =>
    HttpResponse.json({ payload: [] }),
  ),
  http.get("*/api/v1/accounts/:accountId/canned_responses", () =>
    HttpResponse.json([]),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
beforeEach(() => window.localStorage.clear());
afterEach(() => {
  server.resetHandlers();
  window.localStorage.clear();
});
afterAll(() => server.close());

function renderView() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ConversationView accountId="1" displayId={18} />
    </QueryClientProvider>,
  );
}

describe("ConversationView — el correo de quien escribe desde una web", () => {
  it("dice si lo comprobó, y en los demás canales nada", async () => {
    const on = (meta: object) =>
      server.use(
        http.get("*/api/v1/accounts/:accountId/conversations/18", () =>
          HttpResponse.json({ ...baseConversation, meta: { ...baseConversation.meta, ...meta } }),
        ),
      );

    on({ channel: "Channel::WebWidget", hmac_verified: true });
    const verified = renderView();
    expect(await screen.findByText("Correo verificado")).toBeInTheDocument();
    verified.unmount();

    on({ channel: "Channel::WebWidget", hmac_verified: false });
    const typed = renderView();
    expect(await screen.findByText("Sin verificar")).toBeInTheDocument();
    typed.unmount();

    on({ channel: "Channel::Whatsapp", hmac_verified: false });
    renderView();
    expect(await screen.findByText("lucia@ejemplo.com")).toBeInTheDocument();
    expect(screen.queryByText("Sin verificar")).toBeNull();
  });
});

describe("ConversationView — bloque de detalles plegable", () => {
  it("pliega AiHandoff, acciones y participantes juntos, muestra asignado y resumen de IA en el header y persiste", async () => {
    server.use(
      http.get("*/api/v1/accounts/:accountId/conversations/18", () =>
        HttpResponse.json({
          ...baseConversation,
          additional_attributes: {
            thread_control: {
              owner: "app",
              metadata: "Consulta por facturación",
            },
          },
        }),
      ),
    );

    const { unmount } = renderView();

    expect(
      await screen.findByText("La IA la derivó: Consulta por facturación"),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Asignar operador")).toBeInTheDocument();
    expect(await screen.findByText("Mateo Ruiz")).toBeInTheDocument();
    expect(
      screen.queryByTestId("collapsed-assignee-summary"),
    ).not.toBeInTheDocument();

    const toggleBtn = screen.getByRole("button", { name: "Ocultar detalles" });
    expect(toggleBtn).toHaveAttribute("title", "Ocultar detalles");
    expect(toggleBtn).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(toggleBtn);

    expect(window.localStorage.getItem(INBOX_DETAILS_COLLAPSED_KEY)).toBe("1");
    expect(screen.getByTestId("conversation-details-panel")).toHaveAttribute(
      "data-collapsed",
      "true",
    );
    expect(
      screen.queryByRole("button", { name: "Devolver a la IA" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Asignar operador")).not.toBeInTheDocument();
    expect(screen.queryByText("Participantes")).not.toBeInTheDocument();

    expect(
      screen.getByTestId("collapsed-assignee-summary"),
    ).toHaveTextContent("Asignada a Sofía Costa");
    expect(screen.getByTestId("collapsed-ai-summary")).toHaveTextContent(
      "La IA la derivó: Consulta por facturación",
    );

    // Persiste al desmontar y volver a montar.
    unmount();
    renderView();

    expect(
      await screen.findByTestId("collapsed-assignee-summary"),
    ).toHaveTextContent("Asignada a Sofía Costa");
    expect(
      screen.getByRole("button", { name: "Mostrar detalles" }),
    ).toHaveAttribute("aria-expanded", "false");
  });

  it("muestra Sin asignar y Responde la IA de Meta en el header cuando está plegado", async () => {
    window.localStorage.setItem(INBOX_DETAILS_COLLAPSED_KEY, "1");
    server.use(
      http.get("*/api/v1/accounts/:accountId/conversations/18", () =>
        HttpResponse.json({
          ...baseConversation,
          meta: {
            ...baseConversation.meta,
            assignee: null,
          },
          additional_attributes: {
            thread_control: { owner: "ai_agent" },
          },
        }),
      ),
    );

    renderView();

    expect(
      await screen.findByText("Buen día, quería consultar el estado del pedido"),
    ).toBeInTheDocument();
    expect(
      screen.getByTestId("collapsed-assignee-summary"),
    ).toHaveTextContent("Sin asignar");
    expect(screen.getByTestId("collapsed-ai-summary")).toHaveTextContent(
      "Responde la IA de Meta",
    );
  });
});

describe("ConversationView — abierta desde una búsqueda (F8)", () => {
  it("pide la ventana alrededor del mensaje, lo marca y ofrece volver a lo último", async () => {
    mockViewParams = new URLSearchParams("q=envio&message=777");
    // jsdom has no layout, so no scrollIntoView; record the call instead.
    const scrolled: Element[] = [];
    Element.prototype.scrollIntoView = function (this: Element) {
      scrolled.push(this);
    };
    let requested = "";
    server.use(
      http.get(
        "*/api/v1/accounts/:accountId/conversations/18/messages",
        ({ request }) => {
          requested = new URL(request.url).search;
          return HttpResponse.json({
            meta: {},
            payload: [
              {
                id: 776,
                content: "antes",
                message_type: 0,
                created_at: 1_700_000_000,
                attachments: [],
                content_attributes: {},
              },
              {
                id: 777,
                content: "el envío sale mañana",
                message_type: 1,
                created_at: 1_700_000_100,
                attachments: [],
                content_attributes: {},
              },
            ],
          });
        },
      ),
    );
    try {
      renderView();
      expect(
        await screen.findByText("Estás viendo un mensaje anterior."),
      ).toBeInTheDocument();
      const target = (await screen.findByText("el envío sale mañana")).closest(
        "[data-message-id]",
      );
      expect(target).toHaveAttribute("data-message-id", "777");
      expect(target?.className).toContain("ring-2");
      expect(requested).toBe("?around=777");
      expect(scrolled).toContain(target);

      fireEvent.click(screen.getByRole("button", { name: "Ir a lo último" }));
      // Drops only `message`; the search stays for the list on the left.
      expect(mockReplace).toHaveBeenCalledWith(
        "/accounts/1/conversations/18?q=envio",
      );
    } finally {
      mockViewParams = new URLSearchParams();
    }
  });
});

describe("ConversationView — buscar dentro del chat (F8)", () => {
  it("busca sólo en esta conversación y abre el chat en el mensaje elegido", async () => {
    mockReplace.mockClear();
    let asked = null as URLSearchParams | null;
    server.use(
      http.get("*/api/v1/accounts/1/search/messages", ({ request }) => {
        asked = new URL(request.url).searchParams;
        return HttpResponse.json({
          payload: [
            {
              message_id: 555,
              conversation_id: 18,
              created_at: 1_700_000_000,
              message_type: "incoming",
              private: false,
              snippet: "¿puedo pagarlo en 3 veces?",
              highlights: [],
              match: "meaning",
              contact: { id: 55, name: "Lucía Fernández" },
              inbox: { id: 2, name: "WhatsApp" },
            },
          ],
          meta: { page: 1, has_more: false },
        });
      }),
    );
    renderView();

    fireEvent.click(
      await screen.findByRole("button", { name: "Buscar en esta conversación" }),
    );
    fireEvent.change(screen.getByPlaceholderText("Buscar en este chat…"), {
      target: { value: "financiación" },
    });

    const hit = await screen.findByText("¿puedo pagarlo en 3 veces?");
    expect(asked?.get("conversation_id")).toBe("18");
    expect(asked?.get("q")).toBe("financiación");
    expect(screen.getByText("Relacionado")).toBeInTheDocument();

    fireEvent.click(hit);
    expect(mockReplace).toHaveBeenCalledWith(
      "/accounts/1/conversations/18?message=555",
    );
  });
});

describe("ConversationView — no leídos", () => {
  it("marca la conversación como vista al abrirla, para que se vaya el contador", async () => {
    let seen = 0;
    server.use(
      http.post(
        "*/api/v1/accounts/:accountId/conversations/18/update_last_seen",
        () => {
          seen += 1;
          return new HttpResponse(null, { status: 200 });
        },
      ),
    );
    renderView();
    await screen.findByText("Buen día, quería consultar el estado del pedido");
    await waitFor(() => expect(seen).toBe(1));
  });
});

describe("ConversationView — notas de cierre (F17)", () => {
  it("con las notas prendidas, Resolver pide el motivo y cierra con él", async () => {
    // jsdom ships <dialog> without showModal/close.
    HTMLDialogElement.prototype.showModal = function () {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
      this.open = false;
    };
    let closed: unknown = null;
    let toggled = false;
    server.use(
      http.get("*/api/v1/accounts/:accountId/closing_notes/settings", () =>
        HttpResponse.json({ enabled: true, required: true, categories: ["Se inscribió"] }),
      ),
      http.post("*/api/v1/accounts/:accountId/closing_notes/18", async ({ request }) => {
        closed = await request.json();
        return HttpResponse.json({ status: "resolved", category: "Se inscribió", note: null });
      }),
      http.post("*/api/v1/accounts/:accountId/conversations/18/toggle_status", () => {
        toggled = true;
        return HttpResponse.json({ payload: { current_status: "resolved" } });
      }),
    );
    renderView();
    // The dialog is there (closed) once the account's settings arrived.
    await waitFor(() => expect(document.querySelector("dialog")).not.toBeNull());

    fireEvent.click(screen.getByRole("button", { name: "Resolver" }));
    const dialog = await screen.findByRole("dialog", { name: "Resolver conversación" });
    fireEvent.click(within(dialog).getByRole("radio", { name: "Se inscribió" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Resolver" }));

    await waitFor(() => expect(closed).toEqual({ category: "Se inscribió", note: null }));
    expect(toggled).toBe(false);
  });

  it("sin notas de cierre, Resolver cambia el estado en pantalla de inmediato antes de que responda la red", async () => {
    let release!: () => void;
    server.use(
      http.post("*/api/v1/accounts/:accountId/conversations/18/toggle_status", async () => {
        await new Promise<void>((r) => {
          release = r;
        });
        return HttpResponse.json({ payload: { current_status: "resolved" } });
      }),
    );
    renderView();
    const resolveBtn = await screen.findByRole("button", { name: "Resolver" });
    fireEvent.click(resolveBtn);

    // Optimistic flip happens immediately while the POST is still in flight.
    expect(await screen.findByRole("button", { name: "Reabrir" })).toBeInTheDocument();
    release();
  });

  it("si Resolver falla, vuelve atrás y lo avisa con el nombre", async () => {
    useLiveToasts.setState({ toasts: [] });
    server.use(
      http.post("*/api/v1/accounts/:accountId/conversations/18/toggle_status", () =>
        HttpResponse.json({ error: "x" }, { status: 500 }),
      ),
    );
    renderView();
    await screen.findAllByText("Lucía Fernández");
    fireEvent.click(await screen.findByRole("button", { name: "Resolver" }));

    await waitFor(() => expect(useLiveToasts.getState().toasts).toHaveLength(1));
    expect(useLiveToasts.getState().toasts[0]).toMatchObject({
      error: true,
      title: "No se pudo cambiar el estado",
      description: "Lucía Fernández: quedó como estaba. Probá de nuevo.",
      href: "/accounts/1/conversations/18",
    });
    expect(await screen.findByRole("button", { name: "Resolver" })).toBeInTheDocument();
  });

  it("muestra autoría vía MCP en burbujas y permite enviar el borrador con un clic", async () => {
    let sentBody: unknown = null;
    server.use(
      http.get("*/api/v1/accounts/:accountId/conversations/18", () =>
        HttpResponse.json({
          id: 18,
          status: "open",
          priority: null,
          unread_count: 0,
          inbox_id: 2,
          labels: [],
          meta: {
            sender: { id: 7, name: "Lucía" },
            channel: "Channel::Api",
            assignee: null,
            team: null,
          },
          messages: [],
          timestamp: 1_700_000_000,
          last_activity_at: 1_700_000_000,
          created_at: 1_700_000_000,
          additional_attributes: {
            mcp_draft: {
              content: "Te reservo el turno del jueves a las 18.",
              app_name: "Claude",
              author_name: "Yamila",
            },
          },
        }),
      ),
      http.get("*/api/v1/accounts/:accountId/conversations/18/messages", () =>
        HttpResponse.json({
          meta: {},
          payload: [
            {
              id: 901,
              content: "Hola, ya revisé tu consulta.",
              message_type: 1,
              content_type: "text",
              status: "sent",
              created_at: 1_700_000_100,
              private: false,
              sender: { id: 1, name: "Yamila", type: "user" },
              additional_attributes: { via: "mcp", app_name: "Claude" },
            },
          ],
        }),
      ),
      http.post(
        "*/api/v1/accounts/:accountId/conversations/18/messages",
        async ({ request }) => {
          sentBody = await request.json();
          return HttpResponse.json({
            id: 902,
            content: "Te reservo el turno del jueves a las 18.",
            message_type: 1,
            content_type: "text",
            status: "sent",
            created_at: 1_700_000_200,
            private: false,
          });
        },
      ),
    );

    renderView();
    expect(
      await screen.findByText(/Enviado por Yamila vía Claude/),
    ).toBeInTheDocument();
    const banner = await screen.findByTestId("mcp-draft-banner");
    expect(banner).toHaveTextContent("Borrador de Yamila vía Claude");
    expect(banner).toHaveTextContent("Te reservo el turno del jueves a las 18.");

    fireEvent.click(within(banner).getByRole("button", { name: "Enviar" }));
    await waitFor(() => expect(sentBody).not.toBeNull());
    expect((sentBody as { content?: string }).content).toBe(
      "Te reservo el turno del jueves a las 18.",
    );
  });
});

describe("ConversationView — un mensaje que está saliendo", () => {
  // The backend stores it before it goes out, so the thread can bring it
  // while the send is still waiting for its answer.
  function chat(answer: () => Promise<Response>) {
    const thread: object[] = [];
    server.use(
      http.get("*/api/v1/accounts/:accountId/conversations/18/messages", () =>
        HttpResponse.json({ meta: {}, payload: thread }),
      ),
      http.post("*/api/v1/accounts/:accountId/conversations/18/messages", async ({ request }) => {
        const body = (await request.json()) as { content: string; content_attributes: object };
        thread.push({
          id: 301,
          content: body.content,
          content_attributes: body.content_attributes,
          message_type: 1,
          content_type: "text",
          status: "sent",
          created_at: 1_700_000_100,
          private: false,
        });
        return answer();
      }),
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ConversationView accountId="1" displayId={18} />
      </QueryClientProvider>,
    );
    return { qc, thread };
  }

  async function write(text: string) {
    const box = await screen.findByLabelText("Respuesta");
    fireEvent.change(box, { target: { value: text } });
    fireEvent.keyDown(box, { key: "Enter" });
  }

  it("se ve una sola vez aunque el hilo ya lo traiga guardado", async () => {
    let finish = () => {};
    const { qc, thread } = chat(async () => {
      await new Promise<void>((resolve) => (finish = resolve));
      return HttpResponse.json(thread[0]);
    });
    await write("Sale el martes");
    await waitFor(() => expect(thread).toHaveLength(1));

    await qc.refetchQueries({ queryKey: ["messages", "1", 18] });
    expect(screen.getAllByText("Sale el martes")).toHaveLength(1);
    expect(screen.getByText("Enviando…")).toBeInTheDocument();

    finish();
    await waitFor(() => expect(screen.queryByText("Enviando…")).toBeNull());
    expect(screen.getAllByText("Sale el martes")).toHaveLength(1);
  });

  it("si la respuesta se perdió pero quedó guardado, no ofrece mandarlo de nuevo", async () => {
    const { thread } = chat(async () => HttpResponse.error());
    await write("Sale el martes");
    await waitFor(() => expect(thread).toHaveLength(1));

    await waitFor(() => expect(screen.queryByText("Enviando…")).toBeNull());
    await waitFor(() => expect(screen.queryByRole("button", { name: "Reintentar" })).toBeNull());
    expect(screen.getAllByText("Sale el martes")).toHaveLength(1);
  });
});

describe("ConversationView — en el celular", () => {
  const desktopMatchMedia = window.matchMedia;
  beforeEach(() => {
    window.matchMedia = (query: string) =>
      ({ ...desktopMatchMedia(query), matches: query === PHONE_SCREEN }) as MediaQueryList;
  });
  afterEach(() => {
    window.matchMedia = desktopMatchMedia;
  });

  it("empieza con los detalles plegados y los abre sin cambiar la preferencia del escritorio", async () => {
    window.localStorage.setItem(INBOX_DETAILS_COLLAPSED_KEY, "0");
    renderView();

    expect(await screen.findByTestId("collapsed-assignee-summary")).toHaveTextContent(
      "Asignada a Sofía Costa",
    );
    expect(screen.queryByLabelText("Asignar operador")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Mostrar detalles" }));
    expect(screen.getByLabelText("Asignar operador")).toBeInTheDocument();
    expect(window.localStorage.getItem(INBOX_DETAILS_COLLAPSED_KEY)).toBe("0");
  });

  it("busca en el chat desde los detalles, que se cierran", async () => {
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Mostrar detalles" }));
    fireEvent.click(
      within(screen.getByTestId("conversation-details-panel")).getByRole("button", {
        name: "Buscar en esta conversación",
      }),
    );
    expect(screen.getByPlaceholderText("Buscar en este chat…")).toBeInTheDocument();
    expect(screen.getByTestId("conversation-details-panel")).toHaveAttribute(
      "data-collapsed",
      "true",
    );
  });

  it("en un chat se desplazan los mensajes, no la página; un correo se lee con la página", async () => {
    const chat = renderView();
    const message = await screen.findByText("Buen día, quería consultar el estado del pedido");
    expect(message.closest(".overflow-y-auto")).toHaveClass("basis-0", "max-lg:min-h-40");
    chat.unmount();

    server.use(
      http.get("*/api/v1/accounts/:accountId/conversations/18", () =>
        HttpResponse.json({
          ...baseConversation,
          meta: { ...baseConversation.meta, channel: "Channel::Email" },
        }),
      ),
    );
    renderView();
    const email = await screen.findByRole("article");
    expect(email.closest(".overflow-y-auto")).not.toHaveClass("basis-0");
  });
});

describe("ConversationView — cuando la conversación no carga", () => {
  it("el panel de contacto avisa y reintenta, en vez de decir que no hay contacto", async () => {
    let fails = true;
    server.use(
      http.get("*/api/v1/accounts/:accountId/conversations/18", () =>
        fails ? new HttpResponse(null, { status: 500 }) : HttpResponse.json(baseConversation),
      ),
    );
    renderView();
    const panel = screen.getByTestId("inbox-contact-panel");
    const retry = await within(panel).findByRole("button", { name: "Reintentar" });
    expect(within(panel).getByText("No se pudo cargar el contacto.")).toBeInTheDocument();
    expect(within(panel).queryByText(/Sin contacto asociado/)).not.toBeInTheDocument();

    fails = false;
    fireEvent.click(retry);
    expect(await within(panel).findByText("lucia@ejemplo.com")).toBeInTheDocument();
  });

  it("si falla sólo el contacto, también se puede reintentar", async () => {
    let fails = true;
    const ok = { payload: { id: 55, name: "Lucía Fernández", email: "lucia@ejemplo.com", custom_attributes: {} } };
    server.use(
      http.get("*/api/v1/accounts/:accountId/contacts/55", () =>
        fails ? new HttpResponse(null, { status: 500 }) : HttpResponse.json(ok),
      ),
    );
    renderView();
    const panel = screen.getByTestId("inbox-contact-panel");
    const retry = await within(panel).findByRole("button", { name: "Reintentar" });
    fails = false;
    fireEvent.click(retry);
    expect(await within(panel).findByText("lucia@ejemplo.com")).toBeInTheDocument();
  });

  it("si de verdad no tiene contacto, lo sigue diciendo", async () => {
    server.use(
      http.get("*/api/v1/accounts/:accountId/conversations/18", () =>
        HttpResponse.json({ ...baseConversation, meta: { ...baseConversation.meta, sender: null } }),
      ),
    );
    renderView();
    expect(await screen.findByText(/Sin contacto asociado/)).toBeInTheDocument();
  });
});
