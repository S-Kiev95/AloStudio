import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/** Meta's limits (F21, step 5). */
export const ICE_BREAKERS_MAX = 4;
export const QUESTION_MAX = 80;
export const MENU_MAX = 20;
export const MENU_TITLE_MAX = 30;

export type MenuItem = { title: string; url: string };
export type InstagramProfile = { ice_breakers: string[]; menu: MenuItem[] };

function url(accountId: string, inboxId: number): string {
  return `/api/v1/accounts/${accountId}/inboxes/${inboxId}/instagram_profile`;
}

function key(accountId: string, inboxId: number) {
  return ["instagram-profile", accountId, inboxId];
}

/** The ice breakers and the menu as Instagram has them now. */
export function useInstagramProfile(accountId: string, inboxId: number) {
  return useQuery({
    queryKey: key(accountId, inboxId),
    queryFn: () => apiFetch<InstagramProfile>(url(accountId, inboxId)),
    retry: false,
  });
}

export function useSaveInstagramProfile(accountId: string, inboxId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: InstagramProfile) =>
      apiFetch<InstagramProfile>(url(accountId, inboxId), {
        method: "PUT",
        body: JSON.stringify(input),
      }),
    onSuccess: (saved) => qc.setQueryData(key(accountId, inboxId), saved),
  });
}
