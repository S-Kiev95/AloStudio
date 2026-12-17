"use client";

import { type CSSProperties, useMemo } from "react";

import {
  Discord,
  Facebook,
  Gmail,
  type IconComponent,
  Instagram,
  LinkedIn,
  Messenger,
  Slack,
  Telegram,
  Threads,
  TikTok,
  WhatsApp,
  XLogo,
  YouTube,
} from "@/components/ui/brand-icons";
import type { LandingText } from "@/lib/i18n/landing/es";
import { cn } from "@/lib/utils";

import { CircularCarousel } from "./circular-carousel";

type CarouselText = LandingText["carousel"];
type NetworkKey = keyof CarouselText["uses"];

// Every network AloStudio works with and what it does there (inbox channels in
// app/domains/<network>, publishing in app/domains/publishing/adapters).
const NETWORKS: { key: NetworkKey; label: string; icon: IconComponent; tint: string }[] = [
  { key: "whatsapp", label: "WhatsApp", icon: WhatsApp, tint: "37, 211, 102" },
  { key: "instagram", label: "Instagram", icon: Instagram, tint: "225, 48, 108" },
  { key: "messenger", label: "Messenger", icon: Messenger, tint: "0, 132, 255" },
  { key: "facebook", label: "Facebook", icon: Facebook, tint: "8, 102, 255" },
  { key: "gmail", label: "Correo", icon: Gmail, tint: "234, 67, 53" },
  { key: "telegram", label: "Telegram", icon: Telegram, tint: "38, 165, 228" },
  { key: "threads", label: "Threads", icon: Threads, tint: "160, 160, 170" },
  { key: "tiktok", label: "TikTok", icon: TikTok, tint: "37, 244, 238" },
  { key: "x", label: "X", icon: XLogo, tint: "160, 160, 170" },
  { key: "youtube", label: "YouTube", icon: YouTube, tint: "255, 0, 0" },
  { key: "linkedin", label: "LinkedIn", icon: LinkedIn, tint: "10, 102, 194" },
  { key: "discord", label: "Discord", icon: Discord, tint: "88, 101, 242" },
  { key: "slack", label: "Slack", icon: Slack, tint: "236, 178, 46" },
];

const itemsIn = (text: CarouselText) => NETWORKS.map(({ key, label, icon: Icon, tint }) => ({
  key,
  title: key === "gmail" ? text.email : label,
  subtitle: text.uses[key],
  content: (
    <span
      style={
        {
          borderColor: `rgba(${tint}, 0.5)`,
          backgroundImage: `radial-gradient(circle at 50% 40%, rgba(${tint}, 0.18), transparent 70%)`,
        } as CSSProperties
      }
      className="flex h-full w-full items-center justify-center rounded-[inherit] border bg-surface dark:bg-surface-2"
    >
      <Icon aria-hidden="true" className="h-[42%] w-[42%]" />
    </span>
  ),
}));

/** Unified inbox visual: every network AloStudio works with, turning on a 3D ring. */
export function ChannelCarousel({ text, className }: { text: CarouselText; className?: string }) {
  const items = useMemo(() => itemsIn(text), [text]);
  return (
    <CircularCarousel
      items={items}
      ariaLabel={text.label}
      labels={text}
      className={cn("h-[420px] text-fg sm:h-[480px]", className)}
      preset="cylinder"
      intro="rise"
      cardWidth={170}
      gap={22}
      speed={7}
      cornerRadius={28}
      fadeColor="var(--bg)"
      captions
    />
  );
}
