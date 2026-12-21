import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";
import type { YouTubePrivacy } from "./publications";

export type LiveState = "scheduled" | "live" | "ended" | "canceled";

export type Live = {
  id: number;
  channel_id: number;
  title: string;
  description: string | null;
  scheduled_for: string;
  privacy_status: YouTubePrivacy;
  made_for_kids: boolean;
  auto_stop: boolean;
  state: LiveState;
  /** Video is arriving from OBS. */
  receiving: boolean;
  started_at: string | null;
  ended_at: string | null;
  permalink: string;
};

export type LiveChatMessage = {
  id: string;
  author: string | null;
  author_avatar: string | null;
  from_channel: boolean;
  text: string;
  published_at: string | null;
};

export type LiveChat = { messages: LiveChatMessage[]; open: boolean };

export type LiveDetail = Live & { chat: LiveChat; problem: string | null };

export type LiveUpdateIn = {
  title: string;
  description: string;
  scheduled_for: string;
  privacy_status: YouTubePrivacy;
};

export type LiveCreateIn = LiveUpdateIn & {
  channel_id: number;
  made_for_kids: boolean;
  auto_stop: boolean;
  thumbnail_media_id: number | null;
};

// The server asks YouTube at most every 15 seconds, however often this asks.
const DETAIL_EVERY_MS = 5_000;
const LIST_EVERY_MS = 60_000;

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/lives`;
}

function listKey(accountId: string) {
  return ["lives", accountId] as const;
}

function detailKey(accountId: string, liveId: number) {
  return ["live", accountId, liveId] as const;
}

export function useLives(accountId: string) {
  return useQuery({
    queryKey: listKey(accountId),
    queryFn: () => apiFetch<Live[]>(base(accountId)),
    refetchInterval: LIST_EVERY_MS,
  });
}

/** A live with its chat, kept up to date until it ends. */
export function useLive(accountId: string, liveId: number) {
  return useQuery({
    queryKey: detailKey(accountId, liveId),
    queryFn: () => apiFetch<LiveDetail>(`${base(accountId)}/${liveId}`),
    refetchInterval: (query) => {
      const state = query.state.data?.state;
      return state === "ended" || state === "canceled" ? false : DETAIL_EVERY_MS;
    },
  });
}

export function useCreateLive(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: LiveCreateIn) =>
      apiFetch<Live & { warning: string | null }>(base(accountId), {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: listKey(accountId) }),
  });
}

function useLiveAction<TInput, TResult>(
  accountId: string,
  liveId: number,
  mutationFn: (input: TInput) => Promise<TResult>,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: listKey(accountId) });
      void qc.invalidateQueries({ queryKey: detailKey(accountId, liveId) });
    },
  });
}

export function useUpdateLive(accountId: string, liveId: number) {
  return useLiveAction(accountId, liveId, (input: LiveUpdateIn) =>
    apiFetch<Live>(`${base(accountId)}/${liveId}`, {
      method: "PATCH",
      body: JSON.stringify(input),
    }),
  );
}

export function useEndLive(accountId: string, liveId: number) {
  return useLiveAction<void, Live>(accountId, liveId, () =>
    apiFetch<Live>(`${base(accountId)}/${liveId}/end`, { method: "POST" }),
  );
}

export function useSendLiveChat(accountId: string, liveId: number) {
  return useLiveAction(accountId, liveId, (text: string) =>
    apiFetch<LiveChat>(`${base(accountId)}/${liveId}/chat`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  );
}

export function useDeleteLive(accountId: string, liveId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<void>(`${base(accountId)}/${liveId}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: listKey(accountId) }),
  });
}

/** Where OBS sends the video. A mutation, not a query, so the key is asked
 *  for on purpose and isn't kept in the cache. */
export function useLiveStreamKey(accountId: string, liveId: number) {
  return useMutation({
    gcTime: 0,
    mutationFn: () =>
      apiFetch<{ address: string | null; key: string | null }>(
        `${base(accountId)}/${liveId}/stream_key`,
      ),
  });
}
