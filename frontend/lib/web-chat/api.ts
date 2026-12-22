import { askGoogle } from "./google";

/**
 * The visitor's side of the website chat (F22): `/api/v1/widget/*`, public,
 * with the chat's token in the address and the visitor's in a header. Not
 * `apiFetch`: that one is the panel's, and sends a 401 to the login.
 */
const API = `${process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend"}/api/v1/widget`;

export type ChatAttachment = {
  id: number;
  file_type: string;
  name: string;
  url: string;
};

export type ChatMessage = {
  id: number;
  content: string;
  /** 0 is the visitor's own; any other, the business's. */
  message_type: number;
  created_at: number | null;
  sender: { type: "ai" | "bot" | "agent"; name: string } | null;
  attachments: ChatAttachment[];
  /** They talked to the AI: `content` is empty. */
  call?: { status: string | null; seconds: number | null };
};

export type VoiceAnswer = { sdp_answer: string; seconds: number; message_id: number };

export type ChatStatus = "open" | "resolved" | "pending" | "snoozed";
export type ChatState = { status: ChatStatus; contact_last_seen_at: number | null };

export type ChatSession = { auth_token: string; pubsub_token: string };
export type ChatThread = {
  meta: { pubsub_token: string; verified: boolean } & Partial<ChatState>;
  payload: ChatMessage[];
};
export type UploadedFile = { external_url: string; name: string; file_type: string };
export type VisitorDetails = Partial<Record<"name" | "email" | "phone_number", string>>;

/** The thread comes in pages of this size. */
export const PAGE_SIZE = 20;

/** `status` 0: the request never got an answer. */
export class ChatError extends Error {
  constructor(
    readonly status: number,
    readonly code?: string,
  ) {
    super(code ?? `HTTP ${status}`);
    this.name = "ChatError";
  }
}

export type ChatApi = ReturnType<typeof chatApi>;

export function chatApi(websiteToken: string) {
  async function call<T>(
    path: string,
    { token, body, query = {}, keepalive }: {
      token?: string | null;
      /** A POST with it; without it, a GET. */
      body?: unknown;
      query?: Record<string, string>;
      /** It has to arrive even if the page closes. */
      keepalive?: boolean;
    },
  ): Promise<T> {
    const search = new URLSearchParams({ website_token: websiteToken, ...query });
    const headers: Record<string, string> = {};
    if (token) headers["X-Auth-Token"] = token;
    const isForm = body instanceof FormData;
    if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
    let res: Response;
    try {
      res = await fetch(`${API}${path}?${search}`, {
        method: body === undefined ? "GET" : "POST",
        headers,
        keepalive,
        body: body === undefined || isForm ? (body as FormData | undefined) : JSON.stringify(body),
      });
    } catch {
      throw new ChatError(0);
    }
    const answer = (await res.json().catch(() => null)) as { code?: string } | null;
    if (!res.ok) throw new ChatError(res.status, answer?.code);
    return answer as T;
  }

  return {
    /** The visitor's session; a new visitor without a token that works. */
    start: (token: string | null) => call<ChatSession>("/config", { token, body: {} }),
    thread: (token: string, before?: number) =>
      call<ChatThread>("/messages", {
        token,
        query: before === undefined ? {} : { before: String(before) },
      }),
    upload: (token: string, file: File) => {
      const form = new FormData();
      form.append("file", file);
      return call<UploadedFile>("/uploads", { token, body: form });
    },
    send: (
      token: string,
      message: { content: string; referer_url: string; attachments: UploadedFile[] },
      contact: VisitorDetails,
    ) =>
      call<ChatMessage & { conversation: ChatState }>("/messages", {
        token,
        body: { message, contact },
      }),
    /** Mails a code to that address; the answer goes back with it. */
    requestCode: (token: string | null, email: string, locale: string) =>
      call<{ challenge: string }>("/verification", { token, body: { email, locale } }),
    /** The session of the address's owner; maybe not the one they had. */
    confirmCode: (token: string | null, challenge: string, code: string) =>
      call<ChatSession>("/verification/confirm", { token, body: { challenge, code } }),
    /** Google's window: null if they closed it. */
    askGoogle: () => askGoogle(websiteToken),
    /** Like `confirmCode`, with what that window gave. */
    confirmGoogle: (token: string | null, proof: string) =>
      call<ChatSession>("/verification/google", { token, body: { proof } }),
    startCall: (token: string, sdp: string, referer_url: string) =>
      call<VoiceAnswer>("/calls", { token, body: { sdp, referer_url } }),
    endCall: (token: string) =>
      call<unknown>("/calls/end", { token, body: {}, keepalive: true }),
    /** From 1 to 5, how the call of that message went. */
    rateCall: (token: string, message_id: number, rating: number, feedback?: string) =>
      call<unknown>("/calls/rating", {
        token,
        body: { message_id, rating, feedback },
        keepalive: true,
      }),
    seen: (token: string) =>
      call<unknown>("/conversations/update_last_seen", { token, body: {} }),
    end: (token: string) => call<unknown>("/conversations/toggle_status", { token, body: {} }),
  };
}
