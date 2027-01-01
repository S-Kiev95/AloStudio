"use client";

import { Ban, Check, Clock, MessageSquare, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { LatticeLoader } from "@/components/ui/lattice-loader";
import {
  type AgentItem,
  type AgentMode,
  type AgentPendingAction,
  type AgentTextItem,
  type AgentToolItem,
  getAgentErrorMessage,
  getAgentErrorThreadId,
  getBrowserTimezone,
  isAgentErrorStatus,
  useAgentStatus,
  useAllowFast,
  useAgentThread,
  useConfirmAgentAction,
  useCreateAgentThread,
  useRejectAgentAction,
  useSendAgentMessage,
} from "@/lib/api/agent";
import { cn } from "@/lib/utils";

import { AgentComposer, type AgentMedia } from "./agent-composer";
import { useAgentShell } from "./agent-shell";
import { formatLocalClock } from "./agent-time";
import { PendingActionCard } from "./pending-action-card";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { animateMessageIn } from "@/lib/motion/neon-motion";

const WRITE_SUGGESTION: MessageKey =
  "agent.suggestions.write";

const READ_SUGGESTIONS = [
  "agent.suggestions.week",
  "agent.suggestions.lastMonth",
] as const;

const INBOX_SUGGESTION: MessageKey = "agent.suggestions.inbox";

const UNCONFIGURED_NOTICE: MessageKey =
  "agent.unconfigured";

const ROLE_NOTE: MessageKey =
  "agent.roleNote";

const EMPTY_GREETING: MessageKey =
  "agent.greeting";

function AnimatedMessageSlot({
  animateIn = true,
  children,
}: {
  animateIn?: boolean;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!animateIn) return;
    return animateMessageIn(ref.current);
  }, [animateIn]);
  return <div ref={ref}>{children}</div>;
}

function ToolStatusIcon({ status }: { status: AgentToolItem["status"] }) {
  switch (status) {
    case "done":
      return <Check className="h-3.5 w-3.5 shrink-0 text-success" aria-hidden />;
    case "error":
      return <X className="h-3.5 w-3.5 shrink-0 text-danger" aria-hidden />;
    case "pending":
      return <Clock className="h-3.5 w-3.5 shrink-0 text-warning" aria-hidden />;
    case "rejected":
      return <Ban className="h-3.5 w-3.5 shrink-0 text-fg-muted" aria-hidden />;
  }
}

function ToolActivityRow({
  accountId,
  item,
}: {
  accountId: string;
  item: AgentToolItem;
}) {
  const t = useT();
  return (
    <div className="my-1 flex flex-col gap-0.5 py-0.5 text-xs">
      <div className="flex flex-wrap items-center gap-1.5 text-fg-muted">
        <ToolStatusIcon status={item.status} />
        <span>{item.label}</span>
        {item.publication_id !== null ? (
          <Link
            href={`/accounts/${accountId}/publications?publication=${item.publication_id}`}
            className="font-medium text-info hover:underline"
          >
            {t("agent.seeInCalendar")}
          </Link>
        ) : null}
      </div>
      {item.detail?.trim() ? (
        <p className="pl-5 whitespace-pre-wrap break-words text-xs text-fg-muted">
          {item.detail}
        </p>
      ) : null}
    </div>
  );
}

const SCREEN_TOKEN = /\[\[pantalla:([a-z_]+)\]\]/g;

/** An answer's text with its ``[[pantalla:clave]]`` as links to the
 *  screen (or its name, when the user can't open it). */
