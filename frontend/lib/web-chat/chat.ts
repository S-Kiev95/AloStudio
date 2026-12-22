import { createStore } from "zustand/vanilla";

import { type CableMessage, createCable } from "@/lib/realtime/cable";

import {
  type ChatApi,
  ChatError,
  type ChatMessage,
  type ChatState,
  type ChatStatus,
  PAGE_SIZE,
  type UploadedFile,
  type VisitorDetails,
} from "./api";
import type { PageLink } from "./page-link";

/** Written here and not on the server yet. */
export type PendingMessage = {
  key: string;
  content: string;
  files: File[];
  /** The ones already up: trying again doesn't send them twice. */
  uploaded: UploadedFile[];
  failed: ChatError | null;
};

export type ChatView = {
  open: boolean;
  /** Whether they wrote on another visit; "unknown" until the page says. */
  visitor: "unknown" | "new" | "returning";
  /** A code proved their email (or the site says who they are). */
  verified: boolean;
  /** Reading what they said then. */
  loading: boolean;
  messages: ChatMessage[];
  pending: PendingMessage[];
  /** null: they haven't written yet. */
  status: ChatStatus | null;
  hasOlder: boolean;
  /** Someone is writing: a person, or the AI (without a name). */
  typing: { name: string | null } | null;
};

/** How long the dots stay without news. The AI waits a few seconds in case
 *  the visitor keeps writing, and then thinks. */
const AI_WAIT_MS = 60_000;
const PERSON_WAIT_MS = 30_000;
/** Without a live connection (some networks block it), ask. */
const POLL_MS = 10_000;

export const isOwn = (message: ChatMessage) => message.message_type === 0;

export type WebChat = ReturnType<typeof createWebChat>;

/**
 * One visitor's chat: their session, the thread and the live connection.
 * Nothing exists on the server until they send their first message, so
 * opening the window to look leaves no trace in the inbox.
 */
