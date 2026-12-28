import { NextResponse } from "next/server";

import { forwardedFor } from "@/lib/auth/forwarded-for";
import { readJson } from "@/lib/auth/read-json";

const BACKEND = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

/** Request a password-reset email. The backend answers the same with or
 *  without an account: 200, or 429 after too many. */
export async function POST(req: Request): Promise<Response> {
  const { email } = (await readJson(req).catch(() => ({}))) as {
    email?: string;
  };
  if (!email) {
    return NextResponse.json(
      { errors: ["El email es obligatorio."], code: "missing_fields" },
      { status: 422 },
    );
  }
  try {
    const res = await fetch(`${BACKEND}/auth/password`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...forwardedFor(req) },
      body: JSON.stringify({ email }),
    });
    const body = await res.json().catch(() => ({}));
    return NextResponse.json(body, { status: res.ok ? 200 : res.status });
  } catch {
    return NextResponse.json(
      { errors: ["No se pudo contactar el servidor."], code: "server_unreachable" },
      { status: 502 },
    );
  }
}