function AnswerText({ accountId, item }: { accountId: string; item: AgentTextItem }) {
  const t = useT();
  const screens = new Map((item.screens ?? []).map((s) => [s.key, s]));
  const parts: React.ReactNode[] = [];
  let last = 0;
  for (const match of item.content.matchAll(SCREEN_TOKEN)) {
    const index = match.index ?? 0;
    parts.push(item.content.slice(last, index));
    const screen = screens.get(match[1] ?? "");
    if (screen?.label) {
      parts.push(
        screen.path !== null ? (
          <Link
            key={index}
            href={`/accounts/${accountId}/${screen.path}`.replace(/\/$/, "")}
            className="font-medium text-lit underline-offset-2 hover:underline"
          >
            {t("helpAssistant.goTo", { screen: screen.label })}
          </Link>
        ) : (
          <span key={index} className="font-medium">
            {screen.label}
          </span>
        ),
      );
    }
    last = index + match[0].length;
  }
  parts.push(item.content.slice(last));
  return <p className="whitespace-pre-wrap break-words">{parts}</p>;
}

function AgentItemRow({
  accountId,
  item,
}: {
  accountId: string;
  item: AgentItem;
}) {
  if (item.kind === "tool") {
    return <ToolActivityRow accountId={accountId} item={item} />;
  }

  const isUser = item.kind === "user";
  const time = formatLocalClock(item.created_at);

  return (
    <div
      className={cn(
        "flex flex-col",
        isUser ? "items-end" : "items-start",
      )}
    >
      <div
        className={cn(
          "max-w-[80%] min-w-0 px-3.5 py-2 text-sm",
          isUser
            ? "rounded-panel rounded-br-sm bg-primary text-primary-fg"
            : "rounded-panel rounded-bl-sm border border-glass bg-surface-2 text-fg",
        )}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap break-words">{item.content}</p>
        ) : (
          <AnswerText accountId={accountId} item={item} />
        )}
      </div>
      {time ? (
        <span
          className={cn(
            "mt-1 font-numeric text-[11px] tabular-nums text-fg-muted",
            isUser ? "text-right" : "text-left",
          )}
        >
          {time}
        </span>
      ) : null}
    </div>
  );
}

const MODE_KEY = "alostudio:help-mode";

function readMode(): AgentMode | null {
  try {
    const value = window.localStorage.getItem(MODE_KEY);
    return value === "free" || value === "fast" ? value : null;
  } catch {
    return null;
  }
}

