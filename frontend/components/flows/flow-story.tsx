"use client";

import { AlertTriangle, CornerDownRight } from "lucide-react";
import type { ReactNode } from "react";

import type { Flow } from "@/lib/api/flows";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

import { BlockIcon } from "./block-icon";
import { blockName, blockText, exitName, type FlowNames, problemText } from "./describe";
import { NEXT, tell, type Told } from "./graph";

/** The flow as a list, for a screen where the canvas doesn't fit: each block
 *  and, under it, what comes after each of its exits. */
export function FlowStory({ flow, names }: { flow: Flow; names: FlowNames }) {
  const t = useT();
  const tag = useIntlTag();
  const told = tell(flow.draft);

  function row(content: ReactNode, key: string) {
    return (
      <p key={key} className="flex items-center gap-2 text-xs text-fg-muted">
        <CornerDownRight className="h-3.5 w-3.5 shrink-0" aria-hidden />
        <span className="min-w-0 truncate">{content}</span>
      </p>
    );
  }

  /** What an exit leads to. */
  function next({ to, again }: Told["exits"][number], key: string): ReactNode {
    if (to) return blocks(to);
    if (again) return row(t("flows.block.goesTo", { name: blockName(t, tag, names, again) }), key);
    return row(t("flows.block.ends"), key);
  }

  /** A block and all that follows. One exit goes on at the same level. */
  function blocks({ block, exits }: Told): ReactNode[] {
    const problems = flow.to_fix.filter((problem) => problem.node === block.id);
    const card = (
      <div
        key={block.id}
        className={cn(
          "space-y-1.5 rounded-md border bg-surface p-3",
          problems.length > 0 ? "border-warning/60" : "border-glass",
        )}
      >
        <p className="flex items-center gap-2.5 text-xs font-medium text-fg-muted">
          <BlockIcon block={block} />
          {t(`flows.kinds.${block.kind}`)}
        </p>
        <p className="whitespace-pre-wrap break-words text-sm text-fg">
          {blockText(t, tag, names, block)}
        </p>
        {problems.map((problem, i) => (
          <p key={i} className="flex items-start gap-1.5 text-xs text-fg">
            <AlertTriangle className="mt-px h-3.5 w-3.5 shrink-0 text-warning" aria-hidden />
            {problemText(t, problem)}
          </p>
        ))}
      </div>
    );
    const [only] = exits;
    if (!only) return [card];
    if (only.port === NEXT) {
      const after = next(only, `${block.id}-next`);
      return [card, ...(Array.isArray(after) ? after : [after])];
    }
    return [
      card,
      ...exits.map((exit) => (
        <div key={`${block.id}-${exit.port}`} className="space-y-2 border-l-2 border-glass pl-3">
          <p className="text-xs font-medium text-fg">{exitName(t, block, exit.port)}</p>
          {next(exit, exit.port)}
        </div>
      )),
    ];
  }

  return (
    <div className="space-y-2 p-3">
      <p className="pb-1 text-xs text-fg-muted">{t("flows.editor.readOnly")}</p>
      {told ? blocks(told) : null}
    </div>
  );
}
