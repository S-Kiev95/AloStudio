import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { currentMonth, shiftMonth, type UsageSummary } from "@/lib/api/usage";

import { CostsView } from "./costs-view";

const SUMMARY: UsageSummary = {
  month: currentMonth(),
  whatsapp: {
    currency: "USD",
    total_cost: 0.8,
    messages: 50,
    billable_messages: 10,
    by_category: [
      { category: "MARKETING", volume: 10, cost: 0.8 },
      { category: "SERVICE", volume: 40, cost: 0 },
    ],
    by_country: [{ country: "UY", volume: 50, cost: 0.8 }],
    by_inbox: [{ inbox_id: 7, name: "WA Ventas", volume: 50, cost: 0.8 }],
    by_day: [],
    last_synced_at: 1763100000,
  },
  campaigns: [
    {
      campaign_id: 3,
      title: "Inscripciones",
      inbox_id: 7,
      messages: 3,
      billable_messages: 3,
      estimated_cost: 0.24,
      complete: true,
    },
  ],
  ai: {
    currency: "USD",
    total_cost: 0.02,
    requests: 4,
    prices_checked_on: "2026-11-14",
    items: [
      {
        purpose: "help_center",
        model: "text-embedding-3-small",
        requests: 4,
        input_tokens: 1000000,
        output_tokens: 0,
        cost: 0.02,
      },
    ],
  },
};

let synced = false;
let putBody: unknown = null;
let whatsappCap: number | null = null;
let forbidden = false;
const server = setupServer(
  http.get("*/api/v1/accounts/1/usage", () =>
    forbidden
      ? HttpResponse.json({ error: "not allowed" }, { status: 401 })
      : HttpResponse.json(SUMMARY),
  ),
  http.get("*/api/v1/accounts/1/usage/limits", () =>
    HttpResponse.json({
      limits: [
        {
          kind: "whatsapp",
          monthly_limit: whatsappCap,
          spent: 9.5,
          percent: whatsappCap ? (9.5 / whatsappCap) * 100 : null,
          reached: whatsappCap !== null && 9.5 >= whatsappCap,
        },
        { kind: "ai", monthly_limit: null, spent: 0.02, percent: null, reached: false },
      ],
    }),
  ),
  http.put("*/api/v1/accounts/1/usage/limits/whatsapp", async ({ request }) => {
    putBody = await request.json();
    whatsappCap = (putBody as { monthly_limit: number }).monthly_limit;
    return HttpResponse.json({
      limits: [
        { kind: "whatsapp", monthly_limit: whatsappCap, spent: 9.5, percent: 95, reached: false },
        { kind: "ai", monthly_limit: null, spent: 0.02, percent: null, reached: false },
      ],
    });
  }),
  http.post("*/api/v1/accounts/1/usage/whatsapp/sync", () => {
    synced = true;
    return HttpResponse.json({
      ...SUMMARY,
      sync_errors: [{ inbox_id: 9, name: "WA Viejo", message: "Token vencido" }],
    });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  synced = false;
  forbidden = false;
  putBody = null;
  whatsappCap = null;
});
afterAll(() => server.close());

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <CostsView accountId="1" />
    </QueryClientProvider>,
  );
}

describe("Gastos", () => {
  it("moves between months", () => {
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
    expect(shiftMonth("2026-12", 1)).toBe("2027-01");
  });

  it("shows WhatsApp by number and category, mass sends and AI", async () => {
    renderView();
    expect(await screen.findByText("WA Ventas")).toBeInTheDocument();
    expect(screen.getByText("Marketing")).toBeInTheDocument();
    expect(screen.getByText("Servicio")).toBeInTheDocument();
    expect(screen.getByText("Inscripciones")).toBeInTheDocument();
    expect(screen.getByText("Help Center")).toBeInTheDocument();
    expect(screen.getByText("text-embedding-3-small")).toBeInTheDocument();
    // The next-month arrow is off on the current month.
    expect(screen.getByRole("button", { name: "Mes siguiente" })).toBeDisabled();
  });

  it("refreshes from Meta and reports a number that failed", async () => {
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: /Actualizar desde Meta/ }));
    await waitFor(() => expect(synced).toBe(true));
    expect(await screen.findByText(/WA Viejo: Token vencido/)).toBeInTheDocument();
  });

  it("sets the monthly WhatsApp cap", async () => {
    renderView();
    const box = await screen.findByTestId("limit-whatsapp");
    fireEvent.click(within(box).getByRole("button", { name: "Poner tope" }));
    fireEvent.change(within(box).getByLabelText("Tope mensual"), { target: { value: "10" } });
    fireEvent.click(within(box).getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(putBody).toEqual({ monthly_limit: 10 }));
    expect(await within(box).findByRole("progressbar")).toHaveAttribute("aria-valuenow", "95");
  });

  it("warns when the cap is reached", async () => {
    whatsappCap = 5;
    renderView();
    const box = await screen.findByTestId("limit-whatsapp");
    expect(await within(box).findByText(/no salen plantillas/)).toBeInTheDocument();
  });

  it("tells agents the costs are for administrators", async () => {
    forbidden = true;
    renderView();
    expect(await screen.findByText(/Solo los administradores/)).toBeInTheDocument();
  });
});

