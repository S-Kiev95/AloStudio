import type { CSSProperties, ReactNode } from "react";

import { cn } from "@/lib/utils";

/** Plate colors, after React Bits «GlassIcons». */
export type GlassColor =
  | "blue"
  | "purple"
  | "red"
  | "indigo"
  | "orange"
  | "green"
  | "teal"
  | "pink"
  | "graphite";

/** Colors handed out in turn to a list of icons. */
export const GLASS_SEQUENCE: GlassColor[] = [
  "blue",
  "purple",
  "teal",
  "orange",
  "pink",
  "green",
  "indigo",
  "red",
];

/**
 * GlassIcon — an icon on a frosted glass tile with a tilted color card behind
 * it (React Bits «GlassIcons», plate "tilt"). CSS only, no WebGL, so every
 * icon of a list can carry one. The tile reacts to the hover of the nearest
 * `.group` (the link or button around it): the card swings out and the glass
 * presses in. The glyph keeps its own icon; only the frame is new.
 */
export function GlassIcon({
  color = "blue",
  size,
  className,
  children,
}: {
  color?: GlassColor;
  /** Tile side in px (default 30). The glyph is a bit over half of it. */
  size?: number;
  className?: string;
  children: ReactNode;
}) {
  const style = size
    ? ({ "--gi-size": `${size}px`, "--gi-radius": `${Math.round(size * 0.3)}px` } as CSSProperties)
    : undefined;
  return (
    <span className={cn("glass-icon", className)} style={style} data-color={color} aria-hidden>
      <span className="glass-icon-plate" />
      <span className="glass-icon-glass" />
      <span className="glass-icon-glyph">{children}</span>
    </span>
  );
}
