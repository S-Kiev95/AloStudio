import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/** Instagram raffles (F20): people take part by commenting on a post. */

export type Raffle = {
  id: number;
  title: string;
  prize: string;
  terms: string;
  keyword: string | null;
  winners: number;
  closes_at: string;
  status: "open" | "drawing" | "drawn";
  drawn_at: string | null;
  seed: string | null;
  error: string | null;
  permalink: string | null;
  caption: string | null;
  entries: number;
};

export type RaffleEntry = {
  id: number;
  position: number;
  username: string | null;
  text: string | null;
  commented_at: string;
  discarded_at: string | null;
  discard_reason: string | null;
  public_replied_at: string | null;
  private_replied_at: string | null;
  private_until: string;
  can_write_privately: boolean;
};

export type RaffleDetail = Raffle & {
  current_winners: RaffleEntry[];
  discarded: RaffleEntry[];
};

export type RaffleMedia = {
  id: string;
  caption: string | null;
  permalink: string | null;
  image_url: string | null;
  published_at: string | null;
};

export type RaffleInput = {
  inbox_id: number;
  ig_media_id: string;
  title: string;
  prize: string;
  terms: string;
  keyword?: string;
  winners: number;
  closes_at: string;
};

export type NotifyFailure = "public" | "private" | "private_expired";

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/raffles`;
}

export function raffleExportUrl(accountId: string, id: number, format: "csv" | "xlsx"): string {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";
  return `${apiBase}${base(accountId)}/${id}/export?format=${format}`;
}

export function useRaffles(accountId: string, enabled = true) {
  return useQuery({
    queryKey: ["raffles", accountId],
    queryFn: () => apiFetch<{ payload: Raffle[] }>(base(accountId)).then((r) => r.payload),
    enabled,
  });
}

export function useRaffle(accountId: string, id: number) {
  return useQuery({
    queryKey: ["raffle", accountId, id],
    queryFn: () => apiFetch<RaffleDetail>(`${base(accountId)}/${id}`),
    // The draw runs in the worker: look again until it ends.
    refetchInterval: (query) => (query.state.data?.status === "drawing" ? 2000 : false),
  });
}

export function useRaffleMedia(accountId: string, inboxId: number | null) {
  return useQuery({
    queryKey: ["raffle-media", accountId, inboxId],
    queryFn: () =>
      apiFetch<{ payload: RaffleMedia[] }>(`${base(accountId)}/media?inbox_id=${inboxId}`).then(
        (r) => r.payload,
      ),
    enabled: inboxId != null,
    retry: false,
  });
}

export function useCreateRaffle(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: RaffleInput) =>
      apiFetch<Raffle>(base(accountId), { method: "POST", body: JSON.stringify(input) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["raffles", accountId] }),
  });
}

export function useDeleteRaffle(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => apiFetch<null>(`${base(accountId)}/${id}`, { method: "DELETE" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["raffles", accountId] }),
  });
}

/** The three actions answer with the raffle as it is now. */
function useRaffleAction<Input, Output extends RaffleDetail>(
  accountId: string,
  id: number,
  path: (input: Input) => string,
  body: (input: Input) => unknown,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: Input) =>
      apiFetch<Output>(`${base(accountId)}/${id}${path(input)}`, {
        method: "POST",
        body: JSON.stringify(body(input)),
      }),
    // Also after an error: a message may have gone out before it.
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["raffles", accountId] });
      return qc.invalidateQueries({ queryKey: ["raffle", accountId, id] });
    },
  });
}

export function useDrawRaffle(accountId: string, id: number) {
  return useRaffleAction<void, RaffleDetail>(accountId, id, () => "/draw", () => ({}));
}

export function useNotifyWinner(accountId: string, id: number) {
  return useRaffleAction<
    { entryId: number; publicMessage: string; privateMessage: string },
    RaffleDetail & { failed: NotifyFailure[] }
  >(
    accountId,
    id,
    ({ entryId }) => `/entries/${entryId}/notify`,
    ({ publicMessage, privateMessage }) => ({
      public_message: publicMessage || undefined,
      private_message: privateMessage || undefined,
    }),
  );
}

export function useDiscardWinner(accountId: string, id: number) {
  return useRaffleAction<{ entryId: number; reason: string }, RaffleDetail>(
    accountId,
    id,
    ({ entryId }) => `/entries/${entryId}/discard`,
    ({ reason }) => ({ reason }),
  );
}
