import { type NextRequest, NextResponse } from "next/server";

import { AUTH_COOKIES } from "@/lib/auth/cookies";
import { LOCALE_COOKIE, type Locale } from "@/lib/i18n/config";
import { parseLocaleUrl, URL_LOCALE_HEADER } from "@/lib/i18n/public-url";

/**
 * Auth guard. Protects the dashboard (everything under /accounts/*) by
 * checking for the presence of the devise auth cookie. The actual login
 * that sets the cookie lands in F.1; the guard is wired now so protected
 * routes redirect unauthenticated users to /login.
 */
export function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl;
  const localized = parseLocaleUrl(pathname);
  if (localized) return localizedPage(req, localized.locale);
  if (pathname.startsWith("/login") || pathname.startsWith("/registro")) {
    return NextResponse.next();
  }
  const hasSession = Boolean(
    req.cookies.get(AUTH_COOKIES.accessToken)?.value,
  );
  if (!hasSession) {
    const loginUrl = new URL("/login", publicOrigin(req));
    loginUrl.searchParams.set("next", req.nextUrl.pathname);
    return NextResponse.redirect(loginUrl);
  }
  return NextResponse.next();
}

/**
 * `/en/precios` is `/precios` with its language fixed by the address:
 * `next.config.mjs` serves the page, this says which language. (Not a
 * `NextResponse.rewrite` here: behind the https proxy Next takes it for
 * another server, `https://localhost:3000`, and answers 500.) The
 * choice is remembered for the screens that have no language in theirs
 * (login, registration), except for signed-in users: their language is the
 * one in their profile, and a shared link must not change it.
 */
function localizedPage(
  req: NextRequest,
  locale: Locale,
): NextResponse {
  const headers = new Headers(req.headers);
  headers.set(URL_LOCALE_HEADER, locale);
  const res = NextResponse.next({ request: { headers } });
  if (!req.cookies.get(AUTH_COOKIES.accessToken)?.value) {
    res.cookies.set(LOCALE_COOKIE, locale, {
      path: "/",
      maxAge: 31536000,
      sameSite: "lax",
    });
  }
  return res;
}

/**
 * The origin the visitor actually typed, not the one Next is bound to.
 *
 * ``req.nextUrl.origin`` is built from the listening address, so behind the
 * Tailscale Funnel it is ``http://localhost:3000`` and the redirect sent
 * signed-out visitors to their own machine — a dead end that reads as the
 * app being down rather than as needing to sign in.
 *
 * A relative ``Location`` would sidestep the question, and is legal HTTP,
 * but not here: Next parses that header as a URL and throws
 * ``ERR_INVALID_URL`` on a relative one, which turns the bad redirect into
 * a 500. Verified the hard way.
 *
 * So we read the proxy's own account of the request. ``x-forwarded-host``
 * first, then ``host`` for a proxy that passes it through untouched. When
 * neither says anything — no proxy at all, or one that hides both — this
 * falls back to ``nextUrl.origin`` and behaves exactly as it used to.
 */
function publicOrigin(req: NextRequest): string {
  const host =
    req.headers.get("x-forwarded-host") ?? req.headers.get("host");
  if (!host) return req.nextUrl.origin;

  // ``x-forwarded-proto`` can be a list when more than one proxy is in the
  // chain; the first entry is the one the client spoke.
  const forwardedProto = req.headers
    .get("x-forwarded-proto")
    ?.split(",")[0]
    ?.trim();
  const proto = forwardedProto || req.nextUrl.protocol.replace(/:$/, "");
  return `${proto}://${host}`;
}

export const config = {
  // Guard the dashboard only. /login, /registro, /api/*, static assets stay public.
  // The other two are the public pages with their language in the address
  // (LOCALES; Next needs them written out here).
  matcher: [
    "/accounts/:path*",
    "/:locale(es|en|pt|fr|de|ja|ko)",
    "/:locale(es|en|pt|fr|de|ja|ko)/precios",
  ],
};
