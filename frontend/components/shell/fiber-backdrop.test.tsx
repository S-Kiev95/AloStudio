import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FiberBackdrop } from "./fiber-backdrop";

vi.mock("@/components/ui/ghost-fibers", () => ({ GhostFibers: () => <canvas /> }));
vi.mock("@/lib/hooks/use-start-turn", () => ({ useStartTurn: () => true }));

function screenIs(phone: boolean) {
  const mql = Object.assign(new EventTarget(), { matches: phone });
  vi.spyOn(window, "matchMedia").mockReturnValue(mql as unknown as MediaQueryList);
  return mql;
}

afterEach(() => vi.restoreAllMocks());

describe("FiberBackdrop", () => {
  it("draws the ribbons on a computer", () => {
    screenIs(false);
    expect(render(<FiberBackdrop />).container.querySelector("canvas")).not.toBeNull();
  });

  it("leaves phones on the plain background, also after a theme switch", async () => {
    const mql = screenIs(true);
    const { container } = render(<FiberBackdrop />);
    await act(async () => document.documentElement.classList.toggle("dark"));
    expect(container.querySelector("canvas")).toBeNull();
    document.documentElement.classList.toggle("dark");
    mql.matches = false;
    await act(async () => void mql.dispatchEvent(new Event("change")));
    expect(container.querySelector("canvas")).not.toBeNull();
  });
});
