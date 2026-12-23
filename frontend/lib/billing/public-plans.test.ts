import { afterEach, describe, expect, it, vi } from "vitest";

import {
  formatCount,
  formatStorageMb,
  formatUsdFromCents,
  getPublicPlans,
} from "./public-plans";

describe("public-plans helpers", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("formatea montos, almacenamiento y cantidades", () => {
    expect(formatUsdFromCents(1000)).toBe("USD 10");
    expect(formatUsdFromCents(2550)).toBe("USD 25,50");
    expect(formatStorageMb(200)).toBe("200 MB");
    expect(formatStorageMb(1024)).toBe("1 GB");
    expect(formatStorageMb(3072)).toBe("3 GB");
    expect(formatCount(1000)).toBe("1.000");
  });

  it("consulta GET /api/v1/billing/plans/public y devuelve null si falla", async () => {
    const mockFetch = vi.fn().mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        currency: "USD",
        plans: [],
        extra_user: { price_usd_cents: null, currency: "USD", interval: "month", note: "" },
        ai_credits: { minimum_usd: 5, currency: "USD", expires: false, per_usd_paid: 1000, per_ai_usd: 2000, trial: 2000 },
        common_features: [],
      }),
    });
    vi.stubGlobal("fetch", mockFetch);

    const okResult = await getPublicPlans();
    expect(okResult).not.toBeNull();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/billing\/plans\/public$/),
      expect.objectContaining({ cache: "no-store" }),
    );

    mockFetch.mockRejectedValueOnce(new Error("ECONNREFUSED"));
    expect(await getPublicPlans()).toBeNull();
  });
});
