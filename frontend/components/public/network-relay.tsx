import { UserRound } from "lucide-react";
import Image from "next/image";
import { type CSSProperties, useId } from "react";

import {
  ChatGPT,
  Claude,
  Gemini,
  Grok,
  Instagram,
  LinkedIn,
  TikTok,
  WhatsApp,
  XLogo,
} from "@/components/ui/brand-icons";
import type { LandingText } from "@/lib/i18n/landing/es";
import { cn } from "@/lib/utils";

import styles from "./network-relay.module.css";

/** What runs AloStudio: a person's own assistant (the «Traé tu agente»
 *  connector, so only ones that can add it) or a person, in the web panel. */
const MANAGERS = [
  { key: "claude", name: "Claude", icon: Claude, tint: "#d97757" },
  { key: "gemini", name: "Gemini", icon: Gemini, tint: "#3186ff" },
  { key: "web", name: null, icon: UserRound, tint: "var(--primary)" },
  { key: "chatgpt", name: "ChatGPT", icon: ChatGPT, tint: "var(--fg)" },
  { key: "grok", name: "Grok", icon: Grok, tint: "var(--fg)" },
] as const;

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
/** On phones, from a row of logos down to AloStudio, and down to the next. */
const DROP = 64;

/** One side's wires, each drawn the way its dots go: `into` AloStudio or out. */
function Wires({
  nodes,
  into,
  down,
}: {
  nodes: readonly { key: string; tint: string }[];
  into?: boolean;
  down?: boolean;
}) {
  const id = useId();
  const [width, height] = down ? [100, DROP] : [120, HEIGHT];
  return (
    <svg
      aria-hidden
      className={cn(styles.wires, down ? styles.down : styles.across)}
      viewBox={`0 0 ${width} ${height}`}
      style={{ height }}
      preserveAspectRatio="none"
      fill="none"
    >
      {nodes.map(({ key, tint }, i) => {
        const node = down ? ((i + 0.5) * width) / nodes.length : i * (CARD + GAP) + CARD / 2;
        const logo = (down ? width : height) / 2;
        const [from, to] = into ? [node, logo] : [logo, node];
        const d = down
          ? `M${from} 0C${from} ${DROP * 0.6} ${to} ${DROP * 0.4} ${to} ${DROP}`
          : `M0 ${from}C68 ${from} 52 ${to} 120 ${to}`;
        const colors = into ? [tint, "var(--primary)"] : ["var(--primary)", tint];
        return (
          <g key={key} style={{ "--delay": `${i * -0.37}s` } as CSSProperties}>
            {/* The dots change color on the way. */}
            <linearGradient
              id={`${id}${key}`}
              x1="0"
              y1="0"
              x2={down ? 0 : width}
              y2={down ? height : 0}
              gradientUnits="userSpaceOnUse"
            >
              <stop offset="0.15" stopColor={colors[0]} />
              <stop offset="0.85" stopColor={colors[1]} />
            </linearGradient>
            <path d={d} className={styles.wire} />
            <path d={d} className={styles.halo} stroke={`url(#${id}${key})`} />
            <path d={d} className={styles.dots} stroke={`url(#${id}${key})`} />
          </g>
        );
      })}
    </svg>
  );
}

/**
 * AloStudio in the middle: whoever runs it on one side, its networks on the
 * other, and dots going through without stopping. Adapted from React Bits'
 * AgentRelay, where they left once per choice; here there is nothing to choose.
 */
export function NetworkRelay({
  text,
  networks,
  className,
}: {
  text: LandingText["relay"];
  networks: LandingText["carousel"];
  className?: string;
}) {
  return (
    <figure className={className}>
      <div
        className={styles.relay}
        style={{ "--card": `${CARD}px`, "--gap": `${GAP}px` } as CSSProperties}
      >
        <ul aria-label={text.managers} className={styles.list}>
          {MANAGERS.map(({ key, name, icon: Icon, tint }) => (
            <li key={key} className={styles.manager} style={{ "--tint": tint } as CSSProperties}>
              <span className={cn(styles.mark, key === "web" && styles.panel)}>
                <Icon className="h-6 w-6" aria-hidden />
              </span>
              <span className={styles.name}>{name ?? text.web}</span>
            </li>
          ))}
        </ul>
        <Wires nodes={MANAGERS} into />
        <Wires nodes={MANAGERS} into down />
        <div className={styles.source}>
          <Image src="/brand/alostudio-icon-192.png" unoptimized alt="AloStudio" width={72} height={72} />
        </div>
        <Wires nodes={NETWORKS} />
        <Wires nodes={NETWORKS} down />
        <ul aria-label={networks.label} className={styles.list}>
          {NETWORKS.map(({ key, name, icon: Icon, tint, ...rest }) => (
            <li key={key} className={styles.card} style={{ "--tint": tint } as CSSProperties}>
              <span
                className={styles.mark}
                style={"tile" in rest ? { background: rest.tile, color: "#fff" } : undefined}
              >
                <Icon className="h-6 w-6" aria-hidden />
              </span>
              <span className="min-w-0">
                <span className={styles.name}>{name}</span>
                <span className={styles.use}>{networks.uses[key]}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>
      <figcaption className="mt-6 text-balance text-center text-sm text-fg-muted">
        {text.caption}
      </figcaption>
    </figure>
  );
}
