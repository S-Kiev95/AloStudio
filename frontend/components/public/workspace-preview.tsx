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

/**
 * Pure CSS/SVG Neon workspace illustration for the landing hero.
 * Uses only semantic theme tokens (`glass-panel`, `glass-card`, `bg-field`,
 * `border-glass`, `bg-electrode` for AI) so it adapts to dark and light mode
 * without stock images or heavy runtime JS.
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

      {/* 3-column panel layout mirroring the real DashboardShell */}
      <div className="grid gap-3 md:grid-cols-12">
        {/* Left mini sidebar + conversation queue */}
        <div className="space-y-2 md:col-span-4">
          <div className="rounded-md border border-glass bg-field/80 p-2.5">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-[11px] font-medium uppercase tracking-[0.08em] text-fg-muted">
              <span className="flex items-center gap-1.5">
                <Inbox className="h-3.5 w-3.5 text-neon" aria-hidden />
                Conversaciones
              </span>
              <span className="whitespace-nowrap font-numeric tabular-nums text-lit">3 abiertas</span>
            </div>

            <ul className="space-y-1.5 text-xs">
              <li className="rounded-md border border-neon/40 bg-focused-glass p-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-lit">Camila Techera</span>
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

          <div className="glass-card flex flex-wrap items-center justify-between gap-x-2 gap-y-1 rounded-md px-3 py-2 text-xs">
            <span className="flex items-center gap-1.5 whitespace-nowrap text-fg-muted">
              <PhoneCall className="h-3.5 w-3.5 text-neon" aria-hidden />
              Llamadas de WhatsApp
            </span>
            <span className="whitespace-nowrap text-[11px] font-medium text-fg">IA de voz o equipo</span>
          </div>
        </div>

        {/* Center active conversation with AI suggestion + knowledge citation */}
        <div className="flex flex-col justify-between rounded-md border border-glass bg-surface/70 p-3 md:col-span-5">
          <div className="space-y-2.5">
            <div className="flex items-center justify-between border-b border-glass pb-2">
              <div>
                <p className="text-xs font-medium text-fg">Camila Techera</p>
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
              Hola, ¿tienen turnos para el jueves de tarde y cuánto sale el abono mensual?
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
              ¡Hola Camila! El jueves tenemos libre a las 15:00 y 16:30. Si querés, ya te reservo el horario en la agenda.
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-glass pt-2.5 text-[11px] text-fg-muted">
            <span className="inline-flex items-center gap-1">
              <MessageCircle className="h-3.5 w-3.5 text-neon" aria-hidden />
              Encuesta · Formulario · Plantilla
            </span>
            <span className="rounded-sm bg-electrode px-2 py-0.5 font-medium text-white">
              Enviar respuesta
            </span>
          </div>
        </div>

        {/* Right CRM + Social calendar summary */}
        <div className="space-y-2 md:col-span-3">
          <div className="glass-card rounded-md p-2.5">
            <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.08em] text-fg-muted">
              <Users className="h-3.5 w-3.5 text-neon" aria-hidden />
              Ficha CRM
            </p>
            <dl className="mt-2 space-y-1.5 text-xs">
              <div className="flex items-center justify-between">
                <dt className="text-fg-muted">Oportunidad</dt>
                <dd className="font-numeric font-medium tabular-nums text-fg">USD 480</dd>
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

          <div className="glass-card rounded-md p-2.5">
            <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.08em] text-fg-muted">
              <Calendar className="h-3.5 w-3.5 text-neon" aria-hidden />
              Calendario redes
            </p>
            <ul className="mt-2 space-y-1.5 text-[11px] text-fg-muted">
              <li className="flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-success" aria-hidden />
                <span>Reel IG + FB · 18:00</span>
              </li>
              <li className="flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-success" aria-hidden />
                <span>Video YouTube · Vie 11:00</span>
              </li>
              <li className="flex items-center gap-1.5">
                <Mail className="h-3.5 w-3.5 shrink-0 text-neon" aria-hidden />
                <span>Campaña WhatsApp</span>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
