"use client";

import "@xyflow/react/dist/base.css";
import "./canvas.css";

import {
  Background,
  BaseEdge,
  type Connection,
  type Edge,
  EdgeLabelRenderer,
  type EdgeProps,
  getBezierPath,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  type ReactFlowProps,
  useReactFlow,
} from "@xyflow/react";
import {
  LayoutGrid,
  type LucideIcon,
  Maximize,
  Minus,
  Plus,
  Redo2,
  Undo2,
  X,
} from "lucide-react";
import { type KeyboardEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import type { FlowGraph, FlowProblem } from "@/lib/api/flows";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { prefersReducedMotion } from "@/lib/motion/neon-motion";

import { AddMenu } from "./add-menu";
import { BlockCard, type BlockNode, CanvasContext, useCanvas } from "./block-card";
import { blockName, exitName, type FlowNames } from "./describe";
import {
  add,
  after,
  BLOCKS_MAX,
  type BlankKind,
  connect,
  disconnect,
  find,
  type Heights,
  move,
  ports,
  reachable,
  remove,
  tidy,
  USUAL_HEIGHT,
  WIDTH,
} from "./graph";

type LineEdge = Edge<Record<string, unknown>, "line">;
type Selection = ReadonlySet<string>;

export type CanvasProps = {
  accountId: string;
  graph: FlowGraph;
  problems: ReadonlyMap<string, FlowProblem[]>;
  names: FlowNames;
  selected: Selection;
  onSelect: (to: (now: Selection) => Selection) => void;
  onChange: (to: (graph: FlowGraph) => FlowGraph, about?: string) => void;
  /** Just added here, to write in it. */
  onAdded: (id: string) => void;
  /** A block to bring into view; another object each time. */
  look: { id: string } | null;
  /** Null with nothing to undo, or to redo. */
  onUndo: (() => void) | null;
  onRedo: (() => void) | null;
};

const nodeTypes = { block: BlockCard };
const edgeTypes = { line: Line };
/** In pixels, around the blocks. */
const MARGIN = 40;
const FIT = {
  // The toolbar is at the bottom.
  padding: { x: MARGIN, top: MARGIN, bottom: 2 * MARGIN },
  minZoom: 0.4,
  maxZoom: 1,
};

/** The flow drawn as blocks and lines. The graph is the truth: React Flow
 *  draws it and says what somebody did, and that changes the graph. */
export default function Canvas(props: CanvasProps) {
  return (
    <ReactFlowProvider>
      <Drawing {...props} />
    </ReactFlowProvider>
  );
}

function Drawing({
  accountId,
  graph,
  problems,
  names,
  selected,
  onSelect,
  onChange,
  onAdded,
  look,
  onUndo,
  onRedo,
}: CanvasProps) {
  const t = useT();
  const tag = useIntlTag();
  const flow = useReactFlow<BlockNode, LineEdge>();
  const box = useRef<HTMLDivElement>(null);
  const [asking, setAsking] = useState<{
    from: string;
    port: string;
    /** On the screen, from the corner of the canvas. */
    at: { x: number; y: number };
    /** On the canvas, when a line was dropped there. */
    place?: { x: number; y: number };
  } | null>(null);

  const drawn = { graph, problems, selected, names, t, tag };
  const [seen, setSeen] = useState(drawn);
  const [nodes, setNodes] = useState(() => drawBlocks([], drawn));
  const [lines, setLines] = useState(() => drawLines([], drawn));
  if ((Object.keys(drawn) as (keyof typeof drawn)[]).some((key) => drawn[key] !== seen[key])) {
    setSeen(drawn);
    setNodes((now) => drawBlocks(now, drawn));
    setLines((now) => drawLines(now, drawn));
  }

  const heights: Heights = Object.fromEntries(nodes.map((n) => [n.id, n.measured?.height]));
  /** Choosing blocks with a box. */
  const boxing = useRef(false);

  // -- what somebody did ----------------------------------------------------
  const onNodesChange: ReactFlowProps<BlockNode>["onNodesChange"] = (changes) => {
    setNodes((now) => changes.applyTo(now));
    const chosen = changes.getByType("select");
    if (chosen.length > 0) {
      onSelect((now) => {
        const next = new Set(now);
        for (const { id, selected: yes } of chosen) next[yes ? "add" : "delete"](id);
        return next;
      });
    }
    // Where it was let go. With the arrows, each one is a step of the same.
    const placed = changes
      .getByType("position")
      .flatMap(({ id, position, dragging }) => (position && !dragging ? [[id, position] as const] : []));
    if (placed.length > 0) {
      onChange((now) => move(now, new Map(placed)), `move-${placed.map(([id]) => id).join()}`);
    }
  };

  const onConnect = ({ source, sourceHandle, target }: Connection) => {
    if (sourceHandle) onChange((now) => connect(now, source, sourceHandle, target));
  };

  /** Let go away from an entry: on a block, it goes to that one; on the
   *  empty canvas, it asks for a new one. */
  const onConnectEnd: ReactFlowProps["onConnectEnd"] = (event, { isValid, fromNode, fromHandle }) => {
    if (isValid || !fromNode || !fromHandle?.id || !box.current) return;
    const point = "changedTouches" in event ? event.changedTouches[0] : event;
    if (!point) return;
    const over = document
      .elementFromPoint(point.clientX, point.clientY)
      ?.closest<HTMLElement>(".react-flow__node, .react-flow__pane");
    const [from, port, to] = [fromNode.id, fromHandle.id, over?.dataset.id];
    if (to && to !== from) onChange((now) => connect(now, from, port, to));
    if (!over || to) return;
    const place = flow.screenToFlowPosition({ x: point.clientX, y: point.clientY });
    setAsking({ from, port, at: inside(box.current, point.clientX, point.clientY), place });
  };

  function onKeyDown(event: KeyboardEvent) {
    const typing = (event.target as Element).closest("input, textarea, select, [role=dialog]");
    if (typing || (event.key !== "Delete" && event.key !== "Backspace")) return;
    event.preventDefault();
    const cut = lines.filter((line) => line.selected);
    onChange((now) =>
      selected.size > 0
        ? remove(now, selected)
        : cut.reduce((left, { source, sourceHandle }) => disconnect(left, source, sourceHandle ?? ""), now),
    );
    // What had the focus is gone.
    box.current?.focus({ preventScroll: true });
  }

  // -- adding ---------------------------------------------------------------
  function onAdd(kind: BlankKind) {
    if (!asking) return;
    const { from, port, place } = asking;
    const added = add(graph, kind, from, port, heights, place);
    onChange(() => added.graph);
    onAdded(added.id);
    setAsking(null);
  }

  function onJoin(to: string) {
    if (!asking) return;
    const { from, port } = asking;
    onChange((now) => connect(now, from, port, to));
    setAsking(null);
  }

  const canvas = useMemo(
    () => ({
      accountId,
      names,
      ask(from: string, port: string, by: Element) {
        if (!box.current) return;
        const { right, top } = by.getBoundingClientRect();
        setAsking({ from, port, at: inside(box.current, right + 8, top) });
      },
      cut(from: string, port: string) {
        onChange((now) => disconnect(now, from, port));
      },
    }),
    [accountId, names, onChange],
  );

  // -- moving around --------------------------------------------------------
  const duration = () => (prefersReducedMotion() ? 0 : 250);

  /** Brings a block into view, if it isn't already, with room to go on
   *  from it. */
  const show = useCallback(
    (block: { x: number; y: number }, height: number) => {
      if (!box.current) return;
      const { left, top, right, bottom } = box.current.getBoundingClientRect();
      const near = flow.flowToScreenPosition({ x: block.x, y: block.y });
      const far = flow.flowToScreenPosition({ x: block.x + WIDTH, y: block.y + height });
      const fits =
        near.x >= left + MARGIN &&
        near.y >= top + MARGIN &&
        far.x <= right - MARGIN &&
        far.y <= bottom - MARGIN;
      if (fits) return;
      void flow.setCenter(block.x + WIDTH / 2, block.y + height / 2, {
        zoom: flow.getZoom(),
        duration: duration(),
      });
    },
    [flow],
  );
  const latest = useRef({ graph, heights });
  latest.current = { graph, heights };
  useEffect(() => {
    const block = look && find(latest.current.graph, look.id);
    if (block) show(block, latest.current.heights[block.id] ?? USUAL_HEIGHT);
  }, [look, show]);

  function onTidy() {
    onChange((now) => tidy(now, heights));
    // Once they are in their new place.
    requestAnimationFrame(() => void flow.fitView({ ...FIT, duration: duration() }));
  }

  const aria = useMemo(
    () => ({
      "node.a11yDescription.default": t("flows.editor.blockHelp"),
      "node.a11yDescription.keyboardDisabled": t("flows.editor.blockHelp"),
      "node.a11yDescription.ariaLiveMessage": () => t("flows.editor.moved"),
      "edge.a11yDescription.default": t("flows.editor.lineHelp"),
      "handle.ariaLabel": t("flows.exits.next"),
    }),
    [t],
  );

  return (
    <CanvasContext.Provider value={canvas}>
      <div
        ref={box}
        tabIndex={-1}
        className="relative h-full w-full focus:outline-none"
        onKeyDown={onKeyDown}
      >
        <ReactFlow<BlockNode, LineEdge>
          className="flow-canvas"
          aria-label={t("flows.editor.canvas")}
          ariaLabelConfig={aria}
          nodes={nodes}
          edges={lines}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          onNodesChange={onNodesChange}
          onEdgesChange={(changes) => {
            // A box would choose the lines of its blocks too.
            if (!boxing.current) setLines((now) => changes.applyTo(now));
          }}
          onSelectionStart={() => {
            boxing.current = true;
          }}
          onSelectionEnd={() => {
            boxing.current = false;
          }}
          onConnect={onConnect}
          onConnectEnd={onConnectEnd}
          onMoveStart={() => setAsking(null)}
          isValidConnection={({ source, target }) => source !== target}
          connectOnClick={false}
          connectionDragThreshold={4}
          connectionRadius={24}
          nodeDragThreshold={3}
          // The keys are ours: what they delete depends on what it joined.
          deleteKeyCode={null}
          zoomOnDoubleClick={false}
          minZoom={0.2}
          maxZoom={1.5}
          fitView
          fitViewOptions={FIT}
        >
          <Background gap={20} size={1.5} />
          <Panel
            position="bottom-left"
            className="flex gap-0.5 rounded-control border border-glass bg-surface p-1"
          >
            <Tool icon={Undo2} label={t("flows.editor.undo")} onClick={onUndo} />
            <Tool icon={Redo2} label={t("flows.editor.redo")} onClick={onRedo} />
            <span className="mx-1 w-px bg-glass" aria-hidden />
            <Tool icon={Minus} label={t("flows.editor.zoomOut")} onClick={() => void flow.zoomOut()} />
            <Tool icon={Plus} label={t("flows.editor.zoomIn")} onClick={() => void flow.zoomIn()} />
            <Tool
              icon={Maximize}
              label={t("flows.editor.fit")}
              onClick={() => void flow.fitView({ ...FIT, duration: duration() })}
            />
            <span className="mx-1 w-px bg-glass" aria-hidden />
            <Tool icon={LayoutGrid} label={t("flows.editor.tidy")} onClick={onTidy} />
          </Panel>
        </ReactFlow>
        {asking && box.current ? (
          <AddMenu
            key={`${asking.from}:${asking.port}`}
            at={asking.at}
            room={{ width: box.current.clientWidth, height: box.current.clientHeight }}
            full={graph.nodes.length >= BLOCKS_MAX}
            others={graph.nodes.filter(
              ({ id, kind }) =>
                kind !== "start" && id !== asking.from && id !== after(graph, asking.from, asking.port),
            )}
            names={names}
            onAdd={onAdd}
            onJoin={onJoin}
            onClose={() => setAsking(null)}
          />
        ) : null}
      </div>
    </CanvasContext.Provider>
  );
}

function Tool({
  icon: Icon,
  label,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  onClick: (() => void) | null;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={!onClick}
      onClick={onClick ?? undefined}
      className="flex h-9 w-9 items-center justify-center rounded-md text-fg-muted hover:bg-hover-glass hover:text-fg disabled:pointer-events-none disabled:opacity-40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <Icon className="h-4 w-4" aria-hidden />
    </button>
  );
}

/** A line, from an exit to a block. The chosen one can be cut, or take
 *  another block in the middle. */
function Line({ source, sourceHandleId, selected, ...ends }: EdgeProps<LineEdge>) {
  const t = useT();
  const { ask, cut } = useCanvas();
  const [path, x, y] = getBezierPath(ends);
  const port = sourceHandleId ?? "";
  const button =
    "flex h-7 w-7 items-center justify-center rounded-full border border-neon bg-surface text-neon hover:bg-focused focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
  return (
    <>
      <BaseEdge path={path} interactionWidth={24} />
      {selected ? (
        <EdgeLabelRenderer>
          <div
            // Over the chosen line, that React Flow lifts to 1000.
            className="nodrag nopan pointer-events-auto absolute z-[1001] flex gap-1"
            style={{ transform: `translate(-50%, -50%) translate(${x}px, ${y}px)` }}
          >
            <button
              type="button"
              aria-label={t("flows.add.here")}
              title={t("flows.add.here")}
              onClick={(event) => ask(source, port, event.currentTarget)}
              className={button}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden />
            </button>
            <button
              type="button"
              aria-label={t("flows.add.cut")}
              title={t("flows.add.cut")}
              onClick={() => cut(source, port)}
              className={button}
            >
              <X className="h-3.5 w-3.5" aria-hidden />
            </button>
          </div>
        </EdgeLabelRenderer>
      ) : null}
    </>
  );
}

function inside(box: Element, x: number, y: number) {
  const { left, top } = box.getBoundingClientRect();
  return { x: x - left, y: y - top };
}

// ---------------------------------------------------------------------------
// From the graph to what React Flow draws. What didn't change stays the same
// object, so only the rest is drawn again.
// ---------------------------------------------------------------------------
type Drawn = Pick<CanvasProps, "graph" | "problems" | "selected" | "names"> & {
  t: ReturnType<typeof useT>;
  tag: string;
};

function drawBlocks(
  before: BlockNode[],
  { graph, problems, selected, names, t, tag }: Drawn,
): BlockNode[] {
  const known = new Map(before.map((node) => [node.id, node]));
  const reached = reachable(graph);
  return graph.nodes.map((block) => {
    const was = known.get(block.id);
    const data = {
      block,
      used: ports(block)
        .filter((port) => after(graph, block.id, port))
        .join(),
      lost: !reached.has(block.id),
      problems: problems.get(block.id),
    };
    const label = `${t(`flows.kinds.${block.kind}`)}: ${blockName(t, tag, names, block)}`;
    if (
      was?.selected === selected.has(block.id) &&
      was.ariaLabel === label &&
      (Object.keys(data) as (keyof typeof data)[]).every((key) => was.data[key] === data[key])
    ) {
      return was;
    }
    return {
      ...was,
      id: block.id,
      type: "block",
      // While it is dragged, where it was dragged to.
      position: was?.data.block === block ? was.position : { x: block.x, y: block.y },
      data,
      selected: selected.has(block.id),
      ariaLabel: label,
    };
  });
}

function drawLines(before: LineEdge[], { graph, names, t, tag, ...now }: Drawn): LineEdge[] {
  const known = new Map(before.map((line) => [line.id, line]));
  return graph.edges.flatMap(({ from, port, to }) => {
    const [source, target] = [find(graph, from), find(graph, to)];
    if (!source || !target) return [];
    const id = `${from}:${port}`;
    const was = known.get(id);
    const ariaLabel = `${blockName(t, tag, names, source)}, ${exitName(t, source, port)}: ${blockName(t, tag, names, target)}`;
    const same = was?.target === to;
    // Choosing a block leaves the line that was chosen.
    const selected = same && now.selected.size === 0 && Boolean(was.selected);
    if (same && was.ariaLabel === ariaLabel && Boolean(was.selected) === selected) return [was];
    return [
      { ...was, id, type: "line", source: from, sourceHandle: port, target: to, ariaLabel, selected },
    ];
  });
}