describe("Gastos: proyección a fin de mes (F18)", () => {
  it("tells where the month is heading and the day it reaches the cap", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/forecasts", () =>
        HttpResponse.json({
          enabled: true,
          forecasts: {},
          channels: {},
          spend: {
            whatsapp: {
              status: "ready",
              spent: 9.5,
              projected: 14.2,
              low: 11.1,
              high: 18.4,
              cap: 12,
              cap_day: "2026-12-21",
              month_end: "2026-12-31",
              days_left: 30,
              accuracy: null,
            },
            ai: {
              status: "ready",
              spent: 0.02,
              projected: 0.3,
              low: 0.2,
              high: 0.4,
              cap: 5,
              cap_day: null,
              month_end: "2026-12-31",
              days_left: 30,
              accuracy: { days: 12, in_band: 11, model_error: 0.01, baseline_error: 0.02 },
            },
          },
        }),
      ),
    );
    renderView();
    expect(
      await screen.findByText("A este ritmo, fin de mes: ~US$ 14,20 (entre US$ 11,10 y US$ 18,40)."),
    ).toBeInTheDocument();
    expect(screen.getByText(/Llega al tope de US\$ 12,00 el 21 dic/)).toBeInTheDocument();
    expect(screen.getByText("No llega al tope de US$ 5,00.")).toBeInTheDocument();
    expect(screen.getByText(/lo real cayó dentro de la banda 11 de 12 días/)).toBeInTheDocument();
  });

  it("says why there is no projection for AI yet", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/forecasts", () =>
        HttpResponse.json({
          enabled: true,
          forecasts: {
            spend_ai_daily: {
              metric: "spend_ai_daily",
              status: "low_volume",
              step: "day",
              timezone: "UTC",
              computed_at: new Date().toISOString(),
              history_points: 40,
              min_history_days: 28,
              model_error: null,
              baseline_error: null,
              accuracy: null,
              points: [],
            },
          },
          channels: {},
          spend: { ai: { status: "low_volume" } },
        }),
      ),
    );
    renderView();
    expect(
      await screen.findByText("Todavía hay pocos días con gasto para proyectar con confianza."),
    ).toBeInTheDocument();
  });
});

