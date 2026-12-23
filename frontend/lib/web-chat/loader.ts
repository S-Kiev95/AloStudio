import type { Locale } from "@/lib/i18n/config";

/** What `chat.js` carries inside, so the button needs no other request. */
export type LoaderConfig = {
  token: string;
  /** Ours, e.g. `https://alostudio.com`: where the window lives. */
  origin: string;
  title: string;
  color: string;
  ink: string;
  /** The button as AloStudio's sign: a lit bubble and ring on the night. */
  neon: boolean;
  side: "right" | "left";
  text: string;
  locale: Locale | "auto";
  theme: "light" | "dark" | "auto";
  domains: string[];
  labels: Record<Locale, { open: string; unread: string; close: string }>;
};

/** What the button and the window say to each other (`postMessage`), always
 *  with `source: "alostudio-chat"`. */
export type ToWindow =
  | { type: "init"; token: string | null; open: boolean; page: string }
  | { type: "visibility"; open: boolean; page: string };
export type FromWindow =
  | { type: "ready" }
  | { type: "session"; token: string | null }
  | { type: "unread"; count: number }
  | { type: "close" };

/**
 * The button on the customer's site. It is sent to the browser as text
 * (`loaderSource`), so it can't use anything from outside its own braces.
 *
 * It runs inside somebody else's page, and leaves it as it found it: its
 * styles in a shadow root, one global (`AloStudioChat`), and the window in
 * a frame that loads only when the visitor opens it.
 */
