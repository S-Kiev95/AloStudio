import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PublicPlansCatalog } from "@/lib/billing/public-plans";
import { config as middlewareConfig } from "@/middleware";

const { getAuthTokens, getPublicPlans, getLocale, getUrlLocale, redirect } = vi.hoisted(() => ({
  getLocale: vi.fn(),
  getUrlLocale: vi.fn(),
  getAuthTokens: vi.fn(),
  getPublicPlans: vi.fn(),
  redirect: vi.fn(() => {
    throw new Error("NEXT_REDIRECT");
  }),
}));

vi.mock("@/lib/auth/session", () => ({ getAuthTokens }));
vi.mock("@/lib/billing/public-plans", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/billing/public-plans")>();
  return { ...actual, getPublicPlans };
});
vi.mock("@/lib/i18n/server", () => ({
  getLocale,
  getUrlLocale,
  getPublicOrigin: async () => new URL("https://alostudio.test"),
}));
vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof import("next/navigation")>()),
  redirect,
}));

import { LOCALES } from "@/lib/i18n/config";
import { LANDING } from "@/lib/i18n/landing";

import Home, { generateMetadata } from "./page";

const SAMPLE_CATALOG: PublicPlansCatalog = {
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
      inbox_channels: ["WhatsApp Cloud API", "Instagram", "Facebook Messenger", "Correo", "Chat web", "API"],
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
      inbox_channels: ["WhatsApp Cloud API", "Telegram", "SMS"],
      publishing_networks: ["YouTube", "TikTok", "LinkedIn"],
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
      tagline: "Con llamadas de WhatsApp e IA de voz",
      description: "Plan Max",
      price_usd_cents: 12000,
      currency: "USD",
      interval: "month",
      trial_days: null,
      included_users: 5,
      channels_scope: "all",
      inbox_channels: ["WhatsApp Cloud API", "Telegram", "SMS"],
      publishing_networks: ["YouTube", "TikTok", "LinkedIn"],
      whatsapp_calls: true,
      forecasts: true,
      writing_assist: true,
      ai_usage_cap_usd_cents: 1500,
      knowledge: { documents: 1000, mb: 3072, minutes: 600 },
      highlighted: false,
    },
  ],
  extra_user: {
    price_usd_cents: 1000,
    currency: "USD",
    interval: "month",
    note: "5 usuarios incluidos por plan.",
  },
  ai_credits: {
    minimum_usd: 5,
    currency: "USD",
    expires: false,
    per_usd_paid: 1000,
    per_ai_usd: 2000,
    trial: 2000,
  },
  common_features: ["5 usuarios incluidos"],
};

describe("Portada / Landing", () => {
  beforeEach(() => {
    getAuthTokens.mockReset();
    getPublicPlans.mockReset();
    redirect.mockClear();
    getPublicPlans.mockResolvedValue(SAMPLE_CATALOG);
    getLocale.mockResolvedValue("es");
    getUrlLocale.mockResolvedValue(null);
  });

  it("sin sesión explica qué es AloStudio, muestra funciones, planes y enlaza legales", async () => {
    // Google y Meta verifican la app leyendo esta página sin sesión: tiene que
    // describir la app (incluido YouTube) y enlazar privacidad y términos.
    getAuthTokens.mockResolvedValue(null);
    render(await Home());

    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: "YouTube" }),
    ).toBeInTheDocument();

    // El índice de módulos lleva a cada bloque de funciones.
    const modules = screen.getByRole("navigation", { name: "Módulos" });
    expect(
      within(modules).getByRole("link", { name: "IA y conocimiento" }),
    ).toHaveAttribute("href", "#ia");
    expect(
      screen.getByRole("heading", {
        level: 3,
        name: "Inteligencia artificial y Base de conocimiento",
      }),
    ).toBeInTheDocument();

    const privacidad = screen.getAllByRole("link", { name: /privacidad/i });
    expect(privacidad.some((a) => a.getAttribute("href") === "/privacidad")).toBe(true);

    const terminos = screen.getAllByRole("link", { name: /términos/i });
    expect(terminos.some((a) => a.getAttribute("href") === "/terminos")).toBe(true);

    const eliminacion = screen.getAllByRole("link", { name: /eliminación de datos/i });
    expect(
      eliminacion.some((a) => a.getAttribute("href") === "/eliminacion-de-datos"),
    ).toBe(true);

    const loginLinks = screen.getAllByRole("link", { name: /iniciar sesión/i });
    expect(loginLinks.some((a) => a.getAttribute("href") === "/login")).toBe(true);

    const signupLinks = screen.getAllByRole("link", { name: /crear cuenta/i });
    expect(signupLinks.some((a) => a.getAttribute("href") === "/registro")).toBe(true);

    const pricingLinks = screen.getAllByRole("link", { name: /precios|comparar planes/i });
    expect(pricingLinks.some((a) => a.getAttribute("href") === "/precios")).toBe(true);

    expect(screen.getByText("USD 30")).toBeInTheDocument();
    expect(screen.getByText("USD 60")).toBeInTheDocument();
    expect(screen.getByText("USD 120")).toBeInTheDocument();
    expect(redirect).not.toHaveBeenCalled();
  });

  it("sigue respondiendo sin error si el catálogo de precios no está disponible", async () => {
    getAuthTokens.mockResolvedValue(null);
    getPublicPlans.mockResolvedValue(null);
    render(await Home());
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /ir a precios/i })).toHaveAttribute(
      "href",
      "/precios",
    );
  });

  it.each(LOCALES)("se ve completa en %s y sus enlaces siguen en ese idioma", async (locale) => {
    getAuthTokens.mockResolvedValue(null);
    getLocale.mockResolvedValue(locale);
    getUrlLocale.mockResolvedValue(locale);
    const { container } = render(await Home());

    const text = LANDING[locale];
    expect(screen.getByRole("heading", { name: text.features.title })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: text.faq.title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: text.hero.pricing })).toHaveAttribute(
      "href",
      `/${locale}/precios`,
    );
    // Nada sin completar ({n}, {amount}…).
    expect(container.textContent).not.toMatch(/\{\w+\}/);
  });

  it("le dice a los buscadores la dirección de cada idioma", async () => {
    getLocale.mockResolvedValue("pt");
    getUrlLocale.mockResolvedValue("pt");
    const meta = await generateMetadata();
    expect(meta.title).toBe(LANDING.pt.meta.title);
    expect(meta.alternates).toMatchObject({
      canonical: "/pt",
      languages: { es: "/es", ja: "/ja", "x-default": "/" },
    });
  });

  it("con sesión manda al panel", async () => {
    getAuthTokens.mockResolvedValue({ accessToken: "x" });
    await expect(Home()).rejects.toThrow("NEXT_REDIRECT");
    expect(redirect).toHaveBeenCalledWith("/accounts");
  });

  it("no queda detrás del guard de sesión", () => {
    expect(middlewareConfig.matcher).not.toContain("/");
  });
});
