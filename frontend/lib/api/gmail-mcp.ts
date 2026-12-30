import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { agentThreadsQueryKey } from "./agent";
import { apiFetch } from "./fetcher";

/** ``read`` searches and reads; ``write`` also drafts, labels and sends. */
export type GmailAccess = "read" | "write";

/** The company's Gmail for the Agent (F24): one per account. */
export type GmailMcpStatus = {
  /** The installation has it and the account's plan includes it. */
  available: boolean;
  connected: boolean;
  email: string | null;
  access: GmailAccess | null;
  /** ``revoked`` when Google no longer accepts the access. */
  problem: "revoked" | null;
};

const base = (accountId: string) => `/api/v1/accounts/${accountId}/gmail_mcp`;
const key = (accountId: string) => ["gmailMcp", accountId] as const;

export function useGmailMcp(accountId: string) {
  return useQuery({
    queryKey: key(accountId),
    queryFn: () => apiFetch<GmailMcpStatus>(base(accountId)),
  });
}

export async function gmailMcpAuthorizeUrl(
  accountId: string,
  access: GmailAccess,
): Promise<string> {
  return (await apiFetch<{ url: string }>(`${base(accountId)}/authorize_url?access=${access}`)).url;
}

export function connectGmailMcp(
  accountId: string,
  input: { code: string; state: string },
): Promise<GmailMcpStatus> {
  return apiFetch<GmailMcpStatus>(base(accountId), {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function useDisconnectGmailMcp(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<GmailMcpStatus>(base(accountId), { method: "DELETE" }),
    onSuccess: (status) => {
      qc.setQueryData(key(accountId), status);
      // The chats that used it went with it.
      void qc.invalidateQueries({ queryKey: agentThreadsQueryKey(accountId) });
    },
  });
}

/** The account a link to Google was made for, from the ``state`` that comes
 *  back: only to know where to return, the server checks it. */
export function gmailMcpAccount(state: string | null): string | null {
  try {
    const body = (state ?? "").split(".")[0].replace(/-/g, "+").replace(/_/g, "/");
    const id: unknown = JSON.parse(atob(body)).account_id;
    return typeof id === "number" ? String(id) : null;
  } catch {
    return null;
  }
}

export function gmailMcpProblemKey(err: unknown): string {
  const code = (err as { body?: { code?: unknown } })?.body?.code;
  if (code === "plan_upgrade_required") return "apiErrors.planUpgradeRequired";
  if (typeof code === "string" && code.startsWith("gmail_mcp.")) {
    return `gmailMcp.problems.${code.slice("gmail_mcp.".length)}`;
  }
  return "gmailMcp.problems.failed";
}
