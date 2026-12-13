import {
  ArrowRight,
  BarChart3,
  Bot,
  CalendarDays,
  ChevronDown,
  ClipboardList,
  Database,
  Download,
  Inbox,
  Megaphone,
  PhoneCall,
  Plug,
  ShieldCheck,
  Sparkles,
  Users,
  Youtube,
} from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { PlansGrid } from "@/components/public/plans-grid";
import { PublicFooter, PublicHeader } from "@/components/public/public-chrome";
import { WorkspacePreview } from "@/components/public/workspace-preview";
import { buttonVariants } from "@/components/ui/button";
import { getAuthTokens } from "@/lib/auth/session";
import { getPublicPlans } from "@/lib/billing/public-plans";
import { cn } from "@/lib/utils";

export const metadata: Metadata = {
  title: "AloStudio · Atención al cliente, redes sociales, CRM e IA en un solo panel",
  description:
    "Reuní WhatsApp, Instagram, Messenger, correo y chat web en una sola bandeja, programá publicaciones en tus redes, gestioná tu CRM y sumá IA entrenada con tu base de conocimiento.",
  openGraph: {
    title: "AloStudio · Atención al cliente, redes sociales, CRM e IA",
    description:
      "Bandeja unificada con WhatsApp Cloud API en coexistencia, IA de chat y voz, CRM con agenda y cobranzas, publicación en redes, encuestas, formularios y conector MCP.",
    type: "website",
    locale: "es_UY",
    siteName: "AloStudio",
    images: [
      {
        url: "/brand/alostudio-icon-512.png",
        width: 512,
        height: 512,
        alt: "AloStudio",
      },
    ],
  },
  twitter: {
    card: "summary",
    title: "AloStudio · Atención al cliente, redes sociales, CRM e IA",
    description:
      "Un solo panel para atender a tus clientes, publicar en tus redes y trabajar con IA sobre la información de tu negocio.",
    images: ["/brand/alostudio-icon-512.png"],
  },
};

