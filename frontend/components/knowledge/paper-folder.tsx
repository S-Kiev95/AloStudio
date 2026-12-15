"use client";

// Ported from React Bits «Folder» (https://reactbits.dev) to TypeScript: the
// standing folder whose front flap drops open ("flap" mode, solid material).
// The book mode and the WebGL glass were left out. Added for the knowledge
// base: `onItemOut` asks whether a page dragged out of the folder may go (and
// puts it back when not), `receiving` opens the flap while a file is dragged
// over, and pages that appear later drop into the folder from above.
// Its styles live in app/globals.css under `.folder-root`.

import { type CSSProperties, type ReactNode, useEffect, useMemo, useRef, useState } from "react";

export type FolderPage = { key: string; title: string; description?: string; busy?: boolean };

type Spring = { value: number; velocity: number };
type Phase = "open" | "receive" | "peek" | "rest";
type Slot = { x: number; y: number; r: number; s: number };
type Geometry = ReturnType<typeof measure>;

const TAU = Math.PI * 2;
const STEP = 1 / 240;
export const FOLDER_MAX_PAGES = 6;
const FLAP_REST = [
  { x: 0.16, rise: 0, r: 3 },
  { x: -0.17, rise: 0.05, r: -3.5 },
  { x: 0, rise: 0.1, r: 0.5 },
  { x: 0.25, rise: 0.08, r: 5 },
  { x: -0.25, rise: 0.09, r: -5.5 },
  { x: 0.08, rise: 0.12, r: 1.5 },
];
const SPREAD_TURN = [4, -5, 3, -6, 5, -3];
const SPREAD_DROP = [0.03, -0.04, 0.05, -0.02, 0.04, -0.05];
const DROP_TURN = [-6, 4, -3, 7, -5, 3];
const FLAP_ANGLES: Record<Phase, number> = { open: -64, receive: -30, peek: -15, rest: 0 };
const LAYERS = { out: 50, drag: 80, focus: 90 };

const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));

/** A "#rgb" or "#rrggbb" color as [r, g, b]. */
function parseColor(value: string): number[] {
  let hex = value.replace("#", "");
  if (hex.length === 3) hex = hex.replace(/./g, (c) => c + c);
  const n = parseInt(hex, 16);
  return Number.isNaN(n) || hex.length !== 6 ? [61, 139, 255] : [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
const mixRgb = (rgb: number[], target: number[], amount: number) =>
  rgb.map((channel, i) => Math.round(channel + (target[i] - channel) * amount));
const rgbString = (rgb: number[]) => `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`;
const luma = (rgb: number[]) => (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255;

type Matrix = number[];
function multiply(a: Matrix, b: Matrix): Matrix {
  const out = new Array<number>(16);
  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 4; row++) {
      out[col * 4 + row] =
        a[row] * b[col * 4] + a[4 + row] * b[col * 4 + 1] + a[8 + row] * b[col * 4 + 2] + a[12 + row] * b[col * 4 + 3];
    }
  }
  return out;
}
const chain = (...list: Matrix[]) => list.reduce(multiply);
const move = (x: number, y: number, z = 0): Matrix => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];
const stretch = (x: number, y: number): Matrix => [x, 0, 0, 0, 0, y, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
function turn(axis: "x" | "y" | "z", degrees: number): Matrix {
  const r = (degrees * Math.PI) / 180;
  const c = Math.cos(r);
  const s = Math.sin(r);
  if (axis === "x") return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1];
  if (axis === "y") return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1];
  return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
}
const toCss = (m: Matrix) =>
  `matrix3d(${m.map((v) => (Math.abs(v) < 1e-7 ? 0 : Number(v.toFixed(6)))).join(", ")})`;

function measure(scale: number, labelWidth: number, hasLabel: boolean) {
  const w = 224 * scale;
  const h = 176 * scale;
  const tabH = 20 * scale;
  const r = 12 * scale;
  const shoulder = tabH * 0.75;
  const frontTop = tabH + h * 0.3;
  const maxTab = w - r * 2 - shoulder * 2 - 10 * scale;
  const tabW = clamp(hasLabel ? labelWidth + 14 * scale + shoulder : w * 0.34, Math.min(w * 0.3, maxTab), maxTab);
  const tabX = w - r - 5 * scale - shoulder - tabW;
  const docW = w * 0.54;
  return { scale, w, h, tabH, r, shoulder, tabW, tabX, frontTop, frontH: tabH + h - frontTop, docW, docH: docW * 1.22 };
}

function backPath(g: Geometry): string {
  const { w, h, tabX, tabW, tabH, shoulder, r } = g;
  const top = tabH;
  const bottom = tabH + h;
  return [
    `M 0 ${top + r}`,
    `Q 0 ${top} ${r} ${top}`,
    `L ${tabX - shoulder} ${top}`,
    `C ${tabX} ${top} ${tabX} 0 ${tabX + shoulder} 0`,
    `L ${tabX + tabW - shoulder} 0`,
    `C ${tabX + tabW} 0 ${tabX + tabW} ${top} ${tabX + tabW + shoulder} ${top}`,
    `L ${w - r} ${top}`,
    `Q ${w} ${top} ${w} ${top + r}`,
    `L ${w} ${bottom - r}`,
    `Q ${w} ${bottom} ${w - r} ${bottom}`,
    `L ${r} ${bottom}`,
    `Q 0 ${bottom} 0 ${bottom - r}`,
    "Z",
  ].join(" ");
}

