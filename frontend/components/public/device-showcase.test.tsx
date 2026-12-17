import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

// Records whether three.js was downloaded: the flat fallback must not pay for it.
const { threeLoaded } = vi.hoisted(() => ({ threeLoaded: vi.fn() }));
vi.mock("three", () => {
  threeLoaded();
  return {};
});

import { DeviceShowcase } from "./device-showcase";

const LABEL = "AloStudio en una laptop y en un celular";

async function expectFlatCapture(container: HTMLElement) {
  await waitFor(() =>
    expect(container.querySelector("img")).toHaveAttribute("src", "/landing/laptop-bandeja.webp"),
  );
  expect(container.querySelector("canvas")).toHaveClass("opacity-0");
  expect(threeLoaded).not.toHaveBeenCalled();
}

describe("DeviceShowcase", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    delete (navigator as Navigator & { connection?: unknown }).connection;
    threeLoaded.mockClear();
  });

  it("sin WebGL 2 muestra una captura del panel en lugar de la escena 3D", async () => {
    const { container } = render(<DeviceShowcase label={LABEL} />);

    expect(screen.getByRole("img", { name: LABEL })).toBeInTheDocument();
    await expectFlatCapture(container);
  });

  it("con ahorro de datos tampoco baja la escena 3D", async () => {
    vi.stubGlobal("WebGL2RenderingContext", class {});
    Object.defineProperty(navigator, "connection", {
      value: { saveData: true },
      configurable: true,
    });

    const { container } = render(<DeviceShowcase label={LABEL} />);

    expect(screen.getByRole("img", { name: LABEL })).toBeInTheDocument();
    await expectFlatCapture(container);
  });
});
