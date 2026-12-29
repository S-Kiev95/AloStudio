import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PublicPlansCatalog } from "@/lib/billing/public-plans";
import { config as middlewareConfig } from "@/middleware";

const { getPublicPlans, getLocale, getUrlLocale } = vi.hoisted(() => ({
  getLocale: vi.fn(),
  getUrlLocale: vi.fn(),
  getPublicPlans: vi.fn(),
}));

vi.mock("@/lib/billing/public-plans", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/billing/public-plans")>();
  return { ...actual, getPublicPlans };
});

vi.mock("@/lib/i18n/server", () => ({
  getLocale,
  getUrlLocale,
  getPublicOrigin: async () => new URL("https://alostudio.test"),
}));

import { LOCALES } from "@/lib/i18n/config";
import { LANDING } from "@/lib/i18n/landing";
import { META_WHATSAPP_RATES_URL } from "@/lib/meta-billing";

import PreciosPage from "./page";

const CATALOG: PublicPlansCatalog = {
  currency: "USD",
  plans: [
    {
      slug: "basic",
      name: "Basic",
      tagline: "Para ordenar tus canales de Meta",
      description: "Plan Basic",
      price_usd_cents: 3000,
      currency: "USD",
      interval: "month",
      trial_days: 30,
      included_users: 5,
      channels_scope: "meta",
      inbox_channels: [
        "WhatsApp Cloud API",
        "Instagram",
        "Facebook Messenger",
        "Correo",
        "Chat web",
        "API",
      ],
      publishing_networks: ["Facebook", "Instagram", "Threads"],
      whatsapp_calls: false,
      forecasts: false,
      writing_assist: false,
      ai_usage_cap_usd_cents: 200,
      knowledge: { documents: 50, mb: 200, minutes: 60 },
      highlighted: false,
    },
    {
      slug: "pro",
      name: "Pro",
      tagline: "Todas las redes y predicciones",
      description: "Plan Pro",
      price_usd_cents: 6000,
      currency: "USD",
      interval: "month",
      trial_days: 30,
      included_users: 5,
      channels_scope: "all",
      inbox_channels: [
        "WhatsApp Cloud API",
        "Instagram",
        "Facebook Messenger",
        "Correo",
        "Chat web",
        "API",
        "Telegram",
        "SMS",
      ],
      publishing_networks: [
        "Facebook",
        "Instagram",
        "Threads",
        "YouTube",
        "TikTok",
        "LinkedIn",
        "X",
        "Telegram",
        "Discord",
        "Slack",
      ],
      whatsapp_calls: false,
      forecasts: true,
      writing_assist: false,
      ai_usage_cap_usd_cents: 600,
      knowledge: { documents: 300, mb: 1024, minutes: 300 },
      highlighted: true,
    },
    {
      slug: "max",
      name: "Max",
      tagline: "Llamadas de WhatsApp e IA de voz",
      description: "Plan Max",
      price_usd_cents: 12000,
      currency: "USD",
      interval: "month",
      trial_days: null,
      included_users: 5,
      channels_scope: "all",
      inbox_channels: [
        "WhatsApp Cloud API",
        "Instagram",
        "Facebook Messenger",
        "Correo",
        "Chat web",
        "API",
        "Telegram",
        "SMS",
      ],
      publishing_networks: [
        "Facebook",
        "Instagram",
        "Threads",
        "YouTube",
        "TikTok",
        "LinkedIn",
        "X",
        "Telegram",
        "Discord",
        "Slack",
      ],
      whatsapp_calls: true,
      forecasts: true,
      writing_assist: true,
      ai_usage_cap_usd_cents: 1500,
      knowledge: { documents: 1000, mb: 3072, minutes: 600 },
      highlighted: false,
    },
  ],
  extra_user: {
    price_usd_cents: null,
    currency: "USD",
    interval: "month",
    note: "Cada plan incluye 5 usuarios.",
  },
  ai_credits: {
    minimum_usd: 5,
    currency: "USD",
    expires: false,
    per_usd_paid: 1000,
    per_ai_usd: 2000,
    trial: 2000,
  },
  common_features: [
    "5 usuarios incluidos (administradores y operadores)",
    "Exportación completa de datos en ZIP",
  ],
};

