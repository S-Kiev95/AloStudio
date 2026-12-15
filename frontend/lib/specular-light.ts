/**
 * Specular rim light for every button (`.specular`, `.lit-tube-solid`), after
 * React Bits «SpecularButton». The light itself is CSS (globals.css): a ring
 * with a conic gradient aimed by `--sb-angle`, dimmed by `--sb-level`, a glow
 * leaning the same way and a pool at `--sb-x`/`--sb-y`. This one listener moves
 * the light of every button to the part of its edge nearest the pointer, so the
 * effect costs nothing per button (no WebGL context each, which browsers cap
 * at ~16).
 */

const SELECTOR = ".lit-tube-solid, .specular";
/** Distance in px at which the light starts to follow the pointer. */
const PROXIMITY = 250;
/** Share of the light that stays on when the pointer is away. */
const IDLE = 0.35;

const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));

type Light = { angle: number; level: number; x: number; y: number };

/** Angle in CSS conic degrees (0 = up, clockwise) from the button's centre to a point. */
const conicAngle = (dx: number, dy: number) => (Math.atan2(dx, -dy) * 180) / Math.PI;

function aim(rect: DOMRect, pointer: { x: number; y: number } | null): Light {
  const halfX = rect.width / 2;
  const halfY = rect.height / 2;
  const cx = rect.left + halfX;
  const cy = rect.top + halfY;
  // At rest the light sits on the top-left corner.
  const inset = Math.min(10, halfY);
  const rest = { angle: conicAngle(-(halfX - inset), -(halfY - inset)), level: IDLE, x: 18, y: 15 };
  if (!pointer) return rest;

  const dx = Math.max(rect.left - pointer.x, 0, pointer.x - rect.right);
  const dy = Math.max(rect.top - pointer.y, 0, pointer.y - rect.bottom);
  const t = clamp(1 - Math.hypot(dx, dy) / PROXIMITY, 0, 1);
  const near = t * t * (3 - 2 * t);
  if (near === 0) return rest;

  // The point of the edge nearest the pointer (pushed out to the edge when inside).
  let ex = clamp(pointer.x, rect.left, rect.right);
  let ey = clamp(pointer.y, rect.top, rect.bottom);
  if (dx === 0 && dy === 0) {
    const toX = halfX - Math.abs(pointer.x - cx);
    const toY = halfY - Math.abs(pointer.y - cy);
    if (toX < toY) ex = pointer.x < cx ? rect.left : rect.right;
    else ey = pointer.y < cy ? rect.top : rect.bottom;
  }
  return {
    angle: conicAngle(ex - cx, ey - cy),
    level: IDLE + (1 - IDLE) * near,
    x: clamp(((pointer.x - rect.left) / rect.width) * 100, 0, 100),
    y: clamp(((pointer.y - rect.top) / rect.height) * 100, 0, 100),
  };
}

