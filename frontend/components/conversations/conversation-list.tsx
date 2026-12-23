"use client";

import {
  ChevronRight,
  ChevronsRight,
  type LucideIcon,
  Megaphone,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { isVoiceCallMessage, useVoiceCallPreview } from "@/components/calls/voice-call-message";
import { pushErrorToast } from "@/components/shell/live-toasts";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Avatar } from "@/components/ui/avatar";
import { ErrorState } from "@/components/ui/error-state";
import { Listbox } from "@/components/ui/listbox";
import { useAgents, useLabels } from "@/lib/api/account";
import {
  type Conversation,
  type FilterCondition,
  useBulkAction,
  useConversations,
  type MessageSearchHit,
  useFilterConversations,
  useMessageSearch,
} from "@/lib/api/conversations";
import {
  type CustomView,
  useCreateCustomView,
  useCustomViews,
  useDeleteCustomView,
} from "@/lib/api/custom-views";
import { useInboxes } from "@/lib/api/inboxes";
import { shortDate } from "@/lib/time";
import { cn } from "@/lib/utils";

import { ChannelBadge, channelLabel } from "./channel-badge";
import { ConversationFilters } from "./conversation-filters";
import { Highlighted } from "./highlighted";
import { PanelLeftClose, useInboxPanels } from "./inbox-shell";
import { useLocale, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { animateRowIgnite } from "@/lib/motion/neon-motion";

const STATUS_PILLS = [
  { key: "open", label: "conversations.list.status.open" },
  { key: "resolved", label: "conversations.list.status.resolved" },
  { key: "pending", label: "conversations.list.status.pending" },
  { key: "all", label: "conversations.list.status.all" },
] as const;

const ASSIGNEE_TABS = [
  { key: undefined, label: "conversations.list.assignee.all", countKey: "all_count" },
  { key: "me", label: "conversations.list.assignee.mine", countKey: "mine_count" },
  { key: "unassigned", label: "conversations.list.assignee.unassigned", countKey: "unassigned_count" },
] as const;

const PER_PAGE = 25;

const SEARCH_DEBOUNCE_MS = 300;

export function ConversationList({ accountId }: { accountId: string }) {
  const t = useT();
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname() ?? "";
  const { listCollapsed, toggleListCollapsed } = useInboxPanels();

  // URL is the source of truth for the shareable list state, so refresh,
  // back/forward, and deep links all just work. Transient UI (selection, the
  // open filter panel) stays local; the advanced filter DSL is complex to
  // serialise so it stays local too (cleared on refresh).
  const status = searchParams.get("status") ?? "open";
  const assigneeType = searchParams.get("assignee") ?? undefined;
  const inboxParam = searchParams.get("inbox_id");
  const inboxId =
    inboxParam && Number.isFinite(Number(inboxParam))
      ? Number(inboxParam)
      : undefined;
  const channelType = searchParams.get("channel") ?? undefined;
  const unattended = searchParams.get("unattended") === "1";
  const page = Math.max(1, Number(searchParams.get("page")) || 1);
  const q = searchParams.get("q") ?? "";

  const activeMatch = /^\/accounts\/[^/]+\/conversations\/(\d+)(?:\/|$)/.exec(
    pathname,
  );
  const activeConversationId = activeMatch ? Number(activeMatch[1]) : null;
  const queryString = searchParams.toString();

  const setParams = useCallback(
    (updates: Record<string, string | null>, push = false) => {
      const sp = new URLSearchParams(searchParams.toString());
      for (const [k, v] of Object.entries(updates)) {
        if (v === null || v === "") sp.delete(k);
        else sp.set(k, v);
      }
      const qs = sp.toString();
      const url = qs ? `${pathname}?${qs}` : pathname;
      if (push) router.push(url, { scroll: false });
      else router.replace(url, { scroll: false });
    },
    [searchParams, pathname, router],
  );

  // What the search box shows. It is ours, not the URL's: each URL change is
  // a navigation, and letters typed while one runs were lost ("eze" → "ee").
  // The URL follows a moment after the typing stops.
  const [searchDraft, setSearchDraft] = useState(q);
  const pushedQ = useRef(q);
  useEffect(() => {
    // Back/forward or a link changed it: show that.
    if (q !== pushedQ.current) {
      pushedQ.current = q;
      setSearchDraft(q);
    }
  }, [q]);
  useEffect(() => {
    if (searchDraft === pushedQ.current) return;
    const id = window.setTimeout(() => {
      pushedQ.current = searchDraft;
      setParams({ q: searchDraft || null, page: null });
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(id);
  }, [searchDraft, setParams]);

  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [filters, setFilters] = useState<FilterCondition[]>([]);
  const [filterMatch, setFilterMatch] = useState<"AND" | "OR">("AND");
  const [showFilters, setShowFilters] = useState(false);

  const trimmed = q.trim();
  const searching = trimmed.length > 0;
  // Search wins over filters when both are set, so the index, search, and
  // filter modes stay mutually exclusive.
  const filtering = !searching && filters.length > 0;

  const indexQ = useConversations(accountId, {
    status,
    assigneeType,
    inboxId,
    channelType,
    unattended,
    page,
  });
  // F8: search answers with messages — the line, not the conversation.
  const searchQ = useMessageSearch(accountId, trimmed, page);
  const hits = searchQ.data?.payload ?? [];
  const filterQ = useFilterConversations(
    accountId,
    filtering ? filters : [],
    page,
  );
  const active = searching ? searchQ : filtering ? filterQ : indexQ;

  const items: Conversation[] = useMemo(
    () =>
      searching
        ? []
        : filtering
          ? (filterQ.data?.payload ?? [])
          : (indexQ.data?.data.payload ?? []),
    [searching, filtering, filterQ.data?.payload, indexQ.data?.data.payload],
  );

  // Flash newly arrived realtime rows once with the Ignition Rule cobalt glow
  // without lighting up the initial fetch or filter changes.
  const listRef = useRef<HTMLUListElement>(null);
  const seenConvIdsRef = useRef<Set<number> | null>(null);
  const listFilterKeyRef = useRef<string>("");
  const listFilterKey = `${accountId}|${status}|${assigneeType ?? ""}|${inboxId ?? ""}|${channelType ?? ""}|${unattended}|${page}|${filtering ? JSON.stringify(filters) : ""}`;

  useEffect(() => {
    if (listFilterKeyRef.current !== listFilterKey) {
      listFilterKeyRef.current = listFilterKey;
      seenConvIdsRef.current = null;
    }
    if (active.isLoading || searching) return;
    if (seenConvIdsRef.current === null) {
      seenConvIdsRef.current = new Set(items.map((c) => c.id));
      return;
    }
    const cleanups: (() => void)[] = [];
    for (const c of items) {
      if (!seenConvIdsRef.current.has(c.id)) {
        seenConvIdsRef.current.add(c.id);
        const rowEl = listRef.current?.querySelector<HTMLElement>(
          `[data-conversation-row="${c.id}"]`,
        );
        if (rowEl) cleanups.push(animateRowIgnite(rowEl));
      }
    }
    return () => {
      for (const cancel of cleanups) cancel();
    };
  }, [items, active.isLoading, searching, listFilterKey]);

  const meta = searching
    ? undefined // message hits have no per-assignee counts
    : filtering
      ? filterQ.data?.meta
      : indexQ.data?.data.meta;

  const bulk = useBulkAction(accountId);
  const views = useCustomViews(accountId, "conversation");
  const createView = useCreateCustomView(accountId);
  const deleteView = useDeleteCustomView(accountId);
  const confirm = useConfirm();
  const agents = useAgents(accountId);
  const labels = useLabels(accountId);
  const inboxes = useInboxes(accountId);

  // One option per channel the account has, by its label: SMS and Twilio
  // SMS read the same, so they share an option (and filter together).
  const channelOptions = useMemo(() => {
    const byLabel = new Map<string, string[]>();
    for (const inbox of inboxes.data ?? []) {
      const label = channelLabel(inbox.channel_type) ?? inbox.channel_type;
      const types = byLabel.get(label) ?? [];
      if (!types.includes(inbox.channel_type)) types.push(inbox.channel_type);
      byLabel.set(label, types);
    }
    return [...byLabel]
      .map(([label, types]) => ({ label, value: types.join(",") }))
      .sort((x, y) => x.label.localeCompare(y.label));
  }, [inboxes.data]);
  const channelInboxes = (inboxes.data ?? []).filter(
    (inbox) =>
      !channelType || channelType.split(",").includes(inbox.channel_type),
  );

  function clearSelected() {
    setSelected(new Set());
  }
  function toggleSelected(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }
  /** Apply it to the selected ones, and say it when it failed or when the
   *  server left some out (no longer there, or not the agent's to see). */
  async function runBulk(change: Omit<Parameters<typeof bulk.mutateAsync>[0], "ids">) {
    const ids = [...selected];
    if (ids.length === 0) return;
    const names = new Map(items.map((c) => [c.id, c.meta?.sender?.name]));
    try {
      const { payload } = await bulk.mutateAsync({ ids, ...change });
      clearSelected();
      const missed = ids.filter((id) => !payload.updated.includes(id));
      if (missed.length === 0) return;
      pushErrorToast(
        t("conversations.failed.partial", {
          done: ids.length - missed.length,
          total: ids.length,
        }),
        t("conversations.failed.partialHint", {
          names: missed
            .map((id) => names.get(id) ?? t("conversations.failed.fallback", { id }))
            .join(", "),
        }),
      );
    } catch {
      // The selection stays, to try again.
      pushErrorToast(
        t("conversations.failed.bulk"),
        t("conversations.failed.bulkHint"),
      );
    }
  }
  const bulkStatus = (status: string) => runBulk({ fields: { status } });
  const bulkAssign = (assigneeId: number | null) =>
    runBulk({ fields: { assignee_id: assigneeId } });
  const bulkAddLabel = (title: string) => runBulk({ labels: { add: [title] } });
  function applyFilters(conds: FilterCondition[], match: "AND" | "OR") {
    setFilters(conds);
    setFilterMatch(match);
    setShowFilters(false);
    setParams({ q: null, page: null }); // filters and search are exclusive
    clearSelected();
  }
  function clearFilters() {
    setFilters([]);
    setShowFilters(false);
    setParams({ page: null });
    clearSelected();
  }
  async function saveView(
    name: string,
    conds: FilterCondition[],
    match: "AND" | "OR",
  ) {
    await createView.mutateAsync({ name, query: { payload: conds } });
    applyFilters(conds, match);
  }
  function applyView(view: CustomView) {
    const conds = view.query?.payload ?? [];
    if (conds.length === 0) return;
    const match = conds[0]?.query_operator === "OR" ? "OR" : "AND";
    applyFilters(conds, match);
  }

  async function removeView(view: CustomView) {
    if (!(await confirm(t("conversations.list.deleteViewConfirm", { name: view.name }))))
      return;
    try {
      await deleteView.mutateAsync(view.id);
    } catch {
      pushErrorToast(t("actions.deleteFailed"), view.name);
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
      {/* Assignee tabs with counts */}
      <div className="flex shrink-0 items-center gap-4 border-b border-glass px-3">
        {ASSIGNEE_TABS.map((tab) => {
          const isActive = assigneeType === tab.key;
          const count = meta?.[tab.countKey];
          return (
            <button
              key={tab.label}
              type="button"
              aria-pressed={isActive}
              onClick={() => {
                setParams({ assignee: tab.key ?? null, page: null }, true);
                clearSelected();
              }}
              className={cn(
                "inline-flex items-center gap-1.5 border-b-2 py-2.5 text-xs font-medium transition-colors",
                "focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-neon",
                isActive
                  ? "border-neon text-lit"
                  : "border-transparent text-fg-muted hover:text-fg",
              )}
            >
              <span>{t(tab.label)}</span>
              {typeof count === "number" ? (
                <span className="font-numeric text-[11px] tabular-nums text-fg-muted">
                  {count}
                </span>
              ) : null}
            </button>
          );
        })}
        {!listCollapsed ? (
          <button
            type="button"
            onClick={toggleListCollapsed}
            aria-expanded={!listCollapsed}
            aria-label={t("conversations.list.collapse")}
            title={t("conversations.list.collapse")}
            className="ml-auto hidden h-8 w-8 items-center justify-center rounded-control text-fg-muted transition-colors hover:bg-hover-glass hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon lg:inline-flex"
          >
            <PanelLeftClose className="h-5 w-5" aria-hidden />
          </button>
        ) : null}
      </div>

      {/* Search, status pills, inbox selector, and active toolbars */}
      <div className="shrink-0 space-y-2 border-b border-glass p-2.5">
        <div className="flex gap-1.5">
          <div className="relative min-w-0 flex-1">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-fg-muted"
              aria-hidden
            />
            <input
              type="search"
              name="conversation-search"
              autoComplete="off"
              aria-label={t("conversations.list.searchLabel")}
              value={searchDraft}
              onChange={(e) => {
                const v = e.target.value;
                setSearchDraft(v);
                clearSelected();
                if (v.trim()) setFilters([]); // search and filters are exclusive
              }}
              placeholder={t("conversations.list.searchPlaceholder")}
              className="glass-field h-9 w-full rounded-control border border-glass bg-field pl-8 pr-8 text-xs text-fg placeholder:text-fg-muted"
            />
            {searchDraft ? (
              <button
                type="button"
                aria-label={t("conversations.list.clearSearch")}
                onClick={() => {
                  pushedQ.current = "";
                  setSearchDraft("");
                  setParams({ q: null, page: null });
                  clearSelected();
                }}
                className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
              >
                <X className="h-3.5 w-3.5" aria-hidden />
              </button>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => setShowFilters((s) => !s)}
            aria-pressed={showFilters}
            aria-label={t("conversations.list.filters")}
            title={t("conversations.list.advancedFilters")}
            className={cn(
              "inline-flex h-9 shrink-0 items-center gap-1 rounded-control border border-glass px-2.5 text-xs font-medium transition-colors",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
              showFilters || filtering
                ? "bg-focused text-lit"
                : "bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
            )}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden />
            {filters.length > 0 ? (
              <span className="rounded-pill bg-neon px-1.5 font-numeric text-[10px] font-semibold tabular-nums text-white">
                {filters.length}
              </span>
            ) : null}
          </button>
        </div>

        {/* Status pills: on a phone, one line that slides sideways */}
        <div className="flex gap-1 max-sm:-mx-2.5 max-sm:overflow-x-auto max-sm:px-2.5 max-sm:[scrollbar-width:none] max-sm:[&::-webkit-scrollbar]:hidden sm:flex-wrap">
          {STATUS_PILLS.map((pill) => {
            const isActive =
              !searching && !filtering && !unattended && status === pill.key;
            return (
              <button
                key={pill.key}
                type="button"
                aria-pressed={isActive}
                onClick={() => {
                  setParams(
                    {
                      status: pill.key === "open" ? null : pill.key,
                      unattended: null,
                      page: null,
                    },
                    true,
                  );
                  clearSelected();
                }}
                className={cn(
                  "shrink-0 rounded-pill border px-2.5 py-0.5 text-xs font-medium transition-colors max-sm:min-h-8",
                  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
                  isActive
                    ? "border-neon bg-focused text-lit"
                    : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
                )}
              >
                {t(pill.label)}
              </button>
            );
          })}
          {/* Only while on: the overview's «Sin atender» card turns it on. */}
          {unattended ? (
            <button
              type="button"
              aria-pressed={!searching && !filtering}
              onClick={() => {
                setParams({ unattended: null, page: null }, true);
                clearSelected();
              }}
              className={cn(
                "inline-flex shrink-0 items-center gap-1 rounded-pill border py-0.5 pl-2.5 pr-1.5 text-xs font-medium transition-colors",
                "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
                !searching && !filtering
                  ? "border-neon bg-focused text-lit"
                  : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
              )}
            >
              {t("overview.live.unattended")}
              <X className="h-3 w-3" aria-hidden />
            </button>
          ) : null}
        </div>

        {/* Channel and inbox selectors on one compact row so the first chats
            sit higher in the 320px rail: picking a channel narrows the
            inboxes to that channel's and starts over from all of them.
            On a phone they wait behind the filters button, unless in use. */}
        <div
          data-testid="conversation-filter-selects"
          className={cn(
            "grid grid-cols-2 gap-1.5",
            !showFilters && !channelType && inboxId == null && "max-sm:hidden",
          )}
        >
          <Listbox
            size="sm"
            className="w-full min-w-0"
            aria-label={t("conversations.filters.attr.channel")}
            value={channelType ?? ""}
            onChange={(v) => {
              setParams({ channel: v || null, inbox_id: null, page: null }, true);
              clearSelected();
            }}
            options={[
              { value: "", label: t("conversations.list.allChannels") },
              ...channelOptions.map((option) => ({ value: option.value, label: option.label })),
            ]}
          />
          <Listbox
            size="sm"
            align="end"
            className="w-full min-w-0"
            aria-label={t("conversations.list.inboxLabel")}
            value={inboxId != null ? String(inboxId) : ""}
            onChange={(v) => {
              setParams({ inbox_id: v || null, page: null }, true);
              clearSelected();
            }}
            options={[
              { value: "", label: t("conversations.list.allInboxes") },
              ...channelInboxes.map((inbox) => ({ value: String(inbox.id), label: inbox.name })),
            ]}
          />
        </div>

        {!searching &&
        !showFilters &&
        selected.size === 0 &&
        (views.data?.length ?? 0) > 0 ? (
          <div className="flex items-center gap-1.5 pt-0.5 max-sm:-mx-2.5 max-sm:overflow-x-auto max-sm:px-2.5 max-sm:[scrollbar-width:none] max-sm:[&::-webkit-scrollbar]:hidden sm:flex-wrap">
            <span className="shrink-0 text-[11px] font-medium text-fg-muted">
              {t("conversations.list.views")}
            </span>
            {views.data!.map((v) => (
              <span
                key={v.id}
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-pill border border-glass bg-field py-0.5 pl-2.5 pr-1 text-xs"
              >
                <button
                  type="button"
                  onClick={() => applyView(v)}
                  className="font-medium text-fg hover:text-lit"
                >
                  {v.name}
                </button>
                <button
                  type="button"
                  onClick={() => void removeView(v)}
                  aria-label={t("conversations.list.deleteView", { name: v.name })}
                  className="rounded-pill p-0.5 text-fg-muted hover:bg-hover-glass hover:text-danger"
                >
                  <X className="h-3 w-3" aria-hidden />
                </button>
              </span>
            ))}
          </div>
        ) : null}

        {selected.size > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5 rounded-md border border-glass bg-surface-2 p-2">
            <span className="font-numeric text-xs font-medium tabular-nums text-fg">
              {t(
                selected.size === 1
                  ? "conversations.list.selectedOne"
                  : "conversations.list.selectedMany",
                { count: selected.size },
              )}
            </span>
            <button
              type="button"
              onClick={clearSelected}
              aria-label={t("conversations.list.cancelSelection")}
              className="ml-auto rounded-md p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
            >
              <X className="h-3.5 w-3.5" aria-hidden />
            </button>
            <div className="flex w-full flex-wrap items-center gap-1.5">
              <FilterButton
                active={false}
                disabled={bulk.isPending}
                onClick={() => bulkStatus("resolved")}
              >
                {t("conversations.list.resolve")}
              </FilterButton>
              <FilterButton
                active={false}
                disabled={bulk.isPending}
                onClick={() => bulkStatus("open")}
              >
                {t("conversations.list.reopen")}
              </FilterButton>
              <FilterButton
                active={false}
                disabled={bulk.isPending}
                onClick={() => bulkStatus("pending")}
              >
                {t("conversations.status.pending")}
              </FilterButton>
              <Listbox
                size="sm"
                aria-label={t("conversations.list.assignTo")}
                value=""
                placeholder={t("conversations.list.assignToPlaceholder")}
                disabled={bulk.isPending}
                onChange={(v) => {
                  if (v) void bulkAssign(v === "none" ? null : Number(v));
                }}
                options={[
                  { value: "none", label: t("conversations.actions.unassigned") },
                  ...(agents.data ?? []).map((a) => ({ value: String(a.id), label: a.name })),
                ]}
              />
              {(labels.data?.length ?? 0) > 0 ? (
                <Listbox
                  size="sm"
                  aria-label={t("conversations.list.tag")}
                  value=""
                  placeholder={t("conversations.list.tagPlaceholder")}
                  disabled={bulk.isPending}
                  onChange={(v) => {
                    if (v) void bulkAddLabel(v);
                  }}
                  options={labels.data!.map((l) => ({ value: l.title, label: l.title }))}
                />
              ) : null}
            </div>
          </div>
        ) : showFilters ? (
          <ConversationFilters
            accountId={accountId}
            initial={filters}
            initialMatch={filterMatch}
            onApply={applyFilters}
            onClear={clearFilters}
            onCancel={() => setShowFilters(false)}
            onSaveView={saveView}
          />
        ) : searching ? (
          <p className="text-xs text-fg-muted">
            {t("conversations.list.resultsFor")}{" "}
            <span className="font-medium text-fg">“{trimmed}”</span>
          </p>
        ) : filtering ? (
          <div className="flex flex-wrap items-center gap-2 rounded-md border border-glass bg-surface-2 px-2.5 py-1.5 text-xs">
            <span className="font-medium text-fg">
              {t(
                filters.length === 1
                  ? "conversations.list.activeFiltersOne"
                  : "conversations.list.activeFiltersMany",
                { count: filters.length },
              )}
            </span>
            <button
              type="button"
              onClick={() => setShowFilters(true)}
              className="ml-auto rounded-md px-1.5 py-0.5 font-medium text-fg-muted hover:text-fg"
            >
              {t("actions.edit")}
            </button>
            <button
              type="button"
              onClick={clearFilters}
              className="rounded-md px-1.5 py-0.5 font-medium text-fg-muted hover:text-fg"
            >
              {t("actions.clear")}
            </button>
          </div>
        ) : null}
      </div>

      {/* Scrollable list */}
      <div className="min-h-0 flex-1 overflow-y-auto">
        {active.isLoading ? (
          <p className="p-6 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : active.isError ? (
          <ErrorState
            bare
            className="items-center p-6 text-center"
            message={t("conversations.list.loadFailed")}
          />
        ) : searching ? (
          hits.length === 0 ? (
            <p className="p-6 text-center text-sm text-fg-muted">
              {t("conversations.list.noResults", { query: trimmed })}
            </p>
          ) : (
            <ul className="divide-y divide-glass">
              {hits.map((hit) => (
                <MessageHitRow
                  key={hit.message_id}
                  accountId={accountId}
                  hit={hit}
                  queryString={queryString}
                  active={activeConversationId === hit.conversation_id}
                />
              ))}
            </ul>
          )
        ) : items.length === 0 ? (
          <p className="p-6 text-center text-sm text-fg-muted">
            {filtering
                ? t("conversations.list.noMatches")
                : t("conversations.list.emptyFilter")}
          </p>
        ) : (
          <ul ref={listRef} className="divide-y divide-glass">
            {items.map((c) => (
              <ConversationRow
                key={c.id}
                accountId={accountId}
                conv={c}
                active={activeConversationId === c.id}
                queryString={queryString}
                selected={selected.has(c.id)}
                onToggle={() => toggleSelected(c.id)}
              />
            ))}
          </ul>
        )}
      </div>

      {/* Compact pagination */}
      {page > 1 ||
      (searching ? searchQ.data?.meta.has_more : items.length >= PER_PAGE) ? (
        <div className="flex shrink-0 items-center justify-between border-t border-glass px-3 py-2">
          <FilterButton
            active={false}
            disabled={page <= 1}
            onClick={() => {
              setParams({ page: page <= 2 ? null : String(page - 1) }, true);
              clearSelected();
            }}
          >
            {t("actions.previous")}
          </FilterButton>
          <span className="font-numeric text-xs tabular-nums text-fg-muted">
            {t("actions.page", { n: page })}
          </span>
          <FilterButton
            active={false}
            disabled={
              searching ? !searchQ.data?.meta.has_more : items.length < PER_PAGE
            }
            onClick={() => {
              setParams({ page: String(page + 1) }, true);
              clearSelected();
            }}
          >
            {t("actions.next")}
          </FilterButton>
        </div>
      ) : null}
    </div>
  );
}

function FilterButton({
  active,
  disabled,
  onClick,
  children,
}: {
  active: boolean;
  disabled?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={active}
      className={cn(
        "rounded-control px-2.5 py-1 text-xs font-medium transition-colors",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
        "disabled:opacity-40",
        active
          ? "border border-neon bg-focused text-lit"
          : "border border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
      )}
    >
      {children}
    </button>
  );
}

// The conversation's priority, as an arrow before the date (the director
// sorts chats for the team): its color says how much it matters, and
// Urgente gets a double one. Nothing when it has none.
const PRIORITY_MARKS: Record<string, { Icon: LucideIcon; className: string; label: MessageKey }> = {
  urgent: { Icon: ChevronsRight, className: "text-danger", label: "conversations.priority.urgent" },
  high: { Icon: ChevronRight, className: "text-warning", label: "conversations.priority.high" },
  medium: { Icon: ChevronRight, className: "text-fg", label: "conversations.priority.medium" },
  low: { Icon: ChevronRight, className: "text-fg-muted", label: "conversations.priority.low" },
};

function PriorityMark({ priority }: { priority: string | null }) {
  const t = useT();
  const mark = priority ? PRIORITY_MARKS[priority] : undefined;
  if (!mark) return null;
  const label = t("conversations.list.priority", { level: t(mark.label) });
  return (
    <mark.Icon className={cn("h-4 w-4 shrink-0", mark.className)} strokeWidth={2.5} aria-label={label}>
      <title>{label}</title>
    </mark.Icon>
  );
}

function ConversationRow({
  accountId,
  conv,
  active,
  queryString,
  selected,
  onToggle,
}: {
  accountId: string;
  conv: Conversation;
  active: boolean;
  queryString: string;
  selected: boolean;
  onToggle: () => void;
}) {
  const locale = useLocale();
  const t = useT();
  const name =
    conv.meta?.sender?.name ??
    t("conversations.list.fallbackName", { id: conv.id });
  const callPreview = useVoiceCallPreview();
  const lastMessage =
    conv.last_non_activity_message ?? conv.messages?.[conv.messages.length - 1];
  const last =
    lastMessage && isVoiceCallMessage(lastMessage)
      ? callPreview(lastMessage)
      : (lastMessage?.content ?? "");
  const unread = conv.unread_count > 0;
  const baseHref = `/accounts/${accountId}/conversations/${conv.id}`;
  const href = queryString ? `${baseHref}?${queryString}` : baseHref;

  return (
    <li
      data-conversation-row={conv.id}
      className={cn(
        "group flex items-center transition-colors",
        active ? "bg-focused" : "hover:bg-hover-glass",
      )}
    >
      <label className="flex shrink-0 cursor-pointer items-center py-3 pl-2.5 pr-1">
        <input
          type="checkbox"
          checked={selected}
          onChange={onToggle}
          aria-label={t("conversations.list.select", { name })}
          className={cn(
            "h-3.5 w-3.5 rounded-sm border-glass accent-neon max-sm:h-5 max-sm:w-5 transition-opacity focus-visible:opacity-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon",
            selected ? "opacity-100" : "opacity-40 group-hover:opacity-100",
          )}
        />
      </label>
      <Link
        href={href}
        aria-current={active ? "page" : undefined}
        className="flex min-w-0 flex-1 items-center gap-2.5 py-2.5 pr-3 focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-neon"
      >
        <Avatar name={name} src={conv.meta?.sender?.thumbnail} size="sm" />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            {/* Before the name, so the column reads as one scannable strip
                of origins rather than an icon floating at a different x on
                every row. */}
            <ChannelBadge channel={conv.meta?.channel} />
            <span
              className={cn(
                "min-w-0 flex-1 truncate text-sm",
                active ? "text-lit" : "text-fg",
                unread ? "font-semibold" : "font-medium",
              )}
            >
              {name}
            </span>
            {conv.ad_referral ? (
              // Origin marker: lets you scan the column for the conversations
              // an ad paid for. The headline rides in the tooltip so the row
              // stays two lines.
              <Megaphone
                className="h-3.5 w-3.5 shrink-0 text-neon"
                aria-label={t("conversations.list.cameFrom", {
                  source:
                    conv.ad_referral.headline ?? t("conversations.list.anAd"),
                })}
              >
                <title>
                  {t("conversations.list.cameFrom", {
                    source:
                      conv.ad_referral.headline ?? t("conversations.list.anAd"),
                  })}
                </title>
              </Megaphone>
            ) : null}
            <PriorityMark priority={conv.priority} />
            <span className="shrink-0 font-numeric text-[11px] tabular-nums text-fg-muted">
              {shortDate(conv.last_activity_at || conv.timestamp, locale)}
            </span>
          </div>
          <div className="mt-0.5 flex items-center gap-2">
            <p
              className={cn(
                "min-w-0 flex-1 truncate text-xs",
                unread ? "text-fg" : "text-fg-muted",
              )}
            >
              {last || "—"}
            </p>
            {unread ? (
              <span className="shrink-0 rounded-pill bg-neon px-1.5 py-0.5 font-numeric text-[10px] font-semibold leading-none tabular-nums text-white">
                {conv.unread_count}
              </span>
            ) : null}
          </div>
        </div>
      </Link>
    </li>
  );
}

/** One search hit: the matching line with the words marked, who and when.
 *  Opens the conversation *at* the message (`?message=`), keeping the list's
 *  own query so the results stay on the left. */
function MessageHitRow({
  accountId,
  hit,
  queryString,
  active,
}: {
  accountId: string;
  hit: MessageSearchHit;
  queryString: string;
  active: boolean;
}) {
  const locale = useLocale();
  const t = useT();
  const sp = new URLSearchParams(queryString);
  sp.set("message", String(hit.message_id));
  const name =
    hit.contact.name ??
    t("conversations.list.fallbackName", { id: hit.conversation_id });

  return (
    <li className={cn(active && "bg-hover-glass")}>
      <Link
        href={`/accounts/${accountId}/conversations/${hit.conversation_id}?${sp}`}
        aria-current={active ? "page" : undefined}
        className="block px-3 py-2.5 focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-neon"
      >
        <div className="flex items-center gap-1.5 text-xs">
          <span className="truncate font-medium text-fg">{name}</span>
          <span className="truncate text-fg-muted">· {hit.inbox.name}</span>
          {hit.created_at ? (
            <span className="ml-auto shrink-0 font-numeric tabular-nums text-fg-muted">
              {shortDate(hit.created_at, locale)}
            </span>
          ) : null}
        </div>
        {hit.private || hit.match === "meaning" || hit.in_audio || hit.in_image ? (
          <div className="mt-1 flex gap-1">
            {hit.match === "meaning" ? (
              // Found by what it is about, with none of the words typed —
              // without the label it reads like a wrong result.
              <span className="rounded-pill bg-primary/15 px-1.5 py-0.5 text-[10px] text-fg">
                {t("conversations.list.related")}
              </span>
            ) : null}
            {hit.private ? (
              <span className="rounded-pill bg-surface-2 px-1.5 py-0.5 text-[10px] text-fg-muted">
                {t("conversations.list.privateNote")}
              </span>
            ) : null}
            {hit.in_audio ? (
              // The words are in what a voice note says, not in any text.
              <span className="rounded-pill bg-surface-2 px-1.5 py-0.5 text-[10px] text-fg-muted">
                {t("conversations.list.voiceNote")}
              </span>
            ) : null}
            {hit.in_image ? (
              // The words are in a picture: a screenshot, a receipt.
              <span className="rounded-pill bg-surface-2 px-1.5 py-0.5 text-[10px] text-fg-muted">
                {t("conversations.list.inImage")}
              </span>
            ) : null}
          </div>
        ) : null}
        <p className="mt-0.5 line-clamp-3 text-sm text-fg-muted">
          <Highlighted text={hit.snippet} spans={hit.highlights} />
        </p>
      </Link>
    </li>
  );
}
