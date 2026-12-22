import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { askGoogle, isChatState, tellChat } from "./google";

const popup = { closed: false };
const say = (data: unknown, origin = location.origin) =>
  window.dispatchEvent(new MessageEvent("message", { data, origin }));
const answer = (proof: string | null) => ({ source: "alostudio-chat-google", proof });

beforeEach(() => {
  vi.useFakeTimers();
  popup.closed = false;
  window.open = vi.fn(() => popup) as never;
});
afterEach(() => {
  vi.useRealTimers();
  window.opener = null;
});

describe("verificar con Google desde el chat", () => {
  it("gives the proof of our own window only", async () => {
    const asked = askGoogle("tok");
    say(answer("robada"), "https://evil.example");
    say({ source: "otro" });
    say(answer("p1"));
    await expect(asked).resolves.toBe("p1");
  });

  it("is nothing if they close it, and an error if it fails or is blocked", async () => {
    const closed = askGoogle("tok");
    popup.closed = true;
    await vi.advanceTimersByTimeAsync(1000);
    await expect(closed).resolves.toBeNull();

    popup.closed = false;
    const failed = askGoogle("tok");
    say(answer(null));
    await expect(failed).rejects.toMatchObject({ code: "google_failed" });

    window.open = vi.fn(() => null);
    await expect(askGoogle("tok")).rejects.toMatchObject({ code: "popup_blocked" });
  });

  it("tells the chat only on our own origin", () => {
    expect(tellChat("p1")).toBe(false);
    const postMessage = vi.fn();
    window.opener = { postMessage };
    expect(tellChat("p1")).toBe(true);
    expect(postMessage).toHaveBeenCalledWith(answer("p1"), location.origin);
  });

  it("tells its return from the panel's sign-in", () => {
    const state = (flow: string) => `${btoa(JSON.stringify({ flow }))}.firma`;
    expect(isChatState(state("web_chat:15:abc"))).toBe(true);
    expect(isChatState("web_chat")).toBe(true);
    expect(isChatState(state("google_login:abc"))).toBe(false);
    expect(isChatState(null)).toBe(false);
    expect(isChatState("basura")).toBe(false);
  });
});