export function AgentChatView({
  accountId,
  threadId,
  page,
  embedded = false,
  defaultMode,
  initialDraft,
  initialMode,
}: {
  accountId: string;
  threadId: number | null;
  /** The screen the person is on, when the chat opens over it (the «?»). */
  page?: string;
  /** Inside the «?» panel: a new chat stays here instead of opening its page. */
  embedded?: boolean;
  /** The mode when the person never picked one (the «?»: Free, no cost). */
  defaultMode?: AgentMode;
  /** A question a button left ready in the composer (``requestAgent``). */
  initialDraft?: string;
  /** The mode that question needs, over the one picked before. */
  initialMode?: AgentMode;
}) {
  const t = useT();
  const router = useRouter();
  const shell = useAgentShell();
  const [pickedMode, setPickedMode] = useState<AgentMode | null>(
    () => initialMode ?? readMode(),
  );
  const scrollRef = useRef<HTMLDivElement>(null);

  const [createdThreadId, setCreatedThreadId] = useState<number | null>(null);
  const [draft, setDraft] = useState(initialDraft ?? "");
  const [media, setMedia] = useState<AgentMedia>({});
  const [optimisticUserMessage, setOptimisticUserMessage] = useState<
    string | null
  >(null);
  const [composerError, setComposerError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const resetSignal = shell?.newChatResetKey ?? 0;

  useEffect(() => {
    setCreatedThreadId(null);
    setDraft(initialDraft ?? "");
    setMedia({});
    setOptimisticUserMessage(null);
    setComposerError(null);
    setActionError(null);
  }, [threadId, resetSignal, initialDraft]);

  const effectiveThreadId = threadId ?? createdThreadId;
  const invalidThreadParam =
    effectiveThreadId !== null &&
    (!Number.isFinite(effectiveThreadId) || effectiveThreadId <= 0);

  const statusQuery = useAgentStatus(accountId);
  const threadQuery = useAgentThread(accountId, effectiveThreadId);
  const createThread = useCreateAgentThread(accountId);
  const sendMessage = useSendAgentMessage(accountId);
  const confirmAction = useConfirmAgentAction(accountId);
  const rejectAction = useRejectAgentAction(accountId);
  const allowFast = useAllowFast(accountId);

  const agentDisabled =
    statusQuery.data?.enabled === false || statusQuery.isError;
  const canWrite = statusQuery.data ? statusQuery.data.can_write : true;
  const isAdministrator = statusQuery.data?.is_administrator !== false;
  // Agents get a note about what they can reach: their own inboxes.
  const showRoleNote = statusQuery.data?.is_administrator === false;

  const modes = statusQuery.data?.modes ?? [];
  const wantedMode = pickedMode ?? defaultMode;
  const mode: AgentMode | undefined =
    wantedMode && modes.includes(wantedMode) ? wantedMode : modes[0];

  function pickMode(next: AgentMode) {
    setPickedMode(next);
    try {
      window.localStorage.setItem(MODE_KEY, next);
    } catch {
      // No storage: the choice lasts while the chat is open.
    }
  }

  const isSending = createThread.isPending || sendMessage.isPending;
  const isActing = confirmAction.isPending || rejectAction.isPending;
  const isBusy = isSending || isActing;

  const items = useMemo(
    () => threadQuery.data?.items ?? [],
    [threadQuery.data?.items],
  );
  const rawPendingAction = threadQuery.data?.pending_action ?? null;
  // Hide any prior pending card while the user has sent a follow-up message
  // (which discards the pending proposal on the backend).
  const visiblePendingAction = isSending ? null : rawPendingAction;

  const lastItemId = items.length > 0 ? items[items.length - 1]?.id ?? 0 : 0;
  const scrollTrigger = `${effectiveThreadId ?? "new"}|${items.length}|${lastItemId}|${visiblePendingAction?.id ?? ""}|${optimisticUserMessage ?? ""}|${actionError ?? ""}`;

  // Track which message IDs were already present on initial thread load so
  // only newly appended messages animate softly into place.
  const seenItemsThreadRef = useRef<number | null>(null);
  const seenItemIdsRef = useRef<Set<number> | null>(null);
  const newlyAddedIds = new Set<number>();
  if (seenItemsThreadRef.current !== effectiveThreadId) {
    seenItemsThreadRef.current = effectiveThreadId;
    seenItemIdsRef.current = null;
  }
  if (!threadQuery.isLoading && items.length > 0) {
    if (seenItemIdsRef.current === null) {
      seenItemIdsRef.current = new Set(items.map((it) => it.id));
    } else {
      for (const it of items) {
        if (!seenItemIdsRef.current.has(it.id)) {
          newlyAddedIds.add(it.id);
        }
      }
    }
  }
  useEffect(() => {
    if (!seenItemIdsRef.current) return;
    for (const it of items) {
      seenItemIdsRef.current.add(it.id);
    }
  }, [items]);

  // The chat follows the newest message, unless they scrolled up to read, as
  // in the inbox. A new chat's greeting is read from the top.
  const isGreeting = effectiveThreadId === null && optimisticUserMessage === null;
  // A service's question takes the place of its card, which keeps its id.
  const isAsked = Boolean(visiblePendingAction?.approval);
  const followNewest = useRef(true);
  const lastScrollTop = useRef(0);
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    followNewest.current = !isGreeting;
    el.scrollTop = isGreeting ? 0 : el.scrollHeight;
  }, [scrollTrigger, isGreeting, isAsked]);

  // The list also shrinks in place: the bars above it load after it, the
  // composer grows as they write, a phone turns or opens its keyboard. And the
  // question grows once its text loads.
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const observer = new ResizeObserver(() => {
      if (followNewest.current) el.scrollTop = el.scrollHeight;
    });
    observer.observe(el);
    if (isAsked && el.firstElementChild) observer.observe(el.firstElementChild);
    return () => observer.disconnect();
  }, [isAsked]);

  // The composer shrinks for an instant to measure its text: the list slides
  // up, and has its size back before the observer can tell.
  useEffect(() => {
    const el = scrollRef.current;
    if (el && followNewest.current) el.scrollTop = el.scrollHeight;
  }, [draft]);

  async function sendContent(rawText: string) {
    const text = rawText.trim();
    const charLen = Array.from(rawText).length;
    const sent = media;
    const hasMedia = Boolean(sent.image || sent.audio);
    if ((!text && !hasMedia) || charLen > 4000 || isBusy || agentDisabled) {
      return;
    }

    const timezone = getBrowserTimezone();
    setComposerError(null);
    setActionError(null);
    setOptimisticUserMessage(
      [sent.audio?.label, text, sent.image?.label].filter(Boolean).join(" · "),
    );
    setDraft("");
    setMedia({});

    try {
      if (effectiveThreadId === null) {
        const created = await createThread.mutateAsync({
          content: text,
          timezone,
          mode,
          page,
          image: sent.image?.dataUrl,
          audio: sent.audio?.dataUrl,
        });
        setCreatedThreadId(created.id);
        setOptimisticUserMessage(null);
        if (!embedded) router.push(`/accounts/${accountId}/agent/${created.id}`);
      } else {
        await sendMessage.mutateAsync({
          threadId: effectiveThreadId,
          content: text,
          timezone,
          mode,
          page,
          image: sent.image?.dataUrl,
          audio: sent.audio?.dataUrl,
        });
        setOptimisticUserMessage(null);
      }
    } catch (err) {
      setOptimisticUserMessage(null);
      setComposerError(getAgentErrorMessage(err));
      // On 502 the backend saved the user's message and the mutation's onError
      // refetches the thread, so do not put the text back into the composer.
      if (!isAgentErrorStatus(err, 502)) {
        setDraft((curr) => (curr ? curr : rawText));
        setMedia((curr) => (curr.image || curr.audio ? curr : sent));
      }
      // A new chat whose first answer failed is saved anyway: show it, with
      // the error, so the next message continues it.
      const savedThreadId =
        effectiveThreadId === null ? getAgentErrorThreadId(err) : null;
      if (savedThreadId !== null) {
        setCreatedThreadId(savedThreadId);
      }
    }
  }

  async function handleConfirm(action: AgentPendingAction, choice?: string) {
    if (effectiveThreadId === null || isBusy || agentDisabled) return;
    setActionError(null);
    setComposerError(null);
    try {
      await confirmAction.mutateAsync({
        threadId: effectiveThreadId,
        actionId: action.id,
        publicationId: action.publication?.id ?? null,
        choice,
      });
    } catch (err) {
      setActionError(getAgentErrorMessage(err));
    }
  }

  async function handleReject(action: AgentPendingAction) {
    if (effectiveThreadId === null || isBusy) return;
    setActionError(null);
    setComposerError(null);
    try {
      await rejectAction.mutateAsync({
        threadId: effectiveThreadId,
        actionId: action.id,
        publicationId: action.publication?.id ?? null,
      });
    } catch (err) {
      setActionError(getAgentErrorMessage(err));
    }
  }

  const headerTitle =
    effectiveThreadId === null
      ? t("agent.newChat")
      : (threadQuery.data?.title ??
        (threadQuery.isLoading ? t("common.loading") : t("agent.chat")));

  // Publishing is administrators' (the panel's rule); the inbox, everyone's.
  const suggestions = isAdministrator
    ? [t(INBOX_SUGGESTION), t(WRITE_SUGGESTION), ...READ_SUGGESTIONS.map((s) => t(s))]
    : [t(INBOX_SUGGESTION), ...READ_SUGGESTIONS.map((s) => t(s))];

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* Header */}
      <header className="flex shrink-0 items-center gap-2.5 border-b border-glass px-4 py-3">
        {shell ? (
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={shell.openMobileList}
            className="md:hidden"
          >
            <MessageSquare className="h-4 w-4" aria-hidden />
            {t("agent.chats")}
          </Button>
        ) : null}
        <h2 className="min-w-0 flex-1 truncate text-sm font-semibold text-fg">
          {headerTitle}
        </h2>
        {modes.length > 1 ? (
          <div role="radiogroup" aria-label={t("helpAssistant.modeLabel")} className="flex shrink-0 gap-1">
            {modes.map((m) => (
              <button
                key={m}
                type="button"
                role="radio"
                aria-checked={mode === m}
                title={m === "fast" ? t("agent.modeFastHint") : t("agent.modeFreeHint")}
                onClick={() => pickMode(m)}
                className={cn(
                  "rounded-control border px-2 py-1 text-xs font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon",
                  mode === m
                    ? "border-neon bg-focused text-fg"
                    : "border-glass text-fg-muted hover:bg-hover-glass",
                )}
              >
                {m === "fast" ? t("helpAssistant.modeFast") : t("helpAssistant.modeFree")}
              </button>
            ))}
          </div>
        ) : null}
      </header>

      {/* Fast spends: an administrator allows it for the account */}
      {statusQuery.data?.is_administrator && statusQuery.data.fast_possible ? (
        <label className="flex shrink-0 items-center gap-2 border-b border-glass px-4 py-2 text-xs text-fg-muted">
          <input
            type="checkbox"
            checked={statusQuery.data.fast_allowed === true}
            disabled={allowFast.isPending}
            onChange={(e) => allowFast.mutate(e.target.checked)}
            className="h-4 w-4 rounded border-glass accent-neon focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
          {t("helpAssistant.allowFast")}
        </label>
      ) : null}

      {/* What an agent reaches: their own inboxes */}
      {showRoleNote ? (
        <div
          role="note"
          className="shrink-0 border-b border-glass bg-surface-2 px-4 py-2 text-xs text-fg-muted"
        >
          {t(ROLE_NOTE)}
        </div>
      ) : null}

      {/* Unconfigured banner on existing threads (old chats remain readable) */}
      {effectiveThreadId !== null && statusQuery.data?.enabled === false ? (
        <div
          role="status"
          className="shrink-0 border-b border-glass bg-surface-2 px-4 py-2 text-xs text-warning"
        >
          {t(UNCONFIGURED_NOTICE)}
        </div>
      ) : null}

      {/* Conversation body */}
      <div
        ref={scrollRef}
        onScroll={(e) => {
          const el = e.currentTarget;
          // Only moving up stops following: the list shrinking also leaves it
          // away from the bottom.
          if (el.scrollHeight - el.scrollTop - el.clientHeight < 120) {
            followNewest.current = !isGreeting;
          } else if (el.scrollTop < lastScrollTop.current) {
            followNewest.current = false;
          }
          lastScrollTop.current = el.scrollTop;
        }}
        className="flex min-h-0 flex-1 flex-col overflow-y-auto px-4 py-4"
      >
        {isGreeting ? (
          statusQuery.isLoading ? (
            <div className="flex flex-1 items-center justify-center p-6">
              <p className="text-sm text-fg-muted">{t("common.loading")}</p>
            </div>
          ) : statusQuery.isError ? (
            <div className="flex flex-1 items-center justify-center p-6">
              <ErrorState
                message={getAgentErrorMessage(
                  statusQuery.error,
                  t("agent.statusFailed"),
                )}
                onRetry={() => void statusQuery.refetch()}
                retrying={statusQuery.isFetching}
                className="w-full max-w-md"
              />
            </div>
          ) : statusQuery.data?.enabled === false ? (
            <div className="flex flex-1 items-center justify-center p-6">
              <div
                role="status"
                className="max-w-md rounded-md border border-glass bg-surface-2 p-5 text-center text-sm text-fg-muted"
              >
                {t(UNCONFIGURED_NOTICE)}
              </div>
            </div>
          ) : (
            <div className="mx-auto flex max-w-xl flex-1 flex-col items-start justify-center gap-4 py-6">
              <div className="flex items-start gap-3">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-control border border-electrode/40 bg-electrode/10 text-electrode">
                  <Sparkles className="h-4 w-4" aria-hidden />
                </span>
                <p className="text-sm leading-relaxed text-fg">
                  {t(EMPTY_GREETING)}
                </p>
              </div>

              <div className="flex w-full flex-col gap-2">
                {suggestions.map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    disabled={isBusy}
                    onClick={() => void sendContent(suggestion)}
                    className="w-full rounded-control border border-glass bg-surface-2 px-3.5 py-2.5 text-left text-sm text-fg transition-colors hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon disabled:opacity-50"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          )
        ) : invalidThreadParam ? (
          <div className="flex flex-1 items-center justify-center p-6">
            <p role="alert" className="text-sm text-danger">
              {t("agent.chatNotFound")}
            </p>
          </div>
        ) : effectiveThreadId !== null && threadQuery.isLoading ? (
          <div className="flex flex-1 items-center justify-center p-6">
            <p className="text-sm text-fg-muted">{t("common.loading")}</p>
          </div>
        ) : effectiveThreadId !== null && threadQuery.isError ? (
          <div className="flex flex-1 items-center justify-center p-6">
            <ErrorState
              message={
                isAgentErrorStatus(threadQuery.error, 404)
                  ? t("agent.chatNotFound")
                  : getAgentErrorMessage(
                      threadQuery.error,
                      t("agent.chatLoadFailed"),
                    )
              }
              onRetry={
                isAgentErrorStatus(threadQuery.error, 404)
                  ? undefined
                  : () => void threadQuery.refetch()
              }
              retrying={threadQuery.isFetching}
              className="w-full max-w-md"
            />
          </div>
        ) : (
          <div className="space-y-3">
            {items.map((item) => (
              <AnimatedMessageSlot
                key={item.id}
                animateIn={newlyAddedIds.has(item.id)}
              >
                <AgentItemRow accountId={accountId} item={item} />
              </AnimatedMessageSlot>
            ))}

            {optimisticUserMessage !== null ? (
              <>
                <AnimatedMessageSlot>
                  <div className="flex flex-col items-end">
                    <div className="max-w-[80%] min-w-0 rounded-panel rounded-br-sm bg-primary px-3.5 py-2 text-sm text-primary-fg">
                      <p className="whitespace-pre-wrap break-words">
                        {optimisticUserMessage}
                      </p>
                    </div>
                  </div>
                </AnimatedMessageSlot>
                <AnimatedMessageSlot>
                  <div className="flex flex-col items-start">
                    <div className="max-w-[80%] min-w-0 rounded-panel rounded-bl-sm border border-electrode/40 bg-surface-2 px-3.5 py-2 text-sm text-fg-muted">
                      <LatticeLoader
                        label={t("agent.thinking")}
                        cellColor="rgb(var(--neon-electrode-rgb))"
                        fontSize={14}
                      />
                    </div>
                  </div>
                </AnimatedMessageSlot>
              </>
            ) : null}

            {visiblePendingAction ? (
              <AnimatedMessageSlot key={visiblePendingAction.id}>
                <PendingActionCard
                  action={visiblePendingAction}
                  canWrite={canWrite}
                  disabled={agentDisabled}
                  isConfirming={confirmAction.isPending}
                  isRejecting={rejectAction.isPending}
                  error={actionError}
                  onConfirm={(choice) => void handleConfirm(visiblePendingAction, choice)}
                  onReject={() => void handleReject(visiblePendingAction)}
                />
              </AnimatedMessageSlot>
            ) : actionError ? (
              <div
                role="alert"
                className="rounded-md border border-danger bg-surface-2 px-3.5 py-2.5 text-xs text-danger"
              >
                {actionError}
              </div>
            ) : null}
          </div>
        )}
      </div>

      {/* Fixed bottom composer */}
      <AgentComposer
        value={draft}
        onChange={setDraft}
        onSubmit={() => void sendContent(draft)}
        disabled={agentDisabled}
        isBusy={isBusy}
        error={composerError}
        media={media}
        onMediaChange={setMedia}
        mediaEnabled={statusQuery.data?.media === true}
        voiceEnabled={statusQuery.data?.voice === true}
      />
    </div>
  );
}
