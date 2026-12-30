/**
 * What the editor does to a flow, without React. Every function returns
 * another graph and leaves the one it was given alone: undoing is going back
 * to the previous one.
 */
import type {
  FlowAnswer,
  FlowBlock,
  FlowGraph,
  FlowKind,
  FlowLimits,
  FlowMessage,
  FlowNetwork,
} from "@/lib/api/flows";

export const NEXT = "next";
/** The server keeps no more. */
export const BLOCKS_MAX = 200;
export const WORDS_MAX = 30;
export const TEXT_MAX = 5000;
/** Of a block on the canvas; its height depends on what it says. */
export const WIDTH = 272;
const COLUMN = WIDTH + 96;
const ROW_GAP = 28;
export const USUAL_HEIGHT = 150;

export type Heights = Readonly<Record<string, number | undefined>>;
type Place = { x: number; y: number };

// ---------------------------------------------------------------------------
// Reading it (the same rules as the server's)
// ---------------------------------------------------------------------------
export function find(graph: FlowGraph, id: string | null): FlowBlock | undefined {
  return graph.nodes.find((n) => n.id === id);
}

/** The buttons and options that bring an answer back, in order. */
export function answers(block: FlowBlock): FlowAnswer[] {
  if (block.kind !== "message") return [];
  return [...block.data.buttons.filter((b) => b.url === undefined), ...block.data.options];
}

/** The exits of a block. */
export function ports(block: FlowBlock): string[] {
  if (block.kind === "condition") return ["yes", "no"];
  if (block.kind === "action" && block.data.do === "hand_to_ai") return [];
  const ids = answers(block).map((a) => a.id);
  return ids.length > 0 ? ids : [NEXT];
}

/** The block an exit leads to. */
export function after(graph: FlowGraph, from: string, port: string): string | undefined {
  return graph.edges.find((e) => e.from === from && e.port === port)?.to;
}

/** The blocks somebody can get to. */
export function reachable(graph: FlowGraph): Set<string> {
  const left = graph.nodes.filter((n) => n.kind === "start").map((n) => n.id);
  const seen = new Set(left);
  for (let from = left.pop(); from !== undefined; from = left.pop()) {
    for (const edge of graph.edges) {
      if (edge.from === from && !seen.has(edge.to)) {
        seen.add(edge.to);
        left.push(edge.to);
      }
    }
  }
  return seen;
}

/** The flow as somebody would tell it: each block, and under each exit what
 *  comes next. One that was already told is only named (`again`). */
export type Told = {
  block: FlowBlock;
  exits: { port: string; to: Told | null; again: FlowBlock | null }[];
};

export function tell(graph: FlowGraph): Told | null {
  const told = new Set<string>();
  function from(block: FlowBlock): Told {
    told.add(block.id);
    return {
      block,
      exits: ports(block).map((port) => {
        const next = find(graph, after(graph, block.id, port) ?? null);
        if (!next) return { port, to: null, again: null };
        return told.has(next.id)
          ? { port, to: null, again: next }
          : { port, to: from(next), again: null };
      }),
    };
  }
  const start = graph.nodes.find((n) => n.kind === "start");
  return start ? from(start) : null;
}

/** How long the text of a message is and can be, as its network counts it;
 *  null while the flow has no channel. */
export function textRoom(
  message: FlowMessage,
  network: FlowNetwork | null,
  limits: FlowLimits,
  notice: boolean,
): { used: number; max: number } | null {
  if (!network) return null;
  const { buttons, options, image } = message;
  const max =
    (buttons.length > 0
      ? limits.text_with_buttons
      : options.length > 0
        ? limits.text_with_options
        : image
          ? limits.text_with_image
          : limits.text) ?? 0;
  const text = message.text.trim();
  // Instagram counts bytes, except next to buttons.
  const inBytes = network === "instagram" && buttons.length === 0;
  return {
    used: inBytes ? new TextEncoder().encode(text).length : [...text].length,
    max: max - (notice ? limits.notice_room : 0),
  };
}