function place(rank: number, count: number, phase: Phase, g: Geometry, pointer: number | null): Slot {
  const rest = FLAP_REST[rank] ?? FLAP_REST[FLAP_REST.length - 1];
  const floor = g.tabH + g.h - 5 * g.scale - g.docH / 2;
  const mid = (count - 1) / 2;
  if (phase === "open") {
    const gap = 12 * g.scale;
    const fit = Math.min(0.94, (g.w * 2.3 - gap * (count - 1)) / (count * g.docW));
    const step = g.docW * fit + gap;
    return {
      x: g.w / 2 + (rank - mid) * step,
      y: g.tabH - g.h * 0.02 + SPREAD_DROP[rank] * g.h * 0.7,
      r: SPREAD_TURN[rank] * 0.55,
      s: fit,
    };
  }
  const part = phase === "receive" ? 1.7 : phase === "peek" ? 1.3 : 1;
  const x = g.w / 2 + rest.x * g.w * part;
  if (phase === "rest") return { x, y: floor - rest.rise * g.h, r: rest.r, s: 1 };
  const near = phase === "peek" && pointer != null ? Math.max(0, 1 - Math.abs(pointer - x) / (g.w * 0.32)) : 0;
  const rise = rest.rise + (phase === "receive" ? 0.03 : 0.1);
  return { x, y: floor - rise * g.h - near * near * g.h * 0.09, r: rest.r * 1.6, s: 1 };
}

function Page({ page }: { page: FolderPage }) {
  return (
    <div className="folder-doc" data-busy={page.busy ? "" : undefined} aria-hidden="true">
      <span className="folder-doc-title">{page.title}</span>
      {page.description ? <span className="folder-doc-text">{page.description}</span> : null}
      <span className="folder-doc-line" style={{ width: "92%" }} />
      <span className="folder-doc-line" style={{ width: "84%" }} />
      <span className="folder-doc-line" style={{ width: "88%" }} />
      <span className="folder-doc-block" />
      <span className="folder-doc-line" style={{ width: "80%" }} />
      <span className="folder-doc-line" style={{ width: "62%" }} />
    </div>
  );
}

type ItemState = {
  x: Spring;
  y: Spring;
  r: Spring;
  s: Spring;
  hover: Spring;
  mx: Spring;
  my: Spring;
  alpha: Spring;
  place: "inside" | "out" | "gone";
  rank: number;
  layer: "inside" | "out" | "drag" | "focus";
  elevated: boolean;
  insertUntil: number;
  outX: number;
  outY: number;
  outR: number;
  outS: number;
  outOrder: number;
  localX: number;
  localY: number;
  fresh: boolean;
};

type Drag = {
  index: number;
  id: number;
  clientX: number;
  clientY: number;
  downX: number;
  downY: number;
  grabX: number;
  grabY: number;
  scale: number;
  clip: { left: number; top: number; right: number; bottom: number } | null;
  active: boolean;
  samples: [number, number, number][];
};

export type PaperFolderProps = {
  pages: FolderPage[];
  label?: string;
  color?: string;
  paperColor?: string;
  size?: number;
  /** A page was let go outside the folder: resolve true to let it go (it
   *  fades out until `pages` changes), false to put it back. */
  onItemOut?: (page: FolderPage, index: number) => Promise<boolean>;
  /** Opens the flap a little, as when a page is about to go in. */
  receiving?: boolean;
  draggable?: boolean;
  theme?: "dark" | "light";
  className?: string;
  style?: CSSProperties;
  folderLabel?: string;
  children?: ReactNode;
};

