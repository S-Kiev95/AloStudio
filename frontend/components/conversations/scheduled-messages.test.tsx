import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterEach, describe, expect, it, vi } from "vitest";

import { defaultScheduleTime, ScheduledMessages } from "./scheduled-messages";

const IN_TWO_HOURS = Math.floor(Date.now() / 1000) + 2 * 3600;

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

function listing() {
  return HttpResponse.json({
    payload: [
      {
        id: 7,
        content: "¿Seguís interesado?",
        template_name: null,
        scheduled_at: IN_TWO_HOURS,
        status: "pending",
        error: null,
        user_id: 1,
      },
      {
        id: 8,
        content: "Te escribo por tu turno",
        template_name: null,
        scheduled_at: IN_TWO_HOURS - 86400,
        status: "failed",
        error: "window_closed",
        user_id: 1,
      },
    ],
  });
}

afterEach(() => vi.restoreAllMocks());

describe("defaultScheduleTime", () => {
  it("propone una hora desde ahora, o la última que llega antes de que cierre la ventana", () => {
    const inAnHour = new Date(defaultScheduleTime()).getTime();
    expect(inAnHour).toBeGreaterThan(Date.now() + 59 * 60 * 1000);
    expect(new Date(defaultScheduleTime()).getMinutes() % 5).toBe(0);

    const until = Math.floor(Date.now() / 1000) + 40 * 60;
    const suggested = new Date(defaultScheduleTime(until)).getTime();
    expect(suggested).toBeLessThanOrEqual(until * 1000);
    expect(suggested).toBeGreaterThan(Date.now());
    expect(new Date(suggested).getMinutes() % 5).toBe(0);
  });
});

describe("ScheduledMessages", () => {
  it("muestra los que esperan y los que no salieron, y descarta uno", async () => {
    const deleted: string[] = [];
    const server = setupServer(
      http.get("*/conversations/1/scheduled_messages", listing),
      http.delete("*/conversations/1/scheduled_messages/:id", ({ params }) => {
        deleted.push(String(params.id));
        return HttpResponse.json({});
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    try {
      wrap(<ScheduledMessages accountId="1" displayId={1} />);
      const list = await screen.findByRole("region", { name: "Mensajes programados" });
      expect(within(list).getByText("¿Seguís interesado?")).toBeInTheDocument();
      expect(
        within(list).getByText(/No se mandó: pasaron 24 h desde el último mensaje del cliente/),
      ).toBeInTheDocument();

      fireEvent.click(within(list).getAllByRole("button", { name: "Descartar" })[0]);
      await waitFor(() => expect(deleted).toEqual(["7"]));
    } finally {
      server.close();
    }
  });

  it("cambia el texto y la hora de uno", async () => {
    const changed: Array<Record<string, unknown>> = [];
    const server = setupServer(
      http.get("*/conversations/1/scheduled_messages", listing),
      http.patch("*/conversations/1/scheduled_messages/7", async ({ request }) => {
        changed.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ id: 7 });
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(<ScheduledMessages accountId="1" displayId={1} />);
      await screen.findByText("¿Seguís interesado?");
      fireEvent.click(screen.getAllByRole("button", { name: "Editar" })[0]);

      fireEvent.change(screen.getByLabelText("Texto del mensaje programado"), {
        target: { value: "¿Te sigue interesando?" },
      });
      fireEvent.change(screen.getByLabelText("Fecha y hora"), {
        target: { value: "2030-05-01T10:30" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Guardar" }));

      await waitFor(() => expect(changed).toHaveLength(1));
      expect(changed[0]).toEqual({
        content: "¿Te sigue interesando?",
        scheduled_at: new Date("2030-05-01T10:30").toISOString(),
      });
    } finally {
      server.close();
    }
  });

  it("dice por qué no lo pudo cambiar", async () => {
    const server = setupServer(
      http.get("*/conversations/1/scheduled_messages", listing),
      http.patch("*/conversations/1/scheduled_messages/7", () =>
        HttpResponse.json(
          { message: "window_closed", code: "scheduled_messages.window_closed" },
          { status: 422 },
        ),
      ),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(<ScheduledMessages accountId="1" displayId={1} />);
      await screen.findByText("¿Seguís interesado?");
      fireEvent.click(screen.getAllByRole("button", { name: "Editar" })[0]);
      fireEvent.change(screen.getByLabelText("Fecha y hora"), {
        target: { value: "2030-05-01T10:30" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Guardar" }));

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Por WhatsApp, a esa hora el texto libre ya no sale",
      );
    } finally {
      server.close();
    }
  });
});
