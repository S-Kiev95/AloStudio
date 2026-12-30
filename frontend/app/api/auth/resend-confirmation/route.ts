import { NextResponse } from "next/server";

import { forwardedFor } from "@/lib/auth/forwarded-for";
import { readJson } from "@/lib/auth/read-json";

const BACKEND = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

/** Resend the confirmation email. The backend answers the same with or
 *  without an account: 204, or 429 after too many. */
export async function POST(req: Request): Promise<Response> {
  const { email, plan } = (await readJson(req).catch(() => ({}))) as {
    email?: string;
    plan?: string;
  };
  if (!email) {
    return NextResponse.json(
      { errors: ["El email es obligatorio."], code: "missing_fields" },
      { status: 422 },
    );
  }
  try {
    const res = await fetch(`${BACKEND}/resend_confirmation`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...forwardedFor(req) },
      body: JSON.stringify({ email, plan }),
    });
    if (res.status === 429) {
      return NextResponse.json(await res.json().catch(() => ({})), {
        status: 429,
      });
    }
  } catch {
    // Swallow — we don't reveal whether the address exists.
  }
  return NextResponse.json({ ok: true });
}
