"use client";

import { type CSSProperties, useEffect, useLayoutEffect, useRef, useState } from "react";

import styles from "./metric-chart.module.css";

type Shown = { text: string; index: number };
type Roll = { from: Shown; to: Shown; direction: 1 | -1; position: number; velocity: number };

/**
 * A number whose digits roll like a counter when it changes, up or down with
 * ``index``. Adapted from React Bits' ActivityRibbon. ``measure`` is the
 * widest text it will show: what goes next to it doesn't move.
 */
export function RollingNumber({
  text,
  index,
  measure,
}: Shown & { measure: string }) {
  const [roll, setRoll] = useState<Roll>({
    from: { text, index },
    to: { text, index },
    direction: 1,
    position: 0,
    velocity: 0,
  });
  const target = useRef<Shown>({ text, index });
  const start = useRef<() => void>(() => {});

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    const wheel: Roll = {
      from: target.current,
      to: target.current,
      direction: 1,
      position: 0,
      velocity: 0,
    };
    let frame = 0;
    let last = 0;

    function settle() {
      cancelAnimationFrame(frame);
      frame = 0;
      wheel.from = wheel.to = target.current;
      wheel.position = wheel.velocity = 0;
      setRoll({ ...wheel });
    }

    // A critically damped spring towards the target. When the target changes
    // on the way, it passes through what it was showing instead of jumping.
    function tick(now: number) {
      const goal = target.current;
      const reverse = (goal.index - wheel.from.index) * wheel.direction < 0;
      const dest =
        goal.text === wheel.from.text ? 0 : goal.text === wheel.to.text ? 1 : reverse ? -1 : 2;
      const dt = Math.max(0, Math.min((now - last) / 1000, 0.05));
      last = now;
      const rate = dest === 2 || dest === -1 ? 18 : 27;
      const distance = wheel.position - dest;
      const slope = wheel.velocity + rate * distance;
      const decay = Math.exp(-rate * dt);
      wheel.position = dest + (distance + slope * dt) * decay;
      wheel.velocity = (wheel.velocity - rate * slope * dt) * decay;
      if (dest === 2 && wheel.position >= 1) {
        wheel.from = wheel.to;
        wheel.to = goal;
        wheel.position -= 1;
      } else if (dest === -1 && wheel.position <= 0) {
        wheel.to = wheel.from;
        wheel.from = goal;
        wheel.position += 1;
      }
      if ((dest === 0 && wheel.position < 0.002) || (dest === 1 && wheel.position > 0.998)) {
        settle();
        return;
      }
      setRoll({ ...wheel });
      frame = requestAnimationFrame(tick);
    }

    start.current = () => {
      const next = target.current;
      if (reduced.matches) {
        settle();
        return;
      }
      if (frame) {
        if (wheel.position < 0.03 && (next.index - wheel.from.index) * wheel.direction > 0) {
          wheel.to = next;
        }
        return;
      }
      if (next.text === wheel.from.text) {
        wheel.from = next;
        return;
      }
      wheel.direction = next.index >= wheel.from.index ? 1 : -1;
      wheel.to = next;
      last = performance.now();
      frame = requestAnimationFrame(tick);
    };
    return () => cancelAnimationFrame(frame);
  }, []);

  useLayoutEffect(() => {
    target.current = { text, index };
    start.current();
  }, [text, index]);

  const before = Array.from(roll.from.text);
  const after = Array.from(roll.to.text);
  const aligned = before.length === after.length;
  const blur = Math.min(1.05, Math.abs(roll.velocity) * 0.072);
  const style = (offset: number): CSSProperties => {
    const y = (offset - roll.position) * roll.direction;
    return {
      transform: `translateY(${y * 84}%) scaleY(${1 - y * y * 0.15})`,
      opacity: Math.min(1, (1 - Math.abs(y)) * 2.5),
      filter: blur > 0.1 ? `blur(${blur.toFixed(2)}px)` : undefined,
    };
  };

  return (
    <span className={styles.number} data-measure={measure}>
      <span className={styles.digits}>
        {(aligned ? before : [roll.from.text]).map((char, i) => {
          const next = aligned ? after[i] : roll.to.text;
          return (
            <span className={styles.glyph} key={i}>
              {char === next ? (
                char
              ) : (
                <>
                  <span className={styles.digit} style={style(0)}>
                    {char}
                  </span>
                  <span className={styles.ghost} style={style(1)} data-in={next} />
                </>
              )}
            </span>
          );
        })}
      </span>
    </span>
  );
}
