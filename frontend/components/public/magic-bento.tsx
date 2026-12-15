"use client";

import { prefersReducedMotion } from "@/lib/motion/neon-motion";
import { useEffect, useRef, type ReactNode } from "react";

/**
 * Bento grid after React Bits «MagicBento», trimmed to what the landing uses:
 * a light that follows the cursor inside the hovered card, card edges that
 * light up near the cursor (across neighbouring cards too), a ring of light
 * across the grid on click, and cards rising in one by one on first view.
 * The light is CSS (globals.css, `.magic-bento*`); one pointer listener and a
 * short rAF loop write each card's `--mb-*` variables.
 */

export type MagicBentoItem = {
  key: string;
  content: ReactNode;
  /** Grid placement and inner layout, e.g. "md:col-span-5 md:row-span-2". */
  className?: string;
};

type Props = {
  items: MagicBentoItem[];
  /** Grid template, e.g. "grid gap-3 md:grid-cols-12". */
  className?: string;
  /** Size of the cursor light, in px. */
  spotlightRadius?: number;
};

const STAGGER = 80;

export function MagicBento({
  items,
  className = "",
  spotlightRadius = 280,
}: Props) {
  const rootRef = useRef<HTMLDivElement>(null);
  const cardRefs = useRef<(HTMLDivElement | null)[]>([]);

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const reduced = prefersReducedMotion();
    const cards = () =>
      cardRefs.current.filter((card): card is HTMLDivElement => Boolean(card));

    const pointer = { x: -1e5, y: -1e5, inside: false };
    const light = { x: -1e5, y: -1e5, near: 0, ready: false };
    const hot = new WeakMap<HTMLDivElement, number>();
    const wave = { x: 0, y: 0, t: -1, duration: 1.1, reach: 800 };
    let raf = 0;
    let last = 0;

    const frame = (now: number) => {
      raf = 0;
      const dt = Math.min(0.05, (now - last) / 1000 || 0);
      last = now;
      const bounds = root.getBoundingClientRect();
      const margin = spotlightRadius * 0.5;
      const near =
        pointer.inside &&
        pointer.x > bounds.left - margin &&
        pointer.x < bounds.right + margin &&
        pointer.y > bounds.top - margin &&
        pointer.y < bounds.bottom + margin
          ? 1
          : 0;
      if (!light.ready && near) {
        light.x = pointer.x;
        light.y = pointer.y;
        light.ready = true;
      }
      let busy = false;
      const follow = reduced ? 1 : 1 - Math.exp(-dt / 0.05);
      light.x += (pointer.x - light.x) * follow;
      light.y += (pointer.y - light.y) * follow;
      if (Math.abs(pointer.x - light.x) + Math.abs(pointer.y - light.y) > 0.3)
        busy = true;
      light.near +=
        (near - light.near) *
        (1 - Math.exp(-dt / (near > light.near ? 0.12 : 0.4)));
      if (Math.abs(near - light.near) < 0.002) light.near = near;
      else busy = true;

      let waveRadius = 0;
      let waveAlpha = 0;
      if (wave.t >= 0) {
        wave.t += dt;
        const progress = Math.min(1, wave.t / wave.duration);
        waveRadius = wave.reach * (1 - Math.pow(1 - progress, 2.2));
        waveAlpha = Math.pow(1 - progress, 1.3);
        if (progress >= 1) {
          wave.t = -1;
          waveAlpha = 0;
        } else busy = true;
      }

      for (const card of cards()) {
        const rect = card.getBoundingClientRect();
        const px = pointer.x - rect.left;
        const py = pointer.y - rect.top;
        const inside =
          pointer.inside &&
          px >= 0 &&
          py >= 0 &&
          px <= rect.width &&
          py <= rect.height;
        const target = inside ? 1 : 0;
        let value = hot.get(card) ?? 0;
        value +=
          (target - value) *
          (1 - Math.exp(-dt / (target > value ? 0.14 : 0.32)));
        if (Math.abs(target - value) < 0.002) value = target;
        else busy = true;
        hot.set(card, value);
        card.style.setProperty(
          "--mb-x",
          `${(light.x - rect.left).toFixed(1)}px`,
        );
        card.style.setProperty(
          "--mb-y",
          `${(light.y - rect.top).toFixed(1)}px`,
        );
        card.style.setProperty("--mb-near", light.near.toFixed(3));
        card.style.setProperty("--mb-hot", value.toFixed(3));
        card.style.setProperty(
          "--mb-wx",
          `${(wave.x - rect.left).toFixed(1)}px`,
        );
        card.style.setProperty(
          "--mb-wy",
          `${(wave.y - rect.top).toFixed(1)}px`,
        );
        card.style.setProperty("--mb-wr", `${waveRadius.toFixed(1)}px`);
        card.style.setProperty("--mb-wa", waveAlpha.toFixed(3));
      }
      if (busy) raf = requestAnimationFrame(frame);
    };

    const wake = () => {
      if (raf) return;
      last = performance.now();
      raf = requestAnimationFrame(frame);
    };

    const onMove = (event: PointerEvent) => {
      pointer.x = event.clientX;
      pointer.y = event.clientY;
      pointer.inside = true;
      wake();
    };
    const onOut = (event: PointerEvent) => {
      if (event.relatedTarget) return;
      pointer.inside = false;
      wake();
    };
    const onClick = (event: MouseEvent) => {
      if (reduced) return;
      const bounds = root.getBoundingClientRect();
      const { clientX: x, clientY: y } = event;
      wave.x = x;
      wave.y = y;
      wave.t = 0;
      wave.reach =
        Math.max(
          Math.hypot(x - bounds.left, y - bounds.top),
          Math.hypot(x - bounds.right, y - bounds.top),
          Math.hypot(x - bounds.left, y - bounds.bottom),
          Math.hypot(x - bounds.right, y - bounds.bottom),
        ) + 140;
      wake();
    };

    window.addEventListener("pointermove", onMove, { passive: true });
    window.addEventListener("scroll", wake, { passive: true, capture: true });
    document.addEventListener("pointerout", onOut);
    root.addEventListener("click", onClick);

    let timer = 0;
    const enter = () => {
      root
        .querySelectorAll<HTMLElement>(".magic-bento__cell")
        .forEach((cell, index) => {
          cell.style.setProperty("--mb-delay", `${index * STAGGER}ms`);
          cell.dataset.state = "in";
        });
      timer = window.setTimeout(
        () => {
          root
            .querySelectorAll<HTMLElement>(".magic-bento__cell")
            .forEach((cell) => cell.style.setProperty("--mb-delay", "0ms"));
        },
        items.length * STAGGER + 900,
      );
    };
    let gate: IntersectionObserver | null = null;
    if (reduced || typeof IntersectionObserver === "undefined") {
      enter();
    } else {
      root.dataset.intro = "";
      gate = new IntersectionObserver(
        (entries, observer) => {
          if (!entries.some((entry) => entry.isIntersecting)) return;
          observer.disconnect();
          enter();
        },
        { threshold: 0.15 },
      );
      gate.observe(root);
    }

    return () => {
      cancelAnimationFrame(raf);
      window.clearTimeout(timer);
      gate?.disconnect();
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("scroll", wake, { capture: true });
      document.removeEventListener("pointerout", onOut);
      root.removeEventListener("click", onClick);
    };
  }, [items.length, spotlightRadius]);

  cardRefs.current.length = items.length;

  return (
    <div
      ref={rootRef}
      className={`magic-bento ${className}`.trim()}
      style={{
        ["--mb-spot-size" as string]: `${spotlightRadius}px`,
        ["--mb-border-size" as string]: `${Math.round(spotlightRadius * 0.75)}px`,
      }}
    >
      {items.map((item, index) => (
        <div
          key={item.key}
          className={`magic-bento__cell ${item.className ?? ""}`.trim()}
        >
          <div
            ref={(element) => {
              cardRefs.current[index] = element;
            }}
            className="magic-bento__card"
          >
            <span className="magic-bento__light" aria-hidden />
            <div className="magic-bento__content">{item.content}</div>
            <span className="magic-bento__border" aria-hidden />
          </div>
        </div>
      ))}
    </div>
  );
}
