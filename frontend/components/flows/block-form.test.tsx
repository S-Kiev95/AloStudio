import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { useState } from "react";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import type { FlowBlock, FlowNetwork } from "@/lib/api/flows";

import { BlockForm } from "./block-form";
import { accountHandlers, message, start, testFlow } from "./test-flow";

const server = setupServer(...accountHandlers);

/** The form of a block, and what it leaves in it. */
function open(network: FlowNetwork, block: FlowBlock) {
  const kept = { data: block.data };
  function Form() {
    const [data, setData] = useState(block.data);
    kept.data = data;
    return (
      <BlockForm
        accountId="1"
        flow={testFlow(network)}
        notice={false}
        fresh={false}
        block={{ ...block, data } as FlowBlock}
        onChange={(to) => setData((now) => to(now as never))}
      />
    );
  }
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <Form />
    </QueryClientProvider>,
  );
  return kept;
}

const block = <Kind extends FlowBlock["kind"]>(
  kind: Kind,
  data: Extract<FlowBlock, { kind: Kind }>["data"],
) => ({ id: "b", kind, x: 0, y: 0, data }) as FlowBlock;

const type = (field: HTMLElement, value: string) => fireEvent.change(field, { target: { value } });
const options = (name: string) =>
  within(screen.getByRole("combobox", { name })).getAllByRole("option").map((o) => o.textContent);

