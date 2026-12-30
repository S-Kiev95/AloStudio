import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
import { ConversationList } from "./conversation-list";
import { chooseListboxOption } from "@/components/ui/listbox-test-utils";

// The list drives its state off the URL; stub the App Router hooks so the
// component renders outside a Next.js router (empty params → defaults).
let mockParams = new URLSearchParams();
const mockReplace = vi.fn();
const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useSearchParams: () => mockParams,
  useRouter: () => ({ push: mockPush, replace: mockReplace }),
  usePathname: () => "/accounts/1/conversations",
}));

const conversation = {
  id: 42,
  status: "open",
  priority: null,
  unread_count: 2,
  inbox_id: 1,
  labels: [],
  meta: { sender: { id: 1, name: "Diana" }, channel: "api" },
  messages: [],
  last_non_activity_message: { content: "Hola, necesito ayuda" },
  timestamp: 1_700_000_000,
  last_activity_at: 1_700_000_000,
  created_at: 1_700_000_000,
};

const server = setupServer(
  http.get("*/custom_filters", () => HttpResponse.json([])),
  http.get("*/agents", () => HttpResponse.json([])),
  http.get("*/labels", () => HttpResponse.json({ payload: [] })),
  http.get("*/inboxes", () => HttpResponse.json({ payload: [] })),
  http.get("*/conversations", () =>
    HttpResponse.json({
      data: {
        meta: {
          mine_count: 1,
          assigned_count: 1,
          unassigned_count: 0,
          all_count: 1,
        },
        payload: [conversation],
      },
    }),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>{ui}</QueryClientProvider>,
  );
}

