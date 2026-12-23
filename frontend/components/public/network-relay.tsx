import Image from "next/image";
import { type CSSProperties, useId } from "react";

import { Instagram, LinkedIn, TikTok, WhatsApp, XLogo } from "@/components/ui/brand-icons";
import type { LandingText } from "@/lib/i18n/landing/es";
import { cn } from "@/lib/utils";

import styles from "./network-relay.module.css";

const NETWORKS = [
  // TikTok on its black tile, as the app icon.
  { key: "tiktok", name: "TikTok", icon: TikTok, tint: "#fe2c55", tile: "#000" },
  { key: "whatsapp", name: "WhatsApp", icon: WhatsApp, tint: "#25d366" },
  { key: "instagram", name: "Instagram", icon: Instagram, tint: "#e1306c" },
  { key: "x", name: "X", icon: XLogo, tint: "var(--fg)" },
  { key: "linkedin", name: "LinkedIn", icon: LinkedIn, tint: "#0a66c2" },
] as const;

const CARD = 64;
const GAP = 14;
const HEIGHT = NETWORKS.length * (CARD + GAP) - GAP;

/**
 * AloStudio in the middle of its networks: dots leave the logo without stopping
 * and reach each one. Adapted from React Bits' AgentRelay, where they left once
 * per choice; here there is nothing to choose.
 */
export function NetworkRelay({
  text,
  className,
}: {
  text: LandingText["carousel"];
  className?: string;
}) {
  const id = useId();
  return (
    <div role="group" aria-label={text.label} className={cn(styles.relay, className)}>
      <div className={styles.source}>
        <Image src="/brand/alostudio-icon-192.png" unoptimized alt="AloStudio" width={72} height={72} />
      </div>
      <svg
        aria-hidden
        className={styles.wires}
        viewBox={`0 0 120 ${HEIGHT}`}
        style={{ height: HEIGHT }}
        preserveAspectRatio="none"
        fill="none"
      >
        {NETWORKS.map(({ key, tint }, i) => {
          const y = i * (CARD + GAP) + CARD / 2;
          const d = `M0 ${HEIGHT / 2}C68 ${HEIGHT / 2} 52 ${y} 120 ${y}`;
          return (
            <g key={key} style={{ "--delay": `${i * -0.37}s` } as CSSProperties}>
              {/* The dots take the network's color on the way. */}
              <linearGradient id={`${id}${key}`} x1="0" x2="120" y1="0" y2="0" gradientUnits="userSpaceOnUse">
                <stop offset="0.15" stopColor="var(--primary)" />
                <stop offset="0.85" stopColor={tint} />
              </linearGradient>
              <path d={d} className={styles.wire} />
              <path d={d} className={styles.halo} stroke={`url(#${id}${key})`} />
              <path d={d} className={styles.dots} stroke={`url(#${id}${key})`} />
            </g>
          );
        })}
      </svg>
      <ul className={styles.list} style={{ gap: GAP }}>
        {NETWORKS.map(({ key, name, icon: Icon, tint, ...rest }) => (
          <li
            key={key}
            className={styles.card}
            style={{ height: CARD, "--tint": tint } as CSSProperties}
          >
            <span
              className={styles.mark}
              style={"tile" in rest ? { background: rest.tile, color: "#fff" } : undefined}
            >
              <Icon className="h-6 w-6" aria-hidden />
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-medium leading-5 text-fg">{name}</span>
              <span className="block text-xs leading-4 text-fg-muted">{text.uses[key]}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
