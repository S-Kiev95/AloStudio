import { GlassIcon } from "@/components/ui/glass-icon";
import {
  BookOpen,
  Calendar,
  CheckCircle2,
  Inbox,
  Mail,
  MessageCircle,
  PhoneCall,
  Sparkles,
  Users,
} from "lucide-react";

import { MagicBento } from "./magic-bento";

/**
 * Neon workspace illustration for the landing hero, laid out as MagicBento
 * cards: each panel lights up under the cursor and its edge glows nearby.
 * Uses only semantic theme tokens (`glass-panel`, `glass-card`, `bg-field`,
 * `border-glass`, `bg-electrode` for AI) so it adapts to dark and light mode
 * without stock images.
 */
export function WorkspacePreview() {
  return (
    <div
      aria-label="Vista previa del panel de AloStudio"
      className="glass-panel relative overflow-hidden rounded-panel p-3 sm:p-4"
    >
      {/* Window chrome */}
      <div className="mb-3 flex items-center justify-between border-b border-glass pb-2.5">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-border-strong" aria-hidden />
          <span className="h-2.5 w-2.5 rounded-full bg-border-strong" aria-hidden />
          <span className="h-2.5 w-2.5 rounded-full bg-neon/70" aria-hidden />
          <span className="ml-2 font-display text-xs tracking-wide text-fg-muted">
            Bandeja unificada · CRM · Redes
          </span>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-sm border border-glass bg-field px-2 py-0.5 text-[11px] font-medium text-fg-muted">
          <span className="h-1.5 w-1.5 rounded-full bg-success" aria-hidden />
          WhatsApp en coexistencia
        </span>
      </div>

      {/* Bento of the real DashboardShell panels: queue, conversation, CRM */}
      <MagicBento
        className="grid gap-3 md:grid-flow-dense md:grid-cols-12"
        items={[
          {
            key: "conversaciones",
            className: "md:col-span-4",
            content: (
              <div className="p-2.5">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-[11px] font-medium uppercase tracking-[0.08em] text-fg-muted">
                  <span className="flex items-center gap-1.5">
                    <GlassIcon color="indigo" size={20}><Inbox aria-hidden /></GlassIcon>
                    Conversaciones
                  </span>
                  <span className="whitespace-nowrap font-numeric tabular-nums text-lit">
                    3 abiertas
                  </span>
                </div>

                <ul className="space-y-1.5 text-xs">
                  <li className="rounded-md border border-neon/40 bg-focused-glass p-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-lit">
                        Camila Techera
                      </span>
                      <span className="rounded-sm bg-success/15 px-1.5 py-0.5 text-[10px] font-medium text-success">
                        WhatsApp
                      </span>
                    </div>
                    <p className="mt-1 truncate text-[11px] text-fg-muted">
                      ¿Tienen horarios disponibles el jueves?
                    </p>
                  </li>

                  <li className="rounded-md border border-glass bg-surface/60 p-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-fg">Estudio Norte</span>
                      <span className="rounded-sm bg-surface-3 px-1.5 py-0.5 text-[10px] font-medium text-lit">
                        Instagram
                      </span>
                    </div>
                    <p className="mt-1 truncate text-[11px] text-fg-muted">
                      Respondió a tu historia con consulta
                    </p>
                  </li>

                  <li className="rounded-md border border-glass bg-surface/60 p-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-fg">Lucas Pereyra</span>
                      <span className="rounded-sm bg-surface-2 px-1.5 py-0.5 text-[10px] font-medium text-fg-muted">
                        Correo
                      </span>
                    </div>
                    <p className="mt-1 truncate text-[11px] text-fg-muted">
                      Presupuesto #1042 aprobado
                    </p>
                  </li>
                </ul>
              </div>
            ),
          },
          {
            key: "conversacion",
            className: "md:col-span-5 md:row-span-2",
            content: (
              <div className="flex h-full flex-col justify-between p-3">
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between border-b border-glass pb-2">
                    <div>
                      <p className="text-xs font-medium text-fg">
                        Camila Techera
                      </p>
                      <p className="text-[11px] text-fg-muted">
                        Etapa: Muy interesada · Asignado a Ventas
                      </p>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-sm bg-electrode/15 px-2 py-0.5 text-[10px] font-medium text-electrode">
                      <Sparkles className="h-3 w-3" aria-hidden />
                      IA en modo sombra
                    </span>
                  </div>

                  <div className="max-w-[92%] rounded-md border border-glass bg-field px-3 py-2 text-xs leading-relaxed text-fg">
                    Hola, ¿tienen turnos para el jueves de tarde y cuánto sale
                    el abono mensual?
                  </div>

                  <div className="ml-auto max-w-[95%] rounded-md border border-electrode/40 bg-electrode/10 px-3 py-2 text-xs leading-relaxed text-fg">
                    <div className="mb-1 flex items-center justify-between gap-2 text-[10px] font-medium text-electrode">
                      <span className="inline-flex items-center gap-1">
                        <Sparkles className="h-3 w-3" aria-hidden />
                        Propuesta de IA lista para enviar
                      </span>
                      <span className="inline-flex items-center gap-1 text-fg-muted">
                        <BookOpen className="h-3 w-3" aria-hidden />
                        Tarifario.pdf
                      </span>
                    </div>
                    ¡Hola Camila! El jueves tenemos libre a las 15:00 y 16:30.
                    Si querés, ya te reservo el horario en la agenda.
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-glass pt-2.5 text-[11px] text-fg-muted">
                  <span className="inline-flex items-center gap-1">
                    <MessageCircle
                      className="h-3.5 w-3.5 text-neon"
                      aria-hidden
                    />
                    Encuesta · Formulario · Plantilla
                  </span>
                  <span className="rounded-sm bg-electrode px-2 py-0.5 font-medium text-white">
                    Enviar respuesta
                  </span>
                </div>
              </div>
            ),
          },
          {
            key: "crm",
            className: "md:col-span-3",
            content: (
              <div className="flex h-full flex-col p-2.5">
                <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.08em] text-fg-muted">
                  <GlassIcon color="blue" size={20}><Users aria-hidden /></GlassIcon>
                  Ficha CRM
                </p>
                <dl className="mt-2 flex flex-1 flex-col justify-around gap-1.5 text-xs">
                  <div className="flex items-center justify-between">
                    <dt className="text-fg-muted">Oportunidad</dt>
                    <dd className="font-numeric font-medium tabular-nums text-fg">
                      USD 480
                    </dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-fg-muted">Cuotas</dt>
                    <dd className="text-success">Al día</dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-fg-muted">Agenda</dt>
                    <dd className="text-fg">Google Cal</dd>
                  </div>
                </dl>
              </div>
            ),
          },
          {
            key: "llamadas",
            className: "md:col-span-4",
            content: (
              <div className="flex h-full flex-wrap content-center items-center justify-between gap-x-2 gap-y-1 px-3 py-2 text-xs">
                <span className="flex items-center gap-1.5 whitespace-nowrap text-fg-muted">
                  <GlassIcon color="orange" size={20}><PhoneCall aria-hidden /></GlassIcon>
                  Llamadas de WhatsApp
                </span>
                <span className="whitespace-nowrap text-[11px] font-medium text-fg">
                  IA de voz o equipo
                </span>
              </div>
            ),
          },
          {
            key: "calendario",
            className: "md:col-span-3",
            content: (
              <div className="p-2.5">
                <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.08em] text-fg-muted">
                  <GlassIcon color="teal" size={20}><Calendar aria-hidden /></GlassIcon>
                  Calendario redes
                </p>
                <ul className="mt-2 space-y-1.5 text-[11px] text-fg-muted">
                  <li className="flex items-center gap-1.5">
                    <CheckCircle2
                      className="h-3.5 w-3.5 shrink-0 text-success"
                      aria-hidden
                    />
                    <span>Reel IG + FB · 18:00</span>
                  </li>
                  <li className="flex items-center gap-1.5">
                    <CheckCircle2
                      className="h-3.5 w-3.5 shrink-0 text-success"
                      aria-hidden
                    />
                    <span>Video YouTube · Vie 11:00</span>
                  </li>
                  <li className="flex items-center gap-1.5">
                    <Mail
                      className="h-3.5 w-3.5 shrink-0 text-neon"
                      aria-hidden
                    />
                    <span>Campaña WhatsApp</span>
                  </li>
                </ul>
              </div>
            ),
          },
        ]}
      />
    </div>
  );
}
