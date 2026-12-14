import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PublicPlansCatalog } from "@/lib/billing/public-plans";
import { config as middlewareConfig } from "@/middleware";

const { getAuthTokens, getPublicPlans, redirect } = vi.hoisted(() => ({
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
vi.mock("next/navigation", () => ({ redirect }));

import Home from "./page";

const SAMPLE_CATALOG: PublicPlansCatalog = {
  currency: "USD",
  plans: [
    {
      slug: "basic",
      name: "Basic",
      tagline: "Para ordenar tus canales de Meta",
      description: "Plan Basic",
      price_usd_cents: 1000,
      currency: "USD",
      interval: "month",
      trial_days: 30,
      included_users: 5,
      channels_scope: "meta",
      inbox_channels: ["WhatsApp Cloud API", "Instagram", "Facebook Messenger", "Correo", "Chat web", "API"],
      publishing_networks: ["Facebook", "Instagram", "Threads"],
      whatsapp_calls: false,
      forecasts: false,
      ai_usage_cap_usd_cents: 500,
      knowledge: { documents: 50, mb: 200, minutes: 60 },
      highlighted: false,
    },
    {
      slug: "pro",
      name: "Pro",
      tagline: "Todas las redes y predicciones",
      description: "Plan Pro",
      price_usd_cents: 2500,
      currency: "USD",
      interval: "month",
      trial_days: 30,
      included_users: 5,
      channels_scope: "all",
      inbox_channels: ["WhatsApp Cloud API", "Telegram", "SMS"],
      publishing_networks: ["YouTube", "TikTok", "LinkedIn"],
      whatsapp_calls: false,
      forecasts: true,
      ai_usage_cap_usd_cents: 1500,
      knowledge: { documents: 300, mb: 1024, minutes: 300 },
      highlighted: true,
    },
    {
      slug: "max",
      name: "Max",
      tagline: "Con llamadas de WhatsApp e IA de voz",
      description: "Plan Max",
      price_usd_cents: 5000,
      currency: "USD",
      interval: "month",
      trial_days: null,
      included_users: 5,
      channels_scope: "all",
      inbox_channels: ["WhatsApp Cloud API", "Telegram", "SMS"],
      publishing_networks: ["YouTube", "TikTok", "LinkedIn"],
      whatsapp_calls: true,
      forecasts: true,
      ai_usage_cap_usd_cents: 4000,
      knowledge: { documents: 1000, mb: 3072, minutes: 600 },
      highlighted: false,
    },
  ],
  extra_user: {
    price_usd_cents: null,
    currency: "USD",
    interval: "month",
    note: "5 usuarios incluidos por plan.",
  },
  ai_credits: {
    minimum_usd: 5,
    currency: "USD",
    expires: false,
    tiers: [
      { from_usd: 5, share: 0.5 },
      { from_usd: 50, share: 0.65 },
      { from_usd: 100, share: 0.75 },
    ],
  },
  common_features: ["5 usuarios incluidos"],
};

describe("Portada / Landing", () => {
  beforeEach(() => {
    getAuthTokens.mockReset();
    getPublicPlans.mockReset();
    redirect.mockClear();
    getPublicPlans.mockResolvedValue(SAMPLE_CATALOG);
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

    expect(screen.getByText("USD 10")).toBeInTheDocument();
    expect(screen.getByText("USD 25")).toBeInTheDocument();
    expect(screen.getByText("USD 50")).toBeInTheDocument();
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

  it("con sesión manda al panel", async () => {
    getAuthTokens.mockResolvedValue({ accessToken: "x" });
    await expect(Home()).rejects.toThrow("NEXT_REDIRECT");
    expect(redirect).toHaveBeenCalledWith("/accounts");
  });

  it("no queda detrás del guard de sesión", () => {
    expect(middlewareConfig.matcher).toEqual(["/accounts/:path*"]);
  });
});
