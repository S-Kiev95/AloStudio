import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";
import type { Flow, FlowChanges, flowCalls } from "@/lib/api/flows";

import { autosave, type SaveState } from "./autosave";
import { testFlow } from "./test-flow";

/** A server that answers when told to, so what goes on its way can be seen. */
function open() {
  const said: { state: SaveState[]; asked: [string, (FlowChanges | string)?][] } = {
    state: [],
    asked: [],
  };
  const answers: { ok: (tag: string) => void; fail: (err: Error) => void }[] = [];
  const ask = (what: string) => (body?: FlowChanges | string) =>
    new Promise<Flow>((resolve, reject) => {
      said.asked.push(body ? [what, body] : [what]);
      answers.push({ ok: (tag) => resolve(testFlow("whatsapp", { tag })), fail: reject });
    });
  const calls = Object.fromEntries(
    ["save", "publish", "pause", "resume", "read"].map((what) => [what, ask(what)]),
  ) as unknown as ReturnType<typeof flowCalls>;
  const saver = autosave(calls, "t1", { state: (state) => said.state.push(state), flow: () => {} });
  /** Answers the oldest one still waiting, and lets what follows go. */
  async function answer(how: string | Error) {
    const { ok, fail } = answers.shift()!;
    if (typeof how === "string") ok(how);
    else fail(how);
    await vi.advanceTimersByTimeAsync(0);
  }
  return { saver, said, answer };
}

const refused = (status: number, code: string) => new ApiError(status, code, { code });
const NO_ANSWER = new TypeError("Failed to fetch");

describe("autosave", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());

  it("junta lo que se cambia seguido y guarda de a uno, con la marca de la respuesta anterior", async () => {
    const { saver, said, answer } = open();
    saver.change({ name: "A" });
    await vi.advanceTimersByTimeAsync(500);
    saver.change({ name: "AB", inbox_id: 2 });
    await vi.advanceTimersByTimeAsync(500);
    expect(said.asked).toEqual([]);
    await vi.advanceTimersByTimeAsync(300);
    expect(said.asked).toEqual([["save", { name: "AB", inbox_id: 2, tag: "t1" }]]);

    // While that one is on its way, another change waits for its turn.
    saver.change({ name: "ABC" });
    await vi.advanceTimersByTimeAsync(5000);
    expect(said.asked).toHaveLength(1);
    await answer("t2");
    expect(said.asked[1]).toEqual(["save", { name: "ABC", tag: "t2" }]);
    expect(said.state).not.toContain("saved");
    await answer("t3");
    expect(said.state.at(-1)).toBe("saved");
    expect(saver.unsaved()).toBe(false);
  });

  it("sin respuesta, manda de nuevo lo mismo antes que lo más nuevo", async () => {
    const { saver, said, answer } = open();
    saver.change({ name: "A" });
    await vi.advanceTimersByTimeAsync(800);
    await answer(NO_ANSWER);
    expect(said.state.at(-1)).toBe("failed");
    expect(saver.unsaved()).toBe(true);

    saver.change({ name: "B" });
    await vi.advanceTimersByTimeAsync(800);
    await answer("t2");
    await answer("t3");
    expect(said.asked.map(([, body]) => body)).toEqual([
      { name: "A", tag: "t1" },
      { name: "A", tag: "t1" },
      { name: "B", tag: "t2" },
    ]);
    expect(said.state.at(-1)).toBe("saved");
  });

  it("lo que no se aceptó va junto con el próximo cambio", async () => {
    const { saver, said, answer } = open();
    saver.change({ name: "A" });
    await vi.advanceTimersByTimeAsync(800);
    await answer(refused(422, "too_big"));
    expect(said.state.at(-1)).toBe("failed");
    saver.change({ inbox_id: 3 });
    await vi.advanceTimersByTimeAsync(800);
    expect(said.asked[1]).toEqual(["save", { name: "A", inbox_id: 3, tag: "t1" }]);
  });

  it("si otra persona lo cambió, no guarda nada más", async () => {
    const { saver, said, answer } = open();
    saver.change({ name: "A" });
    await vi.advanceTimersByTimeAsync(800);
    await answer(refused(409, "changed_elsewhere"));
    expect(said.state.at(-1)).toBe("conflict");
    saver.change({ name: "B" });
    await vi.advanceTimersByTimeAsync(5000);
    expect(said.asked).toHaveLength(1);
    // Leaving doesn't ask: there is nothing to save here any more.
    expect(saver.unsaved()).toBe(false);
  });

  it("tampoco si se entera al publicar o al volver a mirar", async () => {
    for (const what of ["publish", "read"] as const) {
      const { saver, said, answer } = open();
      const done = saver.run(what).catch(() => {});
      await vi.advanceTimersByTimeAsync(0);
      // The draft that was read isn't the last one saved here.
      await answer(what === "publish" ? refused(409, "changed_elsewhere") : "t9");
      await done;
      expect(said.state).toEqual(["conflict"]);
      saver.change({ name: "B" });
      await vi.advanceTimersByTimeAsync(5000);
      expect(said.asked).toHaveLength(1);
    }
  });

  it("publica después de guardar, y no publica si no pudo guardar", async () => {
    const { saver, said, answer } = open();
    saver.change({ name: "A" });
    const published = saver.run("publish");
    await vi.advanceTimersByTimeAsync(0);
    expect(said.asked.map(([what]) => what)).toEqual(["save"]);
    await answer("t2");
    expect(said.asked[1]).toEqual(["publish", "t2"]);
    await answer("t2");
    await expect(published).resolves.toMatchObject({ tag: "t2" });

    saver.change({ name: "B" });
    const failed = expect(saver.run("publish")).rejects.toBe(NO_ANSWER);
    await vi.advanceTimersByTimeAsync(0);
    await answer(NO_ANSWER);
    await failed;
    expect(said.asked.map(([what]) => what)).toEqual(["save", "publish", "save"]);
  });
});
