import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ROLE_ADMINISTRATOR } from "./account";
import { apiFetch } from "./fetcher";
import { validateMediaFile } from "./media";

/**
 * Client-side hooks over the ``/api/v1/profile`` endpoints. The
 * server-only :func:`lib/auth/profile.ts:getProfile` is for the
 * dashboard layout's initial render; these are for the Settings →
 * Profile / Security forms.
 */

export type ProfileUser = {
  id: number;
  name: string;
  email: string;
  available_name?: string;
  display_name?: string | null;
  job_title?: string | null;
  avatar_url?: string | null;
  message_signature?: string | null;
  pubsub_token?: string;
  ui_settings?: Record<string, unknown>;
  custom_attributes?: Record<string, unknown>;
  account_id?: number;
  accounts?: {
    id: number;
    name: string;
    role?: number;
    availability?: string;
  }[];
};

export type ProfileResponse = {
  data: ProfileUser;
};

export type ProfileUpdateInput = {
  name?: string;
  display_name?: string | null;
  job_title?: string | null;
  avatar_url?: string | null;
  message_signature?: string | null;
  phone_number?: string | null;
  /** Replaces the whole hash on the backend: send it merged. */
  ui_settings?: Record<string, unknown>;
};

export type ChangePasswordInput = {
  current_password: string;
  password: string;
  password_confirmation: string;
};

/** ``GET /api/v1/profile`` — current user envelope. */
export function useProfile() {
  return useQuery({
    queryKey: ["profile"],
    queryFn: async () => {
      const res = await apiFetch<ProfileResponse>("/api/v1/profile");
      return res.data;
    },
    staleTime: 60_000,
  });
}

/** True when the signed-in user is an administrator on ``accountId``. */
export function useIsAccountAdmin(accountId: string): boolean {
  const profile = useProfile();
  const targetId = Number(accountId);
  const entry = profile.data?.accounts?.find((a) => a.id === targetId);
  return entry?.role === ROLE_ADMINISTRATOR;
}

function invalidate(qc: ReturnType<typeof useQueryClient>) {
  qc.invalidateQueries({ queryKey: ["profile"] });
}

/** ``PUT /api/v1/profile`` — partial profile update (no password). */
export function useUpdateProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: ProfileUpdateInput) => {
      const res = await apiFetch<ProfileResponse>("/api/v1/profile", {
        method: "PUT",
        body: JSON.stringify({ profile: input }),
      });
      return res.data;
    },
    onSuccess: () => invalidate(qc),
  });
}

/** ``POST /api/v1/profile/avatar`` — the photo they picked. Removing it is an
 *  update with an empty ``avatar_url``. */
export function useUploadProfilePhoto() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (file: File) => {
      const problem = validateMediaFile(file);
      if (problem) throw new Error(problem);
      const body = new FormData();
      body.append("file", file, file.name);
      const res = await apiFetch<ProfileResponse>("/api/v1/profile/avatar", {
        method: "POST",
        body,
      });
      return res.data;
    },
    onSuccess: () => invalidate(qc),
  });
}

/**
 * ``PUT /api/v1/profile`` — password rotation branch. Same endpoint as
 * profile update; the backend checks ``current_password`` before
 * accepting the new password (422 on mismatch).
 */
export function useChangePassword() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: ChangePasswordInput) => {
      const res = await apiFetch<ProfileResponse>("/api/v1/profile", {
        method: "PUT",
        body: JSON.stringify({ profile: input }),
      });
      return res.data;
    },
    onSuccess: () => invalidate(qc),
  });
}

/** ``POST /api/v1/profile/email`` — mails a code to the email they want.
 *  Returns the challenge to answer it with. */
export function useAskNewEmail() {
  return useMutation({
    mutationFn: async (input: { email: string; current_password: string }) => {
      const res = await apiFetch<{ challenge: string }>(
        "/api/v1/profile/email",
        { method: "POST", body: JSON.stringify(input) },
      );
      return res.challenge;
    },
  });
}

/** ``PUT /api/v1/profile/email`` — with the code, it is their email. Every
 *  session ends but this one, which the proxy replaces. */
export function useConfirmNewEmail() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { challenge: string; code: string }) =>
      apiFetch<ProfileResponse>("/api/v1/profile/email", {
        method: "PUT",
        body: JSON.stringify(input),
      }),
    onSuccess: () => invalidate(qc),
  });
}

type UiSettings = Record<string, unknown>;

// One change at a time: the backend replaces ui_settings whole, so each one
// starts from what the last one left.
let uiSettings: Promise<void> = Promise.resolve();

/** Change the profile's `ui_settings`, keeping what else is there. `change`
 *  returns null when there is nothing to do. */
function saveUiSettings(change: (ui: UiSettings) => UiSettings | null): Promise<void> {
  uiSettings = uiSettings.then(async () => {
    try {
      const res = await apiFetch<ProfileResponse>("/api/v1/profile");
      const ui = res.data.ui_settings ?? {};
      const changed = change(ui);
      if (!changed) return;
      await apiFetch<ProfileResponse>("/api/v1/profile", {
        method: "PUT",
        body: JSON.stringify({ profile: { ui_settings: { ...ui, ...changed } } }),
      });
    } catch {
      // Best effort: see each caller for what is lost.
    }
  });
  return uiSettings;
}

/**
 * Save `locale` in the profile unless it already has one. A failure only
 * means mail keeps coming in Spanish: the app itself is already in their
 * language.
 */
export function saveLocaleIfMissing(locale: string): Promise<void> {
  return saveUiSettings((ui) => (typeof ui.locale === "string" && ui.locale ? null : { locale }));
}

/** The tour was seen, or put off. A failure only means it shows once more. */
export function useSaveTourSeen() {
  const qc = useQueryClient();
  // Mi perfil saves over the settings it has loaded: have it load these.
  return () => void saveUiSettings(() => ({ tour: "done" })).then(() => invalidate(qc));
}
