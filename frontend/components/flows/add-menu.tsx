"use client";

import { useEffect, useRef } from "react";

import type { FlowBlock } from "@/lib/api/flows";
import { useDismissOnOutsideAndEscape } from "@/lib/hooks/use-dismiss";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { animatePopoverIn } from "@/lib/motion/neon-motion";

import { BlockIcon, KindIcon } from "./block-icon";
import { blockName, type FlowNames } from "./describe";
import { type BlankKind, KINDS } from "./graph";

const MENU_WIDTH = 272;
const EDGE = 8;

/** What goes after an exit: a new block, or one that is already there. */
export function AddMenu({
  at,
  room,
  full,
  others,
  names,
  onAdd,
  onJoin,
  onClose,
}: {
  /** Where it opens, in a canvas as big as `room`. */
  at: { x: number; y: number };
  room: { width: number; height: number };
  /** No more blocks fit in the flow. */
  full: boolean;
  others: FlowBlock[];
  names: FlowNames;
  onAdd: (kind: BlankKind) => void;
  onJoin: (id: string) => void;
  onClose: () => void;
}) {
  const t = useT();
  const tag = useIntlTag();
  const ref = useRef<HTMLDivElement>(null);
  const opener = useRef<Element | null>(null);
  useDismissOnOutsideAndEscape(ref, true, onClose, { stopEscapePropagation: true });
  useEffect(() => {
    opener.current ??= document.activeElement;
    ref.current?.querySelector("button")?.focus({ preventScroll: true });
    const stop = animatePopoverIn(ref.current);
    return () => {
      stop();
      // Unless the form of the new block took it.
      if (document.activeElement === document.body && opener.current instanceof HTMLElement) {
        opener.current.focus({ preventScroll: true });
      }
    };
  }, []);

  // Towards the side with more room.
  const up = at.y > room.height / 2;
  const style = {
    width: MENU_WIDTH,
    left: Math.max(EDGE, Math.min(at.x, room.width - MENU_WIDTH - EDGE)),
    maxHeight: (up ? at.y : room.height - at.y) - EDGE,
    ...(up ? { bottom: room.height - at.y } : { top: at.y }),
  };
  const item =
    "flex w-full items-center gap-3 rounded-md px-2 py-2 text-left hover:bg-hover-glass focus-visible:bg-hover-glass focus-visible:outline-none";

  return (
    <div
      ref={ref}
      role="dialog"
      aria-label={t("flows.add.title")}
      style={style}
      className="absolute z-20 overflow-y-auto rounded-md border border-glass bg-surface p-2 shadow-menu"
    >
      {full
        ? null
        : KINDS.map((kind) => (
            <button key={kind} type="button" onClick={() => onAdd(kind)} className={item}>
              <KindIcon kind={kind} />
              <span className="min-w-0">
                <span className="block text-sm text-fg">{t(`flows.kinds.${kind}`)}</span>
                <span className="block text-xs text-fg-muted">{t(`flows.kindHints.${kind}`)}</span>
              </span>
            </button>
          ))}
      {others.length > 0 ? (
        <>
          <p className="px-2 pb-1 pt-3 text-xs font-medium text-fg-muted">{t("flows.add.goTo")}</p>
          {others.map((block) => (
            <button key={block.id} type="button" onClick={() => onJoin(block.id)} className={item}>
              <BlockIcon block={block} />
              <span className="truncate text-sm text-fg">{blockName(t, tag, names, block)}</span>
            </button>
          ))}
        </>
      ) : null}
    </div>
  );
}
