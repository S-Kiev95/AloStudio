import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { whileCompiling } from "@/lib/webgl";

import { isStarting, startTurn } from "./use-start-turn";

/** Una pausa entera: 100 ms y dos cuadros. */
const TURN_MS = 130;

describe("startTurn", () => {
  let started: string[] = [];
  let painted: PerformanceEntry[] = [];

  /** Pide turno para una pieza que está a esa altura (la pantalla mide 768). */
  function ask(name: string, top: number) {
    const element = document.createElement("div");
    element.getBoundingClientRect = () => ({ top, bottom: top + 300 }) as DOMRect;
    document.body.append(element);
    void startTurn(element).then(() => started.push(name));
    return element;
  }

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setTimeout", "requestAnimationFrame", "performance"] });
    vi.spyOn(performance, "getEntriesByName").mockImplementation(() => painted);
    vi.advanceTimersByTime(1000);
    painted = [{} as PerformanceEntry];
    started = [];
  });

  afterEach(async () => {
    document.body.replaceChildren();
    await vi.advanceTimersByTimeAsync(1000);
    vi.useRealTimers();
  });

  it("arrancan de a una, primero la más cercana a lo que se ve", async () => {
    ask("tarjetas", 5000);
    void startTurn(null).then(() => started.push("fondo"));
    ask("voz", 1500);
    ask("laptop", 100);

    expect(started).toEqual([]);
    await vi.advanceTimersByTimeAsync(TURN_MS);
    expect(started).toEqual(["laptop"]);
    await vi.advanceTimersByTimeAsync(TURN_MS);
    expect(started).toEqual(["laptop", "fondo"]);
    await vi.advanceTimersByTimeAsync(TURN_MS);
    expect(started).toEqual(["laptop", "fondo", "voz"]);
    await vi.advanceTimersByTimeAsync(TURN_MS);
    expect(started).toEqual(["laptop", "fondo", "voz", "tarjetas"]);
  });

  it("ninguna arranca antes de que se pinte la página ni mientras se enciende el cartel", async () => {
    const sign = document.createElement("span");
    sign.className = "neon-wordmark-ignite";
    document.body.append(sign);
    painted = [];
    ask("laptop", 100);

    await vi.advanceTimersByTimeAsync(500);
    painted = [{} as PerformanceEntry];
    await vi.advanceTimersByTimeAsync(500);
    expect(started).toEqual([]);
    sign.className = "";
    await vi.advanceTimersByTimeAsync(TURN_MS);
    expect(started).toEqual(["laptop"]);
  });

  it("cada una espera a que la anterior termine de compilar", async () => {
    let finish = () => {};
    void whileCompiling(new Promise<void>((resolve) => (finish = resolve)));
    ask("voz", 100);

    await vi.advanceTimersByTimeAsync(500);
    expect(started).toEqual([]);
    finish();
    await vi.advanceTimersByTimeAsync(TURN_MS);
    expect(started).toEqual(["voz"]);
  });

  it("mientras alguien baja por la página, solo arranca lo que ya se ve", async () => {
    ask("tarjetas", 5000);
    for (let i = 0; i < 5; i += 1) {
      window.dispatchEvent(new Event("scroll"));
      await vi.advanceTimersByTimeAsync(TURN_MS);
    }
    expect(started).toEqual([]);

    ask("voz", 100);
    void startTurn(null).then(() => started.push("fondo"));
    for (let i = 0; i < 3; i += 1) {
      expect(isStarting()).toBe(true);
      window.dispatchEvent(new Event("scroll"));
      await vi.advanceTimersByTimeAsync(TURN_MS);
    }
    expect(started).toEqual(["voz", "fondo"]);
    expect(isStarting()).toBe(false);

    await vi.advanceTimersByTimeAsync(400);
    expect(started).toEqual(["voz", "fondo", "tarjetas"]);
  });

  it("la que se fue de la página pierde el turno", async () => {
    ask("laptop", 100).remove();
    ask("voz", 100);

    await vi.advanceTimersByTimeAsync(TURN_MS);
    expect(started).toEqual(["voz"]);
  });
});