export function listenForSpecularLight(): () => void {
  const lights = new WeakMap<HTMLElement, Light>();
  let pointer: { x: number; y: number } | null = null;
  let raf = 0;

  const update = () => {
    raf = 0;
    const height = window.innerHeight;
    document.querySelectorAll<HTMLElement>(SELECTOR).forEach((el) => {
      const rect = el.getBoundingClientRect();
      if (!rect.width || rect.bottom < -PROXIMITY || rect.top > height + PROXIMITY) return;
      const next = aim(rect, pointer);
      const prev = lights.get(el);
      // Keep the angle continuous so the light glides the short way round.
      if (prev) next.angle += 360 * Math.round((prev.angle - next.angle) / 360);
      if (
        prev &&
        Math.abs(prev.angle - next.angle) < 0.5 &&
        Math.abs(prev.level - next.level) < 0.01 &&
        Math.abs(prev.x - next.x) < 1 &&
        Math.abs(prev.y - next.y) < 1
      ) {
        return;
      }
      lights.set(el, next);
      el.style.setProperty("--sb-angle", `${next.angle.toFixed(1)}deg`);
      el.style.setProperty("--sb-level", next.level.toFixed(3));
      el.style.setProperty("--sb-x", `${next.x.toFixed(1)}%`);
      el.style.setProperty("--sb-y", `${next.y.toFixed(1)}%`);
    });
  };

  const schedule = () => {
    if (!raf) raf = requestAnimationFrame(update);
  };
  const onMove = (event: PointerEvent) => {
    pointer = { x: event.clientX, y: event.clientY };
    schedule();
  };
  const onEnd = (event: PointerEvent) => {
    if (event.pointerType === "mouse") return;
    pointer = null;
    schedule();
  };
  const onLeave = () => {
    pointer = null;
    schedule();
  };

  window.addEventListener("pointermove", onMove, { passive: true });
  window.addEventListener("pointerdown", onMove, { passive: true });
  window.addEventListener("pointerup", onEnd, { passive: true });
  window.addEventListener("pointercancel", onEnd, { passive: true });
  window.addEventListener("scroll", schedule, { passive: true, capture: true });
  document.documentElement.addEventListener("pointerleave", onLeave);
  schedule();

  return () => {
    cancelAnimationFrame(raf);
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerdown", onMove);
    window.removeEventListener("pointerup", onEnd);
    window.removeEventListener("pointercancel", onEnd);
    window.removeEventListener("scroll", schedule, { capture: true });
    document.documentElement.removeEventListener("pointerleave", onLeave);
  };
}

/**
 * Border glow for every card and modal (`.glass-card`, `dialog.glass-dialog`),
 * after React Bits «BorderGlow». The light is CSS (globals.css): a cobalt mesh
 * on the edge and a soft halo, both inside a cone aimed by `--bg-angle` and
 * shown by `--bg-edge` (0 at the centre, 100 at the edge). One listener aims
 * the card under the pointer, so plain cards and forms need no wrapper.
 */
const GLOW_SELECTOR = ".glass-card, dialog.glass-dialog";

export function listenForBorderGlow(): () => void {
  let lit: HTMLElement | null = null;
  let pointer: { x: number; y: number; target: Element | null } | null = null;
  let raf = 0;

  const off = (el: HTMLElement | null) => el?.style.setProperty("--bg-edge", "0");

  const update = () => {
    raf = 0;
    const card = (pointer?.target?.closest(GLOW_SELECTOR) as HTMLElement | null) ?? null;
    if (card !== lit) {
      off(lit);
      lit = card;
    }
    if (!card || !pointer) return;
    const rect = card.getBoundingClientRect();
    const halfX = rect.width / 2;
    const halfY = rect.height / 2;
    if (!halfX || !halfY) return;
    const dx = pointer.x - (rect.left + halfX);
    const dy = pointer.y - (rect.top + halfY);
    const edge = clamp(Math.max(Math.abs(dx) / halfX, Math.abs(dy) / halfY), 0, 1);
    card.style.setProperty("--bg-edge", (edge * 100).toFixed(1));
    card.style.setProperty("--bg-angle", `${conicAngle(dx, dy).toFixed(1)}deg`);
  };

  const schedule = () => {
    if (!raf) raf = requestAnimationFrame(update);
  };
  const onMove = (event: PointerEvent) => {
    if (event.pointerType !== "mouse" && event.pointerType !== "pen") return;
    pointer = { x: event.clientX, y: event.clientY, target: event.target as Element | null };
    schedule();
  };
  const onLeave = () => {
    pointer = null;
    schedule();
  };

  window.addEventListener("pointermove", onMove, { passive: true });
  document.documentElement.addEventListener("pointerleave", onLeave);

  return () => {
    cancelAnimationFrame(raf);
    off(lit);
    window.removeEventListener("pointermove", onMove);
    document.documentElement.removeEventListener("pointerleave", onLeave);
  };
}
