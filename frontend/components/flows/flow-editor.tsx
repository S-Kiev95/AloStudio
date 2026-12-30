"use client";

import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Check, Loader2, Pause, Play, Send } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";

import { PageHeader } from "@/components/shell/page-header";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { useAgents } from "@/lib/api/account";
import { ApiError } from "@/lib/api/errors";
import {
  type Flow,
  FLOW_NAME_MAX,
  flowCalls,
  type FlowGraph,
  type FlowProblem,
  listKey,
} from "@/lib/api/flows";
import { useLifecycleSettings } from "@/lib/api/lifecycle";
import { useTeams } from "@/lib/api/teams";
import { useMedia } from "@/lib/hooks/use-media";
import { useT } from "@/lib/i18n/provider";

import { autosave, type SaveState } from "./autosave";
import { type FlowNames, pauseQuestion, refusalCode, refusalText } from "./describe";
import { FlowStory } from "./flow-story";
import { find, history, openHistory, remove } from "./graph";
import { BlockSettings, FlowSettings, SeveralBlocks } from "./side-panel";
import { FlowStatusChip } from "./status-chip";

// React Flow is only for whoever draws one.
const Canvas = dynamic(() => import("./canvas"), { ssr: false });

/** Where the canvas and a form fit side by side. */
const WIDE = "(min-width: 768px)";
const NONE: ReadonlySet<string> = new Set();
/** What the blocks pick from, made in the settings. */
const LISTS = ["labels", "lifecycle", "agents", "teams", "inboxes"];

/** Draws a flow. What changes is saved by itself; customers get it when it
 *  is published. */
