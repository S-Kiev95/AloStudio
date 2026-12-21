import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import type { Campaign } from "@/lib/api/campaigns";

import { CampaignForm } from "./campaign-form";

const oneOff = {
  id: 3,
  display_id: 3,
  title: "Inscripciones 2027",
  description: null,
  message: "Abrimos inscripciones",
  sender_id: null,
  enabled: true,
  account_id: 1,
  inbox_id: 5,
  trigger_rules: {},
  campaign_type: "one_off",
  campaign_status: "active",
  audience: [],
  scheduled_at: "2026-01-10T13:00:00Z",
  trigger_only_during_business_hours: null,
  template_params: null,
  created_at: 1_700_000_000,
} as unknown as Campaign;

let asked: { inbox_id: number; audience: unknown[] } | null = null;

const server = setupServer(
  http.get("*/inboxes", () =>
    HttpResponse.json({
      payload: [{ id: 5, channel_id: 1, name: "API", channel_type: "Channel::Api" }],
    }),
  ),
  http.get("*/labels", () => HttpResponse.json({ payload: [] })),
  http.post("*/campaigns/audience_summary", async ({ request }) => {
    asked = (await request.json()) as typeof asked;
    return HttpResponse.json({ recipients: 40, blocked: 2, opted_out: 3 });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  asked = null;
});
afterAll(() => server.close());

function renderForm(onSubmit = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <CampaignForm accountId="1" initial={oneOff} onSubmit={onSubmit} onCancel={vi.fn()} />
    </QueryClientProvider>,
  );
  return onSubmit;
}