describe("ConversationList", () => {
  it("keeps every letter typed in the search and updates the URL once typing stops", async () => {
    mockReplace.mockClear();
    renderWithQuery(<ConversationList accountId="1" />);
    const input = screen.getByPlaceholderText("Buscar en los mensajes…");
    for (const value of ["e", "ez", "eze"]) {
      fireEvent.change(input, { target: { value } });
    }
    // The box shows what was typed right away, whatever the URL says.
    expect(input).toHaveValue("eze");
    expect(mockReplace).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(mockReplace).toHaveBeenCalledWith("/accounts/1/conversations?q=eze", {
        scroll: false,
      }),
    );
    expect(mockReplace).toHaveBeenCalledTimes(1);
  });

  it("keeps the channel and inbox pickers behind the filters button on a phone, unless in use", () => {
    const pickers = () => screen.getByTestId("conversation-filter-selects");
    const { unmount } = renderWithQuery(<ConversationList accountId="1" />);
    expect(pickers()).toHaveClass("max-sm:hidden");
    fireEvent.click(screen.getByRole("button", { name: "Filtros" }));
    expect(pickers()).not.toHaveClass("max-sm:hidden");
    unmount();

    mockParams = new URLSearchParams("inbox_id=1");
    renderWithQuery(<ConversationList accountId="1" />);
    expect(pickers()).not.toHaveClass("max-sm:hidden");
    mockParams = new URLSearchParams();
  });

  it("offers one channel option per channel the account has", async () => {
    server.use(
      http.get("*/inboxes", () =>
        HttpResponse.json({
          payload: [
            { id: 1, name: "Ventas", channel_type: "Channel::Whatsapp" },
            { id: 2, name: "Soporte", channel_type: "Channel::Whatsapp" },
            { id: 3, name: "SMS propio", channel_type: "Channel::Sms" },
            { id: 4, name: "Twilio", channel_type: "Channel::TwilioSms" },
          ],
        }),
      ),
    );
    renderWithQuery(<ConversationList accountId="1" />);
    fireEvent.click(await screen.findByRole("combobox", { name: "Canal" }));
    await waitFor(() =>
      expect(
        screen
          .getAllByRole("option")
          .map((o) => [o.textContent, o.getAttribute("data-value")]),
      ).toEqual([
        ["Todos los canales", ""],
        ["SMS", "Channel::Sms,Channel::TwilioSms"],
        ["WhatsApp", "Channel::Whatsapp"],
      ]),
    );
  });

  it("searching lists the matching messages, with the words marked", async () => {
    // F8: the answer is the line that matched, not the conversation.
    mockParams = new URLSearchParams("q=envio");
    server.use(
      http.get("*/api/v1/accounts/1/search/messages", ({ request }) => {
        expect(new URL(request.url).searchParams.get("q")).toBe("envio");
        return HttpResponse.json({
          payload: [
            {
              message_id: 901,
              conversation_id: 42,
              created_at: 1_700_000_000,
              message_type: "incoming",
              private: false,
              snippet: "¿Hacen Envío al interior?",
              highlights: [[7, 12]],
              match: "text",
              contact: { id: 1, name: "Diana" },
              inbox: { id: 1, name: "Ventas" },
            },
          ],
          meta: { page: 1, has_more: false },
        });
      }),
    );
    try {
      renderWithQuery(<ConversationList accountId="1" />);
      const mark = await screen.findByText("Envío");
      expect(mark.tagName).toBe("MARK");
      // Opens the conversation at that message, keeping the search.
      expect(mark.closest("a")).toHaveAttribute(
        "href",
        "/accounts/1/conversations/42?q=envio&message=901",
      );
    } finally {
      mockParams = new URLSearchParams();
    }
  });

  it("labels a hit found by meaning, which has none of the words", async () => {
    mockParams = new URLSearchParams("q=financiación");
    server.use(
      http.get("*/api/v1/accounts/1/search/messages", () =>
        HttpResponse.json({
          payload: [
            {
              message_id: 902,
              conversation_id: 42,
              created_at: 1_700_000_000,
              message_type: "incoming",
              private: false,
              snippet: "¿puedo pagarlo en 3 veces?",
              highlights: [],
              match: "meaning",
              contact: { id: 1, name: "Diana" },
              inbox: { id: 1, name: "Ventas" },
            },
          ],
          meta: { page: 1, has_more: false },
        }),
      ),
    );
    try {
      renderWithQuery(<ConversationList accountId="1" />);
      expect(await screen.findByText("Relacionado")).toBeInTheDocument();
      expect(screen.getByText("¿puedo pagarlo en 3 veces?")).toBeInTheDocument();
    } finally {
      mockParams = new URLSearchParams();
    }
  });

  it("labels a hit whose words are in an image", async () => {
    // F8: the text read in a screenshot or a receipt, not in any message.
    mockParams = new URLSearchParams("q=transferencia");
    server.use(
      http.get("*/api/v1/accounts/1/search/messages", () =>
        HttpResponse.json({
          payload: [
            {
              message_id: 903,
              conversation_id: 42,
              created_at: 1_700_000_000,
              message_type: "incoming",
              private: false,
              snippet: "Transferencia realizada",
              highlights: [[0, 13]],
              match: "text",
              in_audio: false,
              in_image: true,
              contact: { id: 1, name: "Diana" },
              inbox: { id: 1, name: "Ventas" },
            },
          ],
          meta: { page: 1, has_more: false },
        }),
      ),
    );
    try {
      renderWithQuery(<ConversationList accountId="1" />);
      expect(await screen.findByText("Imagen")).toBeInTheDocument();
      expect(screen.queryByText("Nota de voz")).not.toBeInTheDocument();
      expect((await screen.findByText("Transferencia")).tagName).toBe("MARK");
    } finally {
      mockParams = new URLSearchParams();
    }
  });

  it("renders conversations returned by the API", async () => {
    renderWithQuery(<ConversationList accountId="1" />);
    expect(await screen.findByText("Diana")).toBeInTheDocument();
    expect(
      await screen.findByText("Hola, necesito ayuda"),
    ).toBeInTheDocument();
    // unread badge
    expect(await screen.findByText("2")).toBeInTheDocument();
  });

  it("marks rows that came from an ad, and leaves the others unmarked", async () => {
    server.use(
      http.get("*/conversations", () =>
        HttpResponse.json({
          data: {
            meta: {
              mine_count: 2,
              assigned_count: 2,
              unassigned_count: 0,
              all_count: 2,
            },
            payload: [
              {
                ...conversation,
                id: 43,
                meta: { sender: { id: 2, name: "Bruno" }, channel: "api" },
                ad_referral: {
                  source: "ad",
                  ad_id: "120210000000000111",
                  headline: "20% OFF en toda la tienda",
                  click_id: null,
                  captured_at: 1_700_000_000,
                },
              },
              conversation, // organic — no referral
            ],
          },
        }),
      ),
    );
    renderWithQuery(<ConversationList accountId="1" />);

    expect(await screen.findByText("Bruno")).toBeInTheDocument();
    // Exactly one marker: the organic row must not get one.
    const marks = screen.getAllByLabelText(/^Vino de/);
    expect(marks).toHaveLength(1);
    expect(marks[0]).toHaveAccessibleName("Vino de 20% OFF en toda la tienda");
  });

  it("marks each row with its priority, and leaves the others unmarked", async () => {
    server.use(
      http.get("*/conversations", () =>
        HttpResponse.json({
          data: {
            meta: { mine_count: 3, assigned_count: 3, unassigned_count: 0, all_count: 3 },
            payload: [
              {
                ...conversation,
                id: 44,
                priority: "urgent",
                meta: { sender: { id: 3, name: "Rosario" }, channel: "api" },
              },
              {
                ...conversation,
                id: 45,
                priority: "low",
                meta: { sender: { id: 4, name: "Dalila" }, channel: "api" },
              },
              conversation, // no priority
            ],
          },
        }),
      ),
    );
    renderWithQuery(<ConversationList accountId="1" />);

    expect(await screen.findByText("Rosario")).toBeInTheDocument();
    const marks = screen.getAllByLabelText(/^Prioridad:/);
    expect(marks.map((m) => m.getAttribute("aria-label"))).toEqual([
      "Prioridad: Urgente",
      "Prioridad: Baja",
    ]);
  });

  it("bulk-assigns selected conversations to an agent", async () => {
    let assignBody: unknown = null;
    server.use(
      http.get("*/agents", () =>
        HttpResponse.json([{ id: 9, name: "Pedro" }]),
      ),
      http.post("*/bulk_actions", async ({ request }) => {
        assignBody = await request.json();
        return HttpResponse.json({ payload: { updated: [42] } });
      }),
    );
    renderWithQuery(<ConversationList accountId="1" />);

    // Select the conversation, then pick an agent in the bulk toolbar.
    fireEvent.click(await screen.findByLabelText("Seleccionar Diana"));
    await chooseListboxOption("Asignar a", "9");

    await waitFor(() => expect(assignBody).not.toBeNull());
    expect(assignBody).toEqual({
      type: "Conversation",
      ids: [42],
      fields: { assignee_id: 9 },
    });
  });

  it("bulk-adds a label to selected conversations", async () => {
    let labelBody: unknown = null;
    server.use(
      http.get("*/labels", () =>
        HttpResponse.json({ payload: [{ id: 3, title: "urgent" }] }),
      ),
      http.post("*/bulk_actions", async ({ request }) => {
        labelBody = await request.json();
        return HttpResponse.json({ payload: { updated: [42] } });
      }),
    );
    renderWithQuery(<ConversationList accountId="1" />);

    fireEvent.click(await screen.findByLabelText("Seleccionar Diana"));
    await chooseListboxOption("Etiquetar", "urgent");

    await waitFor(() => expect(labelBody).not.toBeNull());
    expect(labelBody).toEqual({
      type: "Conversation",
      ids: [42],
      fields: {},
      labels: { add: ["urgent"] },
    });
  });

  it("«Sin atender» pide sólo las que nadie contestó y se quita con un clic", async () => {
    mockParams = new URLSearchParams("status=open&unattended=1");
    mockPush.mockClear();
    let asked: URLSearchParams | null = null;
    server.use(
      http.get("*/conversations", ({ request }) => {
        asked = new URL(request.url).searchParams;
        return HttpResponse.json({
          data: {
            meta: { mine_count: 0, assigned_count: 0, unassigned_count: 1, all_count: 1 },
            payload: [conversation],
          },
        });
      }),
    );
    renderWithQuery(<ConversationList accountId="1" />);
    await screen.findByText("Diana");
    expect(asked!.get("status")).toBe("open");
    expect(asked!.get("conversation_type")).toBe("unattended");
    expect(screen.getByRole("button", { name: "Abiertas" })).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(screen.getByRole("button", { name: "Sin atender" }));
    expect(mockPush).toHaveBeenCalledWith(
      expect.stringMatching(/\?status=open$/),
      { scroll: false },
    );
    mockParams = new URLSearchParams();
  });

  it("pregunta antes de eliminar una vista guardada", async () => {
    let deletes = 0;
    server.use(
      http.get("*/custom_filters", () =>
        HttpResponse.json([
          { id: 5, name: "Urgentes", filter_type: "conversation", query: { payload: [] } },
        ]),
      ),
      http.delete("*/custom_filters/5", () => {
        deletes += 1;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const ask = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    renderWithQuery(<ConversationList accountId="1" />);
    const remove = await screen.findByRole("button", { name: "Eliminar vista Urgentes" });

    fireEvent.click(remove);
    await waitFor(() =>
      expect(ask).toHaveBeenCalledWith(
        '¿Eliminar la vista "Urgentes"? Las conversaciones no se borran.',
      ),
    );
    expect(deletes).toBe(0);

    fireEvent.click(remove);
    await waitFor(() => expect(deletes).toBe(1));
    ask.mockRestore();
  });

  describe("cuando un cambio en lote no sale", () => {
    beforeEach(() => useLiveToasts.setState({ toasts: [] }));

    it("avisa y deja la selección para probar de nuevo", async () => {
      server.use(
        http.post("*/bulk_actions", () => HttpResponse.json({ error: "x" }, { status: 500 })),
      );
      renderWithQuery(<ConversationList accountId="1" />);
      fireEvent.click(await screen.findByLabelText("Seleccionar Diana"));
      fireEvent.click(screen.getByRole("button", { name: "Resolver" }));

      await waitFor(() => expect(useLiveToasts.getState().toasts).toHaveLength(1));
      expect(useLiveToasts.getState().toasts[0]).toMatchObject({
        error: true,
        title: "No se pudo completar el cambio",
      });
      expect(screen.getByLabelText("Seleccionar Diana")).toBeChecked();
    });

    it("si cambió sólo una parte, dice cuántas y cuáles faltaron", async () => {
      server.use(
        http.get("*/conversations", () =>
          HttpResponse.json({
            data: {
              meta: { mine_count: 0, assigned_count: 0, unassigned_count: 2, all_count: 2 },
              payload: [
                conversation,
                { ...conversation, id: 43, meta: { ...conversation.meta, sender: { id: 2, name: "Pedro" } } },
              ],
            },
          }),
        ),
        http.post("*/bulk_actions", () => HttpResponse.json({ payload: { updated: [42] } })),
      );
      renderWithQuery(<ConversationList accountId="1" />);
      fireEvent.click(await screen.findByLabelText("Seleccionar Diana"));
      fireEvent.click(screen.getByLabelText("Seleccionar Pedro"));
      fireEvent.click(screen.getByRole("button", { name: "Resolver" }));

      await waitFor(() => expect(useLiveToasts.getState().toasts).toHaveLength(1));
      expect(useLiveToasts.getState().toasts[0]).toMatchObject({
        title: "Se cambiaron 1 de 2",
        description: "Quedaron sin cambiar: Pedro.",
      });
    });
  });
});