export function createWebChat({ api, ai }: { api: ChatApi; ai: boolean }) {
  const view = createStore<ChatView>(() => ({
    open: false,
    visitor: "unknown",
    verified: false,
    loading: false,
    messages: [],
    pending: [],
    status: null,
    hasOlder: false,
    typing: null,
  }));
  const { getState: get, setState: set } = view;

  let page: PageLink | null = null;
  /** The address of the customer's page they are on. */
  let where = "";
  let token: string | null = null;
  let details: VisitorDetails = {};
  let hangUp: (() => void) | null = null;
  let live = false;
  let sending = false;
  let typingTimer: ReturnType<typeof setTimeout> | undefined;
  let keys = 0;
  /** Of the last code they asked for. */
  let challenge = "";
  /** Up to when they read, by the server's clock. */
  let seenAt = 0;
  let unread = 0;

  // --- The thread ----------------------------------------------------------
  function merge(news: ChatMessage[]) {
    const byId = new Map(get().messages.map((m) => [m.id, m]));
    for (const message of news) byId.set(message.id, message);
    set({ messages: [...byId.values()].sort((a, b) => a.id - b.id) });
  }

  function showTyping(name: string | null, ms: number) {
    clearTimeout(typingTimer);
    set({ typing: { name } });
    typingTimer = setTimeout(() => set({ typing: null }), ms);
  }

  function hideTyping() {
    clearTimeout(typingTimer);
    set({ typing: null });
  }

  function setStatus(status: ChatStatus) {
    // «pending» is the AI's; out of it, its dots make no sense.
    if (status !== "pending" && get().typing?.name === null) hideTyping();
    set({ status });
  }

  /** Read if the window is in front of them; if not, counted on the button. */
  function settleUnread() {
    const theirs = get().messages.filter((m) => !isOwn(m));
    if (token && get().open && !document.hidden) {
      const last = Math.max(0, ...theirs.map((m) => m.created_at ?? 0));
      if (last > seenAt) {
        seenAt = last;
        api.seen(token).catch(() => {});
      }
    }
    const count = theirs.filter((m) => (m.created_at ?? 0) > seenAt).length;
    if (count !== unread) {
      unread = count;
      page?.say({ type: "unread", count });
    }
  }

  /** From here on they are who `session` says. */
  function become(session: string | null) {
    hangUp?.();
    hangUp = null;
    live = false;
    token = session;
    seenAt = 0;
    page?.say({ type: "session", token });
    hideTyping();
    set({
      visitor: token ? "returning" : "new",
      verified: false,
      messages: [],
      status: null,
      hasOlder: false,
    });
    settleUnread();
  }

  /** The server doesn't know this visitor (their contact was deleted), or
   *  they leave. */
  const forget = () => become(null);

  async function refresh() {
    const asked = token;
    if (!asked) return;
    try {
      const { meta, payload } = await api.thread(asked);
      // They verified their email, or left, while it was on its way.
      if (token !== asked) return;
      listen(meta.pubsub_token);
      set({ verified: meta.verified });
      const known = get().messages;
      // Away for more than a page: what is in between would be a hole.
      const hole =
        payload.length === PAGE_SIZE && payload[0].id > (known[known.length - 1]?.id ?? 0);
      if (hole) set({ messages: [], hasOlder: true });
      merge(payload);
      if (meta.status) setStatus(meta.status);
      seenAt = Math.max(seenAt, meta.contact_last_seen_at ?? 0);
      settleUnread();
      const last = payload[payload.length - 1];
      const age = Date.now() - (last?.created_at ?? 0) * 1000;
      if (ai && meta.status === "pending" && last && isOwn(last) && !last.call && age < AI_WAIT_MS) {
        showTyping(null, AI_WAIT_MS - Math.max(age, 0));
      }
    } catch (error) {
      if (token === asked && error instanceof ChatError && error.status === 404) forget();
    } finally {
      set({ loading: false });
    }
  }

  /** A code or Google proved who they are. */
  async function verified(session: string) {
    become(session);
    set({ loading: true, verified: true });
    await refresh();
  }

  async function older() {
    const first = get().messages[0];
    if (!token || !first) return;
    try {
      const { payload } = await api.thread(token, first.id);
      set({ hasOlder: payload.length === PAGE_SIZE });
      merge(payload);
    } catch {
      // The button stays there to try again.
    }
  }

  // --- Live ----------------------------------------------------------------
  function listen(pubsubToken: string) {
    const url = process.env.NEXT_PUBLIC_CABLE_URL;
    if (hangUp || !url) return;
    hangUp = createCable(
      url,
      { channel: "RoomChannel", pubsub_token: pubsubToken },
      hear,
      (now) => {
        live = now;
        if (now) void refresh(); // What was said until this moment.
      },
    );
  }

  function hear({ event, data }: CableMessage) {
    if (event === "message.created" || event === "message.updated") {
      const message = data as ChatMessage;
      const first = get().messages[0];
      if (event === "message.updated" && first && message.id < first.id) return;
      if (isOwn(message)) {
        // It can come this way before the request that sent it answers.
        const flying = get().pending.find((p) => !p.failed);
        if (!message.call && flying?.content === message.content) drop(flying.key);
      } else if (event === "message.created") {
        hideTyping();
      }
      merge([message]);
      settleUnread();
    } else if (event === "conversation.status_changed") {
      setStatus((data as ChatState).status);
    } else if (event === "conversation.typing_on") {
      showTyping((data as { sender: { name: string } }).sender.name, PERSON_WAIT_MS);
    } else if (event === "conversation.typing_off") {
      hideTyping();
    }
  }

  // --- Writing -------------------------------------------------------------
  const pendingOf = (key: string) => get().pending.find((p) => p.key === key);

  function change(key: string, patch: Partial<PendingMessage>) {
    set({ pending: get().pending.map((p) => (p.key === key ? { ...p, ...patch } : p)) });
  }

  function drop(key: string) {
    set({ pending: get().pending.filter((p) => p.key !== key) });
  }

  async function deliver(key: string, again = false): Promise<void> {
    const message = pendingOf(key);
    if (!message) return;
    try {
      if (!token) {
        const session = await api.start(null);
        token = session.auth_token;
        page?.say({ type: "session", token });
        listen(session.pubsub_token);
      }
      const uploaded = [...message.uploaded];
      for (const file of message.files.slice(uploaded.length)) {
        uploaded.push(await api.upload(token, file));
        change(key, { uploaded: [...uploaded] });
      }
      const { conversation, ...sent } = await api.send(
        token,
        { content: message.content, referer_url: where, attachments: uploaded },
        details,
      );
      details = {};
      drop(key);
      merge([sent]);
      setStatus(conversation.status);
      if (ai && conversation.status === "pending") showTyping(null, AI_WAIT_MS);
      // The button remembers them one more week.
      page?.say({ type: "session", token });
    } catch (error) {
      if (!again && token && error instanceof ChatError && error.status === 404) {
        forget();
        return deliver(key, true);
      }
      change(key, { failed: error instanceof ChatError ? error : new ChatError(0) });
    }
  }

  /** One at a time: two first messages at once would be two conversations. */
  async function flush() {
    if (sending) return;
    sending = true;
    try {
      for (;;) {
        const next = get().pending.find((p) => !p.failed);
        if (!next) return;
        await deliver(next.key);
      }
    } finally {
      sending = false;
    }
  }

  return {
    view,

    /** Follows the page around it. Returns how to stop. */
    start(link: PageLink): () => void {
      page = link;
      const unlisten = link.listen((message) => {
        where = message.page;
        set({ open: message.open });
        if (message.type === "init") {
          token = message.token;
          set({ visitor: token ? "returning" : "new", loading: token !== null });
          void refresh();
        }
        settleUnread();
      });
      document.addEventListener("visibilitychange", settleUnread);
      const poll = setInterval(() => {
        if (!live && get().open && !document.hidden) void refresh();
      }, POLL_MS);
      return () => {
        unlisten();
        document.removeEventListener("visibilitychange", settleUnread);
        clearInterval(poll);
        clearTimeout(typingTimer);
        hangUp?.();
        hangUp = null;
        live = false;
      };
    },

    send(content: string, files: File[] = []) {
      const key = String(++keys);
      set({ pending: [...get().pending, { key, content, files, uploaded: [], failed: null }] });
      void flush();
    },

    /** What they answered before starting; it goes with the first message. */
    introduce(answers: VisitorDetails) {
      details = answers;
    },

    retry(key: string) {
      change(key, { failed: null });
      void flush();
    },

    discard: drop,

    async request(email: string, locale: string) {
      ({ challenge } = await api.requestCode(token, email, locale));
    },

    async confirm(code: string) {
      await verified((await api.confirmCode(token, challenge, code)).auth_token);
    },

    /** False if they closed Google's window. From a click: it opens one. */
    async google() {
      const proof = await api.askGoogle();
      if (!proof) return false;
      await verified((await api.confirmGoogle(token, proof)).auth_token);
      return true;
    },

    leave: forget,

    /** Talking to the AI; only with their email verified. */
    async startCall(sdp: string) {
      if (!token) throw new ChatError(403);
      const answer = await api.startCall(token, sdp, where);
      void refresh(); // The call is now in the thread.
      return answer;
    },

    endCall() {
      if (!token) return;
      api.endCall(token).then(refresh, () => {});
    },

    /** Nothing to tell them if it doesn't arrive: it was a favour. */
    rateCall(message: number, rating: number, feedback?: string) {
      if (token) api.rateCall(token, message, rating, feedback).catch(() => {});
    },

    older,

    async end() {
      if (!token) return;
      try {
        await api.end(token);
        setStatus("resolved");
      } catch {
        // Still open; the button is there.
      }
    },
  };
}
