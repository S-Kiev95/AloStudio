import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";
import type { Inbox } from "./inboxes";

/** Flows (F25): what the account answers by itself on WhatsApp and
 *  Instagram, drawn as blocks. The rules are the server's
 *  (`app/domains/flows/graph.py`). */

export const FLOW_NAME_MAX = 120;

/** The channels where one can answer. Of WhatsApp, only a number connected
 *  with Meta: the server says so when it isn't. */
export function flowInboxes(inboxes: Inbox[] | undefined): Inbox[] {
  const networks = ["Channel::Whatsapp", "Channel::Instagram"];
  return (inboxes ?? []).filter((inbox) => networks.includes(inbox.channel_type));
}

export type FlowStatus = "draft" | "active" | "paused";
export type FlowNetwork = "whatsapp" | "instagram";

export type FlowStart = {
  on: "keyword" | "first_message" | "any_message" | "comment";
  words: string[];
  /** Of a comment: "any", "next", or Instagram's id of the post. */
  post: string;
  public_replies: string[];
};

/** A button or an option. With `url` it opens a link, even while it is
 *  still to write (""), and brings no answer back. */
export type FlowAnswer = { id: string; title: string; url?: string };

export type FlowMessage = {
  text: string;
  image: string;
  buttons: FlowAnswer[];
  options: FlowAnswer[];
};

export type FlowCondition = {
  test: "label" | "stage" | "words" | "open" | "follows";
  value: string;
  words: string[];
};

export type FlowWait = { minutes: number; stop_if_writes: boolean };

export type FlowAction = {
  do:
    | "add_label"
    | "remove_label"
    | "set_stage"
    | "assign_agent"
    | "assign_team"
    | "private_note"
    | "opportunity"
    | "hand_to_ai";
  /** An id for a person or a team; a text for the rest. */
  value: string | number | null;
};

type Block<Kind extends string, Data> = {
  id: string;
  kind: Kind;
  x: number;
  y: number;
  data: Data;
};

export type StartBlock = Block<"start", FlowStart>;
export type MessageBlock = Block<"message", FlowMessage>;
export type ConditionBlock = Block<"condition", FlowCondition>;
export type WaitBlock = Block<"wait", FlowWait>;
export type ActionBlock = Block<"action", FlowAction>;
export type FlowBlock = StartBlock | MessageBlock | ConditionBlock | WaitBlock | ActionBlock;
export type FlowKind = FlowBlock["kind"];

/** From an exit of a block to another block. */
export type FlowLine = { from: string; port: string; to: string };

export type FlowGraph = {
  nodes: FlowBlock[];
  edges: FlowLine[];
  /** Its first message says that nobody is writing it. */
  notice: boolean;
  /** The language of that line. */
  locale: string;
};

/** Something to fix before publishing; `node` is null when it is about the
 *  flow and not about one of its blocks. */
export type FlowProblem = {
  node: string | null;
  code: string;
  max?: number;
  word?: string;
  flow?: { id: number; name: string };
};

/** What the network takes in a message; only the last two without one. */
export type FlowLimits = {
  text?: number;
  text_with_image?: number;
  text_with_options?: number;
  text_with_buttons?: number;
  buttons?: number;
  button_title?: number;
  options?: number;
  option_title?: number;
  links_mix?: boolean;
  options_with_image?: boolean;
  notice_room: number;
  wait: number;
};

export type FlowSummary = {
  id: number;
  name: string;
  status: FlowStatus;
  inbox_id: number | null;
  version: number | null;
  /** Something in the draft isn't published yet. */
  changed: boolean;
  /** What starts it for customers. */
  start: FlowStart | null;
  started: number;
  answered: number;
  created_at: string;
  updated_at: string;
};

export type Flow = FlowSummary & {
  draft: FlowGraph;
  /** Which draft that is. It goes back with the next one, and to publish it,
   *  so two people don't undo each other. */
  tag: string;
  to_fix: FlowProblem[];
  network: FlowNetwork | null;
  limits: FlowLimits;
};

export type FlowChanges = {
  name?: string;
  inbox_id?: number | null;
  draft?: FlowGraph;
  tag?: string;
};

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/flows`;
}

export const listKey = (accountId: string) => ["flows", accountId] as const;

export function useFlows(accountId: string) {
  return useQuery({
    queryKey: listKey(accountId),
    queryFn: () => apiFetch<{ payload: FlowSummary[] }>(base(accountId)).then((r) => r.payload),
  });
}

/** The flow as it was when the editor opened. From there on the editor has
 *  the newest one, so nothing asks for it again behind its back. */
export function useFlow(accountId: string, flowId: number) {
  return useQuery({
    queryKey: ["flow", accountId, flowId],
    queryFn: flowCalls(accountId, flowId).read,
    staleTime: Infinity,
    gcTime: 0,
  });
}

/** One change at a time, for the editor, which orders them itself. */
export function flowCalls(accountId: string, flowId: number) {
  const url = `${base(accountId)}/${flowId}`;
  const post = (what: string, body?: object) =>
    apiFetch<Flow>(`${url}/${what}`, { method: "POST", body: body && JSON.stringify(body) });
  return {
    read: () => apiFetch<Flow>(url),
    save: (changes: FlowChanges) =>
      apiFetch<Flow>(url, { method: "PATCH", body: JSON.stringify(changes) }),
    publish: (tag: string) => post("publish", { tag }),
    pause: () => post("pause"),
    resume: () => post("resume"),
  };
}

export type NewFlow = { name: string; inbox_id: number | null; draft?: FlowGraph };

export function useCreateFlow(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (flow: NewFlow) =>
      apiFetch<Flow>(base(accountId), { method: "POST", body: JSON.stringify(flow) }),
    onSettled: () => qc.invalidateQueries({ queryKey: listKey(accountId) }),
  });
}

/** Another one with the same draft, switched off. */
export function useDuplicateFlow(accountId: string) {
  const create = useCreateFlow(accountId);
  return useMutation({
    mutationFn: async ({ id, name }: { id: number; name: string }) => {
      const { inbox_id, draft } = await apiFetch<Flow>(`${base(accountId)}/${id}`);
      return create.mutateAsync({ name, inbox_id, draft });
    },
  });
}

export function useSwitchFlow(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, on }: { id: number; on: boolean }) =>
      flowCalls(accountId, id)[on ? "resume" : "pause"](),
    onSettled: () => qc.invalidateQueries({ queryKey: listKey(accountId) }),
  });
}

export function useDeleteFlow(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => apiFetch(`${base(accountId)}/${id}`, { method: "DELETE" }),
    onSettled: () => qc.invalidateQueries({ queryKey: listKey(accountId) }),
  });
}
