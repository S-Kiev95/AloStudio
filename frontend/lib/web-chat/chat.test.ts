import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { type CableMessage, createCable } from "@/lib/realtime/cable";

import { type ChatApi, ChatError, type ChatMessage, type ChatStatus } from "./api";
import { createWebChat } from "./chat";
import type { ToWindow } from "./loader";

vi.mock("@/lib/realtime/cable", () => ({ createCable: vi.fn(() => () => {}) }));

const NOW = new Date("2026-12-16T15:00:00Z");
const seconds = () => Math.floor(Date.now() / 1000);

let lastId = 100;
function message(over: Partial<ChatMessage> = {}): ChatMessage {
  return {
    id: ++lastId,
    content: "",
    message_type: 0,
    created_at: seconds(),
    sender: null,
    attachments: [],
    ...over,
  };
}
const answer = (content: string, over: Partial<ChatMessage> = {}) =>
  message({ content, message_type: 1, sender: { type: "agent", name: "Rosa" }, ...over });

function setup({
  ai = false,
  token = null as string | null,
  open = true,
  status = "open" as ChatStatus,
  thread = [] as ChatMessage[],
} = {}) {
  const api = {
    start: vi.fn(async () => ({ auth_token: "visitor", pubsub_token: "pub" })),
    thread: vi.fn(async (_token: string, before?: number) => ({
      meta: {
        pubsub_token: "pub",
        verified: _token === "owner",
        status,
        contact_last_seen_at: null,
      },
      payload: before === undefined ? thread : [],
    })),
    upload: vi.fn(async (_token: string, file: File) => ({
      external_url: `signed:${file.name}`,
      name: file.name,
      file_type: "file",
    })),
    send: vi.fn(async (_token: string, { content }: { content: string }) => ({
      ...message({ content }),
      conversation: { status, contact_last_seen_at: null },
    })),
    requestCode: vi.fn(async () => ({ challenge: "reto" })),
    confirmCode: vi.fn(async () => ({ auth_token: "owner", pubsub_token: "pub2" })),
    seen: vi.fn(async () => null),
    end: vi.fn(async () => null),
  };
  const chat = createWebChat({ api: api as unknown as ChatApi, ai });
  const said = vi.fn();
  let tell: (message: ToWindow) => void = () => {};
  const stop = chat.start({
    framed: true,
    say: said,
    listen(on) {
      tell = on;
      return () => {};
    },
  });
  tell({ type: "init", token, open, page: "https://tienda.test/ramos" });
  const texts = () => chat.view.getState().messages.map((m) => m.content);
  /** The server says something through the live connection. */
  const hear = (event: string, data: object) => {
    const [, , onMessage] = vi.mocked(createCable).mock.lastCall!;
    onMessage({ event, data } as CableMessage);
  };
  return { api, chat, said, stop, texts, hear, tell };
}

const settled = () => vi.advanceTimersByTimeAsync(0);

beforeEach(() => {
  vi.useFakeTimers({ now: NOW });
  vi.stubEnv("NEXT_PUBLIC_CABLE_URL", "ws://x/cable");
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.mocked(createCable).mockClear();
});

