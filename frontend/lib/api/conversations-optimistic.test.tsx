import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { delay, http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import type { ReactNode } from "react";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import {
  type Conversation,
  useAssignAgent,
  useSetLabels,
  useTogglePriority,
} from "./conversations";

const BASE = "*/api/v1/accounts/1/conversations/18";

let refuse = false;
const server = setupServer(
  http.post(`${BASE}/labels`, async () => {
    await delay(200);
    return refuse
      ? HttpResponse.json({ error: "no" }, { status: 422 })
      : HttpResponse.json({ payload: ["vip"] });
  }),
  http.post(`${BASE}/assignments`, async () => {
    await delay(200);
    return HttpResponse.json({});
  }),
  http.post(`${BASE}/toggle_priority`, async () => {
    await delay(200);
    return HttpResponse.json({});
  }),
  // The refetch after the change settles.
  http.get(BASE, () => HttpResponse.json(conversation())),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  refuse = false;
});
afterAll(() => server.close());

function conversation(): Conversation {
  return {
    id: 18,
    status: "open",
    priority: null,
    unread_count: 0,
    inbox_id: 1,
    labels: [],
    meta: { assignee: null, team: null },
    messages: [],
  } as unknown as Conversation;
}

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(["conversation", "1", 18], conversation());
  qc.setQueryData(["agents", "1"], [{ id: 7, name: "Sofía" }]);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
  const shown = () => qc.getQueryData<Conversation>(["conversation", "1", 18]);
  return { qc, wrapper, shown };
}

describe("the conversation header changes before the server answers", () => {
  it("labels show at once", async () => {
    const { wrapper, shown } = setup();
    const { result } = renderHook(() => useSetLabels("1", 18), { wrapper });
    act(() => result.current.mutate(["vip"]));
    await waitFor(() => expect(shown()?.labels).toEqual(["vip"]));
    expect(result.current.isPending).toBe(true);
  });

  it("and go back when the server refuses them", async () => {
    refuse = true;
    const { wrapper, shown } = setup();
    const { result } = renderHook(() => useSetLabels("1", 18), { wrapper });
    act(() => result.current.mutate(["vip"]));
    await waitFor(() => expect(shown()?.labels).toEqual(["vip"]));
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(shown()?.labels).toEqual([]);
  });

  it("the assignee shows with the name of the agents already loaded", async () => {
    const { wrapper, shown } = setup();
    const { result } = renderHook(() => useAssignAgent("1", 18), { wrapper });
    act(() => result.current.mutate(7));
    await waitFor(() => expect(shown()?.meta.assignee).toEqual({ id: 7, name: "Sofía" }));
    expect(result.current.isPending).toBe(true);
  });

  it("priority shows at once, «none» as no priority", async () => {
    const { wrapper, shown } = setup();
    const { result } = renderHook(() => useTogglePriority("1", 18), { wrapper });
    act(() => result.current.mutate("urgent"));
    await waitFor(() => expect(shown()?.priority).toBe("urgent"));
    act(() => result.current.mutate("none"));
    await waitFor(() => expect(shown()?.priority).toBeNull());
  });
});
