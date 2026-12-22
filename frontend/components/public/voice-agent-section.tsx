"use client";

import type { LandingText } from "@/lib/i18n/landing/es";
import { GLASS_SEQUENCE, GlassIcon } from "@/components/ui/glass-icon";
import { BookOpen, CalendarCheck, PhoneIncoming, UserRound } from "lucide-react";

import { AnimatedContent } from "./animated-content";
import { LandingChat } from "./landing-chat";
import { Strands } from "./strands";
import { useLightPage } from "./use-light-page";

/** One per item of `text.items`. */
const ICONS = [PhoneIncoming, BookOpen, CalendarCheck, UserRound] as const;

/** Landing section for the voice AI: the orb "listens" while the copy says what it does. */
export function VoiceAgentSection({
  text,
  chat,
}: {
  text: LandingText["voice"];
  /** Our own chat, to try it right there. */
  chat: string | null;
}) {
  const light = useLightPage();

  return (
    <section
      id="agente-de-voz"
      aria-labelledby="agente-de-voz-title"
      className="relative scroll-mt-24 overflow-hidden border-t border-glass py-20 sm:py-24"
    >
      <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.9fr)] lg:gap-16">
        <div>
          <p className="text-xs font-medium uppercase tracking-[0.18em] text-electrode">
            {text.eyebrow}
          </p>
          <h2
            id="agente-de-voz-title"
            className="mt-3 text-balance font-display text-3xl leading-tight text-fg sm:text-4xl"
          >
            {text.title}
          </h2>
          <p className="mt-4 max-w-[60ch] text-sm leading-relaxed text-fg-muted sm:text-base">
            {text.text}
          </p>

          <AnimatedContent
            as="ul"
            distance={40}
            stagger={0.1}
            className="mt-10 grid gap-x-10 gap-y-7 sm:grid-cols-2"
          >
            {text.items.map((item, i) => {
              const Icon = ICONS[i] ?? UserRound;
              return (
                <li key={item.title} className="flex items-start gap-3.5">
                  <GlassIcon color={GLASS_SEQUENCE[(i + 1) % GLASS_SEQUENCE.length]} size={36}>
                    <Icon aria-hidden />
                  </GlassIcon>
                  <div className="min-w-0">
                    <h3 className="text-sm font-medium text-fg">{item.title}</h3>
                    <p className="mt-1 text-sm leading-relaxed text-fg-muted">{item.text}</p>
                  </div>
                </li>
              );
            })}
          </AnimatedContent>

          {chat ? <LandingChat token={chat} label={text.tryIt} hint={text.tryItHint} /> : null}
        </div>

        <AnimatedContent distance={60} scale={0.94} className="relative mx-auto w-full max-w-[460px]">
          <div aria-hidden="true" className="aspect-square w-full">
            <Strands listening lightMode={light} energy={0.55} glassSize={1.05} />
          </div>
          <p className="mx-auto -mt-4 flex w-fit items-center gap-2 rounded-pill border border-glass bg-surface/80 px-4 py-2 text-xs text-fg-muted backdrop-blur">
            <span className="relative flex h-2 w-2" aria-hidden>
              <span className="absolute inline-flex h-full w-full rounded-full bg-electrode opacity-70 motion-safe:animate-ping" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-electrode" />
            </span>
            {text.live}
          </p>
        </AnimatedContent>
      </div>
    </section>
  );
}