// ---------------------------------------------------------------------------
// Changing it
// ---------------------------------------------------------------------------
export type BlankKind = Exclude<FlowKind, "start">;

const BLANK: { [K in BlankKind]: () => Extract<FlowBlock, { kind: K }>["data"] } = {
  message: () => ({ text: "", image: "", buttons: [], options: [] }),
  condition: () => ({ test: "label", value: "", words: [] }),
  wait: () => ({ minutes: 60, stop_if_writes: false }),
  action: () => ({ do: "add_label", value: "" }),
};
export const KINDS = Object.keys(BLANK) as BlankKind[];

/** `prefix` and the first number that none of `taken` has. */
export function freeId(taken: string[], prefix: string): string {
  let n = 1;
  while (taken.includes(`${prefix}${n}`)) n += 1;
  return `${prefix}${n}`;
}

/** What a block says, or does. An exit that goes away takes its line with
 *  it. But the first button of a message leads where the message did, and
 *  a message left without buttons where the first of them did. */
export function setData<B extends FlowBlock>(
  graph: FlowGraph,
  block: B,
  data: B["data"],
): FlowGraph {
  const changed = { ...block, data } as FlowBlock;
  const [before, now] = [ports(block), ports(changed)];
  const [first] = now;
  const kept =
    before.includes(NEXT) || now.includes(NEXT)
      ? before.find((port) => after(graph, block.id, port) !== undefined)
      : undefined;
  return {
    ...graph,
    nodes: graph.nodes.map((n) => (n.id === block.id ? changed : n)),
    edges: graph.edges.flatMap((edge) => {
      if (edge.from !== block.id || now.includes(edge.port)) return [edge];
      return edge.port === kept && first !== undefined ? [{ ...edge, port: first }] : [];
    }),
  };
}

/** An exit leads to one block at most: the last one it was joined to. */
export function connect(graph: FlowGraph, from: string, port: string, to: string): FlowGraph {
  if (find(graph, to)?.kind === "start" || after(graph, from, port) === to) return graph;
  return { ...graph, edges: [...disconnect(graph, from, port).edges, { from, port, to }] };
}

export function disconnect(graph: FlowGraph, from: string, port: string): FlowGraph {
  if (after(graph, from, port) === undefined) return graph;
  return { ...graph, edges: graph.edges.filter((e) => e.from !== from || e.port !== port) };
}

/** Without those blocks. What led to one that went on by itself leads now to
 *  what came after it. The start stays. */
export function remove(graph: FlowGraph, ids: Iterable<string>): FlowGraph {
  return [...ids].reduce((left, id) => {
    if ((find(left, id)?.kind ?? "start") === "start") return left;
    const next = after(left, id, NEXT);
    return {
      ...left,
      nodes: left.nodes.filter((n) => n.id !== id),
      edges: left.edges.flatMap((edge) => {
        if (edge.from === id) return [];
        if (edge.to !== id) return [edge];
        return next !== undefined && next !== id ? [{ ...edge, to: next }] : [];
      }),
    };
  }, graph);
}

/** A new block after an exit, before the one it led to. `at` is where it was
 *  dropped; without it, the next column. */
export function add(
  graph: FlowGraph,
  kind: BlankKind,
  from: string,
  port: string,
  heights: Heights = {},
  at?: Place,
): { graph: FlowGraph; id: string } {
  const id = freeId(graph.nodes.map((n) => n.id), "n");
  const source = find(graph, from);
  const next = find(graph, after(graph, from, port) ?? null);
  let nodes = graph.nodes;
  let place = at;
  if (!place && source && next && next.x > source.x) {
    // Between the two: it takes the place of the second, and what is from
    // there on moves a column.
    place = { x: next.x, y: next.y };
    nodes = nodes.map((n) => (n.x >= next.x ? { ...n, x: n.x + COLUMN } : n));
  }
  place ??= freePlace(nodes, { x: (source?.x ?? 0) + COLUMN, y: source?.y ?? 0 }, heights);
  const block = { id, kind, ...round(place), data: BLANK[kind]() } as FlowBlock;
  let changed = connect({ ...graph, nodes: [...nodes, block] }, from, port, id);
  const [first] = ports(block);
  if (next && first !== undefined) changed = connect(changed, id, first, next.id);
  return { graph: changed, id };
}

