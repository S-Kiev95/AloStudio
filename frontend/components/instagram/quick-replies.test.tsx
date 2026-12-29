import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { MessageComposer } from "@/components/conversations/message-composer";
import type { Message } from "@/lib/api/conversations";

import { QuickRepliesView, cleanQuickReplies } from "./quick-replies";

let sent: Record<string, unknown> | null = null;
const server = setupServer(
  http.get("*/canned_responses", () => HttpResponse.json([])),
  http.post("*/conversations/1/messages", async ({ request }) => {
    sent = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ id: 1 });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  sent = null;
});
afterAll(() => server.close());

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("Botones de Instagram (F21)", () => {
  it("manda el texto con los botones debajo", async () => {
    wrap(<MessageComposer accountId="1" displayId={1} channel="Channel::Instagram" />);
    fireEvent.click(screen.getByRole("button", { name: "Botones" }));
    fireEvent.change(screen.getByLabelText("Opción 1"), { target: { value: "Precios" } });
    fireEvent.change(screen.getByLabelText("Opción 2"), { target: { value: " Horarios " } });
    const box = screen.getByLabelText("Respuesta");
    expect(screen.getByText(/Escribí el texto que va arriba/)).toBeInTheDocument();
    fireEvent.change(box, { target: { value: "¿Qué te interesa?" } });
    fireEvent.keyDown(box, { key: "Enter" });

    await waitFor(() => expect(sent).not.toBeNull());
    expect(sent).toMatchObject({
      content: "¿Qué te interesa?",
      content_attributes: { quick_replies: ["Precios", "Horarios"] },
    });
    expect(screen.queryByLabelText("Opción 1")).toBeNull();
  });

  it("manda botones dentro del mensaje, uno con link", async () => {
    wrap(<MessageComposer accountId="1" displayId={1} channel="Channel::Instagram" />);
    fireEvent.click(screen.getByRole("button", { name: "Botones" }));
    fireEvent.click(screen.getByRole("radio", { name: "Dentro del mensaje" }));
    fireEvent.change(screen.getByLabelText("Opción 1"), { target: { value: "Ver carreras" } });
    fireEvent.change(screen.getByLabelText("Link de Ver carreras"), {
      target: { value: "https://ctc.edu.uy" },
    });
    fireEvent.change(screen.getByLabelText("Opción 2"), { target: { value: "Hablar" } });
    expect(screen.getAllByRole("button", { name: /Agregar botón/ })).toHaveLength(1);
    const box = screen.getByLabelText("Respuesta");
    fireEvent.change(box, { target: { value: "Mirá" } });
    fireEvent.keyDown(box, { key: "Enter" });

    await waitFor(() => expect(sent).not.toBeNull());
    expect(sent).toMatchObject({
      content_attributes: {
        instagram_buttons: [{ title: "Ver carreras", url: "https://ctc.edu.uy" }, { title: "Hablar" }],
      },
    });
    expect((sent?.content_attributes as Record<string, unknown>).quick_replies).toBeUndefined();
  });

  it("solo aparece en Instagram", () => {
    wrap(<MessageComposer accountId="1" displayId={1} channel="Channel::Whatsapp" />);
    expect(screen.queryByRole("button", { name: "Botones" })).toBeNull();
  });

  it("muestra los botones del mensaje y marca el toque del cliente", () => {
    const base = { id: 1, content: "x" } as unknown as Message;
    const { rerender } = render(
      <QuickRepliesView
        message={{ ...base, content_attributes: { quick_replies: ["Precios", "Horarios"] } }}
      />,
    );
    expect(screen.getByText("Precios")).toBeInTheDocument();
    rerender(
      <QuickRepliesView message={{ ...base, content_attributes: { quick_reply: { payload: "Precios" } } }} />,
    );
    expect(screen.getByText("Tocó un botón")).toBeInTheDocument();
    rerender(
      <QuickRepliesView
        message={{ ...base, content_attributes: { instagram_buttons: [{ title: "Ver", url: "https://x.uy" }] } }}
      />,
    );
    expect(screen.getByTestId("instagram-buttons")).toHaveTextContent("Ver");
    // Los de WhatsApp se ven igual.
    rerender(
      <QuickRepliesView
        message={{ ...base, content_attributes: { whatsapp_buttons: [{ title: "Excel", payload: "flow:1:a" }] } }}
      />,
    );
    expect(screen.getByTestId("instagram-buttons")).toHaveTextContent("Excel");
  });

  it("limpia blancos y repetidos", () => {
    expect(cleanQuickReplies([" A ", "a", "", "B"])).toEqual(["A", "B"]);
  });
});
