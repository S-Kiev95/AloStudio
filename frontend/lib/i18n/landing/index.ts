/**
 * Texts of the public site in the seven languages. For server components
 * only: importing it from a client component would put every language in the
 * browser bundle. Pass the texts down as props instead.
 */
import type { Locale } from "../config";
import { de } from "./de";
import { en } from "./en";
import { es, type LandingText } from "./es";
import { fr } from "./fr";
import { ja } from "./ja";
import { ko } from "./ko";
import { pt } from "./pt";

export type { LandingText };

export const LANDING: Record<Locale, LandingText> = { es, en, pt, fr, de, ja, ko };

/** `fill("{count} users", { count: 5 })` → `"5 users"`. */
export function fill(text: string, vars: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in vars ? String(vars[name]) : match,
  );
}

/** A text of the plans endpoint (always Spanish) in the visitor's language,
 *  or as it came when it is not one we know. */
export function catalogText(text: LandingText, value: string): string {
  const index = (es.catalog as readonly string[]).indexOf(value);
  return text.catalog[index] ?? value;
}
