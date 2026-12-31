"use client";

import { AlertTriangle, CheckCircle2, Trash2, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import {
  type Flow,
  type FlowBlock,
  type FlowGraph,
  flowInboxes,
  type FlowProblem,
} from "@/lib/api/flows";
import { useInboxes } from "@/lib/api/inboxes";
import { LOCALE_NAMES, LOCALES } from "@/lib/i18n/config";
import { useIntlTag, useT } from "@/lib/i18n/provider";

import { BlockForm } from "./block-form";
import { BlockIcon } from "./block-icon";
import { blockName, type FlowNames, problemText } from "./describe";
import { CheckField, Field, Problems } from "./fields";
import { find, reachable, setData } from "./graph";

type Change = (to: (graph: FlowGraph) => FlowGraph, about?: string) => void;

/** Of the flow, with no block chosen: where it answers and what to fix. */
export function FlowSettings({
  accountId,
  flow,
  toFix,
  graph,
  names,
  onChange,
  onInbox,
  onShow,
}: {
  accountId: string;
  flow: Flow;
  toFix: FlowProblem[];
  graph: FlowGraph;
  names: FlowNames;
  onChange: Change;
  onInbox: (id: number) => void;
  /** Goes to a block. */
  onShow: (id: string) => void;
}) {
  const t = useT();
  const tag = useIntlTag();
  const inboxes = flowInboxes(useInboxes(accountId).data);
  const on = flow.status === "active";

  return (
    <div className="space-y-5">
      <h2 className="text-sm font-medium text-fg">{t("flows.editor.settings")}</h2>
      <Field label={t("flows.channel")} hint={on ? t("flows.editor.channelLocked") : undefined}>
        {(ids) => (
          <Select
            {...ids}
            disabled={on}
            value={flow.inbox_id ?? ""}
            onChange={(e) => onInbox(Number(e.target.value))}
          >
            {flow.inbox_id === null ? <option value="">{t("flows.action.pick")}</option> : null}
            {inboxes.map((inbox) => (
              <option key={inbox.id} value={inbox.id}>
                {inbox.name}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <div className="space-y-3">
        <CheckField
          label={t("flows.editor.notice")}
          hint={t("flows.editor.noticeHint")}
          checked={graph.notice}
          onChange={(notice) => onChange((g) => ({ ...g, notice }))}
        />
        {graph.notice ? (
          <Field label={t("flows.editor.noticeLanguage")}>
            {(ids) => (
              <Select
                {...ids}
                value={graph.locale}
                onChange={(e) => onChange((g) => ({ ...g, locale: e.target.value }))}
              >
                {LOCALES.map((locale) => (
                  <option key={locale} value={locale}>
                    {LOCALE_NAMES[locale]}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        ) : null}
      </div>
      <section className="space-y-2 border-t border-glass pt-4">
        {toFix.length === 0 ? (
          flow.changed ? (
            <p className="flex items-center gap-2 text-sm text-fg">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-success" aria-hidden />
              {t("flows.editor.ready")}
            </p>
          ) : null
        ) : (
          <>
            <h3 className="text-xs font-medium text-fg">{t("flows.editor.toFix")}</h3>
            <ul className="space-y-1">
              {toFix.map((problem, i) => {
                const block = find(graph, problem.node);
                return (
                  <li key={`${problem.node}-${problem.code}-${i}`}>
                    <button
                      type="button"
                      disabled={!block}
                      onClick={() => block && onShow(block.id)}
                      className="flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left enabled:hover:bg-hover-glass focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden />
                      <span className="min-w-0">
                        <span className="block text-sm text-fg">{problemText(t, problem)}</span>
                        {block ? (
                          <span className="block truncate text-xs text-fg-muted">
                            {blockName(t, tag, names, block)}
                          </span>
                        ) : null}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </>
        )}
        <p className="pt-1 text-xs text-fg-muted">{t("flows.editor.howTo")}</p>
      </section>
    </div>
  );
}

/** Of a block: what to fix in it and its form. */
export function BlockSettings({
  accountId,
  flow,
  problems,
  graph,
  block,
  fresh,
  onChange,
  onDelete,
  onClose,
}: {
  accountId: string;
  flow: Flow;
  problems: FlowProblem[];
  graph: FlowGraph;
  block: FlowBlock;
  fresh: boolean;
  onChange: Change;
  onDelete: () => void;
  onClose: () => void;
}) {
  const t = useT();
  const { id, kind } = block;
  const lost = !reachable(graph).has(id);
  const button =
    "inline-flex h-9 w-9 items-center justify-center rounded-md text-fg-muted hover:bg-hover-glass focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2.5">
        <BlockIcon block={block} />
        <h2 className="min-w-0 flex-1 text-sm font-medium text-fg">{t(`flows.kinds.${kind}`)}</h2>
        <span className="-my-2 -mr-2 flex">
          {kind === "start" ? null : (
            <button
              type="button"
              aria-label={t("flows.block.delete")}
              title={t("flows.block.delete")}
              onClick={onDelete}
              className={`${button} hover:text-danger`}
            >
              <Trash2 className="h-4 w-4" aria-hidden />
            </button>
          )}
          <button
            type="button"
            aria-label={t("actions.close")}
            title={t("actions.close")}
            onClick={onClose}
            className={`${button} hover:text-fg`}
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </span>
      </div>
      <Problems problems={problems} />
      {lost ? <p className="text-xs text-fg-muted">{t("flows.block.unreachable")}</p> : null}
      <BlockForm
        key={id}
        accountId={accountId}
        flow={flow}
        notice={graph.notice}
        fresh={fresh}
        block={block}
        onChange={(to, about) =>
          onChange(
            (now) => {
              const current = find(now, id);
              return current ? setData(now, current, to(current.data as never)) : now;
            },
            about && `${id}-${about}`,
          )
        }
      />
    </div>
  );
}

export function SeveralBlocks({ count, onDelete }: { count: number; onDelete: () => void }) {
  const t = useT();
  return (
    <div className="space-y-4">
      <h2 className="text-sm font-medium text-fg">{t("flows.block.several", { count })}</h2>
      <Button type="button" size="sm" variant="secondary" onClick={onDelete}>
        <Trash2 className="h-4 w-4" aria-hidden />
        {t("flows.block.deleteSeveral")}
      </Button>
    </div>
  );
}
