import { afterEach, describe, expect, it, vi } from "vitest";

import { linkPage } from "./page-link";

const KEY = "alostudio-chat:tok";

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("what the window has around it", () => {
  it("on its own, keeps the session itself", () => {
    const page = linkPage("tok");
    expect(page.framed).toBe(false);
    page.say({ type: "session", token: "mine" });
    expect(localStorage.getItem(KEY)).toBe("mine");

    const heard = vi.fn();
    linkPage("tok").listen(heard);
    expect(heard).toHaveBeenCalledWith(
      expect.objectContaining({ type: "init", token: "mine", open: true }),
    );
    page.say({ type: "session", token: null });
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it("in a site, talks only to it once it knows who it is", () => {
    const site = { postMessage: vi.fn() } as unknown as Window;
    vi.spyOn(window, "parent", "get").mockReturnValue(site);
    const heard = vi.fn();
    const page = linkPage("tok");
    const stop = page.listen(heard);
    expect(page.framed).toBe(true);
    expect(site.postMessage).toHaveBeenLastCalledWith(
      { source: "alostudio-chat", type: "ready" },
      "*",
    );

    const speak = (source: Window, data: object, origin = "https://tienda.test") =>
      window.dispatchEvent(
        new MessageEvent("message", { source: source as MessageEventSource, origin, data }),
      );
    const init = { source: "alostudio-chat", type: "init", token: null, open: true, page: "" };
    speak(window, init, "https://otro.test"); // Somebody else's frame.
    speak(site, { ...init, source: "other-widget" });
    expect(heard).not.toHaveBeenCalled();
    speak(site, init);
    expect(heard.mock.calls).toEqual([[init]]);

    page.say({ type: "session", token: "mine" });
    expect(site.postMessage).toHaveBeenLastCalledWith(
      { source: "alostudio-chat", type: "session", token: "mine" },
      "https://tienda.test",
    );
    expect(localStorage.getItem(KEY)).toBeNull();

    stop();
    speak(site, init);
    expect(heard).toHaveBeenCalledOnce();
  });
});
