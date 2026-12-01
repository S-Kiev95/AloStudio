import type { Locale } from "./config";
import { es, type Messages } from "./messages/es";

/**
 * The dictionaries this bundle has. Spanish always (it is the source and the
 * fallback); the server registers the other six (`dictionaries.ts`), and in
 * the browser the root layout hands over just the page's language
 * (`I18nProvider`'s `messages`). Only Spanish is imported here so the other
 * languages stay out of the client bundle.
 */
const loaded: Partial<Record<Locale, Messages>> = { es };

export function registerMessages(locale: Locale, messages: Messages): void {
  loaded[locale] = messages;
}

/** Every dotted path to a text: `"nav.home"`, `"auth.login.title"`… */
type Paths<T> = {
  [K in keyof T & string]: T[K] extends string ? K : `${K}.${Paths<T[K]>}`;
}[keyof T & string];

export type MessageKey = Paths<Messages>;
export type Vars = Record<string, string | number>;
export type Translate = (key: MessageKey, vars?: Vars) => string;

function lookup(messages: Messages, key: string): string | undefined {
  let node: unknown = messages;
  for (const part of key.split(".")) {
    if (node === null || typeof node !== "object") return undefined;
    node = (node as Record<string, unknown>)[part];
  }
  return typeof node === "string" ? node : undefined;
}

/**
 * A `t()` for one language. `{name}` in a text is replaced by `vars.name`.
 * A key missing from a translation falls back to Spanish, then to the key
 * itself, so a gap shows up on screen instead of breaking the page.
 */
export function createTranslate(locale: Locale): Translate {
  const messages = loaded[locale] ?? es;
  return (key, vars) => {
    const text = lookup(messages, key) ?? lookup(es, key) ?? key;
    if (!vars) return text;
    return text.replace(/\{(\w+)\}/g, (match, name: string) =>
      name in vars ? String(vars[name]) : match,
    );
  };
}

/**
 * For texts the backend sends (a setting's title, a plug's name): the
 * translation under `key` when the dictionary has one, else the backend's
 * own text. Lets the screen translate what it knows without hiding what it
 * doesn't.
 */
export function translateOr(t: Translate, key: string, fallback: string): string {
  const text = t(key as MessageKey);
  return text === key ? fallback : text;
}
