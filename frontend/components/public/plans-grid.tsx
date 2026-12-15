import { Check, PhoneCall, Sparkles, TrendingUp, Users } from "lucide-react";
import Link from "next/link";

import { ReflectiveCard } from "@/components/public/reflective-card";
import { buttonVariants } from "@/components/ui/button";
import {
  type PublicPlanItem,
  type PublicPlansCatalog,
  formatCount,
  formatStorageMb,
  formatUsdFromCents,
} from "@/lib/billing/public-plans";
import { cn } from "@/lib/utils";
import { type GlassColor, GlassIcon } from "@/components/ui/glass-icon";

/** Card color behind each plan feature's glass icon. */
const PLAN_ICON_COLOR = new Map<unknown, GlassColor>([
  [Users, "blue"],
  [Check, "teal"],
  [PhoneCall, "orange"],
  [TrendingUp, "green"],
  [Sparkles, "purple"],
]);

type PlansGridProps = {
  catalog: PublicPlansCatalog;
  mode?: "summary" | "full";
};

function PlanHighlights({ plan, mode }: { plan: PublicPlanItem; mode: "summary" | "full" }) {
  const channelsLine =
    plan.channels_scope === "meta"
      ? "Meta (WhatsApp, Instagram, Facebook y Threads) + correo, chat web y API"
      : "Todos los canales y redes (Meta, correo, chat web, API, Telegram, SMS, YouTube, TikTok, LinkedIn, X, Discord y Slack)";

  const items = [
    {
      icon: Users,
      text: `${plan.included_users} usuarios incluidos (administradores y operadores)`,
      accent: false,
    },
    {
      icon: Check,
      text: channelsLine,
      accent: false,
    },
    {
      icon: Sparkles,
      text: `Tope mensual de IA de ${formatUsdFromCents(plan.ai_usage_cap_usd_cents)} + recarga de créditos sin vencimiento`,
      accent: true,
    },
    {
      icon: Check,
      text: `Base de conocimiento: ${formatCount(plan.knowledge.documents)} documentos · ${formatStorageMb(plan.knowledge.mb)} · ${formatCount(plan.knowledge.minutes)} min/mes de audio y video`,
      accent: false,
    },
  ];

  if (mode === "full") {
    if (plan.forecasts) {
      items.push({
        icon: TrendingUp,
        text: "Predicciones con ML (demanda, gasto y rendimiento de publicaciones)",
        accent: false,
      });
    }
    if (plan.whatsapp_calls) {
      items.push({
        icon: PhoneCall,
        text: "Llamadas de WhatsApp desde el navegador, grabación, resumen e IA de voz",
        accent: false,
      });
    }
  } else {
    if (plan.whatsapp_calls) {
      items.push({
        icon: PhoneCall,
        text: "Llamadas de WhatsApp e IA de voz + predicciones con ML",
        accent: false,
      });
    } else if (plan.forecasts) {
      items.push({
        icon: TrendingUp,
        text: "Incluye predicciones con ML",
        accent: false,
      });
    }
  }

  return (
    <ul className="space-y-2.5 text-sm leading-relaxed text-fg-muted">
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <li key={item.text} className="flex items-start gap-2.5">
            <GlassIcon color={item.accent ? "purple" : PLAN_ICON_COLOR.get(item.icon) ?? "teal"} size={22}>
              <Icon aria-hidden />
            </GlassIcon>
            <span>{item.text}</span>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Shared 3-column plan grid used by both the landing summary and `/precios`.
 * Each plan sits on a chrome-blue ReflectiveCard (brushed metal that catches
 * the cursor); the highlighted plan adds a cobalt rim and Lit Text, prices use
 * tabular numerals, and the lit tube stays only on primary CTAs.
 */
export function PlansGrid({ catalog, mode = "full" }: PlansGridProps) {
  const extraPriceLabel =
    catalog.extra_user.price_usd_cents !== null
      ? `${formatUsdFromCents(catalog.extra_user.price_usd_cents)}/mes por usuario extra`
      : "Usuarios extra: a consultar";

  return (
    <div className="grid gap-5 md:grid-cols-3 md:gap-4 lg:gap-5">
      {catalog.plans.map((plan) => (
        <ReflectiveCard
          key={plan.slug}
          tint="#7fa6ff"
          lightTint="#d4e0ff"
          roughness={0.35}
          shine={1.1}
          glare={0.55}
          radius={16}
          className={cn(plan.highlighted && "reflective-card--lit")}
        >
          <article className="flex h-full flex-col justify-between p-6">
            <div className="space-y-5">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h3
                    className={cn(
                      "font-display text-2xl",
                      plan.highlighted ? "text-lit" : "text-fg",
                    )}
                  >
                    {plan.name}
                  </h3>
                  {plan.highlighted ? (
                    <span className="rounded-sm border border-neon/40 bg-focused-glass px-2.5 py-0.5 text-xs font-medium text-lit">
                      Más elegido
                    </span>
                  ) : null}
                </div>
                <p className="text-sm text-fg-muted">{plan.tagline}</p>
              </div>

              <div className="border-y border-glass py-4">
                <div className="flex items-baseline gap-1.5">
                  <span className="font-numeric text-3xl font-semibold tabular-nums text-fg">
                    {formatUsdFromCents(plan.price_usd_cents)}
                  </span>
                  <span className="text-sm text-fg-muted">/ mes</span>
                </div>
                <p className="mt-1.5 text-xs text-fg-muted">
                  {plan.trial_days
                    ? `${plan.trial_days} días de prueba gratis · `
                    : "Sin prueba gratis · "}
                  {extraPriceLabel}
                </p>
              </div>

              <PlanHighlights plan={plan} mode={mode} />
            </div>

            <div className="mt-6 pt-4">
              <Link
                href="/registro"
                className={cn(
                  buttonVariants({
                    variant: plan.highlighted ? "primary" : "secondary",
                    size: "md",
                  }),
                  "w-full",
                )}
              >
                Crear cuenta
              </Link>
              <p className="mt-2 text-center text-xs text-fg-muted">
                Elegís el plan {plan.name} al ingresar al panel.
              </p>
            </div>
          </article>
        </ReflectiveCard>
      ))}
    </div>
  );
}
