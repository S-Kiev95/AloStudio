import type { AgentMode } from "@/lib/api/agent";

/**
 * Asking the «?» panel to open a new chat with a question ready (F20:
 * «Analizar con el agente» on a poll's or form's statistics).
 *
 * The panel lives in the shell, so a button anywhere only asks it. The
 * question waits in the composer: nothing is spent until the person sends
 * it, and they can add to it first.
 */
export type AgentRequest = {
  /** The account it's about: after switching accounts it's left out. */
  accountId: string;
  prompt: string;
  /** Fast when the answer needs the account's data (Free can't read it). */
  mode?: AgentMode;
};

const bus = typeof window !== "undefined" ? new EventTarget() : null;
const EVENT = "agent-request";

export function requestAgent(request: AgentRequest): void {
  bus?.dispatchEvent(new CustomEvent<AgentRequest>(EVENT, { detail: request }));
}

export function onAgentRequest(handler: (request: AgentRequest) => void): () => void {
  if (!bus) return () => undefined;
  const listener = (event: Event) => handler((event as CustomEvent<AgentRequest>).detail);
  bus.addEventListener(EVENT, listener);
  return () => bus.removeEventListener(EVENT, listener);
}
