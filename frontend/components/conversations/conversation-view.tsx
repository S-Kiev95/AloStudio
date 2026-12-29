"use client";

import {
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Megaphone,
  RotateCcw,
  Search,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { CallButton } from "@/components/calls/call-button";
import { CloseDialog } from "@/components/closing/close-dialog";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import {
  type AdReferral,
  useConversation,
  useDiscardConversationDraft,
  useMarkSeen,
  useDeleteMessage,
  useReactToMessage,
  useMessages,
  usePendingMessages,
  useSendMessage,
  useToggleStatus,
} from "@/lib/api/conversations";
import { useClosingSettings } from "@/lib/api/closing";
import { PHONE_SCREEN } from "@/lib/phone";
import { cn } from "@/lib/utils";

import { AiHandoff, describeThreadControl } from "./ai-handoff";
import { ChatSearch } from "./chat-search";
import { ContactPanel } from "./contact-panel";
import { ConversationActions } from "./conversation-actions";
import { ConversationParticipants } from "./conversation-participants";
import { EmailComposer } from "./email-composer";
import { EmailMessage } from "./email-message";
import { ApiError } from "@/lib/api/errors";
import { useInboxPanels } from "./inbox-shell";
import { MessageBubble, PendingMessageBubble } from "./message-bubble";
import { MessageComposer } from "./message-composer";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { useConfirm } from "@/components/ui/confirm-dialog";

const STATUS_CHIP: Record<string, { label: MessageKey; className: string }> = {
  open: {
    label: "conversations.status.open",
    className: "border border-success bg-surface-2 text-success",
  },
  pending: {
    label: "conversations.status.pending",
    className: "border border-warning bg-surface-2 text-warning",
  },
  resolved: {
    label: "conversations.status.resolved",
    className: "border border-glass bg-surface-2 text-fg-muted",
  },
  snoozed: {
    label: "conversations.status.snoozed",
    className: "border border-glass bg-surface-2 text-fg-muted",
  },
};

/** Where this chat came from, when it started with an ad or a ref link.
 *
 *  Worth its own line rather than a tooltip: knowing the person arrived
 *  through "20% OFF" tells the agent what was promised before they reply.
 *
 *  The wording stays "Vino de" rather than "Vino del anuncio" because the
 *  same referral block also covers ig.me / m.me links, where calling the
 *  origin an ad would be wrong. */
function AdOrigin({ referral }: { referral?: AdReferral | null }) {
  const t = useT();
  if (!referral) return null;
  const label =
    referral.headline?.trim() ||
    (referral.ad_id
      ? t("conversations.view.adNumber", { id: referral.ad_id })
      : t("conversations.view.aLink"));
  return (
    <p
      className="mt-0.5 flex items-center gap-1.5 text-xs text-fg-muted"
      title={
        referral.ad_id
          ? t("conversations.view.adId", { id: referral.ad_id })
          : undefined
      }
    >
      <Megaphone className="h-3 w-3 shrink-0 text-primary" aria-hidden />
      <span className="shrink-0">{t("conversations.view.cameFrom")}</span>
      <span className="truncate font-medium text-fg">{label}</span>
    </p>
  );
}

function subscribePhone(onChange: () => void) {
  const mql = window.matchMedia(PHONE_SCREEN);
  mql.addEventListener?.("change", onChange);
  return () => mql.removeEventListener?.("change", onChange);
}

/** A phone, upright (the details float over the thread) or on its side. */
function useIsPhone(): boolean {
  return useSyncExternalStore(
    subscribePhone,
    () => window.matchMedia(PHONE_SCREEN).matches,
    () => false,
  );
}

function StatusChip({ status }: { status: string }) {
  const t = useT();
  const s = STATUS_CHIP[status];
  if (!s) return null;
  return (
    <span
      className={cn(
        "hidden shrink-0 rounded-pill px-2.5 py-0.5 text-xs font-medium sm:inline-flex",
        s.className,
      )}
    >
      {t(s.label)}
    </span>
  );
}

export function ConversationView({
  accountId,
  displayId,
}: {
  accountId: string;
  displayId: number;
}) {
  const confirm = useConfirm();
  const t = useT();
  const {
    contactCollapsed,
    toggleContactCollapsed,
    detailsCollapsed: panelCollapsed,
    toggleDetailsCollapsed,
  } = useInboxPanels();
  // On a phone the details cover the thread while open, so every chat starts
  // with them closed; the desktop preference is left alone.
  const isPhone = useIsPhone();
  const [phoneDetailsOpen, setPhoneDetailsOpen] = useState(false);
  useEffect(() => setPhoneDetailsOpen(false), [displayId]);
  const detailsCollapsed = isPhone ? !phoneDetailsOpen : panelCollapsed;
  const conv = useConversation(accountId, displayId);
  // F8: a search hit opens the thread *at* that message (`?message=`).
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const aroundId = Number(searchParams.get("message")) || undefined;
  const urlDraft = searchParams.get("draft") ?? undefined;
  const [editedMcpDraft, setEditedMcpDraft] = useState<string | undefined>(
    undefined,
  );
  useEffect(() => setEditedMcpDraft(undefined), [displayId]);
  const initialDraft = editedMcpDraft ?? urlDraft;
  const messages = useMessages(accountId, displayId, aroundId);
  const [searchOpen, setSearchOpen] = useState(false);
  useEffect(() => setSearchOpen(false), [displayId]);
  function openAt(messageId: number) {
    const sp = new URLSearchParams(searchParams.toString());
    sp.set("message", String(messageId));
    router.replace(`${pathname}?${sp}`);
  }
  function jumpToLatest() {
    const sp = new URLSearchParams(searchParams.toString());
    sp.delete("message");
    const rest = sp.toString();
    router.replace(rest ? `${pathname}?${rest}` : pathname);
  }
  // A message is stored before it goes out, so for a while it comes both ways:
  // only its "sending" bubble shows. One whose answer got lost but is stored
  // says there how it went, and isn't offered to be sent again.
  const stored = new Set(messages.data?.payload.map((m) => m.content_attributes?.echo_id));
  const pending = usePendingMessages(accountId, displayId).filter(
    (p) => !(p.failed && stored.has(p.echoId)),
  );
  const sending = new Set<unknown>(pending.map((p) => p.echoId));
  const toggle = useToggleStatus(accountId, displayId);
  // Closing notes (F17): when the account asks why, resolving opens the dialog.
  const closing = useClosingSettings(accountId);
  const [closingOpen, setClosingOpen] = useState(false);
  const del = useDeleteMessage(accountId, displayId);
  const react = useReactToMessage(accountId, displayId);
  const [reactError, setReactError] = useState<{ id: number; text: string } | null>(null);

  function handleReact(id: number, emoji: string) {
    setReactError(null);
    react.mutate(
      { messageId: id, emoji },
      {
        onError: (err) =>
          setReactError({
            id,
            text: err instanceof ApiError ? err.message : t("conversations.bubble.reactFailed"),
          }),
      },
    );
  }
  const sendDraft = useSendMessage(accountId, displayId);
  const discardDraft = useDiscardConversationDraft(accountId, displayId);
  const mcpDraft = conv.data?.additional_attributes?.mcp_draft ?? null;

  async function handleDelete(id: number) {
    if (
      await confirm(
        t("conversations.view.deleteConfirm"),
      )
    ) {
      del.mutate(id);
    }
  }

  const status = conv.data?.status;
  const contactName = conv.data?.meta?.sender?.name ?? `#${displayId}`;
  const contactId = conv.data?.meta?.sender?.id ?? null;
  const resolved = status === "resolved";
  // A bot assignee comes without a name: it is AloStudio's AI.
  const assigneeName =
    conv.data?.meta?.assignee?.name?.trim() ||
    (conv.data?.meta?.assignee_type === "AgentBot" ? t("conversations.actions.aiAgent") : null);
  const assigneeSummary = assigneeName
    ? t("conversations.view.assignedTo", { name: assigneeName })
    : t("conversations.actions.unassigned");
  const handoffInfo = describeThreadControl(
    conv.data?.additional_attributes?.thread_control,
    t,
  );
  const detailsToggleLabel = detailsCollapsed
    ? t("conversations.view.showDetails")
    : t("conversations.view.hideDetails");
  // Email is read and answered differently enough that the chat view is
  // the wrong shape for it: subject, recipients, long bodies, and a
  // thread you scan rather than scroll.
  const isEmail = conv.data?.meta?.channel === "Channel::Email";
  const isWhatsapp = conv.data?.meta?.channel === "Channel::Whatsapp";
  const isInstagram = conv.data?.meta?.channel === "Channel::Instagram";
  const subject = conv.data?.additional_attributes?.mail_subject ?? null;

  // The chat follows the newest message, unless the agent scrolled up to
  // read; sending brings them back down.
  const threadRef = useRef<HTMLDivElement>(null);
  const followNewest = useRef(true);
  const lastScrollTop = useRef(0);
  const sentCount = useRef(0);
  const newestId = messages.data?.payload.at(-1)?.id;
  // Seen: on opening the thread and on every message that lands while it is
  // open, so the list only counts what nobody has looked at.
  const markSeen = useMarkSeen(accountId, displayId);
  useEffect(() => {
    if (newestId !== undefined) markSeen.mutate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountId, displayId, newestId]);
  useEffect(() => {
    // Opened at a search hit: stay there instead of sliding to the bottom.
    followNewest.current = !aroundId;
  }, [displayId, aroundId]);
  useEffect(() => {
    if (!aroundId || !messages.data) return;
    threadRef.current
      ?.querySelector(`[data-message-id="${aroundId}"]`)
      ?.scrollIntoView({ block: "center" });
  }, [aroundId, messages.data]);
  // Sending from an old window means wanting the present back.
  useEffect(() => {
    if (aroundId && pending.length > 0) jumpToLatest();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pending.length]);
  useEffect(() => {
    if (pending.length > sentCount.current) followNewest.current = true;
    sentCount.current = pending.length;
    const thread = threadRef.current;
    if (thread && !isEmail && followNewest.current) {
      thread.scrollTop = thread.scrollHeight;
    }
  }, [displayId, isEmail, newestId, pending.length]);
  // The bars above the thread load after it and shrink it.
  useEffect(() => {
    const thread = threadRef.current;
    if (!thread || isEmail || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      if (followNewest.current) thread.scrollTop = thread.scrollHeight;
    });
    observer.observe(thread);
    return () => observer.disconnect();
  }, [isEmail]);

  // Who the reply goes to. The newest message's sender is the person who
  // last wrote, which is who "reply" means on a thread.
  const replyTo =
    [...(messages.data?.payload ?? [])]
      .reverse()
      .find((m) => m.message_type === 0)?.content_attributes?.email?.from ??
    null;

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      {/* It scrolls only when the bars and the composer alone don't fit. */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto overflow-x-hidden">
        {/* Header */}
        <header className="flex shrink-0 items-center gap-1.5 border-b border-glass px-3 py-3 sm:gap-3 sm:px-4">
          <Link
            href={`/accounts/${accountId}/conversations`}
            aria-label={t("actions.back")}
            className="rounded-md p-1 text-fg-muted hover:bg-hover-glass hover:text-fg lg:hidden"
          >
            <ArrowLeft className="h-5 w-5" aria-hidden />
          </Link>
          <Avatar
            name={contactName}
            src={conv.data?.meta?.sender?.thumbnail}
            size="sm"
          />
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-sm font-semibold text-fg">
              {contactName}
            </h2>
            {isEmail && subject ? (
              <p className="truncate text-xs text-fg" title={subject}>
                {subject}
              </p>
            ) : null}
            <div className="flex min-w-0 items-center gap-1.5 text-xs text-fg-muted">
              <span className="shrink-0 font-numeric tabular-nums">
                #{displayId}
              </span>
              {detailsCollapsed && conv.data ? (
                <>
                  <span aria-hidden>·</span>
                  <span
                    data-testid="collapsed-assignee-summary"
                    className="min-w-0 truncate"
                    title={assigneeSummary}
                  >
                    {assigneeSummary}
                  </span>
                  {handoffInfo ? (
                    <>
                      <span aria-hidden>·</span>
                      <span
                        data-testid="collapsed-ai-summary"
                        className="min-w-0 truncate text-fg"
                        title={handoffInfo.summary}
                      >
                        {handoffInfo.summary}
                      </span>
                    </>
                  ) : null}
                </>
              ) : null}
            </div>
            <AdOrigin referral={conv.data?.ad_referral} />
          </div>
          {status ? <StatusChip status={status} /> : null}
          <Button
            variant="secondary"
            size="sm"
            className="w-9 shrink-0 px-0 sm:w-auto sm:px-3.5"
            loading={toggle.isPending}
            onClick={() => {
              if (!resolved && closing.data?.enabled) setClosingOpen(true);
              else toggle.mutate(resolved ? "open" : "resolved");
            }}
          >
            {resolved ? (
              <>
                <RotateCcw className={cn("h-4 w-4", toggle.isPending && "hidden sm:block")} aria-hidden />
                <span className="sr-only sm:not-sr-only">{t("conversations.list.reopen")}</span>
              </>
            ) : (
              <>
                <CheckCircle2 className={cn("h-4 w-4", toggle.isPending && "hidden sm:block")} aria-hidden />
                <span className="sr-only sm:not-sr-only">{t("conversations.list.resolve")}</span>
              </>
            )}
          </Button>
          {closing.data?.enabled ? (
            <CloseDialog
              accountId={accountId}
              displayId={displayId}
              settings={closing.data}
              open={closingOpen}
              onClose={() => setClosingOpen(false)}
            />
          ) : null}
          {isWhatsapp ? (
            <CallButton
              accountId={accountId}
              conversationId={displayId}
              contactName={contactName}
              thumbnail={conv.data?.meta?.sender?.thumbnail}
            />
          ) : null}
          {/* On a phone it lives in the details, to leave room for the name. */}
          <button
            type="button"
            onClick={() => setSearchOpen((open) => !open)}
            aria-expanded={searchOpen}
            aria-label={t("conversations.view.searchInChat")}
            title={t("conversations.view.searchInChat")}
            className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-control text-fg-muted transition-colors hover:bg-hover-glass hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon sm:inline-flex"
          >
            <Search className="h-4 w-4" aria-hidden />
          </button>
          <button
            type="button"
            onClick={() =>
              isPhone ? setPhoneDetailsOpen((open) => !open) : toggleDetailsCollapsed()
            }
            aria-expanded={!detailsCollapsed}
            aria-label={detailsToggleLabel}
            title={detailsToggleLabel}
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-control text-fg-muted transition-colors hover:bg-hover-glass hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon"
          >
            {detailsCollapsed ? (
              <ChevronDown className="h-5 w-5" aria-hidden />
            ) : (
              <ChevronUp className="h-5 w-5" aria-hidden />
            )}
          </button>
        </header>

        <div
          data-testid="conversation-details-panel"
          data-collapsed={detailsCollapsed ? "true" : "false"}
          className={cn(
            "max-sm:relative max-sm:z-20 transition-[max-height,opacity] duration-200 ease-out motion-reduce:transition-none",
            detailsCollapsed
              ? "hidden max-h-0 overflow-hidden opacity-0"
              : "shrink-0 opacity-100",
          )}
        >
          {!detailsCollapsed ? (
            // On a phone this floats over the thread instead of pushing it down.
            <div className="max-sm:absolute max-sm:inset-x-0 max-sm:top-0 max-sm:bg-surface max-sm:shadow-menu">
              {isPhone ? (
                <button
                  type="button"
                  onClick={() => {
                    setPhoneDetailsOpen(false);
                    setSearchOpen(true);
                  }}
                  className="flex h-11 w-full items-center gap-2 border-b border-glass px-4 text-sm text-fg hover:bg-hover-glass sm:hidden"
                >
                  <Search className="h-4 w-4 text-fg-muted" aria-hidden />
                  {t("conversations.view.searchInChat")}
                </button>
              ) : null}
              {/* Meta Business Agent handoff (WhatsApp numbers answered by Meta's AI) */}
              <AiHandoff
                accountId={accountId}
                displayId={displayId}
                control={conv.data?.additional_attributes?.thread_control}
              />

              {/* Actions (assignee / team / "+ Etiqueta" / priority / macro) */}
              {conv.data ? (
                <ConversationActions
                  accountId={accountId}
                  displayId={displayId}
                  priority={conv.data.priority}
                  assigneeId={conv.data.meta?.assignee?.id ?? null}
                  assigneeType={conv.data.meta?.assignee_type ?? null}
                  threadControl={conv.data.additional_attributes?.thread_control ?? null}
                  teamId={conv.data.meta?.team?.id ?? null}
                  labels={conv.data.labels ?? []}
                />
              ) : null}

              {/* Participants (agents watching this conversation) */}
              {conv.data && !isEmail ? (
                <ConversationParticipants
                  accountId={accountId}
                  displayId={displayId}
                />
              ) : null}
            </div>
          ) : null}
        </div>

        {searchOpen ? (
          <ChatSearch
            accountId={accountId}
            displayId={displayId}
            onPick={openAt}
            onClose={() => setSearchOpen(false)}
          />
        ) : null}

        {aroundId ? (
          <div className="flex shrink-0 items-center gap-2 border-b border-glass bg-surface-2 px-4 py-1.5 text-xs text-fg-muted">
            <span>{t("conversations.view.olderMessage")}</span>
            <button
              type="button"
              onClick={jumpToLatest}
              className="ml-auto rounded-md px-1.5 py-0.5 font-medium text-fg hover:bg-hover-glass"
            >
              {t("conversations.view.jumpToLatest")}
            </button>
          </div>
        ) : null}

        {/* Thread */}
        <div
          ref={threadRef}
          onScroll={(e) => {
            const el = e.currentTarget;
            // Only moving up stops following: the thread shrinking while the
            // bars above it load also leaves it away from the bottom.
            if (el.scrollHeight - el.scrollTop - el.clientHeight < 120) {
              followNewest.current = true;
            } else if (el.scrollTop < lastScrollTop.current) {
              followNewest.current = false;
            }
            lastScrollTop.current = el.scrollTop;
          }}
          className={cn(
            "min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4",
            // Below `lg` the frame grows with what it holds: a chat doesn't
            // count for that, so it scrolls here and opens at the newest. An
            // email is read with the whole page.
            !isEmail && "basis-0 max-lg:min-h-40",
          )}
        >
          {messages.isLoading ? (
            <p className="text-center text-sm text-fg-muted">{t("common.loading")}</p>
          ) : messages.isError ? (
            <ErrorState
              bare
              className="items-center text-center"
              message={t("conversations.view.loadFailed")}
            />
          ) : (messages.data?.payload.length ?? 0) === 0 &&
            (isEmail || pending.length === 0) ? (
            <p className="text-center text-sm text-fg-muted">{t("conversations.view.noMessages")}</p>
          ) : (
            messages.data?.payload.map((m, i, all) =>
              isEmail ? (
                <EmailMessage
                  key={m.id}
                  message={m}
                  // Only the newest is open. On a ten-message thread the
                  // alternative is a wall nobody reads — every mail client
                  // collapses the rest for the same reason.
                  defaultOpen={i === all.length - 1}
                />
              ) : sending.has(m.content_attributes?.echo_id) ? null : (
                <div
                  key={m.id}
                  data-message-id={m.id}
                  className={cn(
                    m.id === aroundId &&
                      "rounded-lg ring-2 ring-primary/60 ring-offset-2 ring-offset-bg",
                  )}
                >
                  <MessageBubble
                    message={m}
                    contactName={conv.data?.meta?.sender?.name}
                    onDelete={handleDelete}
                    onReact={isInstagram ? handleReact : undefined}
                    reactError={reactError?.id === m.id ? reactError.text : null}
                  />
                </div>
              ),
            )
          )}
          {isEmail
            ? null
            : pending.map((p) => (
                <PendingMessageBubble
                  key={p.mutationId}
                  accountId={accountId}
                  displayId={displayId}
                  pending={p}
                />
              ))}
        </div>

        {mcpDraft ? (
          <div
            data-testid="mcp-draft-banner"
            className="shrink-0 space-y-2 border-t border-warning bg-surface-2 px-4 py-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-medium text-warning">
                {mcpDraft.author_name
                  ? t("conversations.draft.titleByVia", {
                      author: mcpDraft.author_name,
                      app: mcpDraft.app_name || "MCP",
                    })
                  : t("conversations.draft.titleVia", {
                      app: mcpDraft.app_name || "MCP",
                    })}
              </p>
              <div className="flex items-center gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  loading={sendDraft.isPending}
                  onClick={() => {
                    const draftAttachments = mcpDraft.attachments
                      ?.filter((a) => Boolean(a.url))
                      .map((a) => ({
                        external_url: a.url!,
                        file_type: a.file_type || "file",
                      }));
                    sendDraft.mutate({
                      content: mcpDraft.content,
                      attachments: draftAttachments?.length
                        ? draftAttachments
                        : undefined,
                    });
                  }}
                >
                  {t("conversations.draft.sendNow")}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={discardDraft.isPending}
                  onClick={() => {
                    setEditedMcpDraft(mcpDraft.content);
                    discardDraft.mutate();
                  }}
                >
                  {t("conversations.draft.editInComposer")}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  loading={discardDraft.isPending}
                  onClick={() => discardDraft.mutate()}
                >
                  {t("conversations.draft.discard")}
                </Button>
              </div>
            </div>
            {mcpDraft.content ? (
              <p className="whitespace-pre-wrap break-words text-sm text-fg">
                {mcpDraft.content}
              </p>
            ) : null}
          </div>
        ) : null}

        {isEmail ? (
          <div className="border-t border-glass p-3">
            <EmailComposer
              accountId={accountId}
              displayId={displayId}
              replyTo={replyTo}
            />
          </div>
        ) : (
          <MessageComposer
            accountId={accountId}
            displayId={displayId}
            inboxId={conv.data?.inbox_id}
            channel={conv.data?.meta?.channel}
            canReply={conv.data?.can_reply}
            initialDraft={initialDraft}
          />
        )}
      </div>

      {/* Right-hand contact panel (lg+ only). */}
      <ContactPanel
        accountId={accountId}
        contactId={contactId}
        conversation={conv}
        currentDisplayId={displayId}
        conversationStatus={status}
        emailVerified={
          conv.data?.meta?.channel === "Channel::WebWidget"
            ? conv.data.meta.hmac_verified === true
            : undefined
        }
        collapsed={contactCollapsed}
        onToggleCollapse={toggleContactCollapsed}
      />
    </div>
  );
}
