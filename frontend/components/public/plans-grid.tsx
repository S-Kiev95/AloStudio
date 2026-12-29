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
import { INTL_TAGS, type Locale } from "@/lib/i18n/config";
import { catalogText, fill, type LandingText } from "@/lib/i18n/landing";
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
  locale: Locale;
  text: LandingText;
  mode?: "summary" | "full";
};

function PlanHighlights({
  plan,
  creditsPerUsd,
  mode,
  locale,
  text: { plans: text },
}: {
  plan: PublicPlanItem;
  creditsPerUsd: number;
  mode: "summary" | "full";
  locale: Locale;
  text: LandingText;
}) {
  const tag = INTL_TAGS[locale];
  const channelsLine =
    plan.channels_scope === "meta"
      ? text.metaChannels
      : text.allChannels;

  const items = [
    {
      icon: Users,
      text: fill(text.users, { count: plan.included_users }),
      accent: false,
    },
    {
      icon: Check,
      text: channelsLine,
      accent: false,
    },
    {
      icon: Sparkles,
      text: fill(text.aiCap, {
        count: formatCount((plan.ai_usage_cap_usd_cents / 100) * creditsPerUsd, tag),
      }),
      accent: true,
    },
    {
      icon: Check,
      text: fill(text.knowledge, {
        documents: formatCount(plan.knowledge.documents, tag),
        storage: formatStorageMb(plan.knowledge.mb, tag),
        minutes: formatCount(plan.knowledge.minutes, tag),
      }),
      accent: false,
    },
  ];

  if (mode === "full") {
    if (plan.forecasts) {
      items.push({
        icon: TrendingUp,
        text: text.forecasts,
        accent: false,
      });
    }
    if (plan.whatsapp_calls) {
      items.push({
        icon: PhoneCall,
        text: text.calls,
        accent: false,
      });
    }
    if (plan.writing_assist) {
      items.push({
        icon: Sparkles,
        text: text.writingAssist,
        accent: true,
      });
    }
  } else {
    if (plan.whatsapp_calls) {
      items.push({
        icon: PhoneCall,
        text: text.callsAndForecasts,
        accent: false,
      });
    } else if (plan.forecasts) {
      items.push({
        icon: TrendingUp,
        text: text.hasForecasts,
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
 * Each plan sits on a ReflectiveCard (brushed metal by day, a dark plate at
 * night); the highlighted plan adds a cobalt rim and Lit Text, prices use
 * tabular numerals, and the lit tube stays only on primary CTAs.
 */
export function PlansGrid({ catalog, locale, text, mode = "full" }: PlansGridProps) {
  const tag = INTL_TAGS[locale];
  const extraPriceLabel =
    catalog.extra_user.price_usd_cents !== null
      ? fill(text.plans.extraUser, {
          amount: formatUsdFromCents(catalog.extra_user.price_usd_cents, tag),
        })
      : text.plans.extraUserAsk;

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
                    <span className="rounded-pill bg-primary-active px-2.5 py-0.5 text-xs font-medium text-white">
                      {text.plans.popular}
                    </span>
                  ) : null}
                </div>
                <p className="text-sm text-fg-muted">{catalogText(text, plan.tagline)}</p>
              </div>

              <div className="border-y border-glass py-4">
                <div className="flex items-baseline gap-1.5">
                  <span className="font-numeric text-3xl font-semibold tabular-nums text-fg">
                    {formatUsdFromCents(plan.price_usd_cents, tag)}
                  </span>
                  <span className="text-sm text-fg-muted">{text.plans.perMonth}</span>
                </div>
                <p className="mt-1.5 text-xs text-fg-muted">
                  {plan.trial_days
                    ? fill(text.plans.trial, {
                        days: plan.trial_days,
                        count: formatCount(catalog.ai_credits.trial, tag),
                      })
                    : text.plans.noTrial}
                  {" · "}
                  {extraPriceLabel}
                </p>
              </div>

              <PlanHighlights
                plan={plan}
                creditsPerUsd={catalog.ai_credits.per_ai_usd}
                mode={mode}
                locale={locale}
                text={text}
              />
            </div>

            <div className="mt-6 pt-4">
              <Link
                href={`/registro?plan=${plan.slug}`}
                className={cn(
                  buttonVariants({
                    variant: plan.highlighted ? "primary" : "secondary",
                    size: "md",
                  }),
                  "w-full",
                )}
              >
                {fill(text.plans.choose, { plan: plan.name })}
              </Link>
            </div>
          </article>
        </ReflectiveCard>
      ))}
    </div>
  );
}
