import {
  ArrowRight,
  Check,
  ChevronDown,
  Minus,
  Sparkles,
  Users,
} from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { PlansGrid } from "@/components/public/plans-grid";
import { PublicFooter, PublicHeader } from "@/components/public/public-chrome";
import { buttonVariants } from "@/components/ui/button";
import {
  type PublicPlansCatalog,
  formatCount,
  formatStorageMb,
  formatUsdFromCents,
  getPublicPlans,
} from "@/lib/billing/public-plans";
import { OPERATOR } from "@/lib/legal/operator";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Precios y planes · AloStudio",
  description:
    "Planes Basic, Pro y Max de AloStudio con 5 usuarios incluidos, tope mensual de IA, créditos prepagos sin vencimiento y límites claros de Base de conocimiento.",
  openGraph: {
    title: "Precios y planes · AloStudio",
    description:
      "Elegí entre Basic (USD 10/mes), Pro (USD 25/mes) y Max (USD 50/mes), todos con 5 usuarios incluidos.",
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
};

const BILLING_FAQS = [
  {
    q: "¿Cómo se cobran los impuestos y las facturas?",
    a: "Los cobros se procesan a través de Polar como Merchant of Record. Los precios publicados son en USD sin impuestos; al momento del pago Polar aplica los impuestos correspondientes a tu país y emite los comprobantes desde el portal de facturación.",
  },
  {
    q: "¿Cuántas pruebas gratis puedo usar?",
    a: "Los planes Basic y Pro ofrecen 30 días de prueba gratis (una prueba por cuenta; Max no incluye prueba). Podés cancelar en cualquier momento desde Ajustes → Facturación antes de que termine el período.",
  },
  {
    q: "¿Qué pasa si falla un pago de renovación?",
    a: "Si una renovación falla, la cuenta mantiene el acceso durante 7 días de gracia mientras Polar reintenta el cobro y te avisamos para actualizar la tarjeta. Pasado ese plazo la cuenta queda en pausa sin borrar ningún dato hasta regularizar.",
  },
  {
    q: "¿El costo de las plantillas de WhatsApp está incluido?",
    a: "No. Al conectar tu número por Embedded Signup, Meta te factura directamente las plantillas de WhatsApp que entrega. El tope del plan y los créditos prepagos se destinan únicamente al consumo de inteligencia artificial dentro de AloStudio.",
  },
] as const;