const FEATURE_BLOCKS = [
  {
    id: "bandeja",
    icon: Inbox,
    aiAccent: false,
    eyebrow: "Bandeja unificada",
    title: "Todos tus mensajes en el mismo lugar, sin perder el ritmo",
    summary:
      "WhatsApp Cloud API (incluso con coexistencia por QR para seguir usando la app de WhatsApp Business en el celular), Instagram, Facebook Messenger, correo, chat web, Telegram, SMS y API llegan a una sola bandeja para todo el equipo.",
    bullets: [
      "Equipos, reparto automático, etiquetas, prioridades, notas privadas, respuestas rápidas y notas de cierre.",
      "Mensajes programados dentro de cada chat y plantillas de WhatsApp con imagen, video o documento.",
      "Mensajes especiales de Instagram: respuestas rápidas, botones, tarjetas, reacciones y respuestas a historias.",
      "Búsqueda en el historial por palabras y significado, incluyendo notas de voz transcritas y texto en imágenes (OCR).",
    ],
  },
  {
    id: "ia",
    icon: Sparkles,
    aiAccent: true,
    eyebrow: "Inteligencia artificial y Base de conocimiento",
    title: "IA que atiende chats y llamadas usando la documentación de tu negocio",
    summary:
      "Activá bots de IA en modo sombra (proponen la respuesta para que tu equipo apruebe) o en vivo para responder, agendar citas, cargar datos en el CRM y derivar a una persona con resumen.",
    bullets: [
      "Llamadas de WhatsApp desde el navegador (recibir y llamar con permiso), grabación opcional, resumen y agente de IA de voz.",
      "Base de conocimiento por cuenta: subí PDF, Word, PowerPoint, Excel, CSV, HTML, imágenes (OCR), audios y videos, con permisos por cliente y por equipo y registro de cada consulta.",
      "Botón de ayuda de IA al escribir (corrige, cambia tono, acorta, traduce o resume la conversación) y Agente de IA en el panel para redactar y programar publicaciones.",
      "Control real de gasto: cada plan incluye tope mensual de IA y podés sumar créditos prepagos que no vencen.",
    ],
  },
  {
    id: "crm",
    icon: Users,
    aiAccent: false,
    eyebrow: "CRM, agenda y cobranzas",
    title: "Seguí cada cliente desde la primera consulta hasta el cobro",
    summary:
      "Tu equipo trabaja sobre la misma ficha de contacto sin cambiar de herramienta: historial de chats, etapas, oportunidades, presupuestos, citas y cuotas pendientes.",
    bullets: [
      "Contactos con etapas configurables, segmentos guardados, empresas (razón social y CUIT) y catálogo de productos sincronizable con Meta.",
      "Agenda de citas en calendario con sincronización a Google Calendar por usuario, más tareas con fecha límite y avisos.",
      "Oportunidades por etapa, armado de presupuestos imprimibles o enviados en PDF por chat y seguimiento de cobranzas con cuenta corriente.",
      "Conversions API de Meta para avisar qué conversaciones nacidas de anuncios terminaron en interesado o venta.",
    ],
  },
  {
    id: "redes",
    icon: CalendarDays,
    aiAccent: false,
    eyebrow: "Publicación y estadísticas en redes",
    title: "Programá contenido y medí resultados en todas tus cuentas",
    summary:
      "Conectá únicamente las cuentas propias de tu negocio en Facebook, Instagram, Threads, YouTube, TikTok, LinkedIn, X, Telegram, Discord y Slack.",
    bullets: [
      "Calendario unificado de publicaciones con biblioteca de medios compartida por la cuenta.",
      "Moderación y respuesta de comentarios, además de autorespuestas configurables en publicaciones de Instagram.",
      "Estadísticas de alcance e interacción y predicciones con machine learning (planes Pro y Max) sobre demanda y mejor horario.",
    ],
  },
  {
    id: "campanas",
    icon: Megaphone,
    aiAccent: false,
    eyebrow: "Campañas, encuestas y formularios de WhatsApp",
    title: "Comunicá a escala y medí cada respuesta sin salir de WhatsApp",
    summary:
      "Enviá campañas masivas por etiquetas o bandeja usando plantillas aprobadas por Meta, respetando la calidad del número, el ritmo diario y las bajas automáticas cuando un contacto escribe BAJA.",
    bullets: [
      "Encuestas con botones o listas interactivas (de 2 a 10 opciones) desde el chat o en campañas.",
      "Formularios nativos de WhatsApp (Flows) de una o varias páginas con 8 tipos de pregunta y vista previa.",
      "Pestaña de Estadísticas con embudo por contacto, tiempos de respuesta, cruce de dos preguntas, exportación a CSV/Excel y análisis con el agente.",
    ],
  },
  {
    id: "conector",
    icon: Plug,
    aiAccent: true,
    eyebrow: "Reportes, gastos y «Traé tu agente»",
    title: "Conectá tu propio asistente por MCP y llevate tus datos cuando quieras",
    summary:
      "Usá AloStudio desde el panel o conectá Claude, ChatGPT, Codex, Antigravity o Copilot con tu usuario y permisos mediante MCP y OAuth 2.0, además de tokens para automatizaciones.",
    bullets: [
      "Reportes de atención, tiempos, motivos de cierre y etapas descargables en CSV y Excel (XLSX).",
      "Pantalla de Gastos de WhatsApp e IA con topes mensuales configurables y alertas al 80 % y 100 %.",
      "Exportación completa de tu cuenta en un ZIP con planillas y archivos adjuntos, disponible incluso si pausás tu plan.",
    ],
  },
] as const;

const STEPS = [
  {
    number: "01",
    title: "Creá tu cuenta",
    text: "Registrate en un minuto, confirmá tu correo y sumá hasta 5 personas de tu equipo sin costo adicional en cualquier plan.",
  },
  {
    number: "02",
    title: "Conectá tus canales",
    text: "Vinculá WhatsApp Cloud API (con número nuevo o escaneando el QR de coexistencia), Instagram, Facebook, correo y tus redes.",
  },
  {
    number: "03",
    title: "Cargá tu información",
    text: "Subí tus documentos, precios, audios o manuales a la Base de conocimiento y definí si la IA sugiere respuestas o atiende en vivo.",
  },
  {
    number: "04",
    title: "Atendé, vendé y medí",
    text: "Seguí oportunidades, citas, cobros, campañas y reportes desde el panel o conectando tu asistente externo por MCP.",
  },
] as const;

