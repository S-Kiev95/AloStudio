import type { Locale } from "@/lib/i18n/config";

/**
 * The chat on a customer's own website (F22): what its button (`chat.js`),
 * its window (`/widget/{token}`) and the panel's preview share.
 */

/** What to ask before the chat, under the name it travels with. */
export type ChatField = {
  name: "name" | "email" | "phone_number";
  required: boolean;
};

/** `visitor_settings` in app/domains/web_widget/settings.py. All of it is
 *  public: any visitor's browser gets it. */
export type ChatSettings = {
  title: string;
  tagline: string;
  color: string;
  greeting: string;
  /** An AI answers right now. */
  ai: boolean;
  /** How long a visitor with a verified email can talk to it a day; 0, not
   *  at all. */
  voice_seconds: number;
  /** Their Google account proves their email. */
  google?: boolean;
  closed: boolean;
  closed_message: string;
  fields: ChatField[];
  attachments: boolean;
  end_conversation: boolean;
  /** Empty: any site. Each one lets its subdomains too. */
  allowed_domains: string[];
  position: "right" | "left";
  launcher_text: string;
  /** `auto`: the visitor's browser's. */
  locale: Locale | "auto";
  theme: "light" | "dark" | "auto";
};

const BACKEND = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

/** The chat with this public token; null when there isn't one (or its
 *  account stopped paying). Throws when the backend doesn't answer. */
export async function fetchChatSettings(token: string): Promise<ChatSettings | null> {
  const res = await fetch(
    `${BACKEND}/api/v1/widget/settings?website_token=${encodeURIComponent(token)}`,
    { cache: "no-store" },
  );
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`widget settings: ${res.status}`);
  return (await res.json()) as ChatSettings;
}

/** The token of the chat our own landing page shows, if the installation has
 *  one. Never in the way of the page: it goes without when nobody answers. */
export async function getLandingChat(): Promise<string | null> {
  try {
    const res = await fetch(`${BACKEND}/api/v1/installation/public`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3_500),
    });
    if (!res.ok) return null;
    const { landing_chat: token } = (await res.json()) as { landing_chat?: unknown };
    return typeof token === "string" && /^\w+$/.test(token) ? token : null;
  } catch {
    return null;
  }
}

/** Who may put the window in a frame; null with no list (anyone). The
 *  button checks the address too, but only this can't be skipped. */
export function frameAncestors(domains: string[]): string | null {
  if (domains.length === 0) return null;
  const sources = domains.flatMap((domain) => {
    // Without a port, on any of them, as the button does.
    const host = domain.includes(":") ? domain : `${domain}:*`;
    return [host, `*.${host}`].flatMap((h) => [`https://${h}`, `http://${h}`]);
  });
  return `frame-ancestors 'self' ${sources.join(" ")}`;
}

const DARK_INK = "#14171c";

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = Number.parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [dark, light] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (light + 0.05) / (dark + 0.05);
}

/** The text over the customer's color: white while it can be read (3:1),
 *  dark from there on. */
export function inkOn(color: string): string {
  return contrast(color, "#ffffff") >= 3 ? "#ffffff" : DARK_INK;
}

/** AloStudio's own blue (`WEB_WIDGET_DEFAULT_COLOR`), what a chat has until
 *  somebody picks another: its button is our neon sign. */
export function isNeon(color: string): boolean {
  return color.toLowerCase() === "#2f5bf0";
}

/** Their color makes small text hard to read (under 4.5:1). */
export function isFaint(color: string): boolean {
  return contrast(color, inkOn(color)) < 4.5;
}
