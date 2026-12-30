import { vi } from "vitest";

import { WIDTH } from "./graph";

/** jsdom measures nothing, and React Flow doesn't draw a line until it knows
 *  how big its blocks are. Undone by `vi.restoreAllMocks` and
 *  `vi.unstubAllGlobals`. */
export function fakeSizes() {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(private readonly tell: ResizeObserverCallback) {}
      observe(target: Element) {
        this.tell([{ target } as ResizeObserverEntry], this as unknown as ResizeObserver);
      }
      unobserve() {}
      disconnect() {}
    },
  );
  vi.stubGlobal("DOMMatrixReadOnly", class {
    m22 = 1;
  });
  vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockReturnValue(WIDTH);
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(150);
}

/** A screen as wide as asked, without animations. */
export function fakeScreen({ wide }: { wide: boolean }) {
  vi.spyOn(window, "matchMedia").mockImplementation(
    (query) =>
      ({
        media: query,
        matches: query.includes("reduced-motion") || (wide && query.includes("min-width")),
      }) as MediaQueryList,
  );
}