export function PaperFolder({
  pages,
  label,
  color = "#3d8bff",
  paperColor = "#ffffff",
  size = 1,
  onItemOut,
  receiving = false,
  draggable = true,
  theme = "dark",
  className = "",
  style,
  folderLabel,
}: PaperFolderProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const backRef = useRef<HTMLDivElement>(null);
  const frontRef = useRef<HTMLDivElement>(null);
  const groundRef = useRef<HTMLSpanElement>(null);
  const itemRefs = useRef<(HTMLDivElement | null)[]>([]);
  const measureRef = useRef<HTMLSpanElement>(null);
  const wakeRef = useRef<(() => void) | null>(null);
  const [open, setOpen] = useState(false);
  const [labelWidth, setLabelWidth] = useState(0);
  const [outside, setOutside] = useState<number[]>([]);

  const entries = useMemo(() => pages.slice(0, FOLDER_MAX_PAGES), [pages]);
  const count = entries.length;
  const entriesKey = entries.map((p) => p.key).join("|");
  const scale = Math.max(0.3, size);
  const g = measure(scale, labelWidth, Boolean(label));
  const total = g.tabH + g.h;

  useEffect(() => {
    const node = measureRef.current;
    if (!node) return;
    let active = true;
    const read = () => active && setLabelWidth(node.offsetWidth);
    read();
    void document.fonts?.ready.then(read);
    return () => {
      active = false;
    };
  }, [label, scale]);

  const rgb = useMemo(() => parseColor(color), [color]);
  const paper = useMemo(() => parseColor(paperColor), [paperColor]);
  const backTone = mixRgb(rgb, [0, 0, 0], 0.16);

  const settingsRef = useRef({ open, receiving, draggable, onItemOut, entries, entriesKey, count, g });
  settingsRef.current = { open, receiving, draggable, onItemOut, entries, entriesKey, count, g };

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const spring = (value: number): Spring => ({ value, velocity: 0 });
    const state = {
      raf: 0,
      last: 0,
      ready: false,
      hovered: false,
      pressed: false,
      pointerX: 0,
      pointerY: 0,
      deskX: 0,
      deskY: 0,
      hoveredItem: -1,
      phase: "rest" as Phase,
      previous: "rest" as Phase,
      changedAt: 0,
      front: spring(0),
      rx: spring(0),
      ry: spring(0),
      lift: spring(0),
      squash: spring(1),
      items: [] as ItemState[],
      focus: -1,
      drag: null as Drag | null,
      dragReceiving: false,
      receiveUntil: 0,
      suppressClick: false,
      dropCount: 0,
      introStart: -1,
      introDone: reduce,
      appear: reduce ? 1 : 0,
      entriesKey: settingsRef.current.entriesKey,
    };
    if (!reduce) root.style.opacity = "0";

    const syncOutside = () => {
      const list: number[] = [];
      state.items.forEach((item, index) => item.place === "out" && list.push(index));
      setOutside((prev) => (prev.length === list.length && prev.every((v, i) => v === list[i]) ? prev : list));
    };

    const ensureItems = (n: number, time: number) => {
      const s = settingsRef.current;
      if (s.entriesKey !== state.entriesKey) {
        // The pages changed (one deleted, one added): every page is back in.
        state.entriesKey = s.entriesKey;
        state.items.forEach((item) => {
          if (item.place !== "inside") {
            item.place = "inside";
            item.elevated = false;
            item.alpha.value = 1;
          }
        });
        state.focus = -1;
        syncOutside();
      }
      while (state.items.length < n) {
        state.items.push({
          x: spring(0),
          y: spring(0),
          r: spring(0),
          s: spring(1),
          hover: spring(0),
          mx: spring(0),
          my: spring(0),
          alpha: spring(state.ready ? 0 : 1),
          place: "inside",
          rank: 0,
          layer: "inside",
          elevated: false,
          insertUntil: state.ready && !reduce ? time + 0.45 : 0,
          outX: 0,
          outY: 0,
          outR: 0,
          outS: 1,
          outOrder: 0,
          localX: 0,
          localY: 0,
          fresh: true,
        });
      }
      if (state.items.length > n) {
        state.items.length = n;
        if (state.focus >= n) state.focus = -1;
        syncOutside();
      }
    };

    const integrate = (item: Spring, target: number, omega: number, zeta: number, dt: number) => {
      const k = omega * omega;
      const d = 2 * zeta * omega;
      const steps = Math.max(1, Math.ceil(dt / STEP));
      const step = dt / steps;
      for (let i = 0; i < steps; i++) {
        item.velocity += (k * (target - item.value) - d * item.velocity) * step;
        item.value += item.velocity * step;
      }
      return Math.abs(target - item.value) > 0.01 || Math.abs(item.velocity) > 0.01;
    };
    const snap = (item: Spring, value: number) => {
      item.value = value;
      item.velocity = 0;
    };

    const toDesk = (clientX: number, clientY: number) => {
      const box = root.getBoundingClientRect();
      return [
        (clientX - box.left) * (root.offsetWidth / (box.width || 1)),
        (clientY - box.top) * (root.offsetHeight / (box.height || 1)),
      ];
    };

    const clipBounds = () => {
      const box = root.getBoundingClientRect();
      let left = 0;
      let top = 0;
      let right = window.innerWidth;
      let bottom = window.innerHeight;
      for (let node = root.parentElement; node && node !== document.body; node = node.parentElement) {
        const computed = getComputedStyle(node);
        if (/(hidden|clip|auto|scroll)/.test(`${computed.overflowX} ${computed.overflowY}`)) {
          const rect = node.getBoundingClientRect();
          left = Math.max(left, rect.left);
          top = Math.max(top, rect.top);
          right = Math.min(right, rect.right);
          bottom = Math.min(bottom, rect.bottom);
          break;
        }
      }
      const kx = root.offsetWidth / (box.width || 1);
      const ky = root.offsetHeight / (box.height || 1);
      return {
        left: (left - box.left) * kx,
        top: (top - box.top) * ky,
        right: (right - box.left) * kx,
        bottom: (bottom - box.top) * ky,
      };
    };

    const overFolder = (x: number, y: number) => {
      const { g: geo } = settingsRef.current;
      return x >= 0 && x <= geo.w && y >= 0 && y <= geo.tabH + geo.h;
    };

    const inPocket = (item: ItemState) => {
      const { g: geo } = settingsRef.current;
      if (state.front.value < -45) return false;
      const halfW = (geo.docW * item.s.value) / 2;
      const halfH = (geo.docH * item.s.value) / 2;
      return (
        item.y.value + halfH > geo.frontTop + 4 * geo.scale && item.x.value + halfW > 0 && item.x.value - halfW < geo.w
      );
    };

    const velocityOf = (samples: Drag["samples"]) => {
      if (samples.length < 2) return [0, 0];
      const first = samples[0];
      const last = samples[samples.length - 1];
      const span = Math.max(0.016, (last[0] - first[0]) / 1000);
      return [(last[1] - first[1]) / span, (last[2] - first[2]) / span];
    };

    const phaseOf = (time: number): Phase => {
      const s = settingsRef.current;
      if (s.open) return "open";
      if (s.receiving || state.dragReceiving || time < state.receiveUntil) return "receive";
      if (state.hovered && !state.drag?.active) return "peek";
      return "rest";
    };

    const slotFor = (rank: number, inside: number, phase: Phase) => {
      const { g: geo } = settingsRef.current;
      const pointer = state.hovered ? ((state.pointerX + 1) / 2) * geo.w : null;
      return place(rank, inside, phase, geo, pointer);
    };

    const frame = (now: number) => {
      state.raf = 0;
      const s = settingsRef.current;
      const geo = s.g;
      const time = now / 1000;
      ensureItems(s.count, time);
      const dt = state.last ? Math.min(0.05, (now - state.last) / 1000) : 1 / 60;
      state.last = now;
      const zeta = reduce ? 1 : 0.71;
      const itemOmega = TAU * 2.1;
      const soft = TAU * 1.6;
      const phase = phaseOf(time);
      if (phase !== state.phase) {
        state.previous = state.phase;
        state.phase = phase;
        state.changedAt = now;
      }
      const elapsed = (now - state.changedAt) / 1000;
      let busy = time < state.receiveUntil;

      const ranks: number[] = [];
      state.items.forEach((item, index) => item.place === "inside" && ranks.push(index));
      const inside = ranks.length;
      ranks.forEach((index, rank) => {
        state.items[index].rank = rank;
      });
      if (state.focus >= 0 && phase !== "open" && state.items[state.focus]?.place === "inside") state.focus = -1;

      // Entrance: the pages drop in from above and the flap closes over them.
      if (state.introStart < 0 && !state.introDone) {
        write();
        state.last = 0;
        return;
      }
      const introTime = state.introDone ? Infinity : time - state.introStart;
      const closeAt = 0.16 + inside * 0.085 + 0.3;
      const holding = introTime < closeAt;
      if (!state.introDone && introTime > closeAt + 1) state.introDone = true;
      if (!state.introDone) busy = true;
      state.appear = state.introDone ? 1 : 1 - (1 - clamp(introTime / 0.34, 0, 1)) ** 3;
      const dropAt = (rank: number) => 0.16 + (inside - 1 - rank) * 0.085;

      const closing = state.previous === "open" && phase !== "open";
      const frontDelay = closing && !reduce ? 0.06 + 0.035 * inside : 0;
      const frontPhase = elapsed < frontDelay ? state.previous : phase;
      const frontTarget = holding ? -42 : FLAP_ANGLES[frontPhase];

      if (!state.ready) {
        state.ready = true;
        snap(state.front, frontTarget);
        state.items.forEach((item) => {
          const slot = slotFor(item.rank, inside, phase);
          snap(item.x, slot.x);
          snap(item.y, state.introDone ? slot.y : slot.y - (geo.h * 0.8 + geo.docH * 0.5));
          snap(item.r, slot.r);
          snap(item.s, slot.s);
          snap(item.alpha, state.introDone ? 1 : 0);
          item.fresh = false;
        });
      }

      busy = integrate(state.front, frontTarget, TAU * 2, zeta, dt) || busy;
      if (state.front.value > 0) {
        state.front.value = -state.front.value;
        state.front.velocity = -state.front.velocity * 0.34;
      }
      if (elapsed < frontDelay) busy = true;

      const engaged = state.hovered && !reduce;
      busy = integrate(state.rx, engaged ? -state.pointerY * 4 : 0, soft, 1, dt) || busy;
      busy = integrate(state.ry, engaged ? state.pointerX * 5 : 0, soft, 1, dt) || busy;
      busy = integrate(state.lift, state.hovered && phase !== "open" ? 1 : 0, soft, 1, dt) || busy;
      busy = integrate(state.squash, state.pressed ? 0.975 : 1, TAU * 3.2, 0.6, dt) || busy;

      const opening = phase === "open" && state.previous !== "open";
      const drag = state.drag?.active ? state.drag : null;
      const hover = state.hoveredItem;
      const hovering = !drag && hover >= 0 ? state.items[hover] : null;
      const lead = hovering && hovering.place === "inside" && phase === "open" ? slotFor(hovering.rank, inside, "open") : null;
      const focusScale = clamp(((geo.tabH + geo.h) * 1.18) / geo.docH, 1.2, 2.2);

      state.items.forEach((item, index) => {
        if (item.fresh) {
          // A page that arrived after the entrance falls in from above.
          const slot = slotFor(item.rank, inside, "rest");
          snap(item.x, slot.x);
          snap(item.y, reduce ? slot.y : geo.frontTop - geo.docH * 1.4);
          snap(item.r, slot.r + (index % 2 ? 8 : -8));
          item.fresh = false;
        }
        let target: Slot;
        let omega = itemOmega;
        let damping = zeta;
        let lift = 0;
        let fade = 1;
        let magnet = false;
        if (item.place === "gone") {
          target = { x: item.outX, y: item.outY, r: item.outR, s: item.outS * 0.85 };
          fade = 0;
          item.layer = "out";
        } else if (state.focus === index) {
          target = { x: geo.w / 2, y: geo.tabH + geo.h * 0.36, r: 0, s: focusScale };
          lift = 2.4;
          item.layer = "focus";
        } else if (drag && drag.index === index) {
          const [vx] = velocityOf(drag.samples);
          target = {
            x: state.deskX + drag.grabX,
            y: state.deskY + drag.grabY,
            r: clamp(vx * 0.012, -14, 14),
            s: drag.scale * 1.05,
          };
          omega = TAU * 5;
          damping = 0.78;
          lift = 1.4;
          if (!item.elevated && !inPocket(item)) item.elevated = true;
          item.layer = item.elevated ? "drag" : "inside";
        } else if (item.place === "out") {
          target = { x: item.outX, y: item.outY, r: item.outR, s: item.outS };
          lift = hover === index ? 1 : 0.15;
          magnet = hover === index;
          item.layer = "out";
        } else {
          const delay = reduce ? 0 : opening ? (0.05 + item.rank * 0.045) : item.rank * 0.03;
          const active = elapsed >= delay ? phase : state.previous;
          target = slotFor(item.rank, inside, active);
          if (elapsed < delay) busy = true;
          if (!state.introDone && introTime < dropAt(item.rank)) {
            target = { ...target, y: target.y - (geo.h * 0.8 + geo.docH * 0.5), r: target.r + (item.rank % 2 ? 9 : -7) };
            fade = 0;
            item.layer = "inside";
          } else if (item.insertUntil > time) {
            busy = true;
            target = { ...target, y: Math.min(target.y, geo.frontTop - geo.docH * 0.5 * target.s - 8 * geo.scale) };
            item.layer = "drag";
            lift = 0.6;
          } else {
            item.insertUntil = 0;
            item.elevated = false;
            item.layer = "inside";
            if (lead && active === "open") {
              if (hover === index) {
                target = { ...target, y: target.y - 6 * geo.scale, r: target.r * 0.2, s: target.s * 1.05 };
                lift = 1;
                magnet = true;
              } else {
                const distance = target.x - lead.x;
                target = {
                  ...target,
                  x: target.x + Math.sign(distance) * 12 * geo.scale * Math.max(0, 1 - Math.abs(distance) / (geo.w * 1.1)),
                };
                lift = 0.2;
              }
            } else if (active === "open") {
              lift = 0.2;
            }
          }
        }
        busy = integrate(item.x, target.x, omega, damping, dt) || busy;
        busy = integrate(item.y, target.y, omega, damping, dt) || busy;
        if (item.layer === "inside") {
          const tilt = (item.r.value * Math.PI) / 180;
          const reach = ((geo.docW * Math.abs(Math.sin(tilt)) + geo.docH * Math.abs(Math.cos(tilt))) * item.s.value) / 2;
          const floor = geo.tabH + geo.h - 2 * geo.scale - reach;
          if (item.y.value > floor) {
            item.y.value = floor;
            if (item.y.velocity > 0) item.y.velocity *= -0.25;
          }
        }
        busy = integrate(item.r, target.r, omega, damping, dt) || busy;
        busy = integrate(item.s, target.s, itemOmega, zeta, dt) || busy;
        busy = integrate(item.hover, lift, itemOmega, zeta, dt) || busy;
        busy = integrate(item.alpha, fade, TAU * 3, 1, dt) || busy;
        busy = integrate(item.mx, magnet ? item.localX * 7 * geo.scale : 0, soft, 0.85, dt) || busy;
        busy = integrate(item.my, magnet ? item.localY * 7 * geo.scale : 0, soft, 0.85, dt) || busy;
      });

      write();
      if (busy || drag) state.raf = requestAnimationFrame(frame);
      else state.last = 0;
    };

    const write = () => {
      const { g: geo, count: n } = settingsRef.current;
      const { w, h, tabH, frontH, docW, docH, scale: k } = geo;
      const pivotX = w / 2;
      const pivotY = tabH + h / 2;
      const zoom = (1 + state.lift.value * 0.012) * state.squash.value * (0.94 + 0.06 * state.appear);
      root.style.opacity = state.appear < 0.999 ? state.appear.toFixed(3) : "";
      const desk = chain(
        move(pivotX, pivotY),
        turn("x", state.rx.value),
        turn("y", state.ry.value),
        stretch(zoom, zoom),
        move(-pivotX, -pivotY),
      );
      const theta = state.front.value;
      const angle = (theta * Math.PI) / 180;
      if (backRef.current) {
        backRef.current.style.transform = toCss(desk);
        backRef.current.style.setProperty("--folder-label", (1 - clamp((-theta - 18) / 26, 0, 1)).toFixed(3));
      }
      const facing = Math.sin(angle) * 0.5 + Math.cos(angle) * 0.86;
      const light = facing / 0.86;
      if (frontRef.current) {
        frontRef.current.style.transform = toCss(chain(desk, move(0, tabH + h, 2 * k), turn("x", theta), move(0, -frontH)));
        frontRef.current.style.setProperty("--folder-glint", clamp((light - 1) * 0.9, 0, 0.18).toFixed(3));
        frontRef.current.style.setProperty("--folder-dim", clamp((1 - light) * 0.22, 0, 0.5).toFixed(3));
      }
      if (groundRef.current) {
        groundRef.current.style.transform = toCss(multiply(desk, move(0, tabH + h)));
        groundRef.current.style.opacity = (0.75 + state.lift.value * 0.25).toFixed(3);
      }
      const outs = state.items
        .map((item, index) => [item, index] as const)
        .filter(([item]) => item.layer === "out")
        .sort((a, b) => a[0].outOrder - b[0].outOrder)
        .map(([, index]) => index);
      state.items.forEach((item, index) => {
        const node = itemRefs.current[index];
        if (!node) return;
        const z = 3 * k + item.hover.value * 26 * k;
        node.style.transform = toCss(
          chain(
            desk,
            move(item.x.value + item.mx.value, item.y.value + item.my.value, z),
            turn("z", item.r.value),
            stretch(item.s.value, item.s.value),
            move(-docW / 2, -docH / 2),
          ),
        );
        let layer = 10 + n - item.rank;
        if (item.layer === "inside" && state.phase === "open" && state.hoveredItem === index) layer = 30;
        if (item.layer === "out") layer = LAYERS.out + outs.indexOf(index);
        if (item.layer === "drag") layer = LAYERS.drag;
        if (item.layer === "focus") layer = LAYERS.focus;
        node.style.zIndex = String(layer);
        node.style.setProperty("--folder-lift", clamp(item.hover.value, 0, 2.4).toFixed(3));
        node.style.opacity = item.alpha.value < 0.995 ? Math.max(0, item.alpha.value).toFixed(3) : "";
        node.style.pointerEvents = item.place === "gone" ? "none" : "";
      });
    };

    const wake = () => {
      if (!state.raf) state.raf = requestAnimationFrame(frame);
    };
    wakeRef.current = wake;

    const putBack = (index: number) => {
      const item = state.items[index];
      if (!item || item.place === "inside") return;
      item.place = "inside";
      item.elevated = false;
      if (!reduce) {
        item.insertUntil = performance.now() / 1000 + 0.24;
        state.receiveUntil = item.insertUntil + 0.14;
      }
      syncOutside();
      wake();
    };

    const startDrag = (drag: Drag) => {
      const item = state.items[drag.index];
      if (!item) return;
      drag.active = true;
      drag.grabX = item.x.value - drag.downX;
      drag.grabY = item.y.value - drag.downY;
      drag.scale = item.place === "out" ? item.outS : item.s.value;
      drag.clip = clipBounds();
      state.suppressClick = true;
      if (state.focus === drag.index) state.focus = -1;
      item.elevated = item.place === "out" || !inPocket(item);
      root.dataset.dragging = "";
    };

    const drop = (drag: Drag, cancelled: boolean) => {
      const s = settingsRef.current;
      const item = state.items[drag.index];
      state.dragReceiving = false;
      delete root.dataset.dragging;
      if (!item) return;
      const [vx, vy] = cancelled ? [0, 0] : velocityOf(drag.samples);
      if (overFolder(state.deskX, state.deskY)) {
        if (item.place === "out" || item.elevated) {
          item.place = "out";
          putBack(drag.index);
        }
        item.elevated = false;
        return;
      }
      const clip = drag.clip ?? clipBounds();
      const halfW = (s.g.docW * drag.scale) / 2;
      const halfH = (s.g.docH * drag.scale) / 2;
      const x = state.deskX + drag.grabX + clamp(vx, -2400, 2400) * 0.09;
      const y = state.deskY + drag.grabY + clamp(vy, -2400, 2400) * 0.09;
      const wasOut = item.place === "out";
      item.place = "out";
      item.elevated = true;
      const margin = 8 * s.g.scale;
      const reachX = halfW * 1.08 + margin;
      const reachY = halfH * 1.08 + margin;
      item.outX = clamp(x, clip.left + reachX, Math.max(clip.left + reachX, clip.right - reachX));
      item.outY = clamp(y, clip.top + reachY, Math.max(clip.top + reachY, clip.bottom - reachY));
      item.outR = clamp(item.r.value * 0.5 + clamp(vx, -2400, 2400) * 0.003 + DROP_TURN[drag.index % 6] * 0.6, -12, 12);
      item.outS = drag.scale;
      state.dropCount += 1;
      item.outOrder = state.dropCount;
      syncOutside();
      if (wasOut || !s.onItemOut) return;
      const key = s.entriesKey;
      void s.onItemOut(s.entries[drag.index], drag.index).then((gone) => {
        if (state.entriesKey !== key || item.place !== "out") return;
        if (gone) {
          item.place = "gone";
          syncOutside();
          wake();
        } else {
          putBack(drag.index);
        }
      });
    };

    const onMove = (event: PointerEvent) => {
      const drag = state.drag;
      if (drag && event.pointerId === drag.id) {
        const [x, y] = toDesk(event.clientX, event.clientY);
        state.deskX = x;
        state.deskY = y;
        const now = performance.now();
        drag.samples.push([now, x, y]);
        while (drag.samples.length > 2 && now - drag.samples[0][0] > 100) drag.samples.shift();
        if (!drag.active) {
          const threshold = event.pointerType === "touch" ? 8 : 4;
          if (Math.hypot(event.clientX - drag.clientX, event.clientY - drag.clientY) > threshold) startDrag(drag);
        }
        if (drag.active) {
          const item = state.items[drag.index];
          state.dragReceiving = Boolean(item && (item.place === "out" || item.elevated) && overFolder(x, y));
        }
        wake();
      }
      if (event.pointerType === "touch") return;
      const box = root.getBoundingClientRect();
      state.pointerX = clamp(((event.clientX - box.left) / box.width) * 2 - 1, -1.5, 1.5);
      state.pointerY = clamp(((event.clientY - box.top) / box.height) * 2 - 1, -1.5, 1.5);
      const target = (event.target as Element | null)?.closest?.("[data-folder-item]");
      const index = target && root.contains(target) ? Number(target.getAttribute("data-folder-item")) : -1;
      state.hoveredItem = index;
      if (target && index >= 0 && !state.drag?.active) {
        const rect = target.getBoundingClientRect();
        const item = state.items[index];
        if (item) {
          item.localX = clamp(((event.clientX - rect.left) / rect.width) * 2 - 1, -1, 1);
          item.localY = clamp(((event.clientY - rect.top) / rect.height) * 2 - 1, -1, 1);
        }
      }
      state.hovered = true;
      wake();
    };

    const onLeave = (event: PointerEvent) => {
      if (event.pointerType === "touch" || state.drag?.active) return;
      state.hovered = false;
      state.pressed = false;
      state.hoveredItem = -1;
      wake();
    };

    const onDown = (event: PointerEvent) => {
      if (event.button > 0) return;
      state.suppressClick = false;
      const target = (event.target as Element | null)?.closest?.("[data-folder-item]");
      if (target && root.contains(target) && settingsRef.current.draggable) {
        const [x, y] = toDesk(event.clientX, event.clientY);
        state.deskX = x;
        state.deskY = y;
        state.drag = {
          index: Number(target.getAttribute("data-folder-item")),
          id: event.pointerId,
          clientX: event.clientX,
          clientY: event.clientY,
          downX: x,
          downY: y,
          grabX: 0,
          grabY: 0,
          scale: 1,
          clip: null,
          active: false,
          samples: [[performance.now(), x, y]],
        };
        try {
          (target as HTMLElement).setPointerCapture(event.pointerId);
        } catch {
          // The pointer is still tracked through the window listeners.
        }
      } else {
        state.pressed = true;
      }
      wake();
    };

    const onUp = (event: PointerEvent) => {
      state.pressed = false;
      const drag = state.drag;
      if (drag && event.pointerId === drag.id) {
        state.drag = null;
        if (drag.active) drop(drag, event.type === "pointercancel");
      }
      wake();
    };

    const onClick = (event: MouseEvent) => {
      const target = (event.target as Element | null)?.closest?.("[data-folder-item]");
      if (state.suppressClick) {
        state.suppressClick = false;
        if (target) event.stopPropagation();
        return;
      }
      if (target && root.contains(target)) {
        const index = Number(target.getAttribute("data-folder-item"));
        const item = state.items[index];
        if (settingsRef.current.open || item?.place === "out" || state.focus === index) {
          event.stopPropagation();
          state.focus = state.focus === index ? -1 : index;
          wake();
          return;
        }
      }
      if (state.focus >= 0) {
        state.focus = -1;
        wake();
        return;
      }
      setOpen((v) => !v);
    };

    const onDocumentDown = (event: PointerEvent) => {
      if (root.contains(event.target as Node)) return;
      if (state.focus >= 0) {
        state.focus = -1;
        wake();
      }
      setOpen(false);
    };

    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (state.focus >= 0) {
        state.focus = -1;
        wake();
        return;
      }
      setOpen(false);
    };

    root.addEventListener("pointermove", onMove);
    root.addEventListener("pointerleave", onLeave);
    root.addEventListener("pointerdown", onDown);
    root.addEventListener("click", onClick, true);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
    document.addEventListener("pointerdown", onDocumentDown);
    document.addEventListener("keydown", onKey);

    let observer: IntersectionObserver | null = null;
    const beginIntro = () => {
      state.introStart = performance.now() / 1000;
      wake();
    };
    if (!reduce) {
      if (typeof IntersectionObserver === "undefined") beginIntro();
      else {
        observer = new IntersectionObserver(
          (list) => {
            if (!list.some((entry) => entry.isIntersecting)) return;
            observer?.disconnect();
            beginIntro();
          },
          { threshold: 0.2 },
        );
        observer.observe(root);
      }
    }
    wake();

    return () => {
      cancelAnimationFrame(state.raf);
      wakeRef.current = null;
      root.removeEventListener("pointermove", onMove);
      root.removeEventListener("pointerleave", onLeave);
      root.removeEventListener("pointerdown", onDown);
      root.removeEventListener("click", onClick, true);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
      document.removeEventListener("pointerdown", onDocumentDown);
      document.removeEventListener("keydown", onKey);
      observer?.disconnect();
    };
  }, []);

  useEffect(() => {
    wakeRef.current?.();
  });

  const vars = {
    "--folder-base": rgbString(rgb),
    "--folder-front-top": rgbString(mixRgb(rgb, [255, 255, 255], 0.12)),
    "--folder-front-bottom": rgbString(mixRgb(rgb, [0, 0, 0], 0.06)),
    "--folder-inside-top": rgbString(mixRgb(rgb, [0, 0, 0], 0.08)),
    "--folder-inside-bottom": rgbString(backTone),
    "--folder-tab-ink": luma(backTone) > 0.6 ? "rgba(0, 0, 0, 0.72)" : "rgba(255, 255, 255, 0.92)",
    "--folder-paper": rgbString(paper),
    "--folder-paper-ink": rgbString(mixRgb(paper, [0, 0, 0], 0.11)),
    "--folder-paper-ink-strong": rgbString(mixRgb(paper, [0, 0, 0], 0.28)),
    "--folder-paper-text": rgbString(mixRgb(paper, [0, 0, 0], 0.72)),
    "--folder-w": `${g.w}px`,
    "--folder-h": `${g.h}px`,
    "--folder-tab-h": `${g.tabH}px`,
    "--folder-front-h": `${g.frontH}px`,
    "--folder-r": `${g.r}px`,
    "--folder-doc-w": `${g.docW}px`,
    "--folder-doc-h": `${g.docH}px`,
    "--folder-depth": `${Math.round(Math.max(g.w, g.h) * 5)}px`,
    "--folder-scale": scale,
    ...style,
  } as CSSProperties;
  const shape = backPath(g);

  return (
    <div
      ref={rootRef}
      className={`folder-root${className ? ` ${className}` : ""}`}
      data-theme={theme}
      data-open={open ? "" : undefined}
      data-draggable={draggable ? "" : undefined}
      style={vars}
    >
      <div
        className="folder-stage"
        role="button"
        tabIndex={0}
        aria-expanded={open}
        aria-label={folderLabel ?? label}
        onKeyDown={(event) => {
          if (event.target !== event.currentTarget) return;
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            setOpen((v) => !v);
          }
        }}
      >
        <span ref={groundRef} className="folder-layer folder-ground" aria-hidden="true" />
        <div ref={backRef} className="folder-layer folder-back" aria-hidden="true">
          <div className="folder-back-fill" style={{ clipPath: `path('${shape}')` }} />
          <svg className="folder-back-rim" width={g.w} height={total} viewBox={`0 0 ${g.w} ${total}`}>
            <path className="folder-focus" d={shape} />
          </svg>
          {label ? (
            <span className="folder-tab-text" style={{ left: g.tabX, width: g.tabW }}>
              {label}
            </span>
          ) : null}
        </div>
        {entries.map((page, index) => (
          <div
            key={index}
            ref={(node) => {
              itemRefs.current[index] = node;
            }}
            className="folder-layer folder-item"
            data-folder-item={index}
            role={open || outside.includes(index) ? "button" : undefined}
            aria-label={page.title}
            tabIndex={-1}
          >
            <Page page={page} />
          </div>
        ))}
        <div ref={frontRef} className="folder-layer folder-front" aria-hidden="true">
          <div className="folder-face" />
        </div>
      </div>
      {label ? (
        <span ref={measureRef} className="folder-tab-text folder-measure" aria-hidden="true">
          {label}
        </span>
      ) : null}
    </div>
  );
}