const FAQS = [
  {
    q: "¿Puedo conectar mi WhatsApp Business actual sin perder la app del celular?",
    a: "Sí. AloStudio soporta WhatsApp Cloud API con coexistencia por QR: conectás tu número desde el alta guiada de Meta, se importan tus contactos y hasta 6 meses de historial, y podés responder tanto desde AloStudio como desde el celular (con las reglas de Meta: sin grupos ni mensajes temporales, y abriendo la app móvil al menos cada 14 días).",
  },
  {
    q: "¿Cómo funcionan los 30 días de prueba y qué pasa si cancelo?",
    a: "Los planes Basic y Pro incluyen 30 días de prueba gratis (una prueba por cuenta); Max comienza sin prueba. Si cancelás o falla un cobro de renovación (con 7 días de gracia), tus conversaciones, contactos y archivos no se borran y siempre podés descargar un ZIP completo desde Ajustes → Exportar datos.",
  },
  {
    q: "¿Cuántos usuarios incluye cada plan?",
    a: "Basic, Pro y Max incluyen 5 usuarios cada uno (administradores y operadores, contando invitaciones pendientes). Los bots, la IA y los tokens de API o MCP no ocupan lugares. Si tu equipo supera los 5 usuarios, podés sumar usuarios extra por mes.",
  },
  {
    q: "¿Cómo se cobran la IA y los mensajes de WhatsApp?",
    a: "Cada plan trae un tope mensual de consumo de IA (USD 5 en Basic, USD 15 en Pro y USD 40 en Max). Si necesitás más, cargás créditos de IA desde USD 5 que no vencen. Los envíos de plantillas de WhatsApp te los factura Meta directo en tu cuenta de WhatsApp Business; AloStudio nunca te los vuelve a cobrar y te muestra el gasto estimado en la pantalla de Gastos.",
  },
  {
    q: "¿Puedo conectar Claude, ChatGPT u otro asistente a mi cuenta?",
    a: "Sí. Con el conector «Traé tu agente» (servidor MCP y OAuth 2.0) aprobás el acceso con tu usuario desde Ajustes → Apps OAuth, o generás tokens de servidor en Ajustes → API y MCP para integrarlo con herramientas como n8n.",
  },
  {
    q: "¿Qué hace AloStudio con los datos de mis cuentas y mis clientes?",
    a: "Los datos se usan únicamente para operar el panel de la cuenta que los conectó. AloStudio no vende datos, no los utiliza para publicidad y no entrena modelos de inteligencia artificial con tu información ni con la de tus clientes.",
  },
] as const;

/**
 * Public landing page (`/`).
 * Signed-in users go straight to `/accounts`. Anonymous visitors (including
 * Google and Meta brand/API verifiers) see the complete product overview,
 * YouTube/Google data usage statement, pricing summary and legal links.
 */