export function FlowEditor({
  accountId,
  flow: opened,
  onReload,
}: {
  accountId: string;
  flow: Flow;
  /** Starts over with what the server has. */
  onReload: () => void;
}) {
  const t = useT();
  const confirm = useConfirm();
  const queries = useQueryClient();
  const wide = useMedia(WIDE);
  const names = useFlowNames(accountId);

  /** Its status, its limits and what to fix, as the server last said. */
  const [flow, setFlow] = useState(opened);
  const [name, setName] = useState(opened.name);
  const [{ now: graph, past, future }, dispatch] = useReducer(history, opened.draft, openHistory);
  const [saving, setSaving] = useState<SaveState>("saved");
  const [saver] = useState(() =>
    autosave(flowCalls(accountId, opened.id), opened.tag, { state: setSaving, flow: setFlow }),
  );
  const [doing, setDoing] = useState<"publish" | "pause" | "resume" | null>(null);
  const [outcome, setOutcome] = useState<{ ok: boolean; text: string } | null>(null);

  // A new one opens on what starts it, the first thing to say.
  const [picked, setPicked] = useState<ReadonlySet<string>>(() =>
    opened.draft.nodes.length === 1 ? new Set(opened.draft.nodes.map((n) => n.id)) : NONE,
  );
  // The ones that are there: deleting or undoing can take one away.
  const chosen = useMemo(() => graph.nodes.filter(({ id }) => picked.has(id)), [graph, picked]);
  const selected = useMemo(() => new Set(chosen.map(({ id }) => id)), [chosen]);
  const [block] = chosen;
  const [fresh, setFresh] = useState<string | null>(null);
  const [look, setLook] = useState<{ id: string } | null>(null);

  const change = useCallback((to: (graph: FlowGraph) => FlowGraph, about?: string) => {
    dispatch({ do: "change", to, about });
    setOutcome(null);
  }, []);
  const undo = useCallback(() => dispatch({ do: "undo" }), []);
  const redo = useCallback(() => dispatch({ do: "redo" }), []);

  const last = useRef(graph);
  useEffect(() => {
    if (last.current === graph) return;
    last.current = graph;
    saver.change({ draft: graph });
    // Until the server says so.
    setFlow((now) => ({ ...now, changed: true }));
  }, [graph, saver]);

  // Nothing is lost by leaving, and what couldn't be saved is tried again
  // when the connection is back.
  useEffect(() => {
    const save = () => saver.flush().catch(() => {});
    // Back from the settings, in another tab, it has what was made there and
    // no longer asks for it. Or somebody else changed the flow meanwhile.
    const onTab = () => {
      if (document.hidden) return void save();
      for (const list of LISTS) void queries.invalidateQueries({ queryKey: [list, accountId] });
      void saver.run("read").catch(() => {});
    };
    const onBack = () => {
      setOutcome(null);
      void save();
    };
    const onLeave = (event: BeforeUnloadEvent) => {
      if (saver.unsaved()) event.preventDefault();
    };
    document.addEventListener("visibilitychange", onTab);
    window.addEventListener("online", onBack);
    window.addEventListener("beforeunload", onLeave);
    return () => {
      document.removeEventListener("visibilitychange", onTab);
      window.removeEventListener("online", onBack);
      window.removeEventListener("beforeunload", onLeave);
      void save().then(() => queries.invalidateQueries({ queryKey: listKey(accountId) }));
    };
  }, [saver, queries, accountId]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const key = event.key.toLowerCase();
      if (!(event.ctrlKey || event.metaKey) || (key !== "z" && key !== "y")) return;
      // A field has its own.
      if ((event.target as Element).closest?.("input, textarea, select, dialog")) return;
      event.preventDefault();
      (key === "y" || event.shiftKey ? redo : undo)();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [undo, redo]);

  async function run(what: "publish" | "pause" | "resume") {
    if (what === "pause" && !(await confirm(pauseQuestion(t, flow.name)))) return;
    setDoing(what);
    setOutcome(null);
    try {
      await saver.run(what);
      if (what !== "pause") setOutcome({ ok: true, text: t("flows.editor.justPublished") });
    } catch (err) {
      setOutcome({ ok: false, text: refusalText(t, err) });
      const code = refusalCode(err);
      if (code === "to_fix") {
        const { to_fix } = (err as ApiError).body as { to_fix: FlowProblem[] };
        setFlow((now) => ({ ...now, to_fix }));
        setPicked(NONE);
      } else if (code === "not_active" || code === "not_paused") {
        void saver.run("read").catch(() => {});
      }
    } finally {
      setDoing(null);
    }
  }

  function onName(next: string) {
    setName(next);
    if (next.trim()) saver.change({ name: next.trim() });
  }

  function onInbox(inbox_id: number) {
    setFlow((now) => ({ ...now, inbox_id }));
    saver.change({ inbox_id });
    void saver.flush().catch(() => {});
  }

  function onShow(id: string) {
    setPicked(new Set([id]));
    setFresh(null);
    setLook({ id });
  }

  function onDelete() {
    change((now) => remove(now, selected));
    setPicked(NONE);
  }

  // Without the ones of a block that was just deleted.
  const toFix = useMemo(
    () => flow.to_fix.filter(({ node }) => !node || find(graph, node)),
    [flow.to_fix, graph],
  );
  const problems = useMemo(() => {
    const byBlock = new Map<string, FlowProblem[]>();
    for (const problem of flow.to_fix) {
      if (problem.node) byBlock.set(problem.node, [...(byBlock.get(problem.node) ?? []), problem]);
    }
    return byBlock;
  }, [flow.to_fix]);

  const conflict = saving === "conflict";

  return (
    <div className="glass-card flex flex-col overflow-clip rounded-md md:h-[calc(100dvh-10rem)] md:min-h-96">
      <PageHeader title={t("flows.title")} />
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-glass bg-surface px-3 py-2">
        <Link
          href={`/accounts/${accountId}/flows`}
          aria-label={t("flows.title")}
          title={t("flows.title")}
          className="-mr-1 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-fg-muted hover:bg-hover-glass hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden />
        </Link>
        {wide ? (
          <input
            aria-label={t("flows.editor.name")}
            maxLength={FLOW_NAME_MAX}
            value={name}
            onChange={(e) => onName(e.target.value)}
            onBlur={() => setName((now) => now.trim() || flow.name)}
            className="h-9 w-64 min-w-0 shrink rounded-control border border-transparent bg-transparent px-2 text-sm font-medium text-fg hover:border-glass focus:border-neon focus:outline-none"
          />
        ) : (
          <h2 className="min-w-0 grow basis-[55%] truncate text-sm font-medium text-fg">{name}</h2>
        )}
        <FlowStatusChip status={flow.status} />
        {wide ? <SaveMark state={saving} onRetry={() => void saver.flush().catch(() => {})} /> : null}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {toFix.length > 0 && chosen.length > 0 ? (
            <Button type="button" size="sm" variant="ghost" onClick={() => setPicked(NONE)}>
              <AlertTriangle className="h-4 w-4 text-warning" aria-hidden />
              {t("flows.editor.toFixCount", { count: toFix.length })}
            </Button>
          ) : null}
          {flow.status === "active" ? (
            <Button
              type="button"
              size="sm"
              variant="secondary"
              loading={doing === "pause"}
              disabled={doing !== null || conflict}
              onClick={() => void run("pause")}
            >
              <Pause className="h-4 w-4" aria-hidden />
              {t("flows.pause")}
            </Button>
          ) : null}
          {flow.status === "paused" && !flow.changed ? (
            <Button
              type="button"
              size="sm"
              loading={doing === "resume"}
              disabled={doing !== null || conflict}
              onClick={() => void run("resume")}
            >
              <Play className="h-4 w-4" aria-hidden />
              {t("flows.resume")}
            </Button>
          ) : null}
          {flow.changed ? (
            <Button
              type="button"
              size="sm"
              loading={doing === "publish"}
              disabled={doing !== null || conflict}
              onClick={() => void run("publish")}
            >
              <Send className="h-4 w-4" aria-hidden />
              {t(flow.status === "draft" ? "flows.editor.publish" : "flows.editor.publishChanges")}
            </Button>
          ) : null}
        </div>
      </header>

      {conflict ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 border-b border-glass bg-warning/10 px-4 py-2"
        >
          <p className="text-sm text-fg">{t("flows.editor.conflict")}</p>
          <Button type="button" size="sm" variant="secondary" onClick={onReload}>
            {t("flows.editor.reload")}
          </Button>
        </div>
      ) : outcome ? (
        <p
          role={outcome.ok ? "status" : "alert"}
          className={
            outcome.ok
              ? "border-b border-glass bg-success/10 px-4 py-2 text-sm text-fg"
              : "border-b border-glass bg-danger/10 px-4 py-2 text-sm text-fg"
          }
        >
          {outcome.text}
        </p>
      ) : null}

      {wide ? (
        <div className="flex min-h-0 flex-1">
          <div className="min-w-0 flex-1">
            <Canvas
              accountId={accountId}
              graph={graph}
              problems={problems}
              names={names}
              selected={selected}
              onSelect={setPicked}
              onChange={change}
              onAdded={(id) => {
                onShow(id);
                setFresh(id);
              }}
              look={look}
              onUndo={past.length > 0 ? undo : null}
              onRedo={future.length > 0 ? redo : null}
            />
          </div>
          <aside className="w-[340px] shrink-0 overflow-y-auto border-l border-glass bg-surface p-4">
            {chosen.length > 1 ? (
              <SeveralBlocks count={chosen.length} onDelete={onDelete} />
            ) : block ? (
              <BlockSettings
                accountId={accountId}
                flow={flow}
                problems={problems.get(block.id) ?? []}
                graph={graph}
                block={block}
                fresh={fresh === block.id}
                onChange={change}
                onDelete={onDelete}
                onClose={() => setPicked(NONE)}
              />
            ) : (
              <FlowSettings
                accountId={accountId}
                flow={flow}
                toFix={toFix}
                graph={graph}
                names={names}
                onChange={change}
                onInbox={onInbox}
                onShow={onShow}
              />
            )}
          </aside>
        </div>
      ) : (
        <FlowStory flow={{ ...flow, draft: graph }} names={names} />
      )}
    </div>
  );
}

