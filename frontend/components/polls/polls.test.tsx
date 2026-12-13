import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import type { ReactNode } from "react";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { type AgentRequest, onAgentRequest } from "@/components/agent/agent-request";
import { ROLE_ADMINISTRATOR } from "@/lib/api/account";
import type { Message } from "@/lib/api/conversations";

import { PollMessage, isPollMessage } from "./poll-message";
import { PollPicker } from "./poll-picker";
import { PollsView } from "./polls-view";
import { TemplatePollField } from "./template-poll-field";

let sent: Record<string, unknown> | null = null;
let created: Record<string, unknown> | null = null;
let statsQuery: URLSearchParams | null = null;

const grid = Array.from({ length: 7 }, () => Array<number>(24).fill(0));
grid[0]![10] = 2;
const pollStats = {
  funnel: {
    messages: 3,
    failed: 0,
    reached: 3,
    delivered: 3,
    read: 2,
    answered: 2,
    pending: 1,
    delivery_rate: 100,
    read_rate: 66.7,
    response_rate: 66.7,
  },
  answers: { total: 2, contacts: 2 },
  timing: { measured: 2, median_minutes: 20, within_hour: 2, within_day: 2, later: 0 },
  by_day: [{ date: "2026-12-11", sends: 3, answers: 2 }],
  by_weekday_hour: grid,
  sources: [
    { key: "chat", label: null, messages: 1, reached: 1, read: 1, answered: 1, response_rate: 100, answers: 1 },
    {
      key: "campaign:5",
      label: "Promo diciembre",
      messages: 2,
      reached: 2,
      read: 1,
      answered: 1,
      response_rate: 50,
      answers: 1,
    },
  ],
  questions: [
    {
      key: "answer",
      label: "¿Qué curso te interesa?",
      type: "choice",
      required: true,
      answered: 2,
      skipped: 0,
      answered_rate: 100,
      options: [
        { option: "Excel", count: 0, percent: 0 },
        { option: "Inglés", count: 2, percent: 100 },
      ],
    },
  ],
  breakdown: [{ section: "Envíos", item: "Respondieron", value: 2, percent: 66.7 }],
};

const poll = {
  id: 4,
  question: "¿Qué curso te interesa?",
  options: ["Excel", "Inglés"],
  contact_attribute: null,
  answers: 2,
  created_at: "2026-12-11T10:00:00Z",
};

const server = setupServer(
  http.get("*/api/v1/profile", () =>
    HttpResponse.json({
      data: {
        id: 1,
        name: "Admin",
        email: "admin@alostudio.test",
        accounts: [{ id: 1, name: "AloStudio", role: ROLE_ADMINISTRATOR }],
      },
    }),
  ),
  http.get("*/api/v1/accounts/1/polls", () => HttpResponse.json({ payload: [poll] })),
  http.post("*/api/v1/accounts/1/polls", async ({ request }) => {
    created = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ ...poll, id: 5, ...created, answers: 0 });
  }),
  http.get("*/api/v1/accounts/1/polls/4", () =>
    HttpResponse.json({
      ...poll,
      results: [
        { option: "Excel", count: 0 },
        { option: "Inglés", count: 2 },
      ],
      responses: [
        {
          contact_id: 3,
          contact_name: "Ana Pérez",
          phone_number: "+59899111222",
          conversation_id: 8,
          option: "Inglés",
          answered_at: "2026-12-11T11:00:00Z",
        },
      ],
    }),
  ),
  http.get("*/api/v1/accounts/1/polls/4/stats", ({ request }) => {
    statsQuery = new URL(request.url).searchParams;
    return HttpResponse.json({ poll, ...pollStats });
  }),
  http.get("*/api/v1/accounts/1/agent", () =>
    HttpResponse.json({ enabled: true, modes: ["fast", "free"], model: "m", can_write: true }),
  ),
  http.post("*/api/v1/accounts/1/conversations/9/whatsapp/poll", async ({ request }) => {
    sent = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ id: 50 });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  sent = null;
  created = null;
  statsQuery = null;
});
afterAll(() => server.close());

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const baseMessage = {
  id: 1,
  content: "texto",
  message_type: 1,
  content_type: "text",
  status: "sent",
  created_at: 1,
  private: false,
} as unknown as Message;

describe("PollPicker", () => {
  it("sends the poll chosen", async () => {
    let closed = false;
    wrap(<PollPicker accountId="1" displayId={9} onClose={() => (closed = true)} />);
    fireEvent.click(await screen.findByLabelText("¿Qué curso te interesa?"));
    fireEvent.click(screen.getByRole("button", { name: /Mandar/ }));
    await waitFor(() => expect(sent).toEqual({ poll_id: 4 }));
    await waitFor(() => expect(closed).toBe(true));
  });

  it("writes a new poll and leaves it chosen", async () => {
    wrap(<PollPicker accountId="1" displayId={9} onClose={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: /Nueva encuesta/ }));
    const create = screen.getByRole("button", { name: "Crear encuesta" });
    expect(create).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Pregunta"), { target: { value: "¿Venís?" } });
    fireEvent.change(screen.getByLabelText("Opción 1"), { target: { value: "Sí" } });
    fireEvent.change(screen.getByLabelText("Opción 2"), { target: { value: "No" } });
    fireEvent.click(screen.getByRole("button", { name: /Agregar opción/ }));
    fireEvent.change(screen.getByLabelText("Opción 3"), { target: { value: " " } });
    fireEvent.click(create);
    await waitFor(() =>
      expect(created).toEqual({ question: "¿Venís?", options: ["Sí", "No"] }),
    );
  });
});