export function chatLoader(cfg: LoaderConfig): void {
  const win = window as Window & { AloStudioChat?: unknown };
  if (win.AloStudioChat) return; // The line pasted twice.

  const here = location.hostname;
  const isHere = (domain: string) => {
    const [name, port] = domain.split(":");
    return (here === name || here.endsWith(`.${name}`)) && (!port || port === location.port);
  };
  if (cfg.domains.length > 0 && !cfg.domains.some(isHere)) {
    console.warn(`[AloStudio] This chat is not allowed on ${here || "this page"}.`);
    return;
  }

  // --- What this browser remembers (all of it may be blocked) -------------
  const KEY = `alostudio-chat:${cfg.token}`;
  const WEEK = 7 * 24 * 60 * 60 * 1000;
  const session = {
    read(): { token: string; at: number } | null {
      try {
        const saved = JSON.parse(localStorage.getItem(KEY) ?? "null");
        return typeof saved?.token === "string" ? saved : null;
      } catch {
        return null;
      }
    },
    write(token: string | null) {
      try {
        if (token) localStorage.setItem(KEY, JSON.stringify({ token, at: Date.now() }));
        else localStorage.removeItem(KEY);
      } catch {
        // A private window: the chat lasts as long as the page.
      }
    },
  };
  let token: string | null = null;
  const wasOpen = {
    read(): boolean {
      try {
        return sessionStorage.getItem(KEY) === "open";
      } catch {
        return false;
      }
    },
    write(open: boolean) {
      try {
        sessionStorage.setItem(KEY, open ? "open" : "closed");
      } catch {
        // The same.
      }
    },
  };

  const base = (tag: string) => tag.toLowerCase().split("-")[0] as Locale;
  const locale =
    cfg.locale !== "auto"
      ? cfg.locale
      : ((navigator.languages ?? [navigator.language]).map(base).find((l) => l in cfg.labels) ??
        "es");
  const labels = cfg.labels[locale];

  // --- Drawing ------------------------------------------------------------
  const CSS = `
    :host { all: initial !important; display: block !important; }
    * { box-sizing: border-box; }
    .button, .panel { position: fixed; z-index: 2147483000; ${cfg.side}: 20px; }
    .button {
      bottom: 20px; display: flex; align-items: center; justify-content: center; gap: 10px;
      height: 60px; min-width: 60px; margin: 0; padding: 0; border: 0; border-radius: 30px;
      background: var(--color); color: var(--ink); cursor: pointer;
      font: 600 16px/1 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      box-shadow: 0 1px 2px rgb(0 0 0 / .16), 0 8px 24px rgb(0 0 0 / .2);
      transition: transform .2s cubic-bezier(.2, .8, .2, 1), box-shadow .2s;
      animation: arrive .4s cubic-bezier(.2, .8, .2, 1) backwards;
      -webkit-tap-highlight-color: transparent; touch-action: manipulation;
    }
    @media (hover: hover) {
      .button:hover { transform: translateY(-2px); box-shadow: 0 2px 4px rgb(0 0 0 / .16), 0 12px 30px rgb(0 0 0 / .26); }
    }
    .button:active { transform: scale(.96); }
    .button:focus-visible { outline: 3px solid var(--color); outline-offset: 3px; }
    .button.wide { padding: 0 24px 0 20px; }
    .open .button.wide { padding: 0; }
    .open .text { display: none; }
    .icon { position: relative; width: 28px; height: 28px; flex: none; }
    svg { position: absolute; inset: 0; width: 100%; height: 100%; transition: transform .25s, opacity .2s; }
    .shut { opacity: 0; transform: rotate(-90deg); }
    .open .chat { opacity: 0; transform: rotate(90deg); }
    .open .shut { opacity: 1; transform: none; }
    .badge {
      position: absolute; top: -4px; ${cfg.side}: -4px; min-width: 22px; height: 22px; padding: 0 6px;
      border-radius: 11px; background: #d92d20; color: #fff; box-shadow: 0 0 0 2px #fff;
      font: 700 12px/22px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; text-align: center;
    }
    .badge[hidden] { display: none; }
    .neon .button {
      border: 2px solid #4f7dff; background: #070b1c; color: #dbe4ff;
      box-shadow: 0 0 12px rgb(61 107 255 / .6), inset 0 0 12px rgb(61 107 255 / .4), 0 8px 24px rgb(0 0 0 / .28);
    }
    .neon svg { filter: drop-shadow(0 0 1.5px #3d6bff) drop-shadow(0 0 5px #3d6bff); }
    .neon .badge { top: -6px; ${cfg.side}: -6px; }
    @media (hover: hover) {
      .neon .button:hover {
        border-color: #7d9dff;
        box-shadow: 0 0 20px rgb(61 107 255 / .8), inset 0 0 14px rgb(61 107 255 / .5), 0 12px 30px rgb(0 0 0 / .32);
      }
    }
    .panel {
      bottom: 96px; width: 400px; height: min(680px, 100vh - 116px); max-width: calc(100vw - 40px);
      overflow: hidden; border-radius: 18px; background: #fff;
      box-shadow: 0 0 0 1px rgb(0 0 0 / .06), 0 12px 48px rgb(0 0 0 / .24);
      transform-origin: bottom ${cfg.side}; opacity: 0; visibility: hidden; transform: translateY(12px) scale(.97);
      transition: opacity .18s ease-out, transform .28s cubic-bezier(.2, .8, .2, 1), visibility 0s .28s;
    }
    .open .panel { opacity: 1; visibility: visible; transform: none; transition-delay: 0s; }
    .dark .panel { background: #14171c; }
    iframe { display: block; width: 100%; height: 100%; border: 0; opacity: 0; transition: opacity .2s; }
    .ready iframe { opacity: 1; }
    .wait {
      position: absolute; top: 50%; left: 50%; width: 32px; height: 32px; margin: -16px; border-radius: 50%;
      border: 3px solid var(--color); border-right-color: transparent; animation: turn .8s linear infinite;
    }
    .ready .wait { display: none; }
    @media (max-width: 500px), (max-height: 500px) {
      .panel {
        top: 0; left: 0; right: 0; bottom: auto; width: 100%; max-width: none; height: 100%; border-radius: 0;
        padding: env(safe-area-inset-top) 0 env(safe-area-inset-bottom);
      }
      /* The window has its own way out, once it is there. */
      .open.ready .button { display: none; }
    }
    @media (prefers-color-scheme: dark) { .auto .panel { background: #14171c; } }
    @media (prefers-reduced-motion: reduce) {
      .button, .panel, iframe, svg { transition: none; animation: none; }
    }
    @media print { .root { display: none; } }
    @keyframes arrive { from { opacity: 0; transform: scale(.6); } }
    @keyframes turn { to { transform: rotate(1turn); } }
  `;

  const start = () => {
    const make = (tag: string, className: string, parent: Node) => {
      const node = document.createElement(tag);
      node.className = className;
      parent.appendChild(node);
      return node;
    };
    // Node by node: a site with Trusted Types refuses `innerHTML`.
    const draw = (className: string, path: string, parent: Node) => {
      const NS = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(NS, "svg");
      svg.setAttribute("class", className);
      svg.setAttribute("viewBox", "0 0 24 24");
      svg.setAttribute("fill", "none");
      svg.setAttribute("stroke", "currentColor");
      svg.setAttribute("stroke-width", "2");
      svg.setAttribute("stroke-linecap", "round");
      svg.setAttribute("stroke-linejoin", "round");
      svg.setAttribute("aria-hidden", "true");
      const line = document.createElementNS(NS, "path");
      line.setAttribute("d", path);
      svg.appendChild(line);
      parent.appendChild(svg);
    };

    const host = document.createElement("div");
    host.id = "alostudio-chat";
    const shadow = host.attachShadow({ mode: "open" });
    try {
      // Not a `<style>`, which a site's security policy can refuse.
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(CSS);
      shadow.adoptedStyleSheets = [sheet];
    } catch {
      make("style", "", shadow).textContent = CSS;
    }
    const root = make("div", `root ${cfg.theme}${cfg.neon ? " neon" : ""}`, shadow);
    root.style.setProperty("--color", cfg.color);
    root.style.setProperty("--ink", cfg.ink);

    const panel = make("div", "panel", root);
    make("div", "wait", panel);
    const button = make("button", cfg.text ? "button wide" : "button", root) as HTMLButtonElement;
    button.type = "button";
    button.setAttribute("aria-expanded", "false");
    const icon = make("span", "icon", button);
    draw("chat", "M21 11.5a8.4 8.4 0 0 1-9 8.4 9.3 9.3 0 0 1-3.7-.8L3 21l1.8-4.6A8.2 8.2 0 0 1 3 11.5a8.4 8.4 0 0 1 9-8.4 8.4 8.4 0 0 1 9 8.4Z", icon);
    draw("shut", "M18 6 6 18M6 6l12 12", icon);
    if (cfg.text) make("span", "text", button).textContent = cfg.text;
    const badge = make("span", "badge", button);
    badge.hidden = true;

    // --- The window -------------------------------------------------------
    let open = false;
    let ready = false;
    let unread = 0;
    let frame: HTMLIFrameElement | null = null;

    const say = (message: ToWindow) => {
      if (!ready) return; // Nobody there yet: it asks for `init` when it is.
      frame?.contentWindow?.postMessage({ source: "alostudio-chat", ...message }, cfg.origin);
    };

    const load = () => {
      if (frame) return;
      frame = document.createElement("iframe");
      frame.allow = "microphone; autoplay"; // To talk to the AI.
      frame.title = cfg.title || labels.open;
      frame.src = `${cfg.origin}/widget/${cfg.token}`;
      panel.appendChild(frame);
    };

    const label = () => {
      const action = unread ? labels.unread.replace("{count}", String(unread)) : labels.open;
      // With a text on it, the name starts by what is read on the screen.
      button.setAttribute(
        "aria-label",
        open ? labels.close : cfg.text ? `${cfg.text}: ${action}` : action,
      );
      badge.hidden = open || unread === 0;
      badge.textContent = unread > 9 ? "9+" : String(unread);
    };

    // On a phone the window is the whole screen, less the keyboard.
    const phone = matchMedia("(max-width: 500px), (max-height: 500px)");
    const page = document.documentElement;
    let pageOverflow: string | null = null;
    const fit = () => {
      const view = window.visualViewport;
      const full = open && phone.matches;
      if (full && pageOverflow === null) {
        pageOverflow = page.style.overflow;
        page.style.overflow = "hidden";
      } else if (!full && pageOverflow !== null) {
        page.style.overflow = pageOverflow;
        pageOverflow = null;
      }
      panel.style.top = full && view ? `${view.offsetTop}px` : "";
      panel.style.height = full && view ? `${view.height}px` : "";
    };
    phone.addEventListener?.("change", fit);
    window.visualViewport?.addEventListener("resize", fit);
    window.visualViewport?.addEventListener("scroll", fit);

    const show = (next: boolean, focus = true) => {
      if (next === open) return;
      open = next;
      if (open) load();
      root.classList.toggle("open", open);
      button.setAttribute("aria-expanded", String(open));
      label();
      fit();
      wasOpen.write(open);
      say({ type: "visibility", open, page: location.href });
      if (!focus) return;
      if (open) frame?.focus();
      else button.focus({ preventScroll: true });
    };

    button.addEventListener("click", () => show(!open));
    root.addEventListener("keydown", (event) => {
      if (event.key === "Escape") show(false);
    });

    addEventListener("message", (event) => {
      if (!frame || event.source !== frame.contentWindow || event.origin !== cfg.origin) return;
      const message = event.data as { source?: string } & FromWindow;
      if (message?.source !== "alostudio-chat") return;
      if (message.type === "ready") {
        ready = true;
        root.classList.add("ready");
        // Read again: another tab may have started the chat meanwhile.
        token = session.read()?.token ?? token;
        say({ type: "init", token, open, page: location.href });
      } else if (message.type === "session") {
        token = message.token;
        session.write(token);
      } else if (message.type === "unread") {
        unread = message.count;
        label();
      } else if (message.type === "close") {
        show(false);
      }
    });

    label();
    // Out of `<body>`: a site that swaps it on every visit (Turbo) would
    // take the chat with it.
    page.appendChild(host);
    win.AloStudioChat = { open: () => show(true), close: () => show(false), toggle: () => show(!open) };

    // Whoever wrote this week gets the answer even with the window closed;
    // for everyone else the page loads nothing more than this button.
    const saved = session.read();
    if (wasOpen.read() && !phone.matches) show(true, false);
    else if (saved && Date.now() - saved.at < WEEK) {
      const idle = window.requestIdleCallback ?? ((run: () => void) => setTimeout(run, 2000));
      idle(() => load());
    }
  };

  win.AloStudioChat = {};
  if (document.body) start();
  else document.addEventListener("DOMContentLoaded", start);
}

/** The text of `chat.js`. */
export function loaderSource(config: LoaderConfig): string {
  // `<` can't close a `<script>` if somebody pastes the file's content.
  return `(${chatLoader.toString()})(${JSON.stringify(config).replace(/</g, "\\u003c")});`;
}
