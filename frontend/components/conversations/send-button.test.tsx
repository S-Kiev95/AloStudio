import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SendButton, sendResult } from "./send-button";

type Props = Partial<Parameters<typeof SendButton>[0]>;
const button = (props: Props) => (
  <SendButton launch={0} result="sent" label="Enviar" sentLabel="Enviado" {...props} />
);
const stage = () => screen.getByRole("button", { name: "Enviar" }).dataset.stage;
const pass = (ms: number) => act(() => vi.advanceTimersByTime(ms));

describe("SendButton", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it("folds, waits for the answer, takes off and is ready again", () => {
    const { rerender } = render(button({}));
    expect(stage()).toBe("ready");
    rerender(button({ launch: 1, result: "pending" }));
    expect(stage()).toBe("fold");
    pass(5000);
    expect(stage()).toBe("wait");
    rerender(button({ launch: 1 }));
    expect(stage()).toBe("fly");
    pass(600);
    expect(stage()).toBe("done");
    expect(screen.getByText("Enviado")).toBeInTheDocument();
    pass(1200);
    expect(stage()).toBe("ready");
  });

  it("does not say it was sent when it was not", () => {
    const { rerender } = render(button({}));
    rerender(button({ launch: 1, result: "failed" }));
    pass(500);
    expect(stage()).toBe("failed");
    expect(screen.queryByText("Enviado")).toBeNull();
    pass(1200);
    expect(stage()).toBe("ready");
    expect(sendResult({ isPending: false, isError: false, data: { status: "failed" } })).toBe("failed");
  });

  it("never locks: the next message takes off over the last one", () => {
    const { rerender } = render(button({}));
    rerender(button({ launch: 1 }));
    pass(500);
    expect(stage()).toBe("fly");
    expect(screen.getByRole("button", { name: "Enviar" })).toBeEnabled();
    rerender(button({ launch: 2, result: "pending" }));
    expect(stage()).toBe("fold");
  });
});
