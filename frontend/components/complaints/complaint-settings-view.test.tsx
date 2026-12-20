import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { ComplaintSettingsView } from "./complaint-settings-view";

let saved: unknown = null;
let openai = true;

const server = setupServer(
  http.get("*/complaints/settings", () =>
    HttpResponse.json({
      enabled: false,
      id_label: "",
      default_id_label: "cédula o número de cliente",
      id_field: null,
      ask_for: "",
      rules: "",
      assessment_available: openai,
    }),
  ),
  http.put("*/complaints/settings", async ({ request }) => {
    saved = await request.json();
    return HttpResponse.json({
      ...(saved as Record<string, unknown>),
      default_id_label: "cédula o número de cliente",
      assessment_available: openai,
    });
  }),
  http.get("*/custom_attribute_definitions", () =>
    HttpResponse.json([
      {
        id: 1,
        attribute_display_name: "Número de socio",
        attribute_display_type: "text",
        attribute_description: null,
        attribute_key: "socio",
        regex_pattern: null,
        regex_cue: null,
        attribute_values: [],
        attribute_model: "contact_attribute",
        default_value: null,
        created_at: null,
        updated_at: null,
      },
    ]),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  saved = null;
  openai = true;
});
afterAll(() => server.close());

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ComplaintSettingsView accountId="1" />
    </QueryClientProvider>,
  );
}

describe("ComplaintSettingsView", () => {
  it("turns complaints on with the datum to ask for and the business's rules", async () => {
    renderView();
    fireEvent.click(await screen.findByRole("checkbox", { name: /La IA toma reclamos/ }));
    const label = screen.getByRole("textbox", { name: /Qué dato pide para identificarlo/ });
    expect(label).toHaveAttribute("placeholder", "cédula o número de cliente");
    fireEvent.change(label, { target: { value: "número de socio" } });
    const field = screen.getByRole("combobox", { name: /Compararlo con este dato de la ficha/ });
    await screen.findByRole("option", { name: "Número de socio" });
    fireEvent.change(field, { target: { value: "attr:socio" } });
    fireEvent.change(screen.getByRole("textbox", { name: /Qué más pregunta la IA/ }), {
      target: { value: "la fecha del cobro" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: /Qué reclamos acepta el negocio/ }), {
      target: { value: "Se devuelve un cobro doble dentro de los 30 días." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Guardado.")).toBeInTheDocument();
    expect(saved).toEqual({
      enabled: true,
      id_label: "número de socio",
      id_field: "attr:socio",
      ask_for: "la fecha del cobro",
      rules: "Se devuelve un cobro doble dentro de los 30 días.",
    });
  });

  it("says the view needs OpenAI and explains a refusal", async () => {
    openai = false;
    server.use(
      http.put("*/complaints/settings", () =>
        HttpResponse.json(
          { message: "Ese dato de la ficha no existe.", code: "complaints.id_field" },
          { status: 422 },
        ),
      ),
    );
    renderView();
    expect(await screen.findByText(/la IA no evalúa si corresponde/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("Ese dato de la ficha ya no existe.")).toBeInTheDocument();
  });
});
