import { afterEach, describe, expect, it, vi } from "vitest";

import { fetchChatSettings, frameAncestors, inkOn, isFaint } from "./settings";

afterEach(() => vi.unstubAllGlobals());

describe("website chat settings", () => {
  it("lets only the allowed sites, and their subdomains, frame the window", () => {
    expect(frameAncestors([])).toBeNull();
    const sources = frameAncestors(["tienda.com", "localhost:3000"])!.split(" ");
    expect(sources).toEqual([
      "frame-ancestors",
      "'self'",
      "https://tienda.com:*",
      "http://tienda.com:*",
      "https://*.tienda.com:*",
      "http://*.tienda.com:*",
      "https://localhost:3000",
      "http://localhost:3000",
      "https://*.localhost:3000",
      "http://*.localhost:3000",
    ]);
  });

  it("writes over the customer's color with the one that can be read", () => {
    expect(inkOn("#2563eb")).toBe("#ffffff");
    expect(isFaint("#2563eb")).toBe(false);
    expect(inkOn("#ffd400")).toBe("#14171c");
    expect(isFaint("#ffd400")).toBe(false);
    expect(isFaint("#1f93ff")).toBe(true);
  });

  it("tells a chat that doesn't exist from a server that doesn't answer", async () => {
    const answer = vi.fn();
    vi.stubGlobal("fetch", answer);
    answer.mockResolvedValueOnce(new Response("{}", { status: 404 }));
    expect(await fetchChatSettings("a b")).toBeNull();
    expect(answer.mock.calls[0][0]).toMatch(/\/api\/v1\/widget\/settings\?website_token=a%20b$/);

    answer.mockResolvedValueOnce(new Response("{}", { status: 502 }));
    await expect(fetchChatSettings("x")).rejects.toThrow("502");
  });
});
