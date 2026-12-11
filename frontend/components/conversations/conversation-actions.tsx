"use client";

import { Plus, Tag } from "lucide-react";
import { useRef, useState } from "react";

import { Listbox } from "@/components/ui/listbox";
import { useAgents, useLabels } from "@/lib/api/account";
import {
  type Priority,
  type ThreadControl,
  useAssignableBots,
  useAssignAgent,
  useAssignBot,
  useAssignTeam,
  useSetLabels,
  useThreadControl,
  useTogglePriority,
} from "@/lib/api/conversations";
import { useExecuteMacro, useMacros } from "@/lib/api/macros";
import { useTeams } from "@/lib/api/teams";
import { useDismissOnOutsideAndEscape } from "@/lib/hooks/use-dismiss";
import { cn } from "@/lib/utils";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

const PRIORITIES: Priority[] = ["none", "low", "medium", "high", "urgent"];
const PRIORITY_LABEL: Record<Priority, MessageKey> = {
  none: "conversations.priority.none",
  low: "conversations.priority.low",
  medium: "conversations.priority.medium",
  high: "conversations.priority.high",
  urgent: "conversations.priority.urgent",
};

/**
 * Compact actions bar for a conversation: assignee, team, "+ Etiqueta",
 * priority, and macros. Reads current values from the loaded conversation;
 * each control fires its mutation (which invalidates the conversation cache).
 */