describe("the visitor's chat", () => {
  it("leaves no trace until they write", async () => {
    const { api, chat, said } = setup();
    await settled();
    expect(chat.view.getState().visitor).toBe("new");
    for (const call of Object.values(api)) expect(call).not.toHaveBeenCalled();

    chat.introduce({ name: "Ana" });
    chat.send("Hola");
    chat.send("¿Hacen envíos?");
    expect(chat.view.getState().pending).toHaveLength(2);
    await settled();

    expect(api.start).toHaveBeenCalledOnce();
    expect(said).toHaveBeenCalledWith({ type: "session", token: "visitor" });
    // In order, and what they answered goes only with the first one.
    expect(api.send.mock.calls).toEqual([
      ["visitor", { content: "Hola", referer_url: "https://tienda.test/ramos", attachments: [] }, { name: "Ana" }],
      ["visitor", { content: "¿Hacen envíos?", referer_url: "https://tienda.test/ramos", attachments: [] }, {}],
    ]);
    expect(chat.view.getState().pending).toEqual([]);
  });

  it("becomes the owner of the email once the code proves it, and can leave", async () => {
    const { api, chat, said, texts } = setup({ thread: [answer("De la otra vez")] });
    await chat.request("ana@example.com", "es");
    expect(api.requestCode).toHaveBeenCalledWith(null, "ana@example.com", "es");
    expect(api.start).not.toHaveBeenCalled();
    await chat.confirm("123456");
    expect(api.confirmCode).toHaveBeenCalledWith(null, "reto", "123456");
    expect(said).toHaveBeenCalledWith({ type: "session", token: "owner" });
    expect(chat.view.getState()).toMatchObject({ visitor: "returning", verified: true });
    expect(texts()).toEqual(["De la otra vez"]);

    chat.leave();
    expect(said).toHaveBeenCalledWith({ type: "session", token: null });
    expect(chat.view.getState()).toMatchObject({ visitor: "new", verified: false, messages: [] });
  });

  it("stays who they were with a wrong code", async () => {
    const { api, chat, said } = setup({ token: "visitor", thread: [answer("Hola")] });
    await settled();
    api.confirmCode.mockRejectedValueOnce(new ChatError(422, "wrong_code"));
    await expect(chat.confirm("000000")).rejects.toThrow("wrong_code");
    expect(said).not.toHaveBeenCalledWith(expect.objectContaining({ type: "session" }));
    expect(chat.view.getState().messages).toHaveLength(1);
  });

  it("keeps what couldn't be sent, and doesn't upload the files twice", async () => {
    const { api, chat, texts } = setup();
    api.send.mockRejectedValueOnce(new ChatError(0));
    chat.send("Mirá", [new File(["x"], "foto.png")]);
    await settled();
    const [failed] = chat.view.getState().pending;
    expect(failed.failed?.status).toBe(0);

    chat.retry(failed.key);
    await settled();
    expect(api.upload).toHaveBeenCalledOnce();
    expect(api.send).toHaveBeenCalledTimes(2);
    expect(texts()).toEqual(["Mirá"]);

    api.send.mockRejectedValueOnce(new ChatError(403));
    chat.send("Otra");
    await settled();
    chat.discard(chat.view.getState().pending[0].key);
    expect(chat.view.getState().pending).toEqual([]);
  });

  it("starts over when the server no longer knows them", async () => {
    const { api, chat, said } = setup({ token: "old", thread: [answer("Hola")] });
    await settled();
    expect(chat.view.getState()).toMatchObject({ visitor: "returning", loading: false });

    api.send.mockRejectedValueOnce(new ChatError(404));
    chat.send("¿Siguen ahí?");
    await settled();
    expect(said).toHaveBeenCalledWith({ type: "session", token: null });
    expect(api.send).toHaveBeenLastCalledWith("visitor", expect.anything(), {});
    expect(chat.view.getState().messages).toHaveLength(1);
  });

  it("shows what arrives live, and marks it read only if they can see it", async () => {
    const { api, chat, said, texts, hear, tell } = setup({ token: "t", thread: [message({ content: "Hola" })] });
    await settled();
    hear("conversation.typing_on", { sender: { name: "Rosa" } });
    expect(chat.view.getState().typing).toEqual({ name: "Rosa" });
    hear("message.created", answer("¡Hola!"));
    expect(chat.view.getState().typing).toBeNull();
    expect(texts()).toEqual(["Hola", "¡Hola!"]);
    expect(api.seen).toHaveBeenCalledOnce();
    expect(said).not.toHaveBeenCalledWith(expect.objectContaining({ type: "unread" }));

    tell({ type: "visibility", open: false, page: "" });
    await vi.advanceTimersByTimeAsync(5_000);
    hear("message.created", answer("¿Sigue ahí?"));
    expect(api.seen).toHaveBeenCalledOnce();
    expect(said).toHaveBeenLastCalledWith({ type: "unread", count: 1 });
    tell({ type: "visibility", open: true, page: "" });
    expect(api.seen).toHaveBeenCalledTimes(2);
    expect(said).toHaveBeenLastCalledWith({ type: "unread", count: 0 });
  });

  it("doesn't show twice a message that comes back live before its answer", async () => {
    const { api, chat, hear } = setup({ token: "t" });
    await settled();
    const sent = message({ content: "Hola" });
    let reply: (value: object) => void = () => {};
    api.send.mockReturnValueOnce(new Promise((resolve) => (reply = resolve)) as never);
    chat.send("Hola");
    await settled();
    hear("message.created", sent);
    expect(chat.view.getState().pending).toEqual([]);
    reply({ ...sent, conversation: { status: "open" } });
    await settled();
    expect(chat.view.getState().messages).toHaveLength(1);
  });

  it("waits for the AI while the conversation is hers", async () => {
    const { chat, hear } = setup({ ai: true, status: "pending" });
    chat.send("Hola");
    await settled();
    expect(chat.view.getState().typing).toEqual({ name: null });
    hear("conversation.status_changed", { status: "open" });
    expect(chat.view.getState().typing).toBeNull();

    chat.send("¿Y?");
    await settled();
    expect(chat.view.getState().typing).toEqual({ name: null });
    await vi.advanceTimersByTimeAsync(61_000); // She never answered.
    expect(chat.view.getState().typing).toBeNull();
  });

  it("asks every few seconds when there is no live connection", async () => {
    const { api, stop } = setup({ token: "t" });
    await settled();
    expect(api.thread).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(api.thread).toHaveBeenCalledTimes(2);

    const [, , , onLive] = vi.mocked(createCable).mock.lastCall!;
    onLive!(true); // Reads once more: what was said meanwhile.
    await vi.advanceTimersByTimeAsync(30_000);
    expect(api.thread).toHaveBeenCalledTimes(3);
    onLive!(false);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(api.thread).toHaveBeenCalledTimes(4);

    stop();
    await vi.advanceTimersByTimeAsync(30_000);
    expect(api.thread).toHaveBeenCalledTimes(4);
  });

  it("reads further back in pages", async () => {
    const page = Array.from({ length: 20 }, (_, i) => answer(`n${i}`));
    const { api, chat, texts } = setup({ token: "t", thread: page });
    await settled();
    expect(chat.view.getState().hasOlder).toBe(true);
    api.thread.mockResolvedValueOnce({
      meta: { pubsub_token: "pub", verified: false, status: "open", contact_last_seen_at: null },
      payload: [answer("el primero", { id: 1 })],
    });
    await chat.older();
    expect(api.thread).toHaveBeenLastCalledWith("t", page[0].id);
    expect(texts()[0]).toBe("el primero");
    expect(chat.view.getState().hasOlder).toBe(false);
  });

  it("ends, and goes on if they write again", async () => {
    const { api, chat } = setup({ token: "t", thread: [message({ content: "Gracias" })] });
    await settled();
    await chat.end();
    expect(api.end).toHaveBeenCalledWith("t");
    expect(chat.view.getState().status).toBe("resolved");
    chat.send("Una cosa más");
    await settled();
    expect(chat.view.getState().status).toBe("open");
  });
});
