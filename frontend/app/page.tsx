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

import { NeonWordmark } from "@/components/brand/neon-wordmark";
import { AnimatedContent } from "@/components/public/animated-content";
import { AboutSection } from "@/components/public/about-section";
import { BlurText } from "@/components/public/blur-text";
import { ChannelCarousel } from "@/components/public/channel-carousel";
import { DeviceShowcase } from "@/components/public/device-showcase";
import { FeatureIndex } from "@/components/public/feature-index";
import { PlansGrid } from "@/components/public/plans-grid";
import { PublicFooter, PublicHeader } from "@/components/public/public-chrome";
import { VoiceAgentSection } from "@/components/public/voice-agent-section";
import { buttonVariants } from "@/components/ui/button";
import { getAuthTokens } from "@/lib/auth/session";
import { getPublicPlans } from "@/lib/billing/public-plans";
import { cn } from "@/lib/utils";
import { GLASS_SEQUENCE, GlassIcon } from "@/components/ui/glass-icon";

export const metadata: Metadata = {
  title:
    "AloStudio · Atención al cliente, redes sociales, CRM e IA en un solo panel",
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

const HIGHLIGHTS = [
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
] as const;

const FEATURE_BLOCKS = [
  {
    id: "bandeja",
    icon: Inbox,
    aiAccent: false,
    name: "Bandeja unificada",
    short: "Bandeja unificada",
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
    name: "Inteligencia artificial y Base de conocimiento",
    short: "IA y conocimiento",
    title:
      "IA que atiende chats y llamadas usando la documentación de tu negocio",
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
    name: "CRM, agenda y cobranzas",
    short: "CRM y cobranzas",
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
    name: "Publicación y estadísticas en redes",
    short: "Redes sociales",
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
    name: "Campañas, encuestas y formularios de WhatsApp",
    short: "Campañas y encuestas",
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
    name: "Reportes, gastos y «Traé tu agente»",
    short: "Conector y reportes",
    title:
      "Conectá tu propio asistente por MCP y llevate tus datos cuando quieras",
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
    n: 1,
    title: "Creá tu cuenta",
    text: "Registrate en un minuto, confirmá tu correo y sumá hasta 5 personas de tu equipo sin costo adicional en cualquier plan.",
  },
  {
    n: 2,
    title: "Conectá tus canales",
    text: "Vinculá WhatsApp Cloud API (con número nuevo o escaneando el QR de coexistencia), Instagram, Facebook, correo y tus redes.",
  },
  {
    n: 3,
    title: "Cargá tu información",
    text: "Subí tus documentos, precios, audios o manuales a la Base de conocimiento y definí si la IA sugiere respuestas o atiende en vivo.",
  },
  {
    n: 4,
    title: "Atendé, vendé y medí",
    text: "Seguí oportunidades, citas, cobros, campañas y reportes desde el panel o conectando tu asistente externo por MCP.",
  },
] as const;

const OPERATIONAL = [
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

/** Section titles: Tilt Neon lettering left unlit, so the hero stays the one sign. */
const SECTION_TITLE =
  "text-balance font-display text-3xl leading-tight text-fg sm:text-4xl";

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
        <section
          aria-labelledby="hero-title"
          className="relative isolate overflow-hidden"
        >
          <div className="relative z-10 mx-auto max-w-6xl px-4 pb-16 pt-10 sm:px-6 sm:pt-14 lg:pb-24 lg:pt-16">
            <h1 id="hero-title" className="text-center leading-none">
              <NeonWordmark
                as="span"
                className="text-[72px] sm:text-[104px] lg:text-[136px]"
              />
            </h1>

            <DeviceShowcase
              className={cn(
                "mx-auto mt-5 sm:mt-6",
                // Right under the name and as big as the first screen allows:
                // the header, the padding and the name take about 14, 17 and
                // 20rem above it at each breakpoint, where the showcase is
                // 4:3, 16:10 and 16:9.
                "w-[min(100%,64rem,max(18rem,calc((100svh_-_14rem)*4/3)))]",
                "sm:w-[min(100%,64rem,max(18rem,calc((100svh_-_17rem)*16/10)))]",
                "lg:w-[min(100%,64rem,max(18rem,calc((100svh_-_20rem)*16/9)))]",
              )}
            />

            <div className="mx-auto mt-8 max-w-3xl text-center">
              <BlurText
                text="AloStudio reúne WhatsApp, Instagram, Messenger, correo y chat web en la misma bandeja, programa tus publicaciones en redes y suma IA que responde chats y llamadas con los documentos reales de tu negocio."
                animateBy="words"
                direction="top"
                trigger="load"
                delay={40}
                className="mx-auto max-w-2xl justify-center text-base leading-relaxed text-fg-muted sm:text-lg"
              />
            </div>

            <div
              className="mx-auto mt-8 flex w-fit max-w-full flex-col items-center gap-4"
            >
              <div className="flex flex-wrap items-center justify-center gap-3">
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
                  href="/precios"
                  className={cn(
                    buttonVariants({ variant: "secondary", size: "md" }),
                    "h-11 px-6 text-sm",
                  )}
                >
                  Ver precios
                </Link>
              </div>
              <p className="text-balance text-center text-xs text-fg-muted">
                30 días de prueba gratis en Basic y Pro · 5 usuarios incluidos
                en todos los planes
              </p>
            </div>

            <AnimatedContent
              as="ul"
              distance={40}
              stagger={0.08}
              className="glass-card mx-auto mt-12 grid max-w-5xl divide-y divide-glass rounded-panel lg:grid-cols-4 lg:divide-x lg:divide-y-0"
            >
              {HIGHLIGHTS.map((item, i) => {
                const Icon = item.icon;
                return (
                  <li
                    key={item.label}
                    className="flex items-center gap-3 px-5 py-4"
                  >
                    <GlassIcon color={GLASS_SEQUENCE[i % GLASS_SEQUENCE.length]} size={34}>
                      <Icon aria-hidden />
                    </GlassIcon>
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-fg">
                        {item.label}
                      </p>
                      <p className="text-xs text-fg-muted">{item.detail}</p>
                    </div>
                  </li>
                );
              })}
            </AnimatedContent>
          </div>
        </section>

        {/* Features: a directory of modules, lit like the panel's sidebar. */}
        <section
          id="funciones"
          aria-labelledby="funciones-title"
          className="scroll-mt-24 border-t border-glass bg-surface/35 py-20 sm:py-24"
        >
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="max-w-2xl">
              <h2 id="funciones-title" className={SECTION_TITLE}>
                Herramientas reales para operar todos los días
              </h2>
              <p className="mt-4 text-sm leading-relaxed text-fg-muted sm:text-base">
                Cada módulo comparte contactos, historial y permisos para que tu
                equipo deje de saltar entre cinco pestañas distintas.
              </p>
            </div>

            <div className="mt-12 lg:grid lg:grid-cols-[240px_minmax(0,1fr)] lg:gap-16">
              <div className="hidden lg:sticky lg:top-24 lg:block lg:self-start">
                <FeatureIndex
                  items={FEATURE_BLOCKS.map((feature, i) => {
                    const Icon = feature.icon;
                    return {
                      id: feature.id,
                      label: feature.short,
                      icon: (
                        <GlassIcon
                          color={feature.aiAccent ? "purple" : GLASS_SEQUENCE[i % GLASS_SEQUENCE.length]}
                          size={22}
                        >
                          <Icon />
                        </GlassIcon>
                      ),
                    };
                  })}
                />
              </div>

              <div className="divide-y divide-glass">
                {FEATURE_BLOCKS.map((feature, i) => {
                  const Icon = feature.icon;
                  return (
                    <AnimatedContent
                      as="article"
                      distance={60}
                      key={feature.id}
                      id={feature.id}
                      aria-labelledby={`${feature.id}-title`}
                      className="scroll-mt-24 py-10 first:pt-0 last:pb-0 sm:py-12"
                    >
                      <div className="flex items-center gap-3.5">
                        <GlassIcon
                          color={feature.aiAccent ? "purple" : GLASS_SEQUENCE[i % GLASS_SEQUENCE.length]}
                          size={42}
                        >
                          <Icon aria-hidden />
                        </GlassIcon>
                        <h3
                          id={`${feature.id}-title`}
                          className="text-balance font-display text-xl leading-tight text-fg sm:text-2xl"
                        >
                          {feature.name}
                        </h3>
                      </div>

                      <p className="mt-5 max-w-[60ch] text-lg font-medium leading-snug text-fg">
                        {feature.title}
                      </p>
                      <p className="mt-3 max-w-[70ch] text-sm leading-relaxed text-fg-muted sm:text-base">
                        {feature.summary}
                      </p>

                      <ul className="mt-6 grid gap-x-10 gap-y-3 text-sm leading-relaxed text-fg-muted md:grid-cols-2">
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

                      {feature.id === "bandeja" && (
                        <ChannelCarousel className="mt-6" />
                      )}
                    </AnimatedContent>
                  );
                })}
              </div>
            </div>
          </div>
        </section>

        <VoiceAgentSection />

        {/* How it works: four stops along one unlit tube. */}
        <section
          id="como-funciona"
          aria-labelledby="como-funciona-title"
          className="scroll-mt-24 border-t border-glass py-20 sm:py-24"
        >
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <h2
              id="como-funciona-title"
              className={cn(SECTION_TITLE, "max-w-2xl")}
            >
              Poné a andar tu operación en cuatro pasos
            </h2>

            {/* Each stop draws the tube to the next one: down on phones, across on desktop. */}
            <AnimatedContent
              as="ol"
              distance={50}
              stagger={0.12}
              className="mt-12 grid gap-10 lg:grid-cols-4 lg:gap-8"
            >
              {STEPS.map((step) => (
                <li
                  key={step.n}
                  className="relative pl-16 after:absolute after:left-5 after:top-10 after:h-full after:w-px after:bg-glass after:content-[''] last:after:hidden lg:pl-0 lg:pt-16 lg:after:left-10 lg:after:top-5 lg:after:h-px lg:after:w-[calc(100%-0.5rem)]"
                >
                  <span className="absolute left-0 top-0 flex h-10 w-10 items-center justify-center rounded-pill border border-glass bg-bg font-display text-lg tabular-nums text-lit">
                    {step.n}
                  </span>
                  <h3 className="text-base font-medium text-fg">
                    {step.title}
                  </h3>
                  <p className="mt-2 max-w-[42ch] text-sm leading-relaxed text-fg-muted">
                    {step.text}
                  </p>
                </li>
              ))}
            </AnimatedContent>
          </div>
        </section>

        {/* Pricing summary */}
        <section
          id="precios"
          aria-labelledby="precios-title"
          className="scroll-mt-24 border-t border-glass bg-surface/35 py-20 sm:py-24"
        >
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="flex flex-col justify-between gap-6 sm:flex-row sm:items-end">
              <div className="max-w-2xl">
                <h2 id="precios-title" className={SECTION_TITLE}>
                  Precios claros, con 5 usuarios incluidos
                </h2>
                <p className="mt-4 text-sm leading-relaxed text-fg-muted sm:text-base">
                  Arrancá con 30 días de prueba en Basic o Pro, o elegí Max si
                  necesitás llamadas de WhatsApp e IA de voz.
                </p>
              </div>
              <Link
                href="/precios"
                className={cn(
                  buttonVariants({ variant: "secondary", size: "md" }),
                  "shrink-0 self-start whitespace-nowrap sm:self-auto",
                )}
              >
                Comparar planes en detalle
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            </div>

            <AnimatedContent distance={60} className="mt-10">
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
                    className={buttonVariants({
                      variant: "primary",
                      size: "md",
                    })}
                  >
                    Ir a Precios
                  </Link>
                </div>
              )}
            </AnimatedContent>
          </div>
        </section>

        {/* Transparency, YouTube / Google & Data Privacy (required for Google & Meta verification) */}
        <section
          aria-label="YouTube, Google y tus datos"
          className="border-t border-glass py-20 sm:py-24"
        >
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <AnimatedContent
              distance={50}
              stagger={0.12}
              className="grid gap-12 lg:grid-cols-2 lg:gap-16"
            >
              <article className="space-y-4">
                <div className="flex items-center gap-3">
                  <Youtube className="h-6 w-6 shrink-0 text-neon" aria-hidden />
                  <h2 className="font-display text-2xl leading-tight text-fg">
                    YouTube
                  </h2>
                </div>
                <p className="max-w-[65ch] text-sm leading-relaxed text-fg-muted sm:text-base">
                  Con permiso del dueño del canal, AloStudio sube los videos que
                  el negocio programa en su calendario, lee y responde los
                  comentarios de esos videos y muestra las estadísticas del
                  canal. Nunca actúa sin una acción explícita del negocio.
                </p>
                <p className="max-w-[65ch] text-sm leading-relaxed text-fg-muted sm:text-base">
                  Con Google Calendar, cada usuario puede sincronizar sus citas
                  de la Agenda y sus tareas con fecha desde Ajustes → Mi perfil.
                </p>
              </article>

              <article className="space-y-4">
                <div className="flex items-center gap-3">
                  <ShieldCheck
                    className="h-6 w-6 shrink-0 text-neon"
                    aria-hidden
                  />
                  <h2 className="font-display text-2xl leading-tight text-fg">
                    Tus datos y control de acceso
                  </h2>
                </div>
                <p className="max-w-[65ch] text-sm leading-relaxed text-fg-muted sm:text-base">
                  AloStudio usa los datos de las cuentas conectadas (Meta,
                  Google, YouTube y otros canales) solo para prestar el servicio
                  al negocio que las conectó: no los vende, no los usa para
                  publicidad y no entrena modelos con ellos.
                </p>
                <p className="max-w-[65ch] text-sm leading-relaxed text-fg-muted sm:text-base">
                  Podés revocar integraciones, pedir borrado o exportar tu
                  cuenta completa en ZIP en cualquier momento. Revisá el detalle
                  en la{" "}
                  <Link
                    href="/privacidad"
                    className="text-info hover:underline"
                  >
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
                <p
                  className="max-w-[65ch] text-xs leading-relaxed text-fg-muted"
                  lang="en"
                >
                  AloStudio is an omnichannel customer service, CRM and social
                  publishing workspace for businesses. Each business connects
                  only its own accounts.
                </p>
              </article>
            </AnimatedContent>

            <AnimatedContent
              as="ul"
              distance={40}
              stagger={0.1}
              className="mt-14 grid gap-6 border-t border-glass pt-10 sm:grid-cols-3"
            >
              {OPERATIONAL.map((item, i) => {
                const Icon = item.icon;
                return (
                  <li key={item.title} className="flex items-start gap-3">
                    <GlassIcon color={GLASS_SEQUENCE[(i + 2) % GLASS_SEQUENCE.length]} size={34}>
                      <Icon aria-hidden />
                    </GlassIcon>
                    <div>
                      <p className="text-sm font-medium text-fg">
                        {item.title}
                      </p>
                      <p className="mt-1 text-sm leading-relaxed text-fg-muted">
                        {item.text}
                      </p>
                    </div>
                  </li>
                );
              })}
            </AnimatedContent>
          </div>
        </section>

        <AboutSection titleClassName={SECTION_TITLE} />

        {/* FAQ */}
        <section
          id="preguntas"
          aria-labelledby="preguntas-title"
          className="scroll-mt-24 border-t border-glass bg-surface/35 py-20 sm:py-24"
        >
          <div className="mx-auto max-w-4xl px-4 sm:px-6">
            <h2 id="preguntas-title" className={SECTION_TITLE}>
              Dudas comunes antes de empezar
            </h2>

            <AnimatedContent
              distance={50}
              className="glass-card mt-10 divide-y divide-glass rounded-panel"
            >
              {FAQS.map((item) => (
                <details key={item.q} className="group px-5 sm:px-6">
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-4 text-sm font-medium text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon sm:text-base [&::-webkit-details-marker]:hidden">
                    <span>{item.q}</span>
                    <ChevronDown
                      className="h-4 w-4 shrink-0 text-fg-muted transition-transform duration-200 group-open:rotate-180"
                      aria-hidden
                    />
                  </summary>
                  <p className="max-w-[70ch] pb-5 text-sm leading-relaxed text-fg-muted">
                    {item.a}
                  </p>
                </details>
              ))}
            </AnimatedContent>
          </div>
        </section>

        {/* Closing CTA: the second lit sign, at the way out. */}
        <section className="border-t border-glass py-20">
          <div className="mx-auto max-w-4xl px-4 sm:px-6">
            <AnimatedContent
              distance={60}
              scale={0.95}
              className="glass-panel rounded-panel p-8 text-center sm:p-12"
            >
              <h2 className="neon-sign text-balance text-3xl sm:text-4xl">
                Ordená tu atención y tus redes en un solo panel
              </h2>
              <p className="mx-auto mt-4 max-w-xl text-sm leading-relaxed text-fg-muted sm:text-base">
                Creá tu cuenta, invitá a tu equipo y conectá tus canales en
                minutos.
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                <Link
                  href="/registro"
                  className={buttonVariants({ variant: "primary", size: "md" })}
                >
                  Crear cuenta
                  <ArrowRight className="h-4 w-4" aria-hidden />
                </Link>
                <Link
                  href="/precios"
                  className={buttonVariants({
                    variant: "secondary",
                    size: "md",
                  })}
                >
                  Ver planes y precios
                </Link>
              </div>
            </AnimatedContent>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
