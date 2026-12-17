import { isLocale, LOCALES, type Locale } from "./config";

/**
 * Addresses of the public site per language. `/` and `/precios` answer in the
 * visitor's language (cookie, then browser); `/en`, `/pt/precios`… always in
 * theirs, so each language can be shared and indexed. The middleware turns
 * the second kind into the first plus this request header.
 */
export const URL_LOCALE_HEADER = "x-alo-locale";

export type PublicPath = "/" | "/precios";

/** `"/en/precios"` → `{ locale: "en", path: "/precios" }`; null for the rest. */
export function parseLocaleUrl(
  pathname: string,
): { locale: Locale; path: PublicPath } | null {
  const [, locale, page, ...rest] = pathname.split("/");
  if (!isLocale(locale) || rest.length > 0) return null;
  if (!page) return { locale, path: "/" };
  return page === "precios" ? { locale, path: "/precios" } : null;
}

/** A public link that stays in the language of the address being read:
 *  `publicHref("en", "/#faq")` → `"/en#faq"`. Null keeps the plain address. */
export function publicHref(urlLocale: Locale | null, path: string): string {
  if (!urlLocale) return path;
  return `/${urlLocale}${path.replace(/^\/(?=#|$)/, "")}`;
}

/** Canonical address and `hreflang` list of a public page. */
export function publicAlternates(urlLocale: Locale | null, path: PublicPath) {
  return {
    canonical: publicHref(urlLocale, path),
    languages: {
      ...Object.fromEntries(LOCALES.map((l) => [l, publicHref(l, path)])),
      "x-default": path,
    },
  };
}
