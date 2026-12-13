import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { InstagramProfileCard } from "./profile-card";

let sent: Record<string, unknown> | null = null;
const server = setupServer(
  http.get("*/inboxes/7/instagram_profile", () =>
    HttpResponse.json({
      ice_breakers: ["¿Horarios?"],
      menu: [{ title: "Web", url: "https://x.test" }],
    }),
  ),
  http.put("*/inboxes/7/instagram_profile", async ({ request }) => {
    sent = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json(sent);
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

describe("Menú y preguntas de Instagram (F21)", () => {
  it("muestra lo que tiene Instagram y guarda los cambios", async () => {
    wrap(<InstagramProfileCard accountId="1" inboxId={7} />);
    await waitFor(() => expect(screen.getByLabelText("Pregunta 1")).toHaveValue("¿Horarios?"));
    expect(screen.getByLabelText("Link de la opción 1")).toHaveValue("https://x.test");

    fireEvent.click(screen.getByRole("button", { name: "Agregar pregunta" }));
    fireEvent.change(screen.getByLabelText("Pregunta 2"), { target: { value: "¿Precios?" } });
    fireEvent.click(screen.getByRole("button", { name: "Agregar opción" }));
    fireEvent.change(screen.getByLabelText("Opción 2"), { target: { value: "Hablar con alguien" } });
    fireEvent.click(screen.getByRole("button", { name: "Quitar opción 1" }));
    fireEvent.click(screen.getByRole("button", { name: "Guardar en Instagram" }));

    await waitFor(() => expect(screen.getByText("Guardado en Instagram.")).toBeInTheDocument());
    expect(sent).toEqual({
      ice_breakers: ["¿Horarios?", "¿Precios?"],
      menu: [{ title: "Hablar con alguien", url: "" }],
    });
  });

  it("muestra por qué Instagram no lo aceptó", async () => {
    server.use(
      http.put("*/inboxes/7/instagram_profile", () =>
        HttpResponse.json({ message: "Instagram no lo aceptó: Falta permiso" }, { status: 502 }),
      ),
    );
    wrap(<InstagramProfileCard accountId="1" inboxId={7} />);
    await waitFor(() => expect(screen.getByLabelText("Pregunta 1")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Guardar en Instagram" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Falta permiso");
  });

  it("no deja pasar de 4 preguntas", async () => {
    wrap(<InstagramProfileCard accountId="1" inboxId={7} />);
    await waitFor(() => expect(screen.getByLabelText("Pregunta 1")).toBeInTheDocument());
    for (let i = 0; i < 3; i++) fireEvent.click(screen.getByRole("button", { name: "Agregar pregunta" }));
    expect(screen.queryByRole("button", { name: "Agregar pregunta" })).toBeNull();
  });
});