export default async function Home() {
  const tokens = await getAuthTokens();
  if (tokens) redirect("/accounts");

  const catalog = await getPublicPlans();

  return (
    <div className="min-h-screen">
      <PublicHeader active="home" />

      <main id="main-content">
        {/* Hero */}
        <section className="mx-auto max-w-6xl px-4 pb-16 pt-12 sm:px-6 sm:pt-16 lg:pb-24 lg:pt-20">
          <div className="mx-auto max-w-3xl text-center">
            <p className="inline-flex items-center gap-2 rounded-pill border border-glass bg-surface/70 px-3.5 py-1 text-xs font-medium text-fg-muted">
              <span className="h-2 w-2 rounded-full bg-neon" aria-hidden />
              Bandeja unificada · Redes sociales · CRM · IA con tu conocimiento
            </p>

            <h1 className="neon-sign mt-6 text-4xl leading-[1.15] sm:text-5xl lg:text-[56px]">
              Atención al cliente, redes y CRM en un solo panel
            </h1>

            <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-fg-muted sm:text-lg">
              AloStudio reúne WhatsApp, Instagram, Messenger, correo y chat web
              en la misma bandeja, programa tus publicaciones en redes y suma IA
              que responde chats y llamadas con los documentos reales de tu
              negocio.
            </p>

            <p className="mx-auto mt-3 max-w-2xl text-xs leading-relaxed text-fg-muted" lang="en">
              AloStudio is an omnichannel customer service, CRM and social
              publishing workspace for businesses. Each business connects only
              its own accounts.
            </p>

            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <Link
                href="/registro"
                className={cn(
                  buttonVariants({ variant: "primary", size: "md" }),
                  "h-11 px-7 text-sm",
                )}
              >
                Crear cuenta
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
              <Link
                href="/login"
                className={cn(
                  buttonVariants({ variant: "secondary", size: "md" }),
                  "h-11 px-6 text-sm",
                )}
              >
                Iniciar sesión
              </Link>
              <Link
                href="/precios"
                className={cn(
                  buttonVariants({ variant: "simple", size: "md" }),
                  "h-11 px-5 text-sm",
                )}
              >
                Ver precios
              </Link>
            </div>
          </div>

          {/* Neon workspace illustration */}
          <div className="mx-auto mt-12 max-w-5xl">
            <WorkspacePreview />
          </div>

          {/* Key verified capability strip */}
          <div className="mx-auto mt-8 grid max-w-5xl gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                icon: Users,
                label: "5 usuarios incluidos",
                detail: "En Basic, Pro y Max",
              },
              {
                icon: PhoneCall,
                label: "WhatsApp Cloud API",
                detail: "Coexistencia por QR y llamadas",
              },
              {
                icon: Database,
                label: "Base de conocimiento",
                detail: "Docs, OCR, audio y video",
              },
              {
                icon: Bot,
                label: "Conector MCP y OAuth",
                detail: "Claude, ChatGPT, Codex y más",
              },
            ].map((stat) => {
              const Icon = stat.icon;
              return (
                <div
                  key={stat.label}
                  className="glass-card flex items-center gap-3 rounded-md px-4 py-3"
                >
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-glass bg-field text-neon">
                    <Icon className="h-4 w-4" aria-hidden />
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-fg">{stat.label}</p>
                    <p className="text-xs text-fg-muted">{stat.detail}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Features */}
        <section
          id="funciones"
          className="border-t border-glass bg-surface/35 py-16 sm:py-20"
        >
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="max-w-2xl space-y-3">
              <p className="text-xs font-medium uppercase tracking-[0.08em] text-neon">
                Qué incluye el panel
              </p>
              <h2 className="neon-sign text-3xl sm:text-4xl">
                Herramientas reales para operar todos los días
              </h2>
              <p className="text-sm leading-relaxed text-fg-muted sm:text-base">
                Cada módulo comparte contactos, historial y permisos para que tu
                equipo deje de saltar entre cinco pestañas distintas.
              </p>
            </div>

            <div className="mt-10 grid gap-5 lg:grid-cols-2">
              {FEATURE_BLOCKS.map((feature) => {
                const Icon = feature.icon;
                return (
                  <article
                    key={feature.id}
                    className="glass-card flex flex-col gap-4 rounded-panel p-6"
                  >
                    <div className="flex items-start gap-3.5">
                      <span
                        className={cn(
                          "flex h-10 w-10 shrink-0 items-center justify-center rounded-control border",
                          feature.aiAccent
                            ? "border-electrode/40 bg-electrode/15 text-electrode"
                            : "border-glass bg-field text-neon",
                        )}
                      >
                        <Icon className="h-5 w-5" aria-hidden />
                      </span>
                      <div className="space-y-1">
                        <p
                          className={cn(
                            "text-xs font-medium uppercase tracking-[0.08em]",
                            feature.aiAccent ? "text-electrode" : "text-neon",
                          )}
                        >
                          {feature.eyebrow}
                        </p>
                        <h3 className="text-lg font-medium leading-snug text-fg">
                          {feature.title}
                        </h3>
                      </div>
                    </div>

                    <p className="text-sm leading-relaxed text-fg-muted">
                      {feature.summary}
                    </p>

                    <ul className="space-y-2 border-t border-glass pt-4 text-sm leading-relaxed text-fg-muted">
                      {feature.bullets.map((bullet) => (
                        <li key={bullet} className="flex items-start gap-2.5">
                          <span
                            className={cn(
                              "mt-2 h-1.5 w-1.5 shrink-0 rounded-full",
                              feature.aiAccent ? "bg-electrode" : "bg-neon",
                            )}
                            aria-hidden
                          />
                          <span>{bullet}</span>
                        </li>
                      ))}
                    </ul>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="como-funciona" className="border-t border-glass py-16 sm:py-20">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="max-w-2xl space-y-3">
              <p className="text-xs font-medium uppercase tracking-[0.08em] text-neon">
                Cómo funciona
              </p>
              <h2 className="neon-sign text-3xl sm:text-4xl">
                Poné a andar tu operación en cuatro pasos
              </h2>
            </div>

            <ol className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((step) => (
                <li
                  key={step.number}
                  className="glass-card flex flex-col gap-3 rounded-panel p-5"
                >
                  <span className="font-display text-2xl tabular-nums text-neon">
                    {step.number}
                  </span>
                  <h3 className="text-base font-medium text-fg">{step.title}</h3>
                  <p className="text-sm leading-relaxed text-fg-muted">
                    {step.text}
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Pricing summary */}
        <section
          id="precios"
          className="border-t border-glass bg-surface/35 py-16 sm:py-20"
        >
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
              <div className="max-w-2xl space-y-3">
                <p className="text-xs font-medium uppercase tracking-[0.08em] text-neon">
                  Planes y precios
                </p>
                <h2 className="neon-sign text-3xl sm:text-4xl">
                  Precios claros, con 5 usuarios incluidos
                </h2>
                <p className="text-sm leading-relaxed text-fg-muted sm:text-base">
                  Arrancá con 30 días de prueba en Basic o Pro, o elegí Max si
                  necesitás llamadas de WhatsApp e IA de voz.
                </p>
              </div>
              <Link
                href="/precios"
                className={cn(
                  buttonVariants({ variant: "secondary", size: "md" }),
                  "shrink-0 self-start sm:self-auto",
                )}
              >
                Comparar planes en detalle
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            </div>

            <div className="mt-10">
              {catalog ? (
                <PlansGrid catalog={catalog} mode="summary" />
              ) : (
                <div className="glass-card flex flex-col items-start justify-between gap-4 rounded-panel p-6 sm:flex-row sm:items-center">
                  <div className="space-y-1">
                    <p className="text-base font-medium text-fg">
                      Consultá todos los planes y límites por nivel
                    </p>
                    <p className="text-sm text-fg-muted">
                      Revisá qué incluye Basic, Pro y Max, los usuarios extra y
                      los créditos de IA prepagos.
                    </p>
                  </div>
                  <Link
                    href="/precios"
                    className={buttonVariants({ variant: "primary", size: "md" })}
                  >
                    Ir a Precios
                  </Link>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Transparency, YouTube / Google & Data Privacy (required for Google & Meta verification) */}
        <section className="border-t border-glass py-16 sm:py-20">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="grid gap-5 lg:grid-cols-2">
              <article className="glass-card space-y-3 rounded-panel p-6">
                <div className="flex items-center gap-2.5">
                  <Youtube className="h-5 w-5 text-neon" aria-hidden />
                  <h2 className="text-xl font-semibold tracking-tight text-fg">
                    YouTube
                  </h2>
                </div>
                <p className="text-sm leading-relaxed text-fg-muted">
                  Con permiso del dueño del canal, AloStudio sube los videos que
                  el negocio programa en su calendario, lee y responde los
                  comentarios de esos videos y muestra las estadísticas del
                  canal. Nunca actúa sin una acción explícita del negocio.
                </p>
                <p className="text-sm leading-relaxed text-fg-muted">
                  Con Google Calendar, cada usuario puede sincronizar sus citas
                  de la Agenda y sus tareas con fecha desde Ajustes → Mi perfil.
                </p>
              </article>

              <article className="glass-card space-y-3 rounded-panel p-6">
                <div className="flex items-center gap-2.5">
                  <ShieldCheck className="h-5 w-5 text-neon" aria-hidden />
                  <h2 className="text-xl font-semibold tracking-tight text-fg">
                    Tus datos y control de acceso
                  </h2>
                </div>
                <p className="text-sm leading-relaxed text-fg-muted">
                  AloStudio usa los datos de las cuentas conectadas (Meta,
                  Google, YouTube y otros canales) solo para prestar el servicio
                  al negocio que las conectó: no los vende, no los usa para
                  publicidad y no entrena modelos con ellos.
                </p>
                <p className="text-sm leading-relaxed text-fg-muted">
                  Podés revocar integraciones, pedir borrado o exportar tu cuenta
                  completa en ZIP en cualquier momento. Revisá el detalle en la{" "}
                  <Link href="/privacidad" className="text-info hover:underline">
                    política de privacidad
                  </Link>
                  , los{" "}
                  <Link href="/terminos" className="text-info hover:underline">
                    términos del servicio
                  </Link>{" "}
                  y la guía de{" "}
                  <Link
                    href="/eliminacion-de-datos"
                    className="text-info hover:underline"
                  >
                    eliminación de datos
                  </Link>
                  .
                </p>
              </article>
            </div>

            {/* Extra verified operational highlights */}
            <div className="mt-5 grid gap-3 sm:grid-cols-3">
              {[
                {
                  icon: ClipboardList,
                  title: "Encuestas y Flows de WhatsApp",
                  text: "Embudo, tiempos de respuesta y cruce de preguntas exportables.",
                },
                {
                  icon: BarChart3,
                  title: "Reportes y control de gastos",
                  text: "Métricas por bandeja y topes mensuales de IA y WhatsApp.",
                },
                {
                  icon: Download,
                  title: "Tus datos son tuyos",
                  text: "Exportación en ZIP con planillas y archivos adjuntos.",
                },
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <div
                    key={item.title}
                    className="glass-card flex items-start gap-3 rounded-md p-4"
                  >
                    <Icon className="mt-0.5 h-4 w-4 shrink-0 text-neon" aria-hidden />
                    <div>
                      <p className="text-sm font-medium text-fg">{item.title}</p>
                      <p className="mt-0.5 text-xs leading-relaxed text-fg-muted">
                        {item.text}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* FAQ */}
        <section
          id="preguntas"
          className="border-t border-glass bg-surface/35 py-16 sm:py-20"
        >
          <div className="mx-auto max-w-4xl px-4 sm:px-6">
            <div className="space-y-3">
              <p className="text-xs font-medium uppercase tracking-[0.08em] text-neon">
                Preguntas frecuentes
              </p>
              <h2 className="neon-sign text-3xl sm:text-4xl">
                Dudas comunes antes de empezar
              </h2>
            </div>

            <div className="mt-8 space-y-3">
              {FAQS.map((item) => (
                <details
                  key={item.q}
                  className="glass-card group rounded-md px-5 py-4"
                >
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-sm font-medium text-fg sm:text-base">
                    <span>{item.q}</span>
                    <ChevronDown
                      className="h-4 w-4 shrink-0 text-fg-muted transition-transform duration-200 group-open:rotate-180"
                      aria-hidden
                    />
                  </summary>
                  <p className="mt-3 border-t border-glass pt-3 text-sm leading-relaxed text-fg-muted">
                    {item.a}
                  </p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* Closing CTA */}
        <section className="border-t border-glass py-16">
          <div className="mx-auto max-w-4xl px-4 sm:px-6">
            <div className="glass-panel rounded-panel p-8 text-center sm:p-10">
              <h2 className="neon-sign text-3xl sm:text-4xl">
                Ordená tu atención y tus redes en un solo panel
              </h2>
              <p className="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-fg-muted sm:text-base">
                Creá tu cuenta, invitá a tu equipo y conectá tus canales en
                minutos.
              </p>
              <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
                <Link
                  href="/registro"
                  className={buttonVariants({ variant: "primary", size: "md" })}
                >
                  Crear cuenta
                  <ArrowRight className="h-4 w-4" aria-hidden />
                </Link>
                <Link
                  href="/precios"
                  className={buttonVariants({ variant: "secondary", size: "md" })}
                >
                  Ver planes y precios
                </Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
