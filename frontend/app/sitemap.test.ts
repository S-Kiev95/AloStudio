import { existsSync } from "node:fs";

import { describe, expect, it, vi } from "vitest";

import { parseLocaleUrl } from "@/lib/i18n/public-url";

import { GET } from "./llms.txt/route";
import robots from "./robots";
import sitemap from "./sitemap";

vi.mock("@/lib/i18n/server", () => ({
  getPublicOrigin: async () => new URL("https://alo.example"),
}));

/** The addresses that no page of the site answers. */
function broken(addresses: string[]): string[] {
  return addresses.filter((address) => {
    const { origin, pathname } = new URL(address);
    const path = parseLocaleUrl(pathname)?.path ?? pathname;
    return origin !== "https://alo.example" || !existsSync(`app${path}/page.tsx`);
  });
}

describe("what search engines and AI agents read", () => {
  it("lists each public page once, in every language", async () => {
    const urls = (await sitemap()).map((entry) => entry.url);
    expect(broken(urls)).toEqual([]);
    expect(new Set(urls).size).toBe(urls.length);
    expect(urls).toContain("https://alo.example/");
    expect(urls).toContain("https://alo.example/en/precios");
    expect((await robots()).sitemap).toBe("https://alo.example/sitemap.xml");
  });

  it("tells an agent what this is and where to connect", async () => {
    const res = await GET();
    const text = await res.text();
    expect(res.headers.get("Content-Type")).toBe("text/plain; charset=utf-8");
    expect(text).toMatch(/^# AloStudio\n\n> \S/);
    expect(text).toContain("https://alo.example/mcp");
    expect(text).not.toContain("undefined");
    const links = [...text.matchAll(/\]\((.+?)\)/g)].map((match) => match[1]!);
    expect(links).toContain("https://alo.example/precios");
    expect(broken(links)).toEqual([]);
  });
});
