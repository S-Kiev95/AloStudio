import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useLiveToasts } from "@/components/shell/live-toasts";
import { useExecuteMacro } from "@/lib/api/macros";

import { ConversationParticipants } from "./conversation-participants";

const apiFetch = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/fetcher", () => ({ apiFetch }));

afterEach(() => {
  apiFetch.mockReset();
  useLiveToasts.setState({ toasts: [] });
});

function show(node: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
}

describe("Changes of the chat that fail say so", () => {
  it("removing a participant", async () => {
    apiFetch.mockImplementation((_url: string, init?: RequestInit) =>
      init?.method === "DELETE"
        ? Promise.reject(new Error("500"))
        : Promise.resolve([{ id: 4, name: "Ana" }]),
    );
    show(<ConversationParticipants accountId="1" displayId={7} />);
    fireEvent.click(await screen.findByRole("button", { name: /Ana/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo quitar al participante.");
    expect(screen.getByText("Ana")).toBeInTheDocument();
  });

  it("running a macro", async () => {
    apiFetch.mockRejectedValue(new Error("500"));
    function Run() {
      const macro = useExecuteMacro("1");
      return <button onClick={() => macro.mutate({ id: 2, conversation_ids: [7] })}>correr</button>;
    }
    show(<Run />);
    fireEvent.click(screen.getByText("correr"));
    await waitFor(() => expect(useLiveToasts.getState().toasts).toHaveLength(1));
    expect(useLiveToasts.getState().toasts[0]).toMatchObject({
      title: "No se pudo ejecutar la macro",
      href: "/accounts/1/conversations/7",
      error: true,
    });
  });
});
