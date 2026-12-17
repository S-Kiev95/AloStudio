import { afterEach, describe, expect, it, vi } from "vitest";

import { createCable, type CableMessage } from "./cable";

class FakeWS {
  static instances: FakeWS[] = [];
  url: string;
  sent: string[] = [];
  closed = false;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(url: string) {
    this.url = url;
    FakeWS.instances.push(this);
  }
  send(data: string) {
    this.sent.push(data);
  }
  close() {
    this.closed = true;
    this.onclose?.();
  }
  emit(data: unknown) {
    this.onmessage?.({ data: JSON.stringify(data) });
  }
}

afterEach(() => {
  FakeWS.instances = [];
  vi.unstubAllGlobals();
});

describe("createCable", () => {
  function setup() {
    vi.stubGlobal("WebSocket", FakeWS as unknown as typeof WebSocket);
    const identifier = { channel: "RoomChannel", pubsub_token: "TKN" };
    const idStr = JSON.stringify(identifier);
    const received: CableMessage[] = [];
    const live: boolean[] = [];
    const dispose = createCable(
      "ws://x/cable",
      identifier,
      (m) => received.push(m),
      (now) => live.push(now),
    );
    return { ws: FakeWS.instances[0], idStr, received, live, dispose };
  }

  it("subscribes with the identifier after the welcome frame", () => {
    const { ws, idStr, dispose } = setup();
    ws.emit({ type: "welcome" });
    expect(ws.sent).toHaveLength(1);
    expect(JSON.parse(ws.sent[0])).toEqual({
      command: "subscribe",
      identifier: idStr,
    });
    dispose();
  });

  it("routes channel messages and ignores ping/confirm", () => {
    const { ws, idStr, received, dispose } = setup();
    ws.emit({ type: "welcome" });
    ws.emit({ type: "ping", message: 123 });
    ws.emit({ type: "confirm_subscription", identifier: idStr });
    ws.emit({
      identifier: idStr,
      message: { event: "message.created", data: { id: 1 } },
    });
    expect(received).toEqual([{ event: "message.created", data: { id: 1 } }]);
    dispose();
  });

  it("closes the socket on dispose", () => {
    const { ws, live, dispose } = setup();
    dispose();
    expect(ws.closed).toBe(true);
    expect(live).toEqual([]);
  });

  it("says when it is connected, and when it stops being so", () => {
    const { ws, idStr, live, dispose } = setup();
    ws.emit({ type: "welcome" });
    expect(live).toEqual([]);
    ws.emit({ type: "confirm_subscription", identifier: idStr });
    expect(live).toEqual([true]);
    ws.close();
    expect(live).toEqual([true, false]);
    dispose();
  });
});

describe("useCable invalidations", () => {
  it("ignores typing events and scopes invalidation to the target conversation", async () => {
    const { QueryClient, QueryClientProvider } = await import("@tanstack/react-query");
    const { renderHook } = await import("@testing-library/react");
    const { createElement } = await import("react");
    const { useCable } = await import("./use-cable");

    vi.stubGlobal("WebSocket", FakeWS as unknown as typeof WebSocket);
    vi.stubEnv("NEXT_PUBLIC_CABLE_URL", "ws://x/cable");

    const qc = new QueryClient();
    const spy = vi.spyOn(qc, "invalidateQueries");
    const identifier = {
      channel: "RoomChannel",
      pubsub_token: "TKN",
      user_id: 7,
      account_id: 1,
    };
    const idStr = JSON.stringify(identifier);

    const { unmount } = renderHook(
      () => useCable({ pubsubToken: "TKN", userId: 7, accountId: "1" }),
      {
        wrapper: ({ children }) =>
          createElement(QueryClientProvider, { client: qc }, children),
      },
    );

    const ws = FakeWS.instances[0];
    ws.emit({ type: "welcome" });
    ws.emit({
      identifier: idStr,
      message: { event: "conversation.typing_on", data: { id: 18 } },
    });
    expect(spy).not.toHaveBeenCalled();

    ws.emit({
      identifier: idStr,
      message: { event: "conversation.status_changed", data: { id: 42 } },
    });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["conversations", "1"] });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["conversation", "1", 42] });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["messages", "1", 42] });

    const contact = { queryKey: ["contact", "1"] };
    const said = (message_type: number) =>
      ws.emit({
        identifier: idStr,
        message: { event: "message.created", data: { conversation_id: 42, message_type } },
      });
    said(0);
    expect(spy).not.toHaveBeenCalledWith(contact);
    said(2); // «Verificó que … es su correo».
    expect(spy).toHaveBeenCalledWith(contact);

    unmount();
  });
});