describe("CampaignForm — a quién le llega", () => {
  it("sin etiquetas va a todos los de la bandeja y avisa quiénes quedan afuera", async () => {
    const onSubmit = renderForm();

    expect(
      await screen.findByText(
        "Le llega a 40 contactos. Quedan afuera 2 bloqueados y 3 que pidieron no recibir campañas.",
      ),
    ).toBeInTheDocument();
    expect(asked).toEqual({ inbox_id: 5, audience: [{ type: "Inbox" }] });

    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(onSubmit.mock.calls[0][0].audience).toEqual([{ type: "Inbox" }]);
  });

  it("avisa que inactiva no se envía y que una fecha vieja tampoco sale", async () => {
    renderForm();
    // The campaign's date is long past and it never started.
    expect(screen.getByText(/pasó hace más de 3 días/)).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Activa"));
    expect(screen.getByText(/Inactiva no se envía/)).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Activa"));
    fireEvent.change(screen.getByLabelText(/Fecha programada/), {
      target: { value: "2099-01-01T10:00" },
    });
    expect(screen.queryByText(/pasó hace más de 3 días/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Inactiva no se envía/)).not.toBeInTheDocument();
  });

  it("estima cuántos responderían con 3 campañas medidas (F18)", async () => {
    server.use(
      http.post("*/campaigns/audience_summary", () =>
        HttpResponse.json({
          recipients: 40,
          blocked: 0,
          opted_out: 0,
          replies: { status: "ready", campaigns: 3, percent: 5, expected: 2, low: 1, high: 4 },
        }),
      ),
    );
    renderForm();
    expect(
      await screen.findByText(
        "Le llega a 40 contactos. Según tus últimas 3 campañas, responderían unas 2 personas (entre 1 y 4).",
      ),
    ).toBeInTheDocument();
  });

  it("en WhatsApp vuelve a mostrar el archivo del encabezado guardado y no guarda sin él", async () => {
    server.use(
      http.get("*/inboxes", () =>
        HttpResponse.json({
          payload: [{ id: 5, channel_id: 1, name: "WA", channel_type: "Channel::Whatsapp" }],
        }),
      ),
      http.get("*/inboxes/5/whatsapp/templates", () =>
        HttpResponse.json({
          templates: [
            {
              name: "promo_flyer",
              language: "es",
              status: "APPROVED",
              category: "MARKETING",
              body_text: "Mirá la promo.",
              variables: [],
              header_format: "DOCUMENT",
              header_text: null,
              header_variables: [],
            },
          ],
          last_updated: null,
        }),
      ),
    );
    const header = {
      media_url: "http://store.test/menu.pdf",
      media_type: "document",
      media_name: "menu.pdf",
    };
    const onSubmit = vi.fn();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <CampaignForm
          accountId="1"
          initial={
            {
              ...oneOff,
              template_params: {
                name: "promo_flyer",
                language: "es",
                processed_params: { header, body: {} },
              },
            } as Campaign
          }
          onSubmit={onSubmit}
          onCancel={vi.fn()}
        />
      </QueryClientProvider>,
    );

    expect(await screen.findByText("menu.pdf")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(onSubmit.mock.calls[0][0].template_params).toEqual({
      name: "promo_flyer",
      language: "es",
      processed_params: { header, body: {} },
    });

    fireEvent.click(screen.getByRole("button", { name: "Quitar el archivo" }));
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    expect(
      await screen.findByText("Elegí el archivo del encabezado de la plantilla."),
    ).toBeInTheDocument();
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("dice cuántas campañas faltan para estimar (F18)", async () => {
    server.use(
      http.post("*/campaigns/audience_summary", () =>
        HttpResponse.json({
          recipients: 40,
          blocked: 0,
          opted_out: 0,
          replies: { status: "not_enough", campaigns: 1, needed: 3 },
        }),
      ),
    );
    renderForm();
    expect(await screen.findByText(/van 1.$/)).toBeInTheDocument();
  });
});

function mockWhatsapp() {
  server.use(
    http.get("*/inboxes", () =>
      HttpResponse.json({
        payload: [
          { id: 5, channel_id: 1, name: "WhatsApp CTC", channel_type: "Channel::Whatsapp" },
        ],
      }),
    ),
    http.get("*/whatsapp/templates", () =>
      HttpResponse.json({
        templates: [
          {
            name: "recordatorio",
            language: "es",
            status: "APPROVED",
            category: "MARKETING",
            body_text: "Hola {{1}}, te esperamos el {{2}}.",
            variables: [1, 2],
          },
        ],
        last_updated: null,
      }),
    ),
  );
}

function renderWithVars(body: Record<string, string>) {
  const onSubmit = vi.fn().mockResolvedValue(undefined);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <CampaignForm
        accountId="1"
        initial={
          {
            ...oneOff,
            message: "",
            template_params: {
              name: "recordatorio",
              language: "es",
              processed_params: { body },
            },
          } as unknown as Campaign
        }
        onSubmit={onSubmit}
        onCancel={vi.fn()}
      />
    </QueryClientProvider>,
  );
  return onSubmit;
}

describe("CampaignForm — variables de la plantilla", () => {
  it("usa el nombre de cada contacto con su respaldo y un texto fijo para todos", async () => {
    mockWhatsapp();
    const onSubmit = renderWithVars({ "1": "", "2": "viernes 20" });

    const source = await screen.findByRole("combobox", { name: /Qué va en esta variable \{\{1\}\}/ });
    fireEvent.change(source, { target: { value: "primer_nombre" } });
    fireEvent.change(screen.getByLabelText(/Si el contacto no tiene ese dato/), {
      target: { value: "estudiante" },
    });

    expect(screen.getByTestId("template-preview")).toHaveTextContent(
      "Hola Juan, te esperamos el viernes 20.",
    );
    fireEvent.click(screen.getByRole("button", { name: /guardar/i }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(onSubmit.mock.calls[0]![0].template_params.processed_params.body).toEqual({
      "1": "{primer_nombre|estudiante}",
      "2": "viernes 20",
    });
  });

  it("no deja guardar llaves escritas a mano, como {{Numero}}", async () => {
    mockWhatsapp();
    const onSubmit = renderWithVars({ "1": "{{Numero}}", "2": "viernes 20" });

    await screen.findByDisplayValue("{{Numero}}");
    fireEvent.click(screen.getByRole("button", { name: /guardar/i }));

    expect(await screen.findByText(/Las variables no llevan llaves/)).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("pide el respaldo cuando la variable usa un dato del contacto", async () => {
    mockWhatsapp();
    const onSubmit = renderWithVars({ "1": "{nombre|}", "2": "viernes 20" });

    const source = await screen.findByRole("combobox", { name: /Qué va en esta variable \{\{1\}\}/ });
    expect(source).toHaveValue("nombre");
    fireEvent.click(screen.getByRole("button", { name: /guardar/i }));

    expect(await screen.findByText(/Completá qué usar cuando el contacto/)).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });
});

describe("CampaignForm — WhatsApp", () => {
  it("manda el texto de la plantilla como mensaje, porque el campo está oculto", async () => {
    server.use(
      http.get("*/inboxes", () =>
        HttpResponse.json({
          payload: [
            { id: 5, channel_id: 1, name: "WhatsApp CTC", channel_type: "Channel::Whatsapp" },
          ],
        }),
      ),
      http.get("*/whatsapp/templates", () =>
        HttpResponse.json({
          templates: [
            {
              name: "recordatorio",
              language: "es",
              status: "APPROVED",
              category: "MARKETING",
              body_text: "Hola {{1}}, te esperamos esta semana.",
              variables: [1],
            },
          ],
          last_updated: null,
        }),
      ),
    );
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <CampaignForm
          accountId="1"
          initial={
            {
              ...oneOff,
              message: "",
              template_params: {
                name: "recordatorio",
                language: "es",
                processed_params: { body: { "1": "Nombre" } },
              },
            } as unknown as Campaign
          }
          onSubmit={onSubmit}
          onCancel={vi.fn()}
        />
      </QueryClientProvider>,
    );

    await screen.findByText("Hola {{1}}, te esperamos esta semana.");
    expect(screen.queryByLabelText(/^Mensaje/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /guardar/i }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(onSubmit.mock.calls[0]![0]).toMatchObject({
      message: "Hola {{1}}, te esperamos esta semana.",
      template_params: { name: "recordatorio" },
    });
  });
});
