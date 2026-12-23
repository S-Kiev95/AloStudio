import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChatSettings } from "@/lib/web-chat/settings";

import { GET } from "./route";

vi.mock("@/lib/i18n/server", () => ({
  getPublicOrigin: async () => new URL("https://alostudio.test"),
}));

const SETTINGS: ChatSettings = {
  title: "Florería Rosa",
  tagline: "",
  color: "#ffd400",
  greeting: "",
  ai: false,
  voice_seconds: 0,
  closed: false,
  closed_message: "",
  fields: [],
  attachments: true,
  end_conversation: true,
  allowed_domains: [],
  position: "left",
  launcher_text: "¿Te ayudamos?",
  locale: "pt",
  theme: "auto",
};

const answer = (status: number, body: unknown = {}) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status })));
const ask = () =>
  GET(new Request("http://x/widget/tok/chat.js"), { params: Promise.resolve({ token: "tok" }) });

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  vi.runAllTimers(); // Forgets what it knew.
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("chat.js", () => {
  it("carries the chat's settings, ready to run", async () => {
    answer(200, SETTINGS);
    const res = await ask();
    expect(res.headers.get("content-type")).toContain("text/javascript");
    expect(res.headers.get("cache-control")).toBe("public, max-age=60");

    new Function(await res.text())();
    const root = document.querySelector("#alostudio-chat")!.shadowRoot!;
    const button = root.querySelector("button")!;
    expect(button).toHaveTextContent("¿Te ayudamos?");
    expect(button.getAttribute("aria-label")).toMatch(/^¿Te ayudamos\?: Abrir o chat/);
    const { style } = root.querySelector<HTMLElement>(".root")!;
    expect(style.getPropertyValue("--color")).toBe("#ffd400");
    expect(style.getPropertyValue("--ink")).toBe("#14171c"); // White can't be read on it.
    button.click();
    expect(root.querySelector("iframe")!.src).toBe("https://alostudio.test/widget/tok");
  });

  it("asks the backend once for many visits, and then sees what changed", async () => {
    answer(200, SETTINGS);
    await Promise.all([ask(), ask(), ask()]);
    expect(fetch).toHaveBeenCalledOnce();

    answer(200, { ...SETTINGS, color: "#2563eb" });
    expect(await (await ask()).text()).toContain("#ffd400");
    vi.advanceTimersByTime(15_000);
    expect(await (await ask()).text()).toContain("#2563eb");
  });

  it("lights up with AloStudio's own color, and with no other", async () => {
    answer(200, { ...SETTINGS, color: "#2F5BF0" });
    expect(await (await ask()).text()).toContain('"neon":true');
    vi.runAllTimers();
    answer(200, SETTINGS);
    expect(await (await ask()).text()).toContain('"neon":false');
  });

  it("breaks nothing on the site when there is no chat or no server", async () => {
    for (const [status, ours] of [
      [500, 503], // Not remembered: the next visit asks again.
      [404, 404],
    ]) {
      answer(status);
      const res = await ask();
      expect(res.status).toBe(ours);
      expect(res.headers.get("cache-control")).toBe("no-store");
      expect(await res.text()).toMatch(/^\/\//);
    }
  });
});
