import type { MessageKey } from "@/lib/i18n/translate";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import type { Agent } from "./account";
import { BILLING_KEY } from "./billing";
import { apiFetch } from "./fetcher";

export type AgentRole = "agent" | "administrator";

export const ROLE_LABEL: Record<AgentRole, MessageKey> = {
  administrator: "settingsAgents.roles.administrator",
  agent: "settingsAgents.roles.agent",
};

export type InviteAgentInput = {
  email: string;
  name: string;
  role?: AgentRole;
  /** Yes to paying one more user than the plan includes (F2). */
  accept_extra_user?: boolean;
};

export type UpdateAgentInput = {
  name?: string;
  role?: AgentRole;
};

/** What the API answers past the users the plan includes, until the
 *  account says yes: how many there would be and the USD each one more
 *  costs a month. */
export type ExtraUserPrice = { included: number; people: number; extra_price: number };

export function extraUserPrice(err: unknown): ExtraUserPrice | null {
  const body = (err as { body?: ExtraUserPrice & { code?: unknown } })?.body;
  return body?.code === "extra_user_price" ? body : null;
}

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/agents`;
}

function invalidate(
  qc: ReturnType<typeof useQueryClient>,
  accountId: string,
) {
  qc.invalidateQueries({ queryKey: ["agents", accountId] });
  qc.invalidateQueries({ queryKey: [...BILLING_KEY, accountId], exact: true });
}

/**
 * ``POST /agents`` — invite a new member by email + role. The backend
 * mints a reset_password_token and emails the invitee a link that
 * lands them on ``/reset-password?token=…`` to set their password.
 */
export function useInviteAgent(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ accept_extra_user, ...agent }: InviteAgentInput) =>
      apiFetch<Agent & { role: number }>(base(accountId), {
        method: "POST",
        body: JSON.stringify({ agent, accept_extra_user }),
      }),
    onSuccess: () => invalidate(qc, accountId),
  });
}

/** ``PATCH /agents/{user_id}`` — admin-only rename or re-role. */
export function useUpdateAgent(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { user_id: number; patch: UpdateAgentInput }) =>
      apiFetch<Agent & { role: number }>(
        `${base(accountId)}/${input.user_id}`,
        { method: "PATCH", body: JSON.stringify({ agent: input.patch }) },
      ),
    onSuccess: () => invalidate(qc, accountId),
  });
}

/**
 * ``DELETE /agents/{user_id}`` — remove the AccountUser link. The User
 * row stays (it may belong to other accounts).
 */
export function useRemoveAgent(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (user_id: number) =>
      apiFetch<Record<string, never>>(`${base(accountId)}/${user_id}`, {
        method: "DELETE",
      }),
    onSuccess: () => invalidate(qc, accountId),
  });
}
