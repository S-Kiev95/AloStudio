import { render } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ReflectiveCard } from "./reflective-card";

// The metal plate needs a real canvas: its turn never comes.
vi.mock("@/lib/hooks/use-start-turn", () => ({ startTurn: () => new Promise(() => {}) }));

let show: (visible: boolean) => void;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame", "performance"] });
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(notify: (entries: { isIntersecting: boolean }[]) => void) {
        show = (visible) => {
          notify([{ isIntersecting: visible }]);
          vi.advanceTimersByTime(100);
        };
      }
      observe() {}
      disconnect() {}
    },
  );
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/** From 0 (gone) to 1. */
const presence = (container: HTMLElement) =>
  Number((container.firstElementChild as HTMLElement).style.getPropertyValue("--rc-presence"));

it("el servidor no manda los colores de ningún tema", () => {
  expect(renderToString(<ReflectiveCard>Basic</ReflectiveCard>)).not.toContain("--rc-base");
});

it("la que ya se ve al abrir la página no desaparece para volver a entrar", () => {
  const { container } = render(<ReflectiveCard>Basic</ReflectiveCard>);
  show(true);
  expect(presence(container)).toBe(1);
});

it("la que está más abajo espera apagada y entra al llegar a ella", () => {
  const { container } = render(<ReflectiveCard>Max</ReflectiveCard>);
  show(false);
  expect(presence(container)).toBe(0);
  show(true);
  expect(presence(container)).toBeGreaterThan(0);
  vi.advanceTimersByTime(1000);
  expect(presence(container)).toBe(1);
});

it("con movimiento reducido ninguna espera apagada", () => {
  vi.spyOn(window, "matchMedia").mockReturnValue({ matches: true } as MediaQueryList);
  const { container } = render(<ReflectiveCard>Max</ReflectiveCard>);
  show(false);
  expect(presence(container)).toBe(1);
});
