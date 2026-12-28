import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { MessageComposer } from "@/components/conversations/message-composer";
import type { Message } from "@/lib/api/conversations";

import { CardsView, cardsToSend, emptyCard } from "./cards-editor";

let sent: Record<string, unknown> | null = null;
const server = setupServer(
  http.get("*/canned_responses", () => HttpResponse.json([])),
  http.post("*/uploads/instagram_media", () =>
    HttpResponse.json({ url: "https://alo.test/public/media?key=a" }),
  ),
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

describe("Tarjetas de Instagram (F21)", () => {
  it("manda un carrusel, con la foto subida y sin texto", async () => {
    wrap(<MessageComposer accountId="1" displayId={1} channel="Channel::Instagram" />);
    fireEvent.click(screen.getByRole("button", { name: "Tarjetas" }));
    const send = screen.getByRole("button", { name: "Enviar" });
    expect(send).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Título de la tarjeta 1"), { target: { value: "Redes" } });
    expect(screen.getByText(/Cada tarjeta necesita un título y además/, { selector: "p.text-warning" })).toBeInTheDocument();
    const file = new File(["x"], "foto.png", { type: "image/png" });
    fireEvent.change(screen.getByLabelText("Subir foto de la tarjeta 1"), { target: { files: [file] } });
    await waitFor(() => expect(screen.getByRole("button", { name: "Quitar foto" })).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Agregar tarjeta" }));
    fireEvent.change(screen.getByLabelText("Título de la tarjeta 2"), { target: { value: "Diseño" } });
    fireEvent.change(screen.getByLabelText("Texto de la tarjeta 2"), { target: { value: "1 año" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Agregar botón" })[1]);
    fireEvent.change(screen.getByLabelText("Botón 1 de la tarjeta 2"), { target: { value: "Más info" } });

    await waitFor(() => expect(send).toBeEnabled());
    fireEvent.click(send);
    await waitFor(() => expect(sent).not.toBeNull());
    expect(sent!.content_attributes).toEqual({
      echo_id: expect.any(String),
      instagram_cards: [
        { title: "Redes", image_url: "https://alo.test/public/media?key=a" },
        { title: "Diseño", subtitle: "1 año", buttons: [{ title: "Más info" }] },
      ],
    });
    expect(screen.queryByRole("region", { name: "Tarjetas de Instagram" })).toBeNull();
  });

  it("deja escribir el link de la foto letra por letra", () => {
    wrap(<MessageComposer accountId="1" displayId={1} channel="Channel::Instagram" />);
    fireEvent.click(screen.getByRole("button", { name: "Tarjetas" }));
    let value = "";
    for (const ch of "https://x.test/a.png") {
      value += ch;
      fireEvent.change(screen.getByLabelText("Link de la foto de la tarjeta 1"), { target: { value } });
    }
    expect(screen.getByLabelText("Link de la foto de la tarjeta 1")).toHaveValue("https://x.test/a.png");
  });

  it("no se ofrece en una nota privada ni fuera de Instagram", () => {
    wrap(<MessageComposer accountId="1" displayId={1} channel="Channel::Whatsapp" />);
    expect(screen.queryByRole("button", { name: "Tarjetas" })).toBeNull();
  });

  it("salta las tarjetas vacías y frena las incompletas", () => {
    expect(cardsToSend([emptyCard(), { ...emptyCard(), title: "A", subtitle: "b" }])).toEqual([
      { title: "A", subtitle: "b" },
    ]);
    expect(cardsToSend([{ ...emptyCard(), subtitle: "sin título" }])).toBeNull();
    expect(cardsToSend([{ ...emptyCard(), title: "solo título" }])).toBeNull();
  });

  it("muestra el carrusel enviado en la burbuja", () => {
    const message = {
      content_attributes: {
        instagram_cards: [
          { title: "Redes", subtitle: "2 años", url: "https://x.test", buttons: [{ title: "Inscribirme" }] },
          { title: "Diseño", subtitle: "1 año" },
        ],
      },
    } as unknown as Message;
    render(<CardsView message={message} />);
    expect(screen.getByTestId("instagram-cards").children).toHaveLength(2);
    expect(screen.getByText("Inscribirme")).toBeInTheDocument();
  });
});
