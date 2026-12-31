import "server-only";

import { AUTH_HEADERS } from "./cookies";
import { getAuthTokens } from "./session";

const BACKEND = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

export type ProfileAccount = {
  id: number;
  name: string;
  /** Backend emits an int (0 = agent, 1 = administrator); tests may pass the name. */
  role: number | string | null;
  availability?: string | null;
};

export type Profile = {
  id: number;
  name: string;
  email: string;
  availableName: string | null;
  avatarUrl: string | null;
  pubsubToken: string | null;
  activeAccountId: number | null;
  accounts: ProfileAccount[];
  /** Interface language saved in the profile (F13), if the user chose one. */
  locale: string | null;
  /** Someone new, who hasn't seen the tour of the app yet. */
  tourPending: boolean;
};

/** Fetch the signed-in user's profile from the backend (server-side). */
export async function getProfile(): Promise<Profile | null> {
  const tokens = await getAuthTokens();
  if (!tokens) return null;
  try {
    const res = await fetch(`${BACKEND}/api/v1/profile`, {
      headers: {
        [AUTH_HEADERS.accessToken]: tokens.accessToken,
        [AUTH_HEADERS.client]: tokens.client,
        [AUTH_HEADERS.uid]: tokens.uid,
      },
      cache: "no-store",
    });
    if (!res.ok) return null;
    const data = (await res.json())?.data ?? {};
    return {
      id: data.id,
      name: data.name ?? "",
      email: data.email ?? "",
      availableName: data.available_name ?? null,
      avatarUrl: data.avatar_url || null,
      pubsubToken: data.pubsub_token ?? null,
      activeAccountId: data.account_id ?? null,
      locale:
        typeof data.ui_settings?.locale === "string"
          ? data.ui_settings.locale
          : null,
      tourPending: data.ui_settings?.tour === "pending",
      accounts: (data.accounts ?? []).map(
        (a: { id: number; name: string; role?: number | string; availability?: string }) => ({
          id: a.id,
          name: a.name,
          role: a.role ?? null,
          availability: a.availability ?? null,
        }),
      ),
    };
  } catch {
    return null;
  }
}