export function ConversationActions({
  accountId,
  displayId,
  priority,
  assigneeId,
  assigneeType = null,
  threadControl = null,
  teamId = null,
  labels,
}: {
  accountId: string;
  displayId: number;
  priority: string | null;
  assigneeId: number | null;
  /** ``AgentBot`` when AloStudio's AI holds the conversation. */
  assigneeType?: string | null;
  /** Set on WhatsApp numbers answered by Meta's agent. */
  threadControl?: ThreadControl | null;
  teamId?: number | null;
  labels: string[];
}) {
  const t = useT();
  const agents = useAgents(accountId);
  const bots = useAssignableBots(accountId, displayId);
  const assignBot = useAssignBot(accountId, displayId);
  const metaControl = useThreadControl(accountId, displayId);
  const teams = useTeams(accountId);
  const accountLabels = useLabels(accountId);
  const setPriority = useTogglePriority(accountId, displayId);
  const assign = useAssignAgent(accountId, displayId);
  const assignTeam = useAssignTeam(accountId, displayId);
  const setLabels = useSetLabels(accountId, displayId);
  const macros = useMacros(accountId);
  const execMacro = useExecuteMacro(accountId);

  const [labelMenuOpen, setLabelMenuOpen] = useState(false);
  const labelWrapRef = useRef<HTMLDivElement>(null);

  useDismissOnOutsideAndEscape(labelWrapRef, labelMenuOpen, () =>
    setLabelMenuOpen(false),
  );

  // Who has it: a person, AloStudio's AI («bot:<id>»), Meta's agent
  // («meta», only on its numbers) or nobody.
  const heldByBot = assigneeType === "AgentBot" && assigneeId != null;
  const assigneeValue = heldByBot
    ? `bot:${assigneeId}`
    : assigneeId != null
      ? String(assigneeId)
      : threadControl?.owner === "ai_agent"
        ? "meta"
        : "";
  const botOptions = (bots.data ?? []).map((b) => ({
    value: `bot:${b.id}`,
    label: t("conversations.actions.aiBot", { name: b.name }),
  }));
  if (heldByBot && !botOptions.some((o) => o.value === assigneeValue)) {
    botOptions.push({ value: assigneeValue, label: t("conversations.actions.aiAgent") });
  }
  const assignError = assignBot.error ?? metaControl.error;
  const assigning = assign.isPending || assignBot.isPending || metaControl.isPending;

  function pickAssignee(value: string) {
    if (value.startsWith("bot:")) {
      assignBot.mutate(Number(value.slice(4)));
    } else if (value === "meta") {
      // Meta answers it now: the person who had it lets go.
      metaControl.mutate("release", {
        onSuccess: () => {
          if (assigneeId != null && !heldByBot) assign.mutate(null);
        },
      });
    } else {
      assign.mutate(value ? Number(value) : null);
    }
  }

  const current = new Set(labels);
  const teamList = teams.data ?? [];

  function toggleLabel(title: string) {
    const next = new Set(current);
    if (next.has(title)) next.delete(title);
    else next.add(title);
    setLabels.mutate([...next]);
  }

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-glass px-4 py-2">
      <div className="flex items-center gap-1.5 text-xs text-fg-muted">
        <span aria-hidden>{t("conversations.actions.assigned")}</span>
        <Listbox
          size="sm"
          value={assigneeValue}
          onChange={pickAssignee}
          disabled={assigning || agents.isLoading}
          aria-label={t("conversations.actions.assignAgent")}
          options={[
            { value: "", label: t("conversations.actions.unassigned") },
            // Bots first: the team list can be long.
            ...botOptions,
            ...(threadControl
              ? [{ value: "meta", label: t("conversations.actions.metaAgent") }]
              : []),
            ...(agents.data ?? []).map((a) => ({ value: String(a.id), label: a.name })),
          ]}
        />
        {assignError ? (
          <span role="alert" className="text-danger">
            {assignError.message}
          </span>
        ) : null}
      </div>

      <div className="flex items-center gap-1.5 text-xs text-fg-muted">
        <span aria-hidden>{t("conversations.actions.team")}</span>
        <Listbox
          size="sm"
          value={teamId != null ? String(teamId) : ""}
          onChange={(v) => assignTeam.mutate(v ? Number(v) : null)}
          disabled={assignTeam.isPending || teams.isLoading}
          aria-label={t("conversations.actions.team")}
          options={[
            {
              value: "",
              label:
                teamList.length === 0
                  ? t("conversations.actions.noTeams")
                  : t("conversations.actions.noTeam"),
            },
            ...teamList.map((team) => ({ value: String(team.id), label: team.name })),
          ]}
        />
      </div>

      {/* Active labels + "+ Etiqueta" picker */}
      <div ref={labelWrapRef} className="relative flex flex-wrap items-center gap-1.5">
        {labels.map((title) => (
          <button
            key={title}
            type="button"
            onClick={() => toggleLabel(title)}
            disabled={setLabels.isPending}
            title={t("conversations.actions.removeLabel")}
            className="inline-flex items-center gap-1 rounded-pill border border-neon bg-focused px-2.5 py-0.5 text-xs font-medium text-lit transition-colors hover:bg-hover-glass"
          >
            <Tag className="h-3 w-3" aria-hidden />
            {title}
          </button>
        ))}
        <button
          type="button"
          aria-expanded={labelMenuOpen}
          onClick={() => setLabelMenuOpen((o) => !o)}
          className="inline-flex items-center gap-1 rounded-pill border border-glass bg-field px-2.5 py-1 text-xs font-medium text-fg-muted transition-colors hover:bg-hover-glass hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon"
        >
          <Plus className="h-3 w-3" aria-hidden />
          {t("conversations.actions.label")}
        </button>

        {labelMenuOpen ? (
          <div
            role="menu"
            aria-label={t("conversations.actions.availableLabels")}
            className="absolute left-0 top-full z-20 mt-1 min-w-[11rem] rounded-md border border-glass bg-surface-2 p-1.5 shadow-menu"
          >
            {!accountLabels.data?.length ? (
              <p className="px-2 py-1.5 text-xs text-fg-muted">
                {t("conversations.actions.noLabels")}
              </p>
            ) : (
              <ul className="max-h-48 overflow-y-auto">
                {accountLabels.data.map((l) => {
                  const on = current.has(l.title);
                  return (
                    <li key={l.id}>
                      <button
                        type="button"
                        role="menuitemcheckbox"
                        aria-checked={on}
                        disabled={setLabels.isPending}
                        onClick={() => toggleLabel(l.title)}
                        className={cn(
                          "flex w-full items-center justify-between gap-2 rounded-sm px-2.5 py-1.5 text-left text-xs transition-colors",
                          on
                            ? "bg-focused font-medium text-lit"
                            : "text-fg hover:bg-hover-glass",
                        )}
                      >
                        <span className="truncate">{l.title}</span>
                        {on ? <span aria-hidden>✓</span> : null}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        ) : null}
      </div>

      <div className="ml-auto flex items-center gap-1.5 text-xs text-fg-muted">
        <span aria-hidden>{t("conversations.actions.priority")}</span>
        <Listbox
          size="sm"
          align="end"
          value={(priority as Priority) ?? "none"}
          onChange={(v) => setPriority.mutate(v as Priority)}
          disabled={setPriority.isPending}
          aria-label={t("conversations.actions.priority")}
          options={PRIORITIES.map((p) => ({ value: p, label: t(PRIORITY_LABEL[p]) }))}
        />
      </div>

      {macros.data?.length ? (
        <div className="flex items-center gap-1.5 text-xs text-fg-muted">
          <span aria-hidden>{t("conversations.actions.macro")}</span>
          <Listbox
            size="sm"
            align="end"
            value=""
            placeholder={t("conversations.actions.runMacroPlaceholder")}
            onChange={(v) => {
              const id = Number(v);
              if (id) execMacro.mutate({ id, conversation_ids: [displayId] });
            }}
            disabled={execMacro.isPending}
            aria-label={t("conversations.actions.runMacro")}
            options={macros.data.map((m) => ({ value: String(m.id), label: m.name }))}
          />
        </div>
      ) : null}
    </div>
  );
}
