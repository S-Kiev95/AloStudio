import { render } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { FloatingLogos } from "./floating-logos";

const loaded = vi.hoisted(() => vi.fn());
vi.mock("three", () => {
  loaded();
  return {};
});

afterEach(() => vi.restoreAllMocks());

it("does not load the 3D logos on a phone", async () => {
  vi.spyOn(window, "matchMedia").mockReturnValue({ matches: true } as MediaQueryList);
  render(<div><FloatingLogos /></div>);
  await new Promise((r) => setTimeout(r, 50));
  expect(loaded).not.toHaveBeenCalled();
});
