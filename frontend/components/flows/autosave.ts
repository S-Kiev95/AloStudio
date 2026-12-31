/**
 * Saves what the editor changes, by itself: a moment after the last change
 * and one call at a time, each with the tag that the one before answered.
 */
import { ApiError } from "@/lib/api/errors";
import type { Flow, FlowChanges, flowCalls } from "@/lib/api/flows";

import { refusalCode } from "./describe";

/** `conflict`: somebody else changed it, and nothing more is saved here. */
export type SaveState = "saved" | "saving" | "failed" | "conflict";
type Changes = Omit<FlowChanges, "tag">;

const PAUSE_MS = 800;

const changedElsewhere = (err: unknown) => refusalCode(err) === "changed_elsewhere";

export function autosave(
  calls: ReturnType<typeof flowCalls>,
  tag: string,
  tell: { state: (state: SaveState) => void; flow: (flow: Flow) => void },
) {
  let waiting: Changes | null = null;
  /** On its way. Without an answer the server may have it, so it goes again
   *  just as it was before anything newer. */
  let sent: Changes | null = null;
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let line: Promise<unknown> = Promise.resolve();

  function inLine<T>(what: () => Promise<T>): Promise<T> {
    const turn = line.then(what);
    line = turn.catch(() => {});
    return turn;
  }

  function stop() {
    stopped = true;
    tell.state("conflict");
  }

  async function save(): Promise<void> {
    clearTimeout(timer);
    while (!stopped && (sent || waiting)) {
      if (!sent) [sent, waiting] = [waiting, null];
      try {
        const flow = await calls.save({ ...sent, tag });
        tag = flow.tag;
        tell.flow(flow);
        sent = null;
      } catch (err) {
        if (err instanceof ApiError && err.status < 500) {
          [waiting, sent] = [{ ...sent, ...waiting }, null];
        }
        if (changedElsewhere(err)) stop();
        else tell.state("failed");
        throw err;
      }
      if (!waiting) tell.state("saved");
    }
  }

  async function run(what: "publish" | "pause" | "resume" | "read"): Promise<Flow> {
    await save();
    try {
      const flow = await (what === "publish" ? calls.publish(tag) : calls[what]());
      // Only saving changes the draft from here.
      if (flow.tag !== tag) stop();
      tell.flow(flow);
      return flow;
    } catch (err) {
      if (changedElsewhere(err)) stop();
      throw err;
    }
  }

  function flush(): Promise<void> {
    return inLine(save);
  }

  return {
    change(changes: Changes) {
      waiting = { ...waiting, ...changes };
      if (stopped) return;
      tell.state("saving");
      clearTimeout(timer);
      timer = setTimeout(() => void flush().catch(() => {}), PAUSE_MS);
    },
    /** What is left to save, now. */
    flush,
    /** That, once everything is saved. */
    run: (what: Parameters<typeof run>[0]): Promise<Flow> => inLine(() => run(what)),
    unsaved: () => !stopped && Boolean(sent ?? waiting),
  };
}
