import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { LandingChat } from "./landing-chat";

type ChatWindow = Window & { AloStudioChat?: unknown };

afterEach(cleanup);

it("opens our chat once it loads, and takes it away with the page", () => {
  const open = vi.fn();
  const { unmount } = render(<LandingChat token="abc" label="Probá" hint="Pista" />);
  const script = document.querySelector<HTMLScriptElement>('script[src="/widget/abc/chat.js"]');
  expect(screen.queryByRole("button")).toBeNull();

  const host = document.createElement("div");
  host.id = "alostudio-chat";
  document.documentElement.appendChild(host);
  (window as ChatWindow).AloStudioChat = { open, close: vi.fn() };
  act(() => void script?.dispatchEvent(new Event("load")));
  fireEvent.click(screen.getByRole("button", { name: "Probá" }));
  expect(open).toHaveBeenCalledOnce();

  unmount();
  expect(document.getElementById("alostudio-chat")).toBeNull();
  expect((window as ChatWindow).AloStudioChat).toBeUndefined();
});