export function move(graph: FlowGraph, places: ReadonlyMap<string, Place>): FlowGraph {
  const nodes = graph.nodes.map((n) => {
    const { x, y } = round(places.get(n.id) ?? n);
    return x === n.x && y === n.y ? n : { ...n, x, y };
  });
  return nodes.some((n, i) => n !== graph.nodes[i]) ? { ...graph, nodes } : graph;
}

const round = ({ x, y }: Place): Place => ({ x: Math.round(x), y: Math.round(y) });

/** That place, or the first one under it where a block fits. */
function freePlace(nodes: FlowBlock[], { x, y }: Place, heights: Heights): Place {
  const beside = nodes
    .filter((n) => Math.abs(n.x - x) < WIDTH)
    .map((n) => ({ top: n.y, bottom: n.y + (heights[n.id] ?? USUAL_HEIGHT) }))
    .sort((a, b) => a.top - b.top);
  for (const { top, bottom } of beside) {
    if (top < y + USUAL_HEIGHT + ROW_GAP && bottom + ROW_GAP > y) y = bottom + ROW_GAP;
  }
  return { x, y };
}

/** Every block in its place: what comes after to the right, each exit under
 *  the one before. */
export function tidy(graph: FlowGraph, heights: Heights = {}): FlowGraph {
  const places = new Map<string, Place>();
  const height = (id: string) => (heights[id] ?? USUAL_HEIGHT) + ROW_GAP;
  /** Puts it and what comes after it from `top` down; says where it ends. */
  function put(told: Told, column: number, top: number): number {
    places.set(told.block.id, { x: column * COLUMN, y: top });
    let bottom = top;
    for (const { to } of told.exits) if (to) bottom = put(to, column + 1, bottom);
    return Math.max(bottom, top + height(told.block.id));
  }
  const told = tell(graph);
  let bottom = told ? put(told, 0, 0) : 0;
  // The ones that nothing leads to, at the end.
  for (const { id } of graph.nodes) {
    if (places.has(id)) continue;
    places.set(id, { x: 0, y: bottom });
    bottom += height(id);
  }
  return move(graph, places);
}

// ---------------------------------------------------------------------------
// Undoing
// ---------------------------------------------------------------------------
const STEPS_BACK = 100;

export type History = {
  now: FlowGraph;
  past: FlowGraph[];
  future: FlowGraph[];
  /** What the last change was: writing in a field counts as one. */
  about: string | null;
};

export type HistoryAction =
  | { do: "change"; to: (graph: FlowGraph) => FlowGraph; about?: string }
  | { do: "undo" | "redo" };

export function openHistory(graph: FlowGraph): History {
  return { now: graph, past: [], future: [], about: null };
}

export function history(state: History, action: HistoryAction): History {
  const { now, past, future } = state;
  if (action.do === "change") {
    const next = action.to(now);
    if (next === now) return state;
    const about = action.about ?? null;
    const goesOn = about !== null && about === state.about;
    return {
      now: next,
      past: goesOn ? past : [...past, now].slice(-STEPS_BACK),
      future: [],
      about,
    };
  }
  const [from, to] = action.do === "undo" ? [past, future] : [future, past];
  const next = from.at(-1);
  if (!next) return state;
  const [left, kept] = [from.slice(0, -1), [...to, now]];
  return action.do === "undo"
    ? { now: next, past: left, future: kept, about: null }
    : { now: next, past: kept, future: left, about: null };
}
