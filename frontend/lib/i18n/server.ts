import "server-only";

import { cookies, headers } from "next/headers";

import { isLocale, LOCALE_COOKIE, type Locale, resolveLocale } from "./config";
// Registers the seven dictionaries: server components answer in any language.
import "./dictionaries";
import { URL_LOCALE_HEADER } from "./public-url";
import { createTranslate, type Translate } from "./translate";

/** The language of the address (`/en/precios`), set by the middleware; null
 *  on every address without one. */
export async function getUrlLocale(): Promise<Locale | null> {
  const value = (await headers()).get(URL_LOCALE_HEADER);
  return isLocale(value) ? value : null;
}

/** The visitor's language on the server: address, cookie, then the browser. */
export async function getLocale(): Promise<Locale> {
  const [jar, head, fromUrl] = await Promise.all([
    cookies(),
    headers(),
    getUrlLocale(),
  ]);
  if (fromUrl) return fromUrl;
  return resolveLocale(
    jar.get(LOCALE_COOKIE)?.value,
    head.get("accept-language"),
  );
}

/** `t()` for server components. */
export async function getT(): Promise<Translate> {
  return createTranslate(await getLocale());
}

/** The origin the visitor typed, for the absolute addresses search engines
 *  need (`metadataBase`). Behind the proxy Next only knows localhost. */
export async function getPublicOrigin(): Promise<URL> {
  const head = await headers();
  const host = head.get("x-forwarded-host") ?? head.get("host") ?? "localhost:3000";
  const proto = head.get("x-forwarded-proto")?.split(",")[0]?.trim() || "http";
  return new URL(`${proto}://${host}`);
}