describe("Gastos: desglose profundo, usos gratuitos y comparación mensual", () => {
  it("muestra plantillas de WhatsApp, tipos de cobro, IA por uso y modelo (incluyendo Jev/Free a US$ 0 y audio) y mes anterior", async () => {
    const deep: UsageSummary = {
      ...SUMMARY,
      whatsapp: {
        ...SUMMARY.whatsapp,
        by_inbox: [
          { inbox_id: 7, name: "WA Ventas", phone_number: "+59899000111", volume: 50, cost: 0.8 },
        ],
        service_messages: { volume: 40, billable_volume: 0, free_volume: 40, cost: 0 },
        by_pricing_type: [
          { pricing_type: "REGULAR", volume: 10, cost: 0.8 },
          { pricing_type: "FREE_CUSTOMER_SERVICE", volume: 40, cost: 0 },
        ],
        by_template: [
          {
            template_name: "promo_verano",
            category: "MARKETING",
            messages: 10,
            billable_messages: 10,
            estimated_cost: 0.8,
            complete: true,
          },
        ],
        by_day: [{ day: `${currentMonth()}-01`, cost: 0.8 }],
      },
      ai: {
        currency: "USD",
        total_cost: 0.18,
        requests: 28,
        input_tokens: 18500,
        output_tokens: 2400,
        audio_seconds: 135,
        prices_checked_on: "2026-11-14",
        by_day: [{ day: `${currentMonth()}-01`, requests: 28, cost: 0.18 }],
        by_purpose: [
          {
            purpose: "voice_call",
            requests: 2,
            input_tokens: 4000,
            output_tokens: 1500,
            audio_seconds: 90,
            cost: 0.18,
          },
          {
            purpose: "decisions",
            requests: 20,
            input_tokens: 12000,
            output_tokens: 600,
            audio_seconds: 0,
            cost: 0,
          },
          {
            purpose: "voice_transcription",
            requests: 6,
            input_tokens: 0,
            output_tokens: 0,
            audio_seconds: 45,
            cost: 0,
          },
        ],
        by_provider: [
          {
            provider: "gemini",
            models: ["gemini-3.8-live"],
            requests: 2,
            input_tokens: 4000,
            output_tokens: 1500,
            audio_seconds: 90,
            cost: 0.18,
          },
          {
            provider: "meta",
            models: ["muse-realtime-voice-1.0"],
            requests: 1,
            input_tokens: 2000,
            output_tokens: 200,
            audio_seconds: 30,
            cost: 0.01,
          },
          {
            provider: "groq_nvidia",
            models: ["openai/gpt-oss-20b"],
            requests: 20,
            input_tokens: 12000,
            output_tokens: 600,
            audio_seconds: 0,
            cost: 0,
          },
          {
            provider: "local",
            models: ["large-v3-turbo"],
            requests: 6,
            input_tokens: 0,
            output_tokens: 0,
            audio_seconds: 45,
            cost: 0,
          },
        ],
        items: [],
      },
      previous_month: {
        month: shiftMonth(currentMonth(), -1),
        whatsapp: { currency: "USD", total_cost: 0.4, messages: 25, billable_messages: 5 },
        campaigns: { count: 1, estimated_cost: 0.12 },
        ai: { currency: "USD", total_cost: 0.09, requests: 10 },
      },
    };
    server.use(http.get("*/api/v1/accounts/1/usage", () => HttpResponse.json(deep)));

    renderView();

    expect(await screen.findByText("+59899000111")).toBeInTheDocument();
    expect(screen.getByText("Ventana de 24 h (gratis)")).toBeInTheDocument();
    expect(screen.getByText("promo_verano")).toBeInTheDocument();
    expect(screen.getByText(/Servicio y atención: 40 mensajes/)).toBeInTheDocument();

    expect(screen.getByText("Llamadas de voz con IA")).toBeInTheDocument();
    expect(screen.getByText("Meta")).toBeInTheDocument();
    expect(screen.getByText("muse-realtime-voice-1.0")).toBeInTheDocument();
    expect(screen.getByText("Clasificación (Jev / F10)")).toBeInTheDocument();
    expect(screen.getByText("Transcripción de notas de voz")).toBeInTheDocument();
    expect(screen.getByText("Groq / NVIDIA (Free)")).toBeInTheDocument();
    expect(screen.getByText("Modelo local (Free)")).toBeInTheDocument();
    expect(screen.getByText("gemini-3.8-live")).toBeInTheDocument();
    expect(screen.getByText("openai/gpt-oss-20b")).toBeInTheDocument();
    expect(screen.getByText("large-v3-turbo")).toBeInTheDocument();
    expect(screen.getAllByText(/2m 15s|1m 30s|45 s/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Gratis/).length).toBeGreaterThan(0);

    // Comparación con el mes anterior (+100 %)
    expect(screen.getAllByText(/Mes ant\.:.*\+100 %/).length).toBeGreaterThan(0);
  });
});

describe("Gastos en créditos (multitenant)", () => {
  it("shows AI in credits, apart from Meta's bill, and takes the cap in credits", async () => {
    server.use(
      http.get("*/api/v1/installation/public", () =>
        HttpResponse.json({ signup_enabled: true, multitenant: true }),
      ),
      http.get("*/api/v1/accounts/1/billing", () =>
        HttpResponse.json({ status: "active", has_access: true, credits_per_ai_usd: 2000 }),
      ),
      http.put("*/api/v1/accounts/1/usage/limits/ai", async ({ request }) => {
        putBody = await request.json();
        return HttpResponse.json({ limits: [] });
      }),
    );
    renderView();
    expect((await screen.findAllByText("40 créditos")).length).toBeGreaterThan(0); // USD 0.02
    expect(screen.queryByText("Total")).not.toBeInTheDocument();
    expect(screen.getByText(/^En créditos de tu plan/)).toBeVisible();

    const box = within(screen.getByTestId("limit-ai"));
    fireEvent.click(box.getByRole("button", { name: "Poner tope" }));
    fireEvent.change(box.getByLabelText("Tope mensual"), { target: { value: "5000" } });
    fireEvent.click(box.getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(putBody).toEqual({ monthly_limit: 2.5 }));
  });
});

describe("Gastos: el nombre del mes", () => {
  it("only capitalizes its first letter", async () => {
    renderView();
    const label = await screen.findByText(/\d{4}$/, { selector: "span" });
    expect(label.textContent).toMatch(/^\p{Lu}/u);
    expect(label.textContent).not.toMatch(/ De /);
    expect(label.className).not.toContain("capitalize");
  });
});
