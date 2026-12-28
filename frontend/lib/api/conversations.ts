import {
  useMutation,
  useMutationState,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useMemo } from "react";

import { pushErrorToast } from "@/components/shell/live-toasts";
import { clientT } from "@/lib/i18n/client-t";
import type { MessageKey } from "@/lib/i18n/translate";

import { apiFetch } from "./fetcher";

// Chatwoot message_type integers.
export const MESSAGE_TYPE = {
  incoming: 0,
  outgoing: 1,
  activity: 2,
  template: 3,
} as const;

export type Sender = {
  id?: number;
  name?: string;
  thumbnail?: string;
  type?: string;
};

export type MCPDraft = {
  content: string;
  attachments?: Array<{
    media_id?: number;
    url?: string;
    file_type?: string;
    filename?: string;
  }>;
  app_name?: string;
  author_name?: string | null;
  created_at?: number;
};

export type Message = {
  id: number;
  /** The channel's own id for it (Meta's ``mid`` on Instagram). */
  source_id?: string | null;
  content: string | null;
  message_type: number;
  content_type: string;
  status: string;
  created_at: number;
  private: boolean;
  sender?: Sender;
  /** ``User``, ``Contact``, ``AgentBot`` (AloStudio's AI or a webhook bot)… */
  sender_type?: string | null;
  additional_attributes?: {
    via?: string;
    app_name?: string;
    sender_name?: string;
  } & Record<string, unknown>;
  content_attributes?: {
    deleted?: boolean;
    /** WhatsApp: the customer or the business changed the text afterwards. */
    edited?: boolean;
    /** WhatsApp reactions, one per side (``contact`` / ``business``). */
    reactions?: Record<string, string>;
    /** A kind of message the panel can't show (a poll, a Flows reply…). */
    is_unsupported?: boolean;
    /** It went out at the time someone scheduled (F5). */
    scheduled_message_id?: number;
    /** Present on Channel::Email messages — the headers the thread view
     *  needs to render this as an email rather than a chat line. */
    email?: {
      subject?: string | null;
      from?: string | null;
      from_name?: string | null;
      to?: string[];
      cc?: string[];
      date?: string | null;
      message_id?: string | null;
    };
  } & Record<string, unknown>;
  attachments?: Array<{
    id: number;
    data_url?: string;
    file_type?: string;
    extension?: string;
    coordinates_lat?: number;
    coordinates_long?: number;
    fallback_title?: string;
    /** Audio only: what the voice note says, once the transcription worker
     *  got to it (F8). Empty until then. */
    transcribed_text?: string;
    /** Contact cards: the name (the phone is ``fallback_title``). */
    meta?: { name?: string; firstName?: string; lastName?: string };
  }>;
};

export type ConversationMeta = {
  sender?: { id: number; name: string; thumbnail?: string } | null;
  channel?: string | null;
  /** On a website's chat: a code proved their email. */
  hmac_verified?: boolean | null;
  /** A bot assignee (``assignee_type`` ``AgentBot``) comes without a name. */
  assignee?: { id: number; name: string | null } | null;
  assignee_type?: "User" | "AgentBot" | null;
  team?: { id: number; name: string } | null;
};

/** Which Meta ad this conversation came from — null unless the person
 *  arrived through a click-to-WhatsApp / click-to-Messenger ad. */
export type AdReferral = {
  source: string | null;
  ad_id: string | null;
  headline: string | null;
  click_id: string | null;
  captured_at: number;
};

export type Conversation = {
  id: number; // display_id
  status: string;
  priority: string | null;
  unread_count: number;
  inbox_id: number;
  labels: string[];
  meta: ConversationMeta;
  messages: Message[];
  last_non_activity_message?: Message | null;
  timestamp: number;
  last_activity_at: number;
  created_at: number;
  /** False on WhatsApp when more than 24 h elapsed since the contact's last
   *  message: only an approved template may be sent. */
  can_reply?: boolean;
  /** WhatsApp: until when free text can be scheduled (unix seconds), a few
   *  minutes before that window closes; ``null`` if the contact never wrote. */
  schedule_text_until?: number | null;
  ad_referral?: AdReferral | null;
  /** ``mail_subject`` on an email conversation — the subject the whole
   *  thread hangs off, which is per-thread and not per-message. */
  additional_attributes?: {
    mail_subject?: string;
    thread_control?: ThreadControl;
    mcp_draft?: MCPDraft | null;
  } & Record<string, unknown>;
};

