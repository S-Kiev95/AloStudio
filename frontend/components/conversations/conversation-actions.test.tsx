import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import {
  afterAll,
  afterEach,
  beforeAll,
  describe,
  expect,
  it,
} from "vitest";

import { useLiveToasts } from "@/components/shell/live-toasts";
import { ConversationActions } from "./conversation-actions";
import { chooseListboxOption } from "@/components/ui/listbox-test-utils";

let executeBody: unknown = null;

const server = setupServer(
  http.get("*/agents", () => HttpResponse.json([])),
  http.get("*/teams", () => HttpResponse.json([])),
  http.get("*/labels", () => HttpResponse.json({ payload: [] })),
  http.get("*/macros", () =>
    HttpResponse.json({
      payload: [
        { id: 5, name: "Cerrar y saludar", visibility: "global", actions: [] },
      ],
    }),
  ),
  http.post("*/macros/5/execute", async ({ request }) => {
    executeBody = await request.json();
    return HttpResponse.json({});
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  executeBody = null;
});
afterAll(() => server.close());

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("ConversationActions macros", () => {
  it("runs the picked macro on the current conversation", async () => {
    wrap(
      <ConversationActions
        accountId="1"
        displayId={42}
        priority={null}
        assigneeId={null}
        labels={[]}
      />,
    );

    await chooseListboxOption("Correr macro", "5");

    await waitFor(() => expect(executeBody).not.toBeNull());
    expect(executeBody).toEqual({ conversation_ids: [42] });
  });
});

describe("ConversationActions cuando el servidor no acepta el cambio", () => {
  it("avisa si no se pudo cambiar la prioridad ni quitar la etiqueta", async () => {
    useLiveToasts.setState({ toasts: [] });
    server.use(
      http.post("*/conversations/42/toggle_priority", () => HttpResponse.json({}, { status: 500 })),
      http.post("*/conversations/42/labels", () => HttpResponse.json({}, { status: 500 })),
    );
    wrap(
      <ConversationActions
        accountId="1"
        displayId={42}
        priority={null}
        assigneeId={null}
        labels={["ventas"]}
      />,
    );
    const titles = () => useLiveToasts.getState().toasts.map((x) => x.title);

    await chooseListboxOption("Prioridad", "high");
    await waitFor(() => expect(titles()).toEqual(["No se pudo cambiar la prioridad"]));

    fireEvent.click(screen.getByRole("button", { name: "ventas" }));
    await waitFor(() => expect(titles()).toContain("No se pudieron cambiar las etiquetas"));
  });
});

/** Open «Asignado» once it is enabled and wait until it offers ``count``
 *  options; returns their ``[label, value]`` pairs. */
async function assigneeOptions(count: number): Promise<[string, string][]> {
  const box = screen.getByRole("combobox", { name: "Asignar operador" });
  await waitFor(() => expect(box).toBeEnabled());
  fireEvent.click(box);
  return waitFor(() => {
    const options = screen.getAllByRole("option");
    expect(options).toHaveLength(count);
    return options.map((o) => [o.textContent ?? "", o.getAttribute("data-value") ?? ""] as [string, string]);
  });
}

describe("ConversationActions assignee bots", () => {
  it("offers the inbox's AI and Meta's agent and assigns the AI", async () => {
    let assignBody: unknown = null;
    server.use(
      http.get("*/agents", () => HttpResponse.json([{ id: 3, name: "Lucía" }])),
      http.get("*/conversations/42/assignable_bots", () =>
        HttpResponse.json({ payload: [{ id: 9, name: "Marcos" }] }),
      ),
      http.post("*/conversations/42/assignments", async ({ request }) => {
        assignBody = await request.json();
        return HttpResponse.json({ id: 9, name: "Marcos" });
      }),
    );
    wrap(
      <ConversationActions
        accountId="1"
        displayId={42}
        priority={null}
        assigneeId={3}
        assigneeType="User"
        threadControl={{ owner: "app" }}
        labels={[]}
      />,
    );

    expect(await assigneeOptions(4)).toEqual([
      ["Sin asignar", ""],
      ["Marcos (IA)", "bot:9"],
      ["Agente de Meta", "meta"],
      ["Lucía", "3"],
    ]);
    fireEvent.click(document.querySelector<HTMLElement>('[role="option"][data-value="bot:9"]')!);

    await waitFor(() => expect(assignBody).not.toBeNull());
    expect(assignBody).toEqual({ assignee_type: "AgentBot", assignee_id: 9 });
  });

  it("shows the AI holding the conversation and hands it to Meta's agent", async () => {
    let controlBody: unknown = null;
    server.use(
      http.get("*/conversations/42/assignable_bots", () =>
        HttpResponse.json({ payload: [{ id: 9, name: "Marcos" }] }),
      ),
      http.post("*/conversations/42/thread_control", async ({ request }) => {
        controlBody = await request.json();
        return HttpResponse.json({});
      }),
    );
    wrap(
      <ConversationActions
        accountId="1"
        displayId={42}
        priority={null}
        assigneeId={9}
        assigneeType="AgentBot"
        threadControl={{ owner: "app" }}
        labels={[]}
      />,
    );

    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Asignar operador" }).textContent).toContain(
        "Marcos (IA)",
      ),
    );
    await chooseListboxOption("Asignar operador", "meta");

    await waitFor(() => expect(controlBody).toEqual({ action: "release" }));
  });

  it("names the AI even when it no longer answers live", async () => {
    server.use(
      http.get("*/conversations/42/assignable_bots", () => HttpResponse.json({ payload: [] })),
    );
    wrap(
      <ConversationActions
        accountId="1"
        displayId={42}
        priority={null}
        assigneeId={9}
        assigneeType="AgentBot"
        labels={[]}
      />,
    );

    expect(await assigneeOptions(2)).toEqual([
      ["Sin asignar", ""],
      ["IA de AloStudio", "bot:9"],
    ]);
  });
});
