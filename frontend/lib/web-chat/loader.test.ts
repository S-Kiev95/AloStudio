import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LOCALES } from "@/lib/i18n/config";
import { WEB_CHAT } from "@/lib/i18n/web-chat";

import { type LoaderConfig, loaderSource } from "./loader";

const ORIGIN = "https://alostudio.test";
const KEY = "alostudio-chat:tok";

/** Runs the text of `chat.js` as a browser would, with nothing around it. */
function paste(over: Partial<LoaderConfig> = {}) {
  const labels = Object.fromEntries(
    LOCALES.map((l) => {
      const { open, openUnread, close } = WEB_CHAT[l];
      return [l, { open, unread: openUnread, close }];
    }),
  ) as LoaderConfig["labels"];
  const source = loaderSource({
    token: "tok",
    origin: ORIGIN,
    title: "Florería Rosa",
    color: "#7a1f4b",
    ink: "#ffffff",
    neon: false,
    side: "right",
    text: "",
    locale: "es",
    theme: "light",
    domains: [],
    labels,
    ...over,
  });
  new Function(source)();
}

const shadow = () => document.querySelector("#alostudio-chat")?.shadowRoot ?? null;
const button = () => shadow()!.querySelector<HTMLButtonElement>("button")!;
const frame = () => shadow()!.querySelector("iframe");

/** The window in the frame: jsdom gives none to a frame in a shadow root. */
const inside = { postMessage: vi.fn() } as unknown as Window;

/** The window says something to the button. */
function say(message: object, origin = ORIGIN, source = inside) {
  window.dispatchEvent(
    new MessageEvent("message", {
      source: source as MessageEventSource,
      origin,
      data: { source: "alostudio-chat", ...message },
    }),
  );
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {} }));
  vi.spyOn(HTMLIFrameElement.prototype, "contentWindow", "get").mockReturnValue(inside);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  document.querySelector("#alostudio-chat")?.remove();
  delete (window as { AloStudioChat?: unknown }).AloStudioChat;
  localStorage.clear();
  sessionStorage.clear();
});

describe("the button on the customer's site", () => {
  it("is AloStudio's neon sign only with AloStudio's color", () => {
    paste();
    expect(shadow()!.querySelector(".neon")).toBeNull();
    document.querySelector("#alostudio-chat")!.remove();
    delete (window as { AloStudioChat?: unknown }).AloStudioChat;
    paste({ neon: true });
    expect(shadow()!.querySelector(".root.neon button")).not.toBeNull();
  });

  it("loads the window only when the visitor opens it", () => {
    paste();
    expect(button()).toHaveAttribute("aria-label", "Abrir el chat");
    vi.runAllTimers();
    expect(frame()).toBeNull();

    button().click();
    expect(frame()!.src).toBe(`${ORIGIN}/widget/tok`);
    expect(button()).toHaveAttribute("aria-expanded", "true");
    expect(button()).toHaveAttribute("aria-label", "Cerrar el chat");

    button().click();
    expect(button()).toHaveAttribute("aria-expanded", "false");
  });

  it("gives the window the visitor's session, and keeps the one it gets", () => {
    localStorage.setItem(KEY, JSON.stringify({ token: "old", at: Date.now() }));
    paste();
    button().click();
    say({ type: "ready" });
    expect(inside.postMessage).toHaveBeenLastCalledWith(
      expect.objectContaining({ type: "init", token: "old", open: true, page: location.href }),
      ORIGIN,
    );
    say({ type: "session", token: "new" });
    expect(JSON.parse(localStorage.getItem(KEY)!).token).toBe("new");
    say({ type: "session", token: null });
    expect(localStorage.getItem(KEY)).toBeNull();

    say({ type: "close" });
    expect(inside.postMessage).toHaveBeenLastCalledWith(
      expect.objectContaining({ type: "visibility", open: false }),
      ORIGIN,
    );
  });

  it("counts what they haven't read, with the window closed", () => {
    paste({ text: "¿Te ayudamos?" });
    button().click();
    say({ type: "ready" });
    button().click();
    say({ type: "unread", count: 2 });
    const badge = shadow()!.querySelector<HTMLElement>(".badge")!;
    expect(badge.hidden).toBe(false);
    expect(badge).toHaveTextContent("2");
    expect(button()).toHaveAttribute("aria-label", "¿Te ayudamos?: Abrir el chat (2 sin leer)");
    button().click();
    expect(badge.hidden).toBe(true);
  });

  it("listens to nobody else", () => {
    paste();
    button().click();
    say({ type: "session", token: "stolen" }, "https://otro.test");
    say({ type: "session", token: "stolen" }, ORIGIN, window);
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it("brings the window by itself to whoever wrote this week", () => {
    const day = 24 * 60 * 60 * 1000;
    localStorage.setItem(KEY, JSON.stringify({ token: "a", at: Date.now() - 2 * day }));
    paste();
    vi.runAllTimers();
    expect(frame()).not.toBeNull();
    expect(button()).toHaveAttribute("aria-expanded", "false");
  });

  it("forgets after a week without writing", () => {
    const day = 24 * 60 * 60 * 1000;
    localStorage.setItem(KEY, JSON.stringify({ token: "a", at: Date.now() - 8 * day }));
    paste();
    vi.runAllTimers();
    expect(frame()).toBeNull();
  });

  it("appears only on the allowed sites, and once", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    paste({ domains: ["tienda.com"] });
    expect(shadow()).toBeNull();
    expect(warn).toHaveBeenCalledOnce();

    paste({ domains: ["tienda.com", location.hostname] });
    paste();
    expect(document.querySelectorAll("#alostudio-chat")).toHaveLength(1);
  });

  it("can be opened from the site's own button", () => {
    paste();
    (window as unknown as { AloStudioChat: { open: () => void } }).AloStudioChat.open();
    expect(button()).toHaveAttribute("aria-expanded", "true");
  });

  it("can't close the tag of whoever pastes its text in the page", () => {
    const source = loaderSource({ title: "</script><script>alert(1)" } as LoaderConfig);
    expect(source).not.toContain("</script>");
  });
});