function SaveMark({ state, onRetry }: { state: SaveState; onRetry: () => void }) {
  const t = useT();
  if (state === "conflict") return null;
  if (state === "failed") {
    return (
      <p role="alert" className="flex items-center gap-2 text-xs text-danger">
        {t("flows.editor.saveFailed")}
        <button
          type="button"
          onClick={onRetry}
          className="font-medium underline underline-offset-2 hover:no-underline"
        >
          {t("actions.retry")}
        </button>
      </p>
    );
  }
  const Icon = state === "saving" ? Loader2 : Check;
  return (
    <p className="flex items-center gap-1.5 text-xs text-fg-muted" aria-live="polite">
      <Icon className={state === "saving" ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} aria-hidden />
      {t(state === "saving" ? "flows.editor.saving" : "flows.editor.saved")}
    </p>
  );
}

/** What the account calls what a block keeps by its key or id. */
function useFlowNames(accountId: string): FlowNames {
  const stages = useLifecycleSettings(accountId).data?.stages;
  const people = useAgents(accountId).data;
  const teams = useTeams(accountId).data;
  return useMemo(
    () => ({
      stages: new Map(stages?.map(({ key, name, emoji }) => [key, `${emoji} ${name}`.trim()])),
      people: new Map(people?.map(({ id, name }) => [id, name])),
      teams: new Map(teams?.map(({ id, name }) => [id, name])),
    }),
    [stages, people, teams],
  );
}
