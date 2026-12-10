import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { getAuthTokens, redirect } = vi.hoisted(() => ({
  getAuthTokens: vi.fn(),
  redirect: vi.fn(() => {
    throw new Error("NEXT_REDIRECT");
  }),
}));
vi.mock("@/lib/auth/session", () => ({ getAuthTokens }));
vi.mock("next/navigation", () => ({ redirect }));

import Home from "./page";

describe("Portada", () => {
  beforeEach(() => {
    getAuthTokens.mockReset();
    redirect.mockClear();
  });

  it("sin sesión explica qué es AloStudio y enlaza la privacidad", async () => {
    // Google verifica la marca leyendo esta página sin sesión: tiene que
    // describir la app y enlazar la política de privacidad.
    getAuthTokens.mockResolvedValue(null);
    render(await Home());
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: "YouTube" }),
    ).toBeInTheDocument();
    const privacidad = screen.getAllByRole("link", { name: /privacidad/i });
    expect(
      privacidad.some((a) => a.getAttribute("href") === "/privacidad"),
    ).toBe(true);
    expect(screen.getByRole("link", { name: "Entrar" })).toHaveAttribute(
      "href",
      "/login",
    );
    expect(redirect).not.toHaveBeenCalled();
  });

  it("con sesión manda al panel", async () => {
    getAuthTokens.mockResolvedValue({ accessToken: "x" });
    await expect(Home()).rejects.toThrow("NEXT_REDIRECT");
    expect(redirect).toHaveBeenCalledWith("/accounts");
  });
});
