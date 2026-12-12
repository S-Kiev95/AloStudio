import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { type PublicForm, WebForm } from "./web-form";

let sent: Record<string, unknown> | null = null;
let status = 200;
const server = setupServer(
  http.post("*/public/forms/tok", async ({ request }) => {
    sent = (await request.json()) as Record<string, unknown>;
    return status === 200
      ? HttpResponse.json({ ok: true })
      : HttpResponse.json({ message: "Falta responder: Nombre" }, { status });
  }),
);
beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  sent = null;
  status = 200;
});
afterAll(() => server.close());

const FORM: PublicForm = {
  title: "Inscripción 2027",
  intro: "Completá tus datos.",
  questions: [
    { key: "a", type: "text", label: "Nombre", help: null, required: true, options: [] },
    { key: "b", type: "choice", label: "Curso", help: null, required: false, options: ["Excel", "Inglés"] },
    { key: "c", type: "multi", label: "Horarios", help: null, required: true, options: ["Mañana", "Tarde", "Noche"] },
  ],
};

describe("WebForm (F21)", () => {
  it("manda las opciones por posición y agradece", async () => {
    render(<WebForm token="tok" form={FORM} />);
    fireEvent.change(screen.getByLabelText(/Nombre/), { target: { value: "Ana" } });
    fireEvent.click(screen.getByLabelText("Inglés"));
    fireEvent.click(screen.getByLabelText("Mañana"));
    fireEvent.click(screen.getByLabelText("Noche"));
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));
    expect(await screen.findByText("¡Listo, recibimos tus respuestas!")).toBeInTheDocument();
    expect(sent).toEqual({ answers: { a: "Ana", b: 1, c: [0, 2] } });
  });

  it("pide las opciones obligatorias sin mandar nada", async () => {
    render(<WebForm token="tok" form={FORM} />);
    fireEvent.change(screen.getByLabelText(/Nombre/), { target: { value: "Ana" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Falta responder: Horarios");
    expect(sent).toBeNull();
  });

  it("muestra lo que el servidor rechaza", async () => {
    status = 422;
    render(<WebForm token="tok" form={{ ...FORM, questions: [FORM.questions[1]] }} />);
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Falta responder: Nombre"));
  });
});
