import { randomBytes } from "node:crypto";

import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { GOOGLE_CHAT_NONCE_COOKIE } from "@/lib/auth/cookies";
import { readJson } from "@/lib/auth/read-json";

const API = `${process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000"}/api/v1/widget/google`;

/**
 * The window a website chat opens to verify a visitor with Google: like
 * `../start`, with a cookie of its own so it doesn't mix with somebody
 * signing in to the panel in the same browser.
 */
export async function GET(req: Request): Promise<Response> {
  const token = new URL(req.url).searchParams.get("website_token") ?? "";
  const nonce = randomBytes(24).toString("hex");
  let url: string | undefined;
  try {
    const query = new URLSearchParams({ website_token: token, nonce });
    const res = await fetch(`${API}/authorize_url?${query}`, { cache: "no-store" });
    if (res.ok) url = (await res.json())?.url;
  } catch {
    url = undefined;
  }
  // Relative by hand: behind the proxy `req.url` is Next's own address.
  if (!url) {
    return new Response(null, {
      status: 302,
      headers: { Location: "/auth/google/callback?error=off&state=web_chat" },
    });
  }
  const response = NextResponse.redirect(url);
  response.cookies.set(GOOGLE_CHAT_NONCE_COOKIE, nonce, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    // Lax: Google brings the browser back with a top-level navigation.
    sameSite: "lax",
    path: "/",
    maxAge: 10 * 60,
  });
  return response;
}

/** What Google answered, for the proof the chat's window shows. */
export async function POST(req: Request): Promise<Response> {
  const { code, state } = (await readJson(req).catch(() => ({}))) as {
    code?: string;
    state?: string;
  };
  const jar = await cookies();
  const nonce = jar.get(GOOGLE_CHAT_NONCE_COOKIE)?.value;
  jar.delete(GOOGLE_CHAT_NONCE_COOKIE);
  if (!code || !state || !nonce) {
    return NextResponse.json({ code: "google_expired" }, { status: 422 });
  }
  try {
    const res = await fetch(API, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code, state, nonce }),
    });
    return NextResponse.json(await res.json().catch(() => ({})), { status: res.status });
  } catch {
    return NextResponse.json({ code: "server_unreachable" }, { status: 502 });
  }
}
