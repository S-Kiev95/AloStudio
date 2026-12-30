"use client";

import {
  Handle,
  type Node,
  type NodeProps,
  Position,
  useUpdateNodeInternals,
} from "@xyflow/react";
import { AlertTriangle, ExternalLink, Plus } from "lucide-react";
import { createContext, memo, useContext, useEffect, useRef } from "react";

import type { FlowBlock, FlowProblem } from "@/lib/api/flows";
import { uploadedFileUrl } from "@/lib/api/uploads";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

import { BlockIcon } from "./block-icon";
import { blockText, exitName, type FlowNames, problemText } from "./describe";
import { ports, WIDTH } from "./graph";

/** What the blocks and the lines need from the canvas. */
export const CanvasContext = createContext<{
  accountId: string;
  names: FlowNames;
  /** Asks what goes after an exit, next to `by`. */
  ask: (from: string, port: string, by: Element) => void;
  cut: (from: string, port: string) => void;
} | null>(null);

export function useCanvas() {
  const canvas = useContext(CanvasContext);
  if (!canvas) throw new Error("useCanvas outside the canvas");
  return canvas;
}

export type BlockNode = Node<
  {
    block: FlowBlock;
    /** Its exits that lead somewhere, joined with commas. */
    used: string;
    /** Nobody gets to it. */
    lost: boolean;
    problems: FlowProblem[] | undefined;
  },
  "block"
>;

/** A block on the canvas: what it does and, at its right edge, an exit for
 *  each way out. */
export const BlockCard = memo(function BlockCard({ id, data, selected }: NodeProps<BlockNode>) {
  const t = useT();
  const tag = useIntlTag();
  const { accountId, names } = useCanvas();
  const { block, used, lost, problems } = data;
  const exits = ports(block);
  const links = block.kind === "message" ? block.data.buttons.filter((b) => b.url !== undefined) : [];
  const image = block.kind === "message" ? block.data.image : "";

  // React Flow measures where each exit is when the block changes size, and
  // one can come, go or shrink to a dot without that. Never as it opens: the
  // view would settle on the first block that asks.
  const measure = useUpdateNodeInternals();
  const shape = `${exits.join()} ${used}`;
  const measured = useRef(shape);
  useEffect(() => {
    if (measured.current === shape) return;
    measured.current = shape;
    measure(id);
  }, [measure, id, shape]);

  return (
    <div
      style={{ width: WIDTH }}
      className={cn(
        "rounded-md border bg-surface transition-colors",
        selected
          ? "border-neon ring-1 ring-neon"
          : problems
            ? "border-warning/60"
            : "border-glass hover:border-border-strong",
        lost && "border-dashed",
      )}
    >
      {block.kind === "start" ? null : (
        <Handle
          type="target"
          position={Position.Left}
          isConnectableStart={false}
          aria-hidden
          className="!top-6 h-3 w-3 rounded-full border-2 border-surface bg-fg-muted"
        />
      )}
      <div className={cn("space-y-2 p-3", lost && "opacity-60")}>
        <div className="flex items-center gap-2.5">
          <BlockIcon block={block} />
          <span className="text-xs font-medium text-fg-muted">
            {t(`flows.kinds.${block.kind}`)}
          </span>
          {problems ? (
            <span
              role="img"
              className="ml-auto text-warning"
              aria-label={problems.map((problem) => problemText(t, problem)).join(" ")}
              title={problems.map((problem) => problemText(t, problem)).join("\n")}
            >
              <AlertTriangle className="h-4 w-4" aria-hidden />
            </span>
          ) : null}
        </div>
        {image ? (
          // eslint-disable-next-line @next/next/no-img-element -- our own storage
          <img
            src={uploadedFileUrl(accountId, image)}
            alt={t("flows.block.image")}
            className="h-28 w-full rounded-md object-cover"
            draggable={false}
          />
        ) : null}
        {image && block.kind === "message" && !block.data.text ? null : (
          <p
            className={cn(
              "line-clamp-6 whitespace-pre-wrap break-words text-sm",
              block.kind === "message" && !block.data.text ? "text-fg-muted" : "text-fg",
            )}
          >
            {blockText(t, tag, names, block)}
          </p>
        )}
        {block.kind === "wait" && block.data.stop_if_writes ? (
          <p className="text-xs text-fg-muted">{t("flows.wait.stops")}</p>
        ) : null}
        {links.map((link) => (
          <p
            key={link.id}
            className="flex items-center justify-center gap-1.5 truncate rounded-control border border-glass px-2 py-1.5 text-xs text-fg-muted"
          >
            <ExternalLink className="h-3 w-3 shrink-0" aria-hidden />
            <span className="truncate">{link.title || "…"}</span>
          </p>
        ))}
      </div>
      {exits.length > 0 ? (
        <ul className="border-t border-glass py-1">
          {exits.map((port) => (
            <Exit
              key={port}
              block={block}
              port={port}
              used={used.split(",").includes(port)}
            />
          ))}
        </ul>
      ) : null}
    </div>
  );
});

function Exit({ block, port, used }: { block: FlowBlock; port: string; used: boolean }) {
  const t = useT();
  const { ask } = useCanvas();
  const name = exitName(t, block, port);
  return (
    <li className="relative flex min-h-8 items-center justify-end py-1 pl-3 pr-6 text-xs">
      <span className="truncate text-fg-muted">{name}</span>
      <Handle
        id={port}
        type="source"
        position={Position.Right}
        isConnectableEnd={false}
        onClick={(event) => {
          if (!used) ask(block.id, port, event.currentTarget);
        }}
        className={cn(
          "flex items-center justify-center rounded-full after:absolute after:-inset-1.5",
          used
            ? "h-3 w-3 border-2 border-surface bg-fg-muted"
            : "h-6 w-6 border border-neon bg-surface text-neon hover:bg-focused",
        )}
      >
        {used ? null : (
          // The mouse is for the exit, that can also be dragged; this is
          // what the keyboard gets to.
          <button
            type="button"
            aria-label={t("flows.add.after", { exit: name })}
            className="pointer-events-none flex h-full w-full items-center justify-center rounded-full"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden />
          </button>
        )}
      </Handle>
    </li>
  );
}