describe("BlockForm", () => {
  beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
  afterEach(() => server.resetHandlers());
  afterAll(() => server.close());

  it("las palabras: con Enter, con una coma o al salir, sin repetir", () => {
    const kept = open("whatsapp", start);
    const field = screen.getByRole("textbox", { name: "Palabras" });
    type(field, "precio, HOLA , info");
    fireEvent.keyDown(field, { key: "Enter" });
    type(field, "  curso ");
    fireEvent.blur(field);
    fireEvent.blur(field);
    expect(kept.data).toMatchObject({ words: ["hola", "precio", "info", "curso"] });
    fireEvent.click(screen.getByRole("button", { name: "Quitar precio" }));
    expect(kept.data).toMatchObject({ words: ["hola", "info", "curso"] });
    // Comments are Instagram's.
    expect(screen.queryByRole("radio", { name: /Comentan/ })).toBeNull();
  });

  it("un comentario: en qué publicación y qué se contesta a la vista", async () => {
    const kept = open("instagram", start);
    fireEvent.click(screen.getByRole("radio", { name: /Comentan en Instagram/ }));
    type(screen.getByRole("combobox", { name: "En qué publicación" }), "any");
    expect(kept.data).toMatchObject({ on: "comment", post: "any" });
    type(screen.getByRole("combobox", { name: "En qué publicación" }), "one");
    fireEvent.click(await screen.findByRole("button", { name: "Pan de campo" }));
    expect(kept.data).toMatchObject({ post: "179" });
    expect(screen.queryByText("La que elegiste no está entre las últimas.")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Agregar respuesta pública" }));
    type(screen.getByRole("textbox", { name: "Respuesta pública 1" }), "¡Te escribimos!");
    expect(kept.data).toMatchObject({ public_replies: ["¡Te escribimos!"] });
  });

  it("dice si la publicación elegida ya quedó atrás", async () => {
    open("instagram", { ...start, data: { ...start.data, on: "comment", post: "100" } });
    expect(await screen.findByText("La que elegiste no está entre las últimas.")).toBeInTheDocument();
  });

  it("los botones de WhatsApp: hasta tres, y pasan a ser una lista con su texto", () => {
    const kept = open("whatsapp", message("m"));
    fireEvent.click(screen.getByRole("button", { name: "Botones" }));
    expect(screen.getByText("Hasta 3, dentro del mensaje. Si abre un link, va uno solo.")).toBeInTheDocument();
    type(screen.getByRole("textbox", { name: "Texto 1" }), "Precios");
    fireEvent.click(screen.getByRole("button", { name: "Agregar botón" }));
    fireEvent.click(screen.getByRole("button", { name: "Agregar botón" }));
    expect(screen.queryByRole("button", { name: "Agregar botón" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Quitar Texto 2" }));
    type(screen.getByRole("textbox", { name: "Texto 2" }), "Horarios");

    fireEvent.click(screen.getByRole("button", { name: "Lista" }));
    expect(kept.data).toMatchObject({
      buttons: [],
      options: [
        { id: "a1", title: "Precios" },
        { id: "a3", title: "Horarios" },
      ],
    });
    // The options of a list don't open links.
    expect(screen.queryByRole("button", { name: "Abre un link" })).toBeNull();
    expect(screen.getByRole("textbox", { name: "Texto 1" })).toHaveAttribute("maxlength", "24");
  });

  it("un botón que abre un link, aunque todavía no esté escrito", () => {
    const kept = open("instagram", message("m", { buttons: [{ id: "a1", title: "Web" }] }));
    fireEvent.click(screen.getByRole("button", { name: "Abre un link" }));
    expect(kept.data).toMatchObject({ buttons: [{ id: "a1", title: "Web", url: "" }] });
    type(screen.getByRole("textbox", { name: "Link" }), "https://tienda.uy");
    expect(kept.data).toMatchObject({ buttons: [{ url: "https://tienda.uy" }] });
    fireEvent.click(screen.getByRole("button", { name: "Sigue el flujo" }));
    expect(kept.data).toMatchObject({ buttons: [{ id: "a1", title: "Web" }] });
    expect(screen.getByRole("button", { name: "Respuestas rápidas" })).toBeInTheDocument();
  });

  it("avisa cuando el texto no entra", () => {
    open("instagram", message("m", { text: "á".repeat(501) }));
    // Instagram counts bytes.
    expect(screen.getByText("1002 de 1000")).toHaveClass("text-danger");
  });

  it("la imagen: solo JPG o PNG, y se ve por nuestra dirección", async () => {
    const stored = "http://minio:9000/bucket/uploads/1/pan.png";
    server.use(
      http.post("*/api/v1/accounts/1/uploads/blob", () => HttpResponse.json({ file_url: stored })),
    );
    const kept = open("whatsapp", message("m"));
    const input = screen.getByLabelText("Agregar imagen", { selector: "input" });
    fireEvent.change(input, { target: { files: [new File(["x"], "a.gif", { type: "image/gif" })] } });
    expect(screen.getByRole("alert")).toHaveTextContent("JPG o PNG");
    fireEvent.change(input, { target: { files: [new File(["x"], "pan.png", { type: "image/png" })] } });
    expect(await screen.findByRole("img", { name: "Imagen" })).toHaveAttribute(
      "src",
      `/api/backend/api/v1/accounts/1/uploads/blob?url=${encodeURIComponent(stored)}`,
    );
    expect(kept.data).toMatchObject({ image: stored });
    fireEvent.click(screen.getByRole("button", { name: "Quitar la imagen" }));
    expect(kept.data).toMatchObject({ image: "" });
  });

  it("si la imagen no sube, lo dice", async () => {
    server.use(
      http.post("*/api/v1/accounts/1/uploads/blob", () => new HttpResponse(null, { status: 500 })),
    );
    open("whatsapp", message("m"));
    fireEvent.change(screen.getByLabelText("Agregar imagen", { selector: "input" }), {
      target: { files: [new File(["x"], "pan.png", { type: "image/png" })] },
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo subir la imagen");
  });

  it("una condición pregunta por lo que tiene la cuenta", async () => {
    const kept = open("whatsapp", block("condition", { test: "label", value: "", words: [] }));
    expect(options("Pregunta")).not.toContain("Sigue la cuenta de Instagram");
    await screen.findByRole("option", { name: "mayorista" });
    type(screen.getByRole("combobox", { name: "Etiqueta" }), "mayorista");
    expect(kept.data).toMatchObject({ test: "label", value: "mayorista" });
    type(screen.getByRole("combobox", { name: "Pregunta" }), "stage");
    expect(await screen.findByRole("option", { name: "🌱 Nuevo" })).toBeInTheDocument();
    expect(kept.data).toMatchObject({ test: "stage", value: "" });
  });

  it("la espera se guarda en minutos y se escribe como sale", () => {
    const kept = open("whatsapp", block("wait", { minutes: 60, stop_if_writes: false }));
    const amount = screen.getByRole("spinbutton", { name: "Cuánto espera" });
    expect(amount).toHaveValue(1);
    type(amount, "1.5");
    expect(kept.data).toMatchObject({ minutes: 90 });
    type(amount, "");
    expect(amount).toHaveValue(null);
    expect(kept.data).toMatchObject({ minutes: 0 });
    type(amount, "3");
    type(screen.getByRole("combobox", { name: "Unidad" }), "1");
    expect(kept.data).toMatchObject({ minutes: 3 });
    fireEvent.click(screen.getByRole("checkbox"));
    expect(kept.data).toEqual({ minutes: 3, stop_if_writes: true });
  });

  it("una acción guarda a la persona por su número y empieza de nuevo al cambiarla", async () => {
    const kept = open("whatsapp", block("action", { do: "assign_agent", value: "" }));
    await screen.findByRole("option", { name: "Ana Pérez" });
    type(screen.getByRole("combobox", { name: "Operador" }), "9");
    expect(kept.data).toEqual({ do: "assign_agent", value: 9 });
    type(screen.getByRole("combobox", { name: "Qué hace" }), "assign_team");
    expect(kept.data).toEqual({ do: "assign_team", value: "" });
    // This account has none: where they are made.
    expect(await screen.findByRole("link", { name: "Ir a Ajustes" })).toHaveAttribute(
      "href",
      "/accounts/1/settings/teams",
    );
  });

  it("lo elegido que ya no existe se sigue viendo hasta que se cambie", async () => {
    const kept = open("whatsapp", block("action", { do: "add_label", value: "vieja" }));
    await waitFor(() => expect(options("Etiqueta")).toEqual(["vieja", "mayorista"]));
    expect(kept.data).toEqual({ do: "add_label", value: "vieja" });
  });
});
