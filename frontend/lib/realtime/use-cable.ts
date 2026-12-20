"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import { pushLiveToast } from "@/components/shell/live-toasts";

import { type Call, upsertActiveCall } from "../api/calls";
import {
  type Notification,
  notificationDetail,
  notificationHref,
  notificationLabelKey,
} from "../api/notifications";
import { useT } from "../i18n/provider";
import { playNotificationSound } from "../notification-sound";
import { createCable, type CableMessage } from "./cable";

function targetConversationDisplayId(msg: CableMessage): number | null {
  const data = msg.data as Record<string, unknown> | null;
  if (!data || typeof data !== "object") return null;
  if (msg.event.startsWith("message.") || msg.event === "first.reply.created") {
    return typeof data.conversation_id === "number" ? data.conversation_id : null;
  }
  if (msg.event.startsWith("conversation.")) {
    return typeof data.id === "number" ? data.id : null;
  }
  return null;
}

/** Notifications about a new message: the message itself already shows. */
const SHOWN_AS_MESSAGE = new Set([
  "conversation_creation",
  "assigned_conversation_new_message",
  "participating_conversation_new_message",
]);

type T = ReturnType<typeof useT>;

/** A customer's message, bottom-right, unless it's the conversation on
 *  screen. */
function toastMessage(msg: CableMessage, accountId: string, t: T) {
  const m = msg.data as {
    id?: number;
    message_type?: number;
    private?: boolean;
    content?: string | null;
    inbox_id?: number;
    conversation_id?: number;
    sender?: { name?: string | null } | null;
    attachments?: unknown[];
  } | null;
  if (!m || m.message_type !== 0 || m.private || m.conversation_id == null) return;
  const href = `/accounts/${accountId}/conversations/${m.conversation_id}`;
  if (!document.hidden && window.location.pathname === href) return;
  const text = (m.content ?? "").trim();
  pushLiveToast({
    id: `message-${m.id}`,
    inboxId: m.inbox_id ?? null,
    title: m.sender?.name?.trim() || t("notifications.live.newMessage"),
    description: text || (m.attachments?.length ? t("notifications.live.attachment") : ""),
    href,
  });
}

function toastNotification(msg: CableMessage, accountId: string, t: T) {
  const n = (msg.data as { notification?: Notification } | null)?.notification;
  if (!n || SHOWN_AS_MESSAGE.has(n.notification_type)) return;
  const displayId = n.primary_actor?.display_id;
  pushLiveToast({
    id: `notification-${n.id}`,
    // A complaint has no conversation actor: its inbox comes in ``meta``.
    inboxId:
      n.primary_actor?.inbox_id ??
      (typeof n.meta?.inbox_id === "number" ? n.meta.inbox_id : null),
    title: t(notificationLabelKey(n)),
    description:
      notificationDetail(n, t) ??
      (displayId != null ? t("conversations.list.fallbackName", { id: displayId }) : ""),
    href: notificationHref(n, accountId) ?? null,
  });
}

/**
 * Subscribes to the account's RoomChannel and invalidates the relevant
 * TanStack Query caches on any inbound event (coarse but robust — new
 * messages + conversation changes refetch live). No-op when the cable
 * URL or pubsub token is missing (falls back to the queries' polling).
 */
export function useCable({
  pubsubToken,
  userId,
  accountId,
}: {
  pubsubToken: string | null;
  userId: number;
  accountId: string;
}) {
  const qc = useQueryClient();
  const t = useT();
  const url = process.env.NEXT_PUBLIC_CABLE_URL;

  useEffect(() => {
    if (!url || !pubsubToken) return;
    const dispose = createCable(
      url,
      {
        channel: "RoomChannel",
        pubsub_token: pubsubToken,
        user_id: userId,
        account_id: Number(accountId),
      },
      (msg) => {
        if (
          msg.event === "conversation.typing_on" ||
          msg.event === "conversation.typing_off"
        ) {
          return;
        }
        // Coarse-but-correct: refetch the affected query buckets. The bell
        // badge tracks ``notification.created`` specifically so we don't
        // wait the 60s poll interval to update.
        if (msg.event === "notification.created") {
          qc.invalidateQueries({ queryKey: ["notifications", accountId] });
          playNotificationSound();
          toastNotification(msg, accountId, t);
          return;
        }
        // A call rang, was taken or ended (F7): the event carries the call.
        if (msg.event === "call.updated") {
          const call = (msg.data as { call?: Call } | null)?.call;
          if (call) upsertActiveCall(qc, accountId, call);
          qc.invalidateQueries({ queryKey: ["messages", accountId] });
          qc.invalidateQueries({ queryKey: ["conversations", accountId] });
          return;
        }
        if (msg.event === "message.created") toastMessage(msg, accountId, t);
        const displayId = targetConversationDisplayId(msg);
        qc.invalidateQueries({ queryKey: ["conversations", accountId] });
        // A line of the system can be about the contact: they verified their
        // email, or the AI saved what they said.
        if ((msg.data as { message_type?: number } | null)?.message_type === 2) {
          qc.invalidateQueries({ queryKey: ["contact", accountId] });
        }
        if (displayId !== null) {
          qc.invalidateQueries({
            queryKey: ["messages", accountId, displayId],
          });
          qc.invalidateQueries({
            queryKey: ["conversation", accountId, displayId],
          });
        } else {
          qc.invalidateQueries({ queryKey: ["messages", accountId] });
          qc.invalidateQueries({ queryKey: ["conversation", accountId] });
        }
      },
    );
    return dispose;
  }, [url, pubsubToken, userId, accountId, qc, t]);
}
