import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { KeyReveal } from "./key-reveal";

const KEY = "alo_abcdefgh1234";
const eye = () => screen.getByRole("button", { name: /para ver: Token|Ocultar: Token/ });
const shown = () => screen.queryByText(`Token: ${KEY}`) !== null;

describe("KeyReveal", () => {
  const writeText = vi.fn();
  beforeEach(() => {
    vi.useFakeTimers();
    writeText.mockReset().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it("keeps the middle out of the page until the eye is held", () => {
    const { container } = render(<KeyReveal label="Token" value={KEY} />);
    expect(container.textContent).toBe("alo_1234");
    fireEvent.keyDown(eye(), { key: "Enter" });
    expect(shown()).toBe(true);
    fireEvent.keyUp(eye(), { key: "Enter" });
    expect(container.textContent).toBe("alo_1234");
  });

  it("hides by itself after five seconds and when the window loses focus", () => {
    render(<KeyReveal label="Token" value={KEY} />);
    fireEvent.keyDown(eye(), { key: " " });
    act(() => vi.advanceTimersByTime(5000));
    expect(shown()).toBe(false);
    fireEvent.keyDown(eye(), { key: " " });
    fireEvent.blur(window);
    expect(shown()).toBe(false);
  });

  it("copies the whole value without showing it, and says when it could not", async () => {
    render(<KeyReveal label="Token" value={KEY} />);
    const copy = screen.getByRole("button", { name: "Copiar Token" });
    await act(async () => void fireEvent.click(copy));
    expect(writeText).toHaveBeenCalledWith(KEY);
    expect(shown()).toBe(false);
    expect(screen.getByRole("status")).toHaveTextContent("Copiado");
    writeText.mockRejectedValue(new Error("no"));
    await act(async () => void fireEvent.click(copy));
    expect(screen.getByRole("status")).toHaveTextContent("No se pudo copiar");
  });
});