describe("Página de precios (/precios)", () => {
  beforeEach(() => {
    getPublicPlans.mockReset();
    getPublicPlans.mockResolvedValue(CATALOG);
    getLocale.mockResolvedValue("es");
    getUrlLocale.mockResolvedValue(null);
  });

  it("muestra Basic, Pro y Max con precios, 5 usuarios, topes F19 y botones a /registro", async () => {
    render(await PreciosPage());

    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Basic" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Pro" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Max" })).toBeInTheDocument();

    expect(screen.getByText("USD 30")).toBeInTheDocument();
    expect(screen.getByText("USD 60")).toBeInTheDocument();
    expect(screen.getByText("USD 120")).toBeInTheDocument();

    // Topes de Base de conocimiento (F19) en la tabla comparativa
    expect(screen.getByText("Hasta 50")).toBeInTheDocument();
    expect(screen.getByText("200 MB")).toBeInTheDocument();
    expect(screen.getByText("60 min / mes")).toBeInTheDocument();

    expect(screen.getByText("Hasta 300")).toBeInTheDocument();
    expect(screen.getByText("1 GB")).toBeInTheDocument();
    expect(screen.getByText("300 min / mes")).toBeInTheDocument();

    expect(screen.getByText("Hasta 1.000")).toBeInTheDocument();
    expect(screen.getByText("3 GB")).toBeInTheDocument();
    expect(screen.getByText("600 min / mes")).toBeInTheDocument();

    // Usuario extra sin precio definido -> "A consultar"
    expect(screen.getAllByText(/A consultar/i).length).toBeGreaterThan(0);

    // Créditos de IA
    expect(screen.getByText("5.000 créditos")).toBeInTheDocument();
    expect(screen.getByText("100.000 créditos")).toBeInTheDocument();
    expect(screen.getByText(/^12\.000 créditos de IA por mes/)).toBeInTheDocument();
    expect(screen.getAllByText(/30 días de prueba gratis con 2\.000 créditos de IA/)).toHaveLength(2);

    // Cada plan lleva el suyo al registro.
    for (const [name, slug] of [["Basic", "basic"], ["Pro", "pro"], ["Max", "max"]]) {
      expect(screen.getByRole("link", { name: `Elegir ${name}` })).toHaveAttribute(
        "href",
        `/registro?plan=${slug}`,
      );
    }
  });

  it("dice que la ayuda de IA al escribir viene solo en Max", async () => {
    render(await PreciosPage());
    const feature = LANDING.es.plans.writingAssist;
    const row = screen.getByRole("row", { name: (name) => name.startsWith(feature) });
    expect(within(row).getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
      "No incluido",
      "No incluido",
      "Incluido",
    ]);
    // Y en las tarjetas, solo en la de Max.
    const cards = screen.getAllByRole("article").filter((card) => within(card).queryByText(feature));
    expect(cards).toHaveLength(1);
    expect(within(cards[0]!).getByRole("heading", { name: "Max" })).toBeInTheDocument();
  });

  it("muestra el precio del usuario extra cuando viene configurado desde el backend", async () => {
    getPublicPlans.mockResolvedValue({
      ...CATALOG,
      extra_user: { ...CATALOG.extra_user, price_usd_cents: 400 },
    });
    render(await PreciosPage());
    expect(screen.getAllByText(/USD 4/).length).toBeGreaterThan(0);
  });

  it.each(LOCALES)("se ve completa en %s", async (locale) => {
    getLocale.mockResolvedValue(locale);
    getUrlLocale.mockResolvedValue(locale);
    const { container } = render(await PreciosPage());
    const text = LANDING[locale].pricingPage;
    expect(screen.getByRole("heading", { level: 1, name: text.title })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: text.table.title })).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/\{\w+\}/);
    // Los mensajes de WhatsApp los cobra Meta: el precio se mira en su página.
    expect(screen.getByRole("link", { name: text.whatsappRates, hidden: true })).toHaveAttribute(
      "href",
      META_WHATSAPP_RATES_URL,
    );
  });

  it("responde con un mensaje claro si el catálogo no está disponible", async () => {
    getPublicPlans.mockResolvedValue(null);
    render(await PreciosPage());
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /volver al inicio/i }),
    ).toHaveAttribute("href", "/");
  });

  it("no queda detrás del guard de sesión", () => {
    expect(middlewareConfig.matcher).not.toContain("/precios");
  });
});