export type ConversationsIndex = {
  data: {
    meta: {
      mine_count: number;
      assigned_count: number;
      unassigned_count: number;
      all_count: number;
    };
    payload: Conversation[];
  };
};

export type MessagesIndex = {
  meta: Record<string, unknown>;
  payload: Message[];
};

export type ConversationFilters = {
  status?: string;
  assigneeType?: string;
  inboxId?: number;
  /** Comma-separated `Channel::*` names, e.g. every WhatsApp inbox. */
  channelType?: string;
  /** Only the ones nobody answered yet: what the «Sin atender» card counts. */
  unattended?: boolean;
  page?: number;
};

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/conversations`;
}

// ---------------------------------------------------------------------------
// Queries
// ---------------------------------------------------------------------------
export function useConversations(
  accountId: string,
  filters: ConversationFilters,
  options?: { refetchOnMount?: boolean },
) {
  const {
    status = "open",
    assigneeType,
    inboxId,
    channelType,
    unattended = false,
    page = 1,
  } = filters;
  return useQuery({
    queryKey: [
      "conversations",
      accountId,
      status,
      assigneeType ?? null,
      inboxId ?? null,
      channelType ?? null,
      unattended,
      page,
    ],
    queryFn: () => {
      const sp = new URLSearchParams();
      sp.set("status", status);
      if (assigneeType) sp.set("assignee_type", assigneeType);
      if (inboxId != null && Number.isFinite(inboxId)) {
        sp.set("inbox_id", String(inboxId));
      }
      if (channelType) sp.set("channel_type", channelType);
      if (unattended) sp.set("conversation_type", "unattended");
      sp.set("page", String(page));
      return apiFetch<ConversationsIndex>(`${base(accountId)}?${sp}`);
    },
    refetchOnMount: options?.refetchOnMount,
  });
}

/** Search/filter envelope — one level less than the index (no `data` wrap). */
export type ConversationsSearch = {
  meta: {
    mine_count: number;
    unassigned_count: number;
    all_count: number;
  };
  payload: Conversation[];
};

/** Free-text search across message content (`GET /conversations/search`). */
export function useSearchConversations(
  accountId: string,
  q: string,
  page = 1,
) {
  const trimmed = q.trim();
  return useQuery({
    queryKey: ["conversations-search", accountId, trimmed, page],
    queryFn: () => {
      const sp = new URLSearchParams();
      sp.set("q", trimmed);
      sp.set("page", String(page));
      return apiFetch<ConversationsSearch>(`${base(accountId)}/search?${sp}`);
    },
    enabled: trimmed.length > 0,
  });
}

// ---------------------------------------------------------------------------
// Advanced filter DSL (`POST /conversations/filter`)
// ---------------------------------------------------------------------------
export type FilterOperator =
  | "equal_to"
  | "not_equal_to"
  | "contains"
  | "does_not_contain"
  | "starts_with"
  | "is_present"
  | "is_not_present"
  | "is_greater_than"
  | "is_less_than";

/** One condition row of the filter DSL (mirrors the Ruby payload entry). */
export type FilterCondition = {
  attribute_key: string;
  filter_operator: FilterOperator;
  values: (string | number)[];
  query_operator?: "AND" | "OR";
};

/**
 * Run the filter DSL. Same `{meta, payload}` envelope as search. Disabled
 * until at least one condition exists so the index stays in charge.
 */
export function useFilterConversations(
  accountId: string,
  conditions: FilterCondition[],
  page = 1,
) {
  return useQuery({
    queryKey: ["conversations-filter", accountId, JSON.stringify(conditions), page],
    queryFn: () =>
      apiFetch<ConversationsSearch>(`${base(accountId)}/filter?page=${page}`, {
        method: "POST",
        body: JSON.stringify({ payload: conditions }),
      }),
    enabled: conditions.length > 0,
  });
}

export function useConversation(accountId: string, displayId: number) {
  return useQuery({
    queryKey: ["conversation", accountId, displayId],
    queryFn: () =>
      apiFetch<Conversation>(`${base(accountId)}/${displayId}`),
    // Another agent's reply can change who owns the thread, and the live
    // event for it goes out before that is saved.
    refetchInterval: 15_000,
  });
}

/** The thread. With `around`, the window around one message instead of the
 *  newest ones — how a search result opens the conversation at the hit.
 *  That window does not poll: it is a place in the past, and new messages
 *  arriving would not land in it anyway. The normal key stays exactly
 *  `["messages", accountId, displayId]`, which sending writes to. */
export function useMessages(
  accountId: string,
  displayId: number,
  around?: number,
) {
  return useQuery({
    queryKey: around
      ? ["messages", accountId, displayId, "around", around]
      : ["messages", accountId, displayId],
    queryFn: () =>
      apiFetch<MessagesIndex>(
        `${base(accountId)}/${displayId}/messages${around ? `?around=${around}` : ""}`,
      ),
    refetchInterval: around ? false : 15_000, // light polling until realtime (F.3 follow-up)
  });
}

// ---------------------------------------------------------------------------
// Search by message (F8) — `GET /search/messages`
// ---------------------------------------------------------------------------
export type MessageSearchHit = {
  message_id: number;
  conversation_id: number; // display_id
  created_at: number | null;
  message_type: string;
  private: boolean;
  snippet: string;
  /** `[start, end)` offsets into `snippet`, in its own characters. */
  highlights: [number, number][];
  /** How it was found: the words are there (`text`), it is about the same
   *  thing without sharing them (`meaning`), or both — which ranks first. */
  match: "text" | "meaning" | "both";
  /** The fragment comes from what a voice note says (F8). */
  in_audio?: boolean;
  /** The fragment comes from the text read in an image (F8). */
  in_image?: boolean;
  contact: { id: number | null; name: string | null };
  inbox: { id: number; name: string };
};

export type MessageSearch = {
  payload: MessageSearchHit[];
  meta: { page: number; has_more: boolean };
};

/** Across the account, or inside one conversation (`conversationId` is the
 *  display id) — the in-chat search box. */
export function useMessageSearch(
  accountId: string,
  q: string,
  page = 1,
  conversationId?: number,
) {
  const trimmed = q.trim();
  return useQuery({
    queryKey: ["message-search", accountId, trimmed, page, conversationId ?? null],
    queryFn: () => {
      const sp = new URLSearchParams({ q: trimmed, page: String(page) });
      if (conversationId) sp.set("conversation_id", String(conversationId));
      return apiFetch<MessageSearch>(
        `/api/v1/accounts/${accountId}/search/messages?${sp}`,
      );
    },
    enabled: trimmed.length > 0,
  });
}

// ---------------------------------------------------------------------------
// Mutations
// ---------------------------------------------------------------------------
export type OutgoingAttachment = {
  external_url: string;
  file_type: string;
  extension?: string;
  /** `voice`: recorded in the inbox, so WhatsApp shows it as a voice note. */
  meta?: { voice?: boolean };
};

export type MessageTemplateParams = {
  name: string;
  language?: string | null;
  processed_params?: {
    /** The header's file (`media_url`, `media_type`, `media_name`) or the
     *  value of its text `{{1}}`. */
    header?: Record<string, string>;
    body?: Record<string, string>;
  };
};

export type SendMessageInput = {
  content?: string;
  isPrivate?: boolean;
  attachments?: OutgoingAttachment[];
  /** Email only. Omitted on every other channel, which has no
   *  concept of copying a third party on a reply. */
  ccEmails?: string;
  bccEmails?: string;
  /** WhatsApp template parameters when sending an approved template. */
  templateParams?: MessageTemplateParams;
  /** The AI suggestion this message started from (shadow mode, 2b). */
  aiReplyId?: number;
  /** Instagram only (F21): buttons under the text. */
  quickReplies?: string[];
  /** Instagram only (F21): buttons inside the message, maybe with a link. */
  instagramButtons?: { title: string; url?: string }[];
  /** F21: cards or a carousel on Instagram (a generic template). */
  instagramCards?: Record<string, unknown>[];
};

export type PendingMessage = {
  mutationId: number;
  /** The stored message carries it as `content_attributes.echo_id`. */
  echoId: string;
  input: SendMessageInput;
  failed: boolean;
  error: string | null;
  submittedAt: number;
};

// The message is stored before it goes out, so the thread can bring it while
// it is still pending: this tells it is the same one.
const echoIds = new WeakMap<SendMessageInput, string>();

function echoIdOf(input: SendMessageInput) {
  let id = echoIds.get(input);
  if (!id) echoIds.set(input, (id = Math.random().toString(36).slice(2)));
  return id;
}

function sendMessageKey(accountId: string, displayId: number) {
  return ["send-message", accountId, displayId];
}

export function useSendMessage(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: sendMessageKey(accountId, displayId),
    // One at a time, so the customer reads them in the order they were
    // written even when a send takes seconds.
    scope: { id: `send-message-${accountId}-${displayId}` },
    // A failed message stays on screen until it is retried or discarded.
    gcTime: Infinity,
    mutationFn: (input: SendMessageInput) =>
      apiFetch<Message>(`${base(accountId)}/${displayId}/messages`, {
        method: "POST",
        body: JSON.stringify({
          content: input.content,
          message_type: "outgoing",
          private: Boolean(input.isPrivate),
          attachments: input.attachments,
          cc_emails: input.ccEmails || undefined,
          bcc_emails: input.bccEmails || undefined,
          template_params: input.templateParams || undefined,
          content_attributes: {
            echo_id: echoIdOf(input),
            ...(input.aiReplyId ? { ai_reply_id: input.aiReplyId } : {}),
            ...(input.quickReplies?.length ? { quick_replies: input.quickReplies } : {}),
            ...(input.instagramButtons?.length
              ? { instagram_buttons: input.instagramButtons }
              : {}),
            ...(input.instagramCards?.length ? { instagram_cards: input.instagramCards } : {}),
          },
        }),
      }),
    // It may have been stored all the same: the answer was lost on the way.
    onError: () => qc.invalidateQueries({ queryKey: ["messages", accountId, displayId] }),
    onSuccess: async (message) => {
      const messagesKey = ["messages", accountId, displayId];
      // In the cache before it stops being pending, so it never blinks; a
      // refetch started earlier would bring the list without it.
      await qc.cancelQueries({ queryKey: messagesKey });
      qc.setQueryData<MessagesIndex>(
        messagesKey,
        (old) =>
          old && {
            ...old,
            payload: old.payload.some((m) => m.id === message.id)
              ? old.payload.map((m) => (m.id === message.id ? message : m))
              : [...old.payload, message],
          },
      );
      qc.invalidateQueries({ queryKey: messagesKey });
      qc.invalidateQueries({ queryKey: ["conversations", accountId] });
      // Replying can take the thread from the AI.
      qc.invalidateQueries({ queryKey: ["conversation", accountId, displayId] });
    },
  });
}

const TYPING_REPEAT_MS = 10_000;
const TYPING_PAUSE_MS = 5_000;

/** Lets whoever writes from a website see that somebody is answering. Call
 *  `key` as the team types; it stops on its own after a pause, or on leaving
 *  the conversation. */
export function useTypingNotice(accountId: string, displayId: number) {
  const notice = useMemo(() => {
    let toldAt = 0;
    let pause: ReturnType<typeof setTimeout> | undefined;
    function tell(typing_status: "on" | "off") {
      // A courtesy: if it doesn't get there, nobody has to know.
      apiFetch(`${base(accountId)}/${displayId}/toggle_typing_status`, {
        method: "POST",
        body: JSON.stringify({ typing_status }),
      }).catch(() => {});
    }
    function stop() {
      clearTimeout(pause);
      if (toldAt) tell("off");
      toldAt = 0;
    }
    function key() {
      if (Date.now() - toldAt > TYPING_REPEAT_MS) {
        toldAt = Date.now();
        tell("on");
      }
      clearTimeout(pause);
      pause = setTimeout(stop, TYPING_PAUSE_MS);
    }
    return { key, stop };
  }, [accountId, displayId]);
  useEffect(() => notice.stop, [notice]);
  return notice;
}

/** Marks the conversation as seen by the team, so its unread badge goes
 *  away in the list. Called on opening it and on each new message that
 *  arrives while it is open. */
export function useMarkSeen(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<unknown>(`${base(accountId)}/${displayId}/update_last_seen`, {
        method: "POST",
      }),
    onSuccess: () => {
      let hadUnread = false;
      qc.setQueriesData<ConversationsIndex>(
        { queryKey: ["conversations", accountId] },
        (old) => {
          if (!old?.data?.payload) return old;
          const idx = old.data.payload.findIndex(
            (c) => c.id === displayId && c.unread_count > 0,
          );
          if (idx === -1) return old;
          hadUnread = true;
          const nextPayload = [...old.data.payload];
          nextPayload[idx] = { ...nextPayload[idx], unread_count: 0 };
          return { ...old, data: { ...old.data, payload: nextPayload } };
        },
      );
      if (hadUnread) {
        qc.invalidateQueries({ queryKey: ["conversations", accountId] });
      }
    },
  });
}

/** Messages still going out or that failed, oldest first. They live in the
 *  mutation cache, so refetching the thread doesn't touch them. */
export function usePendingMessages(accountId: string, displayId: number) {
  return useMutationState({
    filters: {
      mutationKey: sendMessageKey(accountId, displayId),
      predicate: (m) =>
        m.state.status === "pending" || m.state.status === "error",
    },
    select: (m): PendingMessage => ({
      mutationId: m.mutationId,
      echoId: echoIdOf(m.state.variables as SendMessageInput),
      input: m.state.variables as SendMessageInput,
      failed: m.state.status === "error",
      error: m.state.error?.message ?? null,
      submittedAt: m.state.submittedAt,
    }),
  });
}

/** Forgets a failed message: discarded, or about to be sent again. */
export function useForgetPendingMessage() {
  const qc = useQueryClient();
  return (mutationId: number) => {
    const cache = qc.getMutationCache();
    const mutation = cache.find({
      predicate: (m) => m.mutationId === mutationId,
    });
    if (mutation) cache.remove(mutation);
  };
}

/** Soft-delete a message — the backend replaces it with a "deleted" marker
 * (it does NOT unsend it from the recipient's WhatsApp). */
export function useDeleteMessage(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (messageId: number) =>
      apiFetch<Record<string, never>>(
        `${base(accountId)}/${displayId}/messages/${messageId}`,
        { method: "DELETE" },
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["messages", accountId, displayId] });
    },
    onError: () => {
      const t = clientT();
      pushErrorToast(
        t("conversations.failed.message"),
        t("conversations.failed.where", {
          name: t("conversations.failed.fallback", { id: displayId }),
        }),
        `/accounts/${accountId}/conversations/${displayId}`,
      );
    },
  });
}

/** React to a message from the account (F21: Instagram); an empty emoji
 *  takes the reaction back. */
export function useReactToMessage(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ messageId, emoji }: { messageId: number; emoji: string }) =>
      apiFetch<Message>(`${base(accountId)}/${displayId}/messages/${messageId}/reaction`, {
        method: "POST",
        body: JSON.stringify({ emoji }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["messages", accountId, displayId] });
    },
  });
}

/** Bulk action over many conversations (`POST /bulk_actions`). */
export function useBulkAction(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: {
      ids: number[];
      fields?: { status?: string; assignee_id?: number | null };
      labels?: { add?: string[]; remove?: string[] };
    }) =>
      apiFetch<{ payload: { updated: number[] } }>(
        `/api/v1/accounts/${accountId}/bulk_actions`,
        {
          method: "POST",
          body: JSON.stringify({
            type: "Conversation",
            ids: input.ids,
            fields: input.fields ?? {},
            labels: input.labels,
          }),
        },
      ),
    // Also when it fails: the server goes one by one, so some may be done.
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["conversations", accountId] });
      qc.invalidateQueries({ queryKey: ["conversations-search", accountId] });
      qc.invalidateQueries({ queryKey: ["conversations-filter", accountId] });
    },
  });
}

export function useDiscardConversationDraft(accountId: string, displayId: number) {
  const qc = useQueryClient();
  const detailKey = ["conversation", accountId, displayId] as const;
  return useMutation({
    mutationFn: () =>
      apiFetch<Record<string, never>>(`${base(accountId)}/${displayId}/draft`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      const prev = qc.getQueryData<Conversation>(detailKey);
      if (prev?.additional_attributes) {
        const nextAttrs = { ...prev.additional_attributes };
        delete nextAttrs.mcp_draft;
        qc.setQueryData<Conversation>(detailKey, {
          ...prev,
          additional_attributes: nextAttrs,
        });
      }
      qc.invalidateQueries({ queryKey: detailKey });
      qc.invalidateQueries({ queryKey: ["conversations", accountId] });
    },
  });
}

/**
 * Optimistic update of the open conversation: the change shows at once,
 * goes back if the server refuses it (saying so: `failed`), and both the conversation and the
 * list are refetched when it settles. Every action of the conversation
 * header uses it (audit of 2026-11-26: each click waited two round trips,
 * ~0.7–1.2 s, before the screen changed).
 */
function optimisticConversation<TVars>(
  qc: ReturnType<typeof useQueryClient>,
  accountId: string,
  displayId: number,
  failed: MessageKey,
  patch: (prev: Conversation, vars: TVars) => Conversation,
) {
  const detailKey = ["conversation", accountId, displayId] as const;
  return {
    onMutate: async (vars: TVars) => {
      await qc.cancelQueries({ queryKey: detailKey });
      const prevDetail = qc.getQueryData<Conversation>(detailKey);
      if (prevDetail) qc.setQueryData<Conversation>(detailKey, patch(prevDetail, vars));
      return { prevDetail };
    },
    onError: (_err: unknown, _vars: TVars, ctx?: { prevDetail?: Conversation }) => {
      if (ctx?.prevDetail) qc.setQueryData<Conversation>(detailKey, ctx.prevDetail);
      const t = clientT();
      const name =
        ctx?.prevDetail?.meta?.sender?.name ??
        t("conversations.failed.fallback", { id: displayId });
      pushErrorToast(
        t(failed),
        t("conversations.failed.where", { name }),
        `/accounts/${accountId}/conversations/${displayId}`,
      );
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: detailKey });
      qc.invalidateQueries({ queryKey: ["conversations", accountId] });
    },
  };
}

export function useToggleStatus(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (status: "open" | "resolved" | "pending") =>
      apiFetch<{ payload: { current_status: string } }>(
        `${base(accountId)}/${displayId}/toggle_status`,
        { method: "POST", body: JSON.stringify({ status }) },
      ),
    ...optimisticConversation(qc, accountId, displayId, "conversations.failed.status", (prev, status: string) => ({
      ...prev,
      status,
    })),
  });
}

/** Who answers a WhatsApp conversation on a number run by Meta Business
 *  Agent: Meta's AI (``ai_agent``) or the team in AloStudio (``app``).
 *  ``metadata`` is what the AI said when it handed the chat off. */
export type ThreadControl = {
  owner: "ai_agent" | "app";
  updated_at?: number;
  metadata?: string;
};

/** Take the conversation from Meta's AI (``take``) or hand it back
 *  (``release``). Meta has to accept first; a refusal comes back as 502
 *  with Meta's reason. */
export function useThreadControl(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (action: "take" | "release") =>
      apiFetch<Conversation>(`${base(accountId)}/${displayId}/thread_control`, {
        method: "POST",
        body: JSON.stringify({ action }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["conversation", accountId, displayId] });
      qc.invalidateQueries({ queryKey: ["messages", accountId, displayId] });
      qc.invalidateQueries({ queryKey: ["conversations", accountId] });
    },
  });
}

export type Priority = "none" | "low" | "medium" | "high" | "urgent";

export function useTogglePriority(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (priority: Priority) =>
      apiFetch<unknown>(`${base(accountId)}/${displayId}/toggle_priority`, {
        method: "POST",
        body: JSON.stringify({
          priority: priority === "none" ? null : priority,
        }),
      }),
    ...optimisticConversation(qc, accountId, displayId, "conversations.failed.priority", (prev, priority: Priority) => ({
      ...prev,
      priority: priority === "none" ? null : priority,
    })),
  });
}

export function useAssignAgent(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (assigneeId: number | null) =>
      apiFetch<unknown>(`${base(accountId)}/${displayId}/assignments`, {
        method: "POST",
        body: JSON.stringify({ assignee_id: assigneeId }),
      }),
    ...optimisticConversation(qc, accountId, displayId, "conversations.failed.assignee", (prev, assigneeId: number | null) => {
      const agent = qc
        .getQueryData<Array<{ id: number; name: string }>>(["agents", accountId])
        ?.find((a) => a.id === assigneeId);
      return {
        ...prev,
        meta: {
          ...prev.meta,
          assignee: assigneeId === null ? null : { id: assigneeId, name: agent?.name ?? "" },
          assignee_type: assigneeId === null ? null : "User",
        },
      };
    }),
  });
}

export type AssignableBot = { id: number; name: string };

/** The bots «Asignado» can give the conversation to: the inbox's
 *  AloStudio AI while it answers live (empty otherwise). */
export function useAssignableBots(accountId: string, displayId: number) {
  return useQuery({
    queryKey: ["assignable-bots", accountId, displayId],
    queryFn: () =>
      apiFetch<{ payload: AssignableBot[] }>(
        `${base(accountId)}/${displayId}/assignable_bots`,
      ).then((r) => r.payload),
    staleTime: 60_000,
  });
}

/** Give the conversation to the inbox's AloStudio AI. It answers the
 *  customer when they wrote last, and takes the thread from Meta's agent
 *  if that one had it. */
export function useAssignBot(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (botId: number) =>
      apiFetch<unknown>(`${base(accountId)}/${displayId}/assignments`, {
        method: "POST",
        body: JSON.stringify({ assignee_type: "AgentBot", assignee_id: botId }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["conversation", accountId, displayId] });
      qc.invalidateQueries({ queryKey: ["messages", accountId, displayId] });
      qc.invalidateQueries({ queryKey: ["conversations", accountId] });
    },
  });
}

export function useAssignTeam(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (teamId: number | null) =>
      apiFetch<unknown>(`${base(accountId)}/${displayId}/assignments`, {
        method: "POST",
        body: JSON.stringify({ team_id: teamId }),
      }),
    ...optimisticConversation(qc, accountId, displayId, "conversations.failed.team", (prev, teamId: number | null) => {
      const team = qc
        .getQueryData<Array<{ id: number; name: string }>>(["teams", accountId])
        ?.find((t) => t.id === teamId);
      return {
        ...prev,
        meta: {
          ...prev.meta,
          team: teamId === null ? null : { id: teamId, name: team?.name ?? "" },
        },
      };
    }),
  });
}

export function useSetLabels(accountId: string, displayId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (labels: string[]) =>
      apiFetch<unknown>(`${base(accountId)}/${displayId}/labels`, {
        method: "POST",
        body: JSON.stringify({ labels }),
      }),
    ...optimisticConversation(qc, accountId, displayId, "conversations.failed.labels", (prev, labels: string[]) => ({
      ...prev,
      labels,
    })),
  });
}

/** An ad this account has received at least one conversation from.
 *
 *  There is no local table of ads — Meta owns them, and we only learn one
 *  exists when an attributed conversation arrives. So this is the distinct
 *  set seen so far, which is what the inbox filter offers as options. */
export type KnownAd = { ad_id: string; headline: string };

export function useKnownAds(accountId: string) {
  return useQuery({
    queryKey: ["known-ads", accountId],
    queryFn: () => apiFetch<KnownAd[]>(`${base(accountId)}/ads`),
    staleTime: 5 * 60_000, // changes only when a new campaign starts
  });
}
