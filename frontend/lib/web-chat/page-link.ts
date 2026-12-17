import type { FromWindow, ToWindow } from "./loader";

/** What the window has around it: the customer's site with its button, or
 *  nothing when it was opened on its own (the panel's «Probarlo»). */
export type PageLink = {
  framed: boolean;
  /** Calls `on` with the visitor's session, and then each time the window
   *  is opened or closed. Returns how to stop. */
  listen: (on: (message: ToWindow) => void) => () => void;
  say: (message: FromWindow) => void;
};

const SOURCE = "alostudio-chat";

export function linkPage(websiteToken: string): PageLink {
  return window.parent === window ? alone(websiteToken) : inSite(window.parent);
}

/** The session lives in the customer's site, through its button: what a
 *  frame of another site saves, the browser may throw away. */
function inSite(site: Window): PageLink {
  // Whose site it is, once it speaks. A page opened from a file has no
  // origin to aim at.
  let origin = "*";
  const say = (message: FromWindow) => site.postMessage({ source: SOURCE, ...message }, origin);
  return {
    framed: true,
    say,
    listen(on) {
      const hear = (event: MessageEvent) => {
        const message = event.data as ({ source?: string } & ToWindow) | null;
        if (event.source !== site || message?.source !== SOURCE) return;
        if (event.origin !== "null") origin = event.origin;
        on(message);
      };
      window.addEventListener("message", hear);
      say({ type: "ready" });
      return () => window.removeEventListener("message", hear);
    },
  };
}

function alone(websiteToken: string): PageLink {
  const key = `${SOURCE}:${websiteToken}`;
  return {
    framed: false,
    say(message) {
      if (message.type !== "session") return;
      try {
        if (message.token) localStorage.setItem(key, message.token);
        else localStorage.removeItem(key);
      } catch {
        // Storage blocked: the chat lasts as long as the page.
      }
    },
    listen(on) {
      let token: string | null = null;
      try {
        token = localStorage.getItem(key);
      } catch {
        // The same.
      }
      on({ type: "init", token, open: true, page: location.href });
      return () => {};
    },
  };
}
