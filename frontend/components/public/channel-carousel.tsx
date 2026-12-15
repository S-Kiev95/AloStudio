"use client";

import type { CSSProperties } from "react";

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
import { cn } from "@/lib/utils";

import { CircularCarousel } from "./circular-carousel";

// Every network AloStudio works with and what it does there (inbox channels in
// app/domains/<network>, publishing in app/domains/publishing/adapters).
const NETWORKS: { key: string; label: string; use: string; icon: IconComponent; tint: string }[] = [
  { key: "whatsapp", label: "WhatsApp", use: "Chats, llamadas, plantillas y campañas", icon: WhatsApp, tint: "37, 211, 102" },
  { key: "instagram", label: "Instagram", use: "Mensajes, comentarios y publicaciones", icon: Instagram, tint: "225, 48, 108" },
  { key: "messenger", label: "Messenger", use: "Mensajes de tu página en la bandeja", icon: Messenger, tint: "0, 132, 255" },
  { key: "facebook", label: "Facebook", use: "Publicaciones y estadísticas de tu página", icon: Facebook, tint: "8, 102, 255" },
  { key: "gmail", label: "Correo", use: "Correos en la bandeja, con plantillas", icon: Gmail, tint: "234, 67, 53" },
  { key: "telegram", label: "Telegram", use: "Chats con tu bot y posts en canales", icon: Telegram, tint: "38, 165, 228" },
  { key: "threads", label: "Threads", use: "Publicaciones programadas y estadísticas", icon: Threads, tint: "160, 160, 170" },
  { key: "tiktok", label: "TikTok", use: "Videos programados", icon: TikTok, tint: "37, 244, 238" },
  { key: "x", label: "X", use: "Posts programados", icon: XLogo, tint: "160, 160, 170" },
  { key: "youtube", label: "YouTube", use: "Videos programados", icon: YouTube, tint: "255, 0, 0" },
  { key: "linkedin", label: "LinkedIn", use: "Publicaciones programadas", icon: LinkedIn, tint: "10, 102, 194" },
  { key: "discord", label: "Discord", use: "Mensajes programados en tus canales", icon: Discord, tint: "88, 101, 242" },
  { key: "slack", label: "Slack", use: "Mensajes programados en tus canales", icon: Slack, tint: "236, 178, 46" },
];

const ITEMS = NETWORKS.map(({ key, label, use, icon: Icon, tint }) => ({
  key,
  title: label,
  subtitle: use,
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
export function ChannelCarousel({ className }: { className?: string }) {
  return (
    <CircularCarousel
      items={ITEMS}
      ariaLabel="Redes con las que trabaja AloStudio"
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
