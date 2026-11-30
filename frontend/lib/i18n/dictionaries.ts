/**
 * The seven dictionaries, for the server only (layout, `getT()`) and the
 * tests. Never import this from a client component: it puts every language
 * in the browser bundle (~350 kB gzip on every screen, audit of 2026-11-26).
 * The browser gets Spanish from `translate.ts` and, for any other language,
 * just that one dictionary from the root layout (`messagesFor`).
 *
 * Importing this module registers them all with `createTranslate`, so on
 * the server it answers in every language as before.
 */
import type { Locale } from "./config";
import { de } from "./messages/de";
import { en } from "./messages/en";
import { es, type Messages } from "./messages/es";
import { fr } from "./messages/fr";
import { ja } from "./messages/ja";
import { ko } from "./messages/ko";
import { pt } from "./messages/pt";
import { registerMessages } from "./translate";

export const MESSAGES: Record<Locale, Messages> = { es, en, pt, fr, de, ja, ko };

for (const [locale, messages] of Object.entries(MESSAGES)) {
  registerMessages(locale as Locale, messages);
}

/** What the browser needs besides Spanish: the page's own dictionary, or
 *  nothing when it is Spanish (already in the bundle). */
export function messagesFor(locale: Locale): Messages | undefined {
  return locale === "es" ? undefined : MESSAGES[locale];
}
