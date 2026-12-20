import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { apiFetch } from "./fetcher";

export type AllToAi = {
  /** Some inbox has an AI that answers. */
  available: boolean;
  /** Open conversations the AI could take and doesn't have. */
  pending: number;
  /** The run in progress, or the one that just ended. */
  run: { running: boolean; total: number; done: number; failed: number } | null;
};

const url = (accountId: string) => `/api/v1/accounts/${accountId}/all_to_ai`;

export function useAllToAi(accountId: string) {
  const qc = useQueryClient();
  const query = useQuery({
    queryKey: ["all-to-ai", accountId],
    queryFn: () => apiFetch<AllToAi>(url(accountId)),
    refetchInterval: (q) => (q.state.data?.run?.running ? 2_000 : 60_000),
  });
  const running = query.data?.run?.running ?? false;
  const wasRunning = useRef(running);
  useEffect(() => {
    if (wasRunning.current && !running) {
      qc.invalidateQueries({ queryKey: ["conversations", accountId] });
      qc.invalidateQueries({ queryKey: ["conversations-filter", accountId] });
    }
    wasRunning.current = running;
  }, [running, qc, accountId]);
  return query;
}

export function useStartAllToAi(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<AllToAi>(url(accountId), { method: "POST" }),
    onSuccess: (data) => qc.setQueryData(["all-to-ai", accountId], data),
  });
}
