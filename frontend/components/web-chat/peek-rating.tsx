import { Star } from "lucide-react";
import {
  type CSSProperties,
  type KeyboardEvent,
  type PointerEvent,
  useEffect,
  useLayoutEffect,
  useRef,
} from "react";

import styles from "./web-chat.module.css";

/** How far the stars rise under the pointer, and the one it is on grows. */
const LIFT = 7;
const MAGNIFY = 1.15;

const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Stars that rise as the pointer goes over them, with what each one means
 * (React Bits' PeekRating, with our icons and only what the chat uses).
 * `value` is 0 until they choose.
 */
export function PeekRating({
  value,
  labels,
  label,
  size = 34,
  onChange,
}: {
  value: number;
  /** One per star. */
  labels: string[];
  label: string;
  size?: number;
  onChange: (value: number) => void;
}) {
  const count = labels.length;
  const row = useRef<HTMLDivElement>(null);
  const tip = useRef<HTMLSpanElement>(null);
  const stars = useRef<(HTMLButtonElement | null)[]>([]);
  // Not state: it changes with every move of the pointer.
  const at = useRef({ hover: null as number | null, pressing: null as number | null, settled: false });

  const paint = () => {
    const { hover, settled } = at.current;
    const peeking = hover !== null && !settled;
    const rises = peeking && !still();
    stars.current.forEach((star, i) => {
      const lift = star?.firstElementChild as HTMLElement | null | undefined;
      if (!star || !lift) return;
      star.dataset.lit = String(i < (peeking ? hover + 1 : value));
      lift.style.transform =
        rises && i <= hover
          ? `translateY(${-LIFT * Math.max(0.25, 1 - (hover - i) * 0.22)}px) scale(${i === hover ? MAGNIFY : 1})`
          : "";
    });
    const el = tip.current;
    if (!el) return;
    if (peeking) {
      // Where it appears, it appears: only from star to star it slides.
      const hidden = el.dataset.show !== "true";
      if (hidden) el.style.transition = "none";
      el.textContent = labels[hover];
      const slot = (row.current?.clientWidth ?? 0) / count;
      el.style.transform = `translateX(calc(${slot * (hover + 0.5)}px - 50%))`;
      if (hidden) {
        void el.offsetWidth;
        el.style.transition = "";
      }
    }
    el.dataset.show = String(peeking);
  };
  useLayoutEffect(paint);

  const peek = (hover: number | null) => {
    if (hover === at.current.hover) return;
    at.current.hover = hover;
    if (hover !== null) at.current.settled = false;
    paint();
  };

  const starAt = (event: PointerEvent) => {
    const rect = row.current!.getBoundingClientRect();
    // Pressed and dragged away: they changed their mind.
    if (event.clientY < rect.top - size || event.clientY > rect.bottom + size) return null;
    const slot = Math.floor(((event.clientX - rect.left) / rect.width) * count);
    return Math.min(count - 1, Math.max(0, slot));
  };

  const choose = (next: number) => {
    at.current.settled = true;
    onChange(next);
    paint();
    const lift = stars.current[next - 1]?.firstElementChild?.firstElementChild;
    if (lift && "animate" in lift && !still()) {
      lift.animate(
        [{ transform: "scale(1)" }, { transform: "scale(1.3)", offset: 0.35 }, { transform: "scale(1)" }],
        { duration: 300, easing: "cubic-bezier(0.23, 1, 0.32, 1)" },
      );
    }
  };

  const release = (event: PointerEvent) => {
    if (event.pointerId !== at.current.pressing) return;
    at.current.pressing = null;
    const { hover } = at.current;
    if (event.type === "pointerup" && hover !== null) choose(hover + 1);
    if (event.type !== "pointerup" || event.pointerType !== "mouse") peek(null);
  };

  const onKeyDown = (event: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key];
    const next =
      event.key === "Home" ? 1 : event.key === "End" ? count : step ? value + step : null;
    if (next === null) return;
    event.preventDefault();
    const chosen = Math.min(count, Math.max(1, next));
    at.current.hover = null;
    onChange(chosen);
    stars.current[chosen - 1]?.focus();
  };

  useEffect(() => {
    // They went to another window with the pointer still here.
    const reset = () => {
      at.current.pressing = null;
      peek(null);
    };
    window.addEventListener("blur", reset);
    return () => window.removeEventListener("blur", reset);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div
      ref={row}
      role="radiogroup"
      aria-label={label}
      className={styles.rating}
      style={{ "--star-size": `${size}px` } as CSSProperties}
      onKeyDown={onKeyDown}
      onPointerDown={(event) => {
        if (event.button !== 0 || at.current.pressing !== null) return;
        event.currentTarget.setPointerCapture?.(event.pointerId);
        at.current.pressing = event.pointerId;
        peek(starAt(event));
      }}
      onPointerMove={(event) => {
        const { pressing } = at.current;
        if (pressing === null ? event.pointerType === "mouse" : pressing === event.pointerId) {
          peek(starAt(event));
        }
      }}
      onPointerUp={release}
      onPointerCancel={release}
      onPointerLeave={() => {
        if (at.current.pressing === null) peek(null);
      }}
    >
      <span ref={tip} className={styles.ratingTip} aria-hidden />
      {labels.map((name, i) => (
        <button
          key={name}
          ref={(el) => {
            stars.current[i] = el;
          }}
          type="button"
          role="radio"
          aria-checked={value === i + 1}
          aria-label={`${i + 1}/${count}: ${name}`}
          tabIndex={i === Math.max(value, 1) - 1 ? 0 : -1}
          className={styles.ratingStar}
          onClick={(event) => {
            // From the keyboard or a screen reader; the pointer has its own.
            if (event.detail === 0) onChange(i + 1);
          }}
        >
          <span>
            <Star size={size} strokeWidth={1.5} aria-hidden />
          </span>
        </button>
      ))}
    </div>
  );
}