function BoolCell({ enabled, label }: { enabled: boolean; label?: string }) {
  if (enabled) {
    return (
      <span className="inline-flex items-center gap-1.5 text-fg">
        <Check className="h-4 w-4 text-success" aria-hidden />
        <span>{label ?? "Incluido"}</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-fg-muted">
      <Minus className="h-4 w-4" aria-hidden />
      <span>No incluido</span>
    </span>
  );
}

function ComparisonTable({ catalog }: { catalog: PublicPlansCatalog }) {
  const { plans, extra_user } = catalog;
  const extraPriceText =
    extra_user.price_usd_cents !== null
      ? `${formatUsdFromCents(extra_user.price_usd_cents)} / mes`
      : "A consultar";

  return (
    <section className="border-t border-glass py-16">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="max-w-2xl space-y-2">
          <p className="text-xs font-medium uppercase tracking-[0.08em] text-neon">
            Comparativa completa
          </p>
          <h2 className="neon-sign text-3xl sm:text-4xl">
            Qué incluye cada plan, sin letra chica
          </h2>
          <p className="text-sm text-fg-muted">
            Todos los límites corresponden a la configuración real de cada plan
            en AloStudio.
          </p>
        </div>

        <div className="glass-card mt-8 overflow-x-auto rounded-panel">
          <table className="w-full min-w-[640px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-glass bg-surface-2/80 text-fg-muted">
                <th scope="col" className="px-5 py-3.5 font-medium">
                  Concepto
                </th>
                {plans.map((plan) => (
                  <th
                    key={plan.slug}
                    scope="col"
                    className={cn(
                      "px-5 py-3.5 font-medium",
                      plan.highlighted && "text-lit",
                    )}
                  >
                    {plan.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-glass">
              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Precio mensual
                </th>
                {plans.map((plan) => (
                  <td
                    key={plan.slug}
                    className="px-5 py-3.5 font-numeric font-medium tabular-nums text-fg"
                  >
                    {formatUsdFromCents(plan.price_usd_cents)} / mes
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Prueba gratis
                </th>
                {plans.map((plan) => (
                  <td key={plan.slug} className="px-5 py-3.5 text-fg-muted">
                    {plan.trial_days ? `${plan.trial_days} días` : "Sin prueba"}
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Usuarios incluidos
                </th>
                {plans.map((plan) => (
                  <td
                    key={plan.slug}
                    className="px-5 py-3.5 font-numeric tabular-nums text-fg"
                  >
                    {plan.included_users} usuarios
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Usuario extra (por unidad)
                </th>
                {plans.map((plan) => (
                  <td key={plan.slug} className="px-5 py-3.5 text-fg-muted">
                    {extraPriceText}
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Canales en Bandeja unificada
                </th>
                {plans.map((plan) => (
                  <td key={plan.slug} className="px-5 py-3.5 text-fg-muted">
                    {plan.inbox_channels.join(", ")}
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Publicación en redes
                </th>
                {plans.map((plan) => (
                  <td key={plan.slug} className="px-5 py-3.5 text-fg-muted">
                    {plan.publishing_networks.join(", ")}
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Llamadas de WhatsApp e IA de voz
                </th>
                {plans.map((plan) => (
                  <td key={plan.slug} className="px-5 py-3.5">
                    <BoolCell enabled={plan.whatsapp_calls} />
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Predicciones con ML (demanda, gasto y redes)
                </th>
                {plans.map((plan) => (
                  <td key={plan.slug} className="px-5 py-3.5">
                    <BoolCell enabled={plan.forecasts} />
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Tope mensual de IA incluido
                </th>
                {plans.map((plan) => (
                  <td
                    key={plan.slug}
                    className="px-5 py-3.5 font-numeric font-medium tabular-nums text-fg"
                  >
                    {formatUsdFromCents(plan.ai_usage_cap_usd_cents)} / mes
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Base de conocimiento · Documentos
                </th>
                {plans.map((plan) => (
                  <td
                    key={plan.slug}
                    className="px-5 py-3.5 font-numeric tabular-nums text-fg"
                  >
                    Hasta {formatCount(plan.knowledge.documents)}
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Base de conocimiento · Almacenamiento
                </th>
                {plans.map((plan) => (
                  <td
                    key={plan.slug}
                    className="px-5 py-3.5 font-numeric tabular-nums text-fg"
                  >
                    {formatStorageMb(plan.knowledge.mb)}
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  Base de conocimiento · Audio y video / mes
                </th>
                {plans.map((plan) => (
                  <td
                    key={plan.slug}
                    className="px-5 py-3.5 font-numeric tabular-nums text-fg"
                  >
                    {formatCount(plan.knowledge.minutes)} min / mes
                  </td>
                ))}
              </tr>

              <tr>
                <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                  CRM, campañas, encuestas, formularios, MCP y exportación ZIP
                </th>
                {plans.map((plan) => (
                  <td key={plan.slug} className="px-5 py-3.5">
                    <BoolCell enabled />
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

function AiCreditsSection({ catalog }: { catalog: PublicPlansCatalog }) {
  const { ai_credits, extra_user } = catalog;
  const tiers = ai_credits.tiers;

  return (
    <section className="border-t border-glass bg-surface/35 py-16">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Extra users card */}
          <article className="glass-card flex flex-col justify-between gap-5 rounded-panel p-6">
            <div className="space-y-3">
              <div className="flex items-center gap-2.5">
                <span className="flex h-9 w-9 items-center justify-center rounded-control border border-glass bg-field text-neon">
                  <Users className="h-4 w-4" aria-hidden />
                </span>
                <div>
                  <p className="text-xs font-medium uppercase tracking-[0.08em] text-neon">
                    Equipos más grandes
                  </p>
                  <h2 className="text-xl font-semibold text-fg">
                    Usuarios adicionales por unidad
                  </h2>
                </div>
              </div>

              <p className="text-sm leading-relaxed text-fg-muted">
                {extra_user.note}
              </p>

              <div className="rounded-md border border-glass bg-field px-4 py-3">
                <p className="text-xs uppercase tracking-[0.08em] text-fg-muted">
                  Precio por usuario extra
                </p>
                {extra_user.price_usd_cents !== null ? (
                  <p className="mt-1 font-numeric text-2xl font-semibold tabular-nums text-fg">
                    {formatUsdFromCents(extra_user.price_usd_cents)}{" "}
                    <span className="text-sm font-normal text-fg-muted">
                      / usuario / mes
                    </span>
                  </p>
                ) : (
                  <p className="mt-1 text-lg font-medium text-fg">
                    A consultar{" "}
                    <span className="text-sm font-normal text-fg-muted">
                      (precio por unidad a confirmar)
                    </span>
                  </p>
                )}
              </div>
            </div>

            <p className="text-xs text-fg-muted">
              ¿Necesitás una instalación dedicada o más usuarios desde el día
              uno? Escribinos a{" "}
              <a
                href={`mailto:${OPERATOR.contactEmail}`}
                className="text-info hover:underline"
              >
                {OPERATOR.contactEmail}
              </a>
              .
            </p>
          </article>

          {/* AI credits card */}
          <article className="glass-card flex flex-col justify-between gap-5 rounded-panel p-6">
            <div className="space-y-3">
              <div className="flex items-center gap-2.5">
                <span className="flex h-9 w-9 items-center justify-center rounded-control border border-electrode/40 bg-electrode/15 text-electrode">
                  <Sparkles className="h-4 w-4" aria-hidden />
                </span>
                <div>
                  <p className="text-xs font-medium uppercase tracking-[0.08em] text-electrode">
                    Consumo flexible de IA
                  </p>
                  <h2 className="text-xl font-semibold text-fg">
                    Créditos de IA prepagos
                  </h2>
                </div>
              </div>

              <p className="text-sm leading-relaxed text-fg-muted">
                Si un mes superás el tope de IA incluido en tu plan, podés
                cargar saldo libre desde{" "}
                <strong className="font-numeric tabular-nums text-fg">
                  USD {ai_credits.minimum_usd}
                </strong>{" "}
                directo desde Ajustes → Facturación. El saldo{" "}
                {ai_credits.expires ? "tiene vencimiento" : "no vence"} y se
                descuenta al costo real del proveedor.
              </p>

              <div className="overflow-hidden rounded-md border border-glass bg-field">
                <table className="w-full border-collapse text-left text-xs sm:text-sm">
                  <thead>
                    <tr className="border-b border-glass bg-surface-2/80 text-fg-muted">
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Carga (USD, sin impuestos)
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Se acredita en saldo de IA
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-glass">
                    {tiers.map((tier, index) => {
                      const next = tiers[index + 1];
                      const rangeLabel = next
                        ? `USD ${tier.from_usd} a ${(next.from_usd - 0.01).toLocaleString("es-UY", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                        : `USD ${tier.from_usd} o más`;
                      const pct = Math.round(tier.share * 100);
                      return (
                        <tr key={tier.from_usd}>
                          <td className="px-4 py-2.5 font-numeric tabular-nums text-fg">
                            {rangeLabel}
                          </td>
                          <td className="px-4 py-2.5 font-numeric font-medium tabular-nums text-electrode">
                            {pct} % del monto cargado
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            <p className="text-xs text-fg-muted">
              A mayor carga, menor margen y más crédito real para tu operación.
            </p>
          </article>
        </div>
      </div>
    </section>
  );
}

/**
 * Public pricing page (`/precios`).
 * Reads plans, included users, AI caps, F19 knowledge limits and AI credit
 * tiers from the single backend source of truth (`GET /api/v1/billing/plans/public`).
 */
export default async function PreciosPage() {
  const catalog = await getPublicPlans();

  return (
    <div className="min-h-screen">
      <PublicHeader active="pricing" />

      <main id="main-content">
        <section className="mx-auto max-w-6xl px-4 pb-16 pt-12 sm:px-6 sm:pt-16">
          <div className="mx-auto max-w-3xl text-center">
            <p className="inline-flex items-center gap-2 rounded-pill border border-glass bg-surface/70 px-3.5 py-1 text-xs font-medium text-fg-muted">
              <span className="h-2 w-2 rounded-full bg-neon" aria-hidden />
              Planes mensuales en USD · 5 usuarios incluidos en todos
            </p>
            <h1 className="neon-sign mt-5 text-4xl leading-[1.15] sm:text-5xl">
              Elegí el plan que acompaña a tu equipo
            </h1>
            <p className="mx-auto mt-4 max-w-2xl text-base leading-relaxed text-fg-muted">
              Empezá con 30 días de prueba gratis en Basic o Pro, o pasá directo
              a Max si necesitás llamadas de WhatsApp e IA de voz. Cambiás de
              plan o cancelás cuando quieras desde el portal de pagos.
            </p>
          </div>

          <div className="mt-12">
            {catalog ? (
              <PlansGrid catalog={catalog} mode="full" />
            ) : (
              <div
                role="status"
                className="glass-card mx-auto max-w-2xl space-y-4 rounded-panel p-8 text-center"
              >
                <h2 className="text-xl font-medium text-fg">
                  No pudimos cargar el detalle de los planes en este momento
                </h2>
                <p className="text-sm text-fg-muted">
                  Intentá recargar en unos segundos o escribinos a{" "}
                  <a
                    href={`mailto:${OPERATOR.contactEmail}`}
                    className="text-info hover:underline"
                  >
                    {OPERATOR.contactEmail}
                  </a>
                  .
                </p>
                <div className="flex justify-center gap-3 pt-2">
                  <Link
                    href="/registro"
                    className={buttonVariants({ variant: "primary", size: "md" })}
                  >
                    Crear cuenta
                  </Link>
                  <Link
                    href="/"
                    className={buttonVariants({ variant: "secondary", size: "md" })}
                  >
                    Volver al inicio
                  </Link>
                </div>
              </div>
            )}
          </div>
        </section>

        {catalog ? (
          <>
            <AiCreditsSection catalog={catalog} />
            <ComparisonTable catalog={catalog} />

            {/* Common features included in every tier */}
            <section className="border-t border-glass bg-surface/35 py-16">
              <div className="mx-auto max-w-6xl px-4 sm:px-6">
                <div className="max-w-2xl space-y-2">
                  <p className="text-xs font-medium uppercase tracking-[0.08em] text-neon">
                    Base común
                  </p>
                  <h2 className="neon-sign text-3xl sm:text-4xl">
                    Incluido en Basic, Pro y Max
                  </h2>
                </div>
                <ul className="mt-8 grid gap-3 sm:grid-cols-2">
                  {catalog.common_features.map((feature) => (
                    <li
                      key={feature}
                      className="glass-card flex items-start gap-3 rounded-md p-4 text-sm text-fg-muted"
                    >
                      <Check
                        className="mt-0.5 h-4 w-4 shrink-0 text-success"
                        aria-hidden
                      />
                      <span>{feature}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </section>
          </>
        ) : null}

        {/* Billing FAQ */}
        <section className="border-t border-glass py-16">
          <div className="mx-auto max-w-4xl px-4 sm:px-6">
            <div className="space-y-2">
              <p className="text-xs font-medium uppercase tracking-[0.08em] text-neon">
                Facturación
              </p>
              <h2 className="neon-sign text-3xl sm:text-4xl">
                Preguntas sobre pagos y planes
              </h2>
            </div>

            <div className="mt-8 space-y-3">
              {BILLING_FAQS.map((item) => (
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

            <div className="glass-panel mt-12 flex flex-col items-start justify-between gap-4 rounded-panel p-6 sm:flex-row sm:items-center sm:p-8">
              <div className="space-y-1">
                <h3 className="text-lg font-medium text-fg">
                  ¿Listo para probar AloStudio con tu equipo?
                </h3>
                <p className="text-sm text-fg-muted">
                  Creá tu cuenta y elegí el plan al ingresar al panel.
                </p>
              </div>
              <Link
                href="/registro"
                className={cn(
                  buttonVariants({ variant: "primary", size: "md" }),
                  "shrink-0",
                )}
              >
                Crear cuenta
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
