import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { ConversationOpportunities } from "./conversation-opportunities";

const pipeline = {
  id: 1,
  name: null,
  is_default: true,
  rotten_days: 30,
  stages: [
    { id: 10, code: "new", name: null, kind: "open", probability: 10, position: 0 },
    { id: 12, code: "won", name: null, kind: "won", probability: 100, position: 1 },
  ],
};

const opportunity = (id: number, stage_id: number, title: string, conversation: number | null) => ({
  id,
  pipeline_id: 1,
  stage_id,
  title,
  description: null,
  value: null,
  currency: null,
  contact_id: 5,
  product_id: null,
  owner_id: 1,
  conversation_id: conversation ? conversation + 1000 : null,
  conversation_display_id: conversation,
  expected_close_on: null,
  closed_at: null,
  lost_reason: null,
  position: 0,
  stage_changed_at: null,
  created_at: null,
  updated_at: null,
  contact: { id: 5, name: "Lucía", avatar_url: null },
  product: null,
  owner: null,
});

let created: Record<string, unknown> | null = null;
const server = setupServer(
  http.get("*/crm/pipelines", () => HttpResponse.json([pipeline])),
  http.get("*/crm/opportunities", () =>
    HttpResponse.json([
      opportunity(1, 12, "Taller de cerámica", null),
      opportunity(2, 10, "Curso de Excel", 42),
    ]),
  ),
  http.post("*/crm/opportunities", async ({ request }) => {
    created = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json(opportunity(3, 10, String(created.title), 42));
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  created = null;
});
afterAll(() => server.close());

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ConversationOpportunities
        accountId="1"
        contact={{ id: 5, name: "Lucía" }}
        conversationDisplayId={42}
      />
    </QueryClientProvider>,
  );
}

describe("ConversationOpportunities", () => {
  it("lista las del contacto, las abiertas primero, y marca las de esta conversación", async () => {
    renderPanel();
    const items = await screen.findAllByRole("button", { name: /Curso de Excel|Taller/ });
    expect(items[0]).toHaveTextContent("Curso de Excel");
    expect(items[0]).toHaveTextContent("esta conversación");
    expect(items[1]).not.toHaveTextContent("esta conversación");
  });

  it("crea una oportunidad vinculada a la conversación", async () => {
    renderPanel();
    await screen.findByText("Curso de Excel");
    fireEvent.click(screen.getByRole("button", { name: "Nueva" }));
    fireEvent.change(await screen.findByLabelText(/Título/), {
      target: { value: "Curso de inglés" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Crear oportunidad/, hidden: true }));
    await new Promise((r) => setTimeout(r, 50));

    expect(created).toMatchObject({
      title: "Curso de inglés",
      contact_id: 5,
      conversation_display_id: 42,
    });
  });
});