describe("PollMessage", () => {
  it("draws a sent poll and an answer", () => {
    const sentPoll = {
      ...baseMessage,
      content_attributes: {
        whatsapp_poll: { poll_id: 4, question: "¿Venís?", options: ["Sí", "No"] },
      },
    } as unknown as Message;
    const answer = {
      ...baseMessage,
      message_type: 0,
      content: "Sí",
      content_attributes: { poll_answer: { poll_id: 4, option_index: 0, option: "Sí" } },
    } as unknown as Message;
    expect(isPollMessage(sentPoll)).toBe(true);
    expect(isPollMessage(answer)).toBe(true);
    expect(isPollMessage(baseMessage)).toBe(false);
    const { unmount } = render(<PollMessage message={sentPoll} />);
    expect(screen.getByText("¿Venís?")).toBeInTheDocument();
    expect(screen.getByText("No")).toBeInTheDocument();
    unmount();
    render(<PollMessage message={answer} />);
    expect(screen.getByText("Respuesta a la encuesta")).toBeInTheDocument();
  });
});

describe("PollsView", () => {
  it("opens a poll on its statistics, filters them and asks the agent", async () => {
    const asked: AgentRequest[] = [];
    const off = onAgentRequest((request) => asked.push(request));
    wrap(<PollsView accountId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: /¿Qué curso te interesa\?/ }));

    expect(await screen.findByText("Contactos alcanzados")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Estadísticas" })).toHaveAttribute("aria-selected", "true");
    // Each option with its count and share of those who answered.
    expect(screen.getByText("Inglés").closest("li")).toHaveTextContent("2 · 100 %");
    expect(screen.getByText("Excel").closest("li")).toHaveTextContent("0 · 0 %");
    expect(screen.getAllByText("Campaña «Promo diciembre»").length).toBeGreaterThan(0);
    expect(screen.getByRole("cell", { name: "Respondieron" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Exportar CSV/ }).getAttribute("href")).toContain(
      "/api/backend/api/v1/accounts/1/polls/4/stats/export?format=csv",
    );
    expect(statsQuery?.get("since")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "30 días" }));
    fireEvent.change(screen.getByLabelText("Origen"), { target: { value: "campaign:5" } });
    await waitFor(() => expect(statsQuery?.get("source")).toBe("campaign:5"));
    expect(Number(statsQuery?.get("until")) - Number(statsQuery?.get("since"))).toBe(30 * 86_400);

    fireEvent.click(await screen.findByRole("button", { name: /Analizar con el agente/ }));
    expect(asked).toEqual([
      {
        accountId: "1",
        prompt:
          "Analizá las estadísticas de la encuesta «¿Qué curso te interesa?» (id 4) y recomendame qué hacer. " +
          "Mirá solo los últimos 30 días. " +
          "Mirá solo lo que llegó por Campaña «Promo diciembre» (origen campaign:5).",
        mode: "fast",
      },
    ]);
    off();
  });

  it("shows who answered what in its own tab", async () => {
    wrap(<PollsView accountId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: /¿Qué curso te interesa\?/ }));
    fireEvent.click(await screen.findByRole("tab", { name: "Quién contestó" }));
    expect(await screen.findByText("Ana Pérez")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Exportar CSV/ })).toHaveAttribute(
      "href",
      "/api/backend/api/v1/accounts/1/polls/4/export?format=csv",
    );
    expect(await screen.findByRole("button", { name: /Borrar encuesta/ })).toBeInTheDocument();
  });
});

describe("TemplatePollField", () => {
  it("offers only the polls whose options are the template's buttons", async () => {
    let chosen: number | null = null;
    wrap(
      <TemplatePollField
        accountId="1"
        quickReplies={["excel", "Inglés"]}
        question="¿Qué curso?"
        value={null}
        onChange={(id) => (chosen = id)}
      />,
    );
    const select = await screen.findByLabelText("Encuesta (opcional)");
    await screen.findByRole("option", { name: "¿Qué curso te interesa?" });
    fireEvent.change(select, { target: { value: "4" } });
    expect(chosen).toBe(4);
  });

  it("makes a poll from the buttons when none matches", async () => {
    let chosen: number | null = null;
    wrap(
      <TemplatePollField
        accountId="1"
        quickReplies={["Sí", "No"]}
        question="¿Venís?"
        value={null}
        onChange={(id) => (chosen = id)}
      />,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Crear encuesta con estos botones" }));
    await waitFor(() => expect(created).toEqual({ question: "¿Venís?", options: ["Sí", "No"] }));
    await waitFor(() => expect(chosen).toBe(5));
  });
});
