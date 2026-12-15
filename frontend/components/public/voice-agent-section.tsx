"use client";

import { GLASS_SEQUENCE, GlassIcon } from "@/components/ui/glass-icon";
import { BookOpen, CalendarCheck, PhoneIncoming, UserRound } from "lucide-react";

import { AnimatedContent } from "./animated-content";
import { Strands } from "./strands";
import { useLightPage } from "./use-light-page";

const CAPABILITIES = [
  {
    icon: PhoneIncoming,
    title: "Atiende tus llamadas de WhatsApp",
    text: "Siempre, solo fuera de horario o cuando nadie del equipo atiende en 20 segundos. Lo elegís en cada bandeja.",
  },
  {
    icon: BookOpen,
    title: "Conoce tu negocio",
    text: "Responde con lo que cargaste en «Sobre el negocio», el Centro de ayuda, tus productos y los documentos de tu base de conocimiento.",
  },
  {
    icon: CalendarCheck,
    title: "Hace cosas mientras habla",
    text: "Agenda citas en horarios libres de verdad, guarda nombre y correo, crea oportunidades y mueve etapas en el CRM. Cada acción queda anotada en la conversación.",
  },
  {
    icon: UserRound,
    title: "Pasa la llamada a tu equipo",
    text: "Si el cliente pide hablar con una persona, le avisa y deja la conversación marcada con una nota para que alguien lo contacte.",
  },
] as const;

/** Landing section for the voice AI: the orb "listens" while the copy says what it does. */
export function VoiceAgentSection() {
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
            Agente de voz con IA
          </p>
          <h2
            id="agente-de-voz-title"
            className="mt-3 text-balance font-display text-3xl leading-tight text-fg sm:text-4xl"
          >
            Un asistente que atiende las llamadas de tu negocio
          </h2>
          <p className="mt-4 max-w-[60ch] text-sm leading-relaxed text-fg-muted sm:text-base">
            Cuando un cliente te llama por WhatsApp, el agente de voz atiende, conversa con naturalidad
            y resuelve con la información real de tu negocio. Desde el saludo se presenta como IA.
          </p>

          <AnimatedContent
            as="ul"
            distance={40}
            stagger={0.1}
            className="mt-10 grid gap-x-10 gap-y-7 sm:grid-cols-2"
          >
            {CAPABILITIES.map((item, i) => {
              const Icon = item.icon;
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
            Llamada de WhatsApp · la IA está atendiendo
          </p>
        </AnimatedContent>
      </div>
    </section>
  );
}
