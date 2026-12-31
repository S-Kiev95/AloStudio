/** What a flow and its blocks say, in the user's language. */
import { ApiError } from "@/lib/api/errors";
import type { FlowBlock, FlowProblem, FlowStart } from "@/lib/api/flows";
import type { MessageKey, Translate } from "@/lib/i18n/translate";

import { answers } from "./graph";

/** The name of what a block keeps by its key or id. */
export type FlowNames = {
  stages: ReadonlyMap<string, string>;
  people: ReadonlyMap<number, string>;
  teams: ReadonlyMap<number, string>;
};

const quoted = (t: Translate, text: string) => t("flows.quoted", { text: text || "…" });

/** «precio», «curso», «taller» o 2 más. `tag`, here and below: the `Intl` one. */
function wordList(t: Translate, tag: string, words: string[], most = 3): string {
  const shown = (words.length > 0 ? words : [""]).slice(0, most).map((word) => quoted(t, word));
  const more = words.length - most;
  return new Intl.ListFormat(tag, { type: "disjunction" }).format(
    more > 0 ? [...shown, t("flows.more", { count: more })] : shown,
  );
}

export function startText(t: Translate, tag: string, start: FlowStart): string {
  const words = wordList(t, tag, start.words);
  if (start.on === "keyword") return t("flows.start.sayWords", { words });
  if (start.on !== "comment") return t(`flows.start.says.${start.on}`);
  const post = start.post === "any" || start.post === "next" ? start.post : null;
  const text = t(`flows.start.says.${post ?? (start.post ? "one" : "none")}`);
  if (start.words.length === 0) return text;
  return `${text} ${t("flows.start.andSay", { words })}`;
}

/** "2 horas", "1 hora 30 minutos". */
export function waitTime(tag: string, minutes: number): string {
  const unit = (amount: number, name: "hour" | "minute") =>
    new Intl.NumberFormat(tag, { style: "unit", unit: name, unitDisplay: "long" }).format(amount);
  const [hours, left] = [Math.floor(minutes / 60), minutes % 60];
  const parts = [hours > 0 ? unit(hours, "hour") : "", left > 0 || hours === 0 ? unit(left, "minute") : ""];
  return parts.filter(Boolean).join(" ");
}

/** What the block does, in a line. */
export function blockText(t: Translate, tag: string, names: FlowNames, block: FlowBlock): string {
  switch (block.kind) {
    case "start":
      return startText(t, tag, block.data);
    case "message":
      return block.data.text || t(block.data.image ? "flows.block.image" : "flows.block.emptyMessage");
    case "wait":
      return t("flows.wait.waits", { time: waitTime(tag, block.data.minutes) });
    case "condition": {
      const { test, value, words } = block.data;
      const what =
        test === "words"
          ? wordList(t, tag, words)
          : quoted(t, test === "stage" ? (names.stages.get(value) ?? value) : value);
      return t(`flows.condition.asks.${test}`, { value: what });
    }
    case "action": {
      const { do: does, value } = block.data;
      const id = Number(value);
      const text = value === null ? "" : String(value);
      const what = {
        add_label: () => quoted(t, text),
        remove_label: () => quoted(t, text),
        set_stage: () => quoted(t, names.stages.get(text) ?? text),
        assign_agent: () => names.people.get(id) ?? "…",
        assign_team: () => names.teams.get(id) ?? "…",
        private_note: () => text || "…",
        opportunity: () => "",
        hand_to_ai: () => "",
      }[does]();
      return t(`flows.action.does.${does}`, { value: what });
    }
  }
}

/** The same, short enough for a menu. */
export function blockName(t: Translate, tag: string, names: FlowNames, block: FlowBlock): string {
  const text = blockText(t, tag, names, block).replace(/\s+/g, " ");
  return text.length > 44 ? `${text.slice(0, 42).trimEnd()}…` : text;
}

/** An exit: the title of its button, «Sí», «Después». */
export function exitName(t: Translate, block: FlowBlock, port: string): string {
  if (port === "yes" || port === "no") return t(`flows.exits.${port}`);
  const answer = answers(block).find((a) => a.id === port);
  return answer ? answer.title || "…" : t("flows.exits.next");
}

/** The text under `key`, or `otherwise` when there is none. */
function known(t: Translate, key: string, otherwise: string, max = 0): string {
  const text = t(key as MessageKey, { max });
  return text === key ? otherwise : text;
}

export function problemText(t: Translate, { code, max, word, flow }: FlowProblem): string {
  if (code === "taken") {
    const name = flow?.name ?? "";
    return word
      ? t("flows.problems.taken_word", { flow: name, word })
      : t("flows.problems.taken", { flow: name });
  }
  return known(t, `flows.problems.${code}`, t("flows.problems.other"), max);
}

/** Why the server didn't do it. */
export function refusalText(t: Translate, err: unknown): string {
  // Without an answer there is no connection, or no server.
  if (!(err instanceof ApiError)) return t("apiErrors.serverUnreachable");
  return known(t, `flows.refused.${refusalCode(err)}`, err.message);
}

/** Asked by somebody who isn't an administrator. */
export function forbidden(err: unknown): boolean {
  return err instanceof ApiError && [401, 403].includes(err.status);
}

export function pauseQuestion(t: Translate, name: string) {
  return {
    message: t("flows.pauseConfirm", { name }),
    confirmLabel: t("flows.pause"),
    destructive: false,
  };
}

export function refusalCode(err: unknown): string | undefined {
  return err instanceof ApiError ? (err.body as { code?: string } | null)?.code : undefined;
}
