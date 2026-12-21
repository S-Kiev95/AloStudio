"use client";

import {
  BadgeCheck,
  ChevronRight,
  ExternalLink,
  MessageSquare,
  PanelRightClose,
  PanelRightOpen,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { Avatar } from "@/components/ui/avatar";
import { ErrorState } from "@/components/ui/error-state";
import { ConversationOpportunities } from "@/components/crm/conversation-opportunities";
import { ContactHandoff } from "@/components/handoff/contact-handoff";
import { ContactStage } from "@/components/lifecycle/contact-stage";
import { useContact, useContactNotes } from "@/lib/api/contacts";
import { useConversations } from "@/lib/api/conversations";
import { useCustomAttributes } from "@/lib/api/custom-attributes";
import { relativeTime } from "@/lib/time";
import { cn } from "@/lib/utils";

import { useInboxPanels } from "./inbox-shell";
import { useLocale, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import type { Translate } from "@/lib/i18n/translate";

const STATUS_BADGE: Record<string, { label: MessageKey; className: string }> = {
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

function ContactPanelFrame({
  collapsed,
  onToggleCollapse,
  children,
}: {
  collapsed: boolean;
  onToggleCollapse: () => void;
  children: ReactNode;
}) {
  const t = useT();
  const toggleLabel = collapsed
    ? t("conversations.contact.expand")
    : t("conversations.contact.collapse");

  return (
    <aside
      aria-label={t("conversations.contact.title")}
      data-testid="inbox-contact-panel"
      data-collapsed={collapsed ? "true" : "false"}
      className={cn(
        "glass-card hidden shrink-0 overflow-hidden border-0 lg:flex lg:flex-col lg:border-l lg:border-glass lg:transition-[width] lg:duration-200 lg:ease-out motion-reduce:transition-none",
        collapsed ? "lg:w-11" : "lg:w-[280px]",
      )}
    >
      <div
        className={cn(
          "flex items-center py-2",
          collapsed ? "justify-center" : "justify-start px-3",
        )}
      >
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-expanded={!collapsed}
          aria-label={toggleLabel}
          title={toggleLabel}
          className="inline-flex h-8 w-8 items-center justify-center rounded-control text-fg-muted transition-colors hover:bg-hover-glass hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon"
        >
          {collapsed ? (
            <PanelRightOpen className="h-5 w-5" aria-hidden />
          ) : (
            <PanelRightClose className="h-5 w-5" aria-hidden />
          )}
        </button>
      </div>
      <div
        className={cn(
          "min-h-0 flex-1 overflow-y-auto px-4 pb-4",
          collapsed && "hidden",
        )}
      >
        {children}
      </div>
    </aside>
  );
}

/**
 * The right-hand panel (~280 px) inside the three-column inbox: surfaces who
 * the conversation is with — large avatar, name, status, email, phone, custom
 * attributes, recent notes, and other open conversations. Read-only here; the
 * full edit surface lives at `/contacts/[id]`.
 */
export function ContactPanel({
  accountId,
  contactId,
  currentDisplayId,
  conversation,
  conversationStatus,
  emailVerified,
  collapsed: collapsedProp,
  onToggleCollapse: onToggleCollapseProp,
}: {
  accountId: string;
  contactId: number | null | undefined;
  currentDisplayId: number;
  /** Its request: without a contact, tells "none" from "not loaded". */
  conversation?: {
    isPending: boolean;
    isError: boolean;
    isFetching: boolean;
    refetch: () => unknown;
  };
  conversationStatus?: string;
  /** Only on a website's chat, where anybody can type any address. */
  emailVerified?: boolean;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
}) {
  const locale = useLocale();
  const t = useT();
  const { contactCollapsed, toggleContactCollapsed } = useInboxPanels();
  const collapsed = collapsedProp ?? contactCollapsed;
  const onToggleCollapse = onToggleCollapseProp ?? toggleContactCollapsed;

  const enabled = typeof contactId === "number" && Number.isFinite(contactId);
  const contact = useContact(accountId, contactId ?? -1);
  const notes = useContactNotes(accountId, contactId ?? -1);
  const attrs = useCustomAttributes(accountId, "contact_attribute");

  if (!enabled) {
    return (
      <ContactPanelFrame
        collapsed={collapsed}
        onToggleCollapse={onToggleCollapse}
      >
        {conversation?.isError ? (
          <ErrorState
            compact
            message={t("conversations.contact.loadFailed")}
            onRetry={() => void conversation.refetch()}
            retrying={conversation.isFetching}
          />
        ) : (
          <p className="text-sm text-fg-muted">
            {conversation?.isPending
              ? t("conversations.contact.loading")
              : t("conversations.contact.none")}
          </p>
        )}
      </ContactPanelFrame>
    );
  }

  if (contact.isLoading) {
    return (
      <ContactPanelFrame
        collapsed={collapsed}
        onToggleCollapse={onToggleCollapse}
      >
        <p className="text-sm text-fg-muted">{t("conversations.contact.loading")}</p>
      </ContactPanelFrame>
    );
  }

  if (contact.isError || !contact.data) {
    return (
      <ContactPanelFrame
        collapsed={collapsed}
        onToggleCollapse={onToggleCollapse}
      >
        <ErrorState
          compact
          message={t("conversations.contact.loadFailed")}
          onRetry={() => void contact.refetch()}
          retrying={contact.isFetching}
        />
      </ContactPanelFrame>
    );
  }

  const c = contact.data;
  const displayName =
    c.name?.trim() ||
    c.email?.trim() ||
    c.phone_number?.trim() ||
    t("conversations.contact.fallbackName", { id: c.id });

  const statusMeta = conversationStatus
    ? STATUS_BADGE[conversationStatus]
    : undefined;

  const customMap = c.custom_attributes ?? {};
  const attrNameByKey = new Map(
    (attrs.data ?? []).map((a) => [a.attribute_key, a.attribute_display_name]),
  );
  const customEntries = Object.entries(customMap).map(([key, val]) => ({
    key,
    label: attrNameByKey.get(key) ?? key,
    value: formatCustom(val, t),
  }));

  return (
    <ContactPanelFrame
      collapsed={collapsed}
      onToggleCollapse={onToggleCollapse}
    >
      <div className="space-y-5 pb-4">
        {/* Identity */}
        <div className="flex flex-col items-center text-center">
          <Avatar name={displayName} src={c.thumbnail} size="xl" />
          <p className="mt-3 max-w-full truncate text-base font-semibold text-fg">
            {displayName}
          </p>
          <div className="mt-1.5 flex flex-wrap items-center justify-center gap-1.5">
            {statusMeta ? (
              <span
                className={cn(
                  "rounded-pill px-2.5 py-0.5 text-xs font-medium",
                  statusMeta.className,
                )}
              >
                {t(statusMeta.label)}
              </span>
            ) : null}
            {c.blocked ? (
              <span className="rounded-pill border border-danger bg-surface-2 px-2 py-0.5 text-[10px] font-medium uppercase text-danger">
                {t("conversations.contact.blocked")}
              </span>
            ) : null}
          </div>
          <Link
            href={`/accounts/${accountId}/contacts/${c.id}`}
            className="mt-2 inline-flex items-center gap-1 text-xs text-info hover:underline"
          >
            {t("conversations.contact.fullProfile")}
            <ExternalLink className="h-3 w-3" aria-hidden />
          </Link>
        </div>

        {/* Lifecycle stage (F17); nothing while the account does not use stages */}
        <ContactStage
          accountId={accountId}
          contactId={c.id}
          conversationId={currentDisplayId}
        />

        {/* Handoff responsible for this chat (agente-ia 2a); admins only */}
        <ContactHandoff accountId={accountId} contactId={c.id} />

        {/* Opportunities (F11): open one for this conversation */}
        <ConversationOpportunities
          accountId={accountId}
          contact={c}
          conversationDisplayId={currentDisplayId}
        />

        {/* Contact methods */}
        <div className="space-y-3 border-t border-glass pt-4 text-sm">
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wide text-fg-muted">
              {t("common.email")}
            </p>
            {c.email ? (
              <a
                href={`mailto:${c.email}`}
                className="mt-0.5 block truncate text-fg hover:text-lit hover:underline"
              >
                {c.email}
              </a>
            ) : (
              <p className="mt-0.5 text-fg-muted">—</p>
            )}
            {c.email && emailVerified !== undefined ? (
              <p
                className={cn(
                  "mt-0.5 flex items-center gap-1 text-xs",
                  emailVerified ? "text-success" : "text-fg-muted",
                )}
              >
                {emailVerified ? (
                  <BadgeCheck className="h-3.5 w-3.5 shrink-0" aria-hidden />
                ) : null}
                {t(
                  emailVerified
                    ? "conversations.contact.emailVerified"
                    : "conversations.contact.emailUnverified",
                )}
              </p>
            ) : null}
          </div>
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wide text-fg-muted">
              {t("profile.phone")}
            </p>
            <p className="mt-0.5 truncate font-numeric tabular-nums text-fg">
              {c.phone_number || "—"}
            </p>
          </div>
        </div>

        {/* Custom attributes */}
        {customEntries.length > 0 ? (
          <div className="border-t border-glass pt-4">
            <h3 className="mb-2 text-[11px] font-medium uppercase tracking-wide text-fg-muted">
              {t("conversations.contact.customAttributes")}
            </h3>
            <dl className="space-y-2 text-xs">
              {customEntries.map((entry) => (
                <div key={entry.key}>
                  <dt className="text-fg-muted">{entry.label}</dt>
                  <dd className="mt-0.5 break-words font-medium text-fg">
                    {entry.value}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        ) : null}

        {/* Recent notes */}
        <div className="border-t border-glass pt-4">
          <h3 className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-fg-muted">
            {t("conversations.contact.recentNotes")}
          </h3>
          {notes.isLoading ? (
            <p className="text-xs text-fg-muted">{t("common.loading")}</p>
          ) : !notes.data?.length ? (
            <p className="text-xs text-fg-muted">{t("conversations.contact.noNotes")}</p>
          ) : (
            <ul className="space-y-1.5">
              {notes.data.slice(0, 3).map((n) => (
                <li
                  key={n.id}
                  className="rounded-md border border-glass bg-surface-2 p-2 text-xs"
                >
                  <p className="line-clamp-3 text-fg">{n.content}</p>
                  <p className="mt-0.5 text-fg-muted">
                    {n.user?.name ?? t("conversations.contact.system")}
                    {n.created_at ? ` · ${relativeTime(n.created_at, locale)}` : ""}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Other open conversations */}
        <OtherConversations
          accountId={accountId}
          contactId={c.id}
          currentDisplayId={currentDisplayId}
        />
      </div>
    </ContactPanelFrame>
  );
}

function OtherConversations({
  accountId,
  contactId,
  currentDisplayId,
}: {
  accountId: string;
  contactId: number;
  currentDisplayId: number;
}) {
  const t = useT();
  // Best-effort: the conversation list endpoint takes no contact filter
  // in the current backend port, so we reuse the open-conversations cache
  // already populated by the left-hand list without triggering extra fetches
  // when switching between conversations.
  const list = useConversations(
    accountId,
    { status: "open" },
    { refetchOnMount: false },
  );
  const all = list.data?.data?.payload ?? [];
  const others = all.filter(
    (c) =>
      c.meta?.sender?.id === contactId && c.id !== currentDisplayId,
  );

  if (others.length === 0) return null;

  return (
    <div className="border-t border-glass pt-4">
      <h3 className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-fg-muted">
        {t("conversations.contact.otherConversations")}
      </h3>
      <ul className="divide-y divide-glass rounded-md border border-glass bg-surface-2">
        {others.slice(0, 5).map((c) => (
          <li key={c.id}>
            <Link
              href={`/accounts/${accountId}/conversations/${c.id}`}
              className="flex items-center gap-2 px-2 py-1.5 text-xs hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-neon"
            >
              <MessageSquare
                className="h-3 w-3 shrink-0 text-fg-muted"
                aria-hidden
              />
              <span className="min-w-0 flex-1 truncate font-numeric text-fg">
                #{c.id}
              </span>
              <span className="shrink-0 text-fg-muted">{c.status}</span>
              <ChevronRight className="h-3 w-3 text-fg-muted" aria-hidden />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function formatCustom(value: unknown, t: Translate): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? t("actions.yes") : t("actions.no");
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}
