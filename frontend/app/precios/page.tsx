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
import { PublicPage } from "@/components/public/public-page";
import { buttonVariants } from "@/components/ui/button";
import {
  type PublicPlansCatalog,
  formatCount,
  formatStorageMb,
  formatUsdFromCents,
  getPublicPlans,
} from "@/lib/billing/public-plans";
import { INTL_TAGS, type Locale } from "@/lib/i18n/config";
import { catalogText, fill, LANDING, type LandingText } from "@/lib/i18n/landing";
import { publicAlternates, publicHref } from "@/lib/i18n/public-url";
import { rich } from "@/lib/i18n/rich";
import { getLocale, getPublicOrigin, getUrlLocale } from "@/lib/i18n/server";
import { OPERATOR } from "@/lib/legal/operator";
import { META_WHATSAPP_RATES_URL } from "@/lib/meta-billing";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

export async function generateMetadata(): Promise<Metadata> {
  const [locale, urlLocale, metadataBase] = await Promise.all([
    getLocale(),
    getUrlLocale(),
    getPublicOrigin(),
  ]);
  const text = LANDING[locale].pricingPage.meta;
  return {
    metadataBase,
    title: text.title,
    description: text.description,
    alternates: publicAlternates(urlLocale, "/precios"),
    openGraph: {
      title: text.title,
      description: text.ogDescription,
      type: "website",
      locale: INTL_TAGS[locale].replace("-", "_"),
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
}

type SectionProps = {
  catalog: PublicPlansCatalog;
  locale: Locale;
  text: LandingText;
};

function BoolCell({
  enabled,
  text,
}: {
  enabled: boolean;
  text: LandingText["pricingPage"]["table"];
}) {
  if (enabled) {
    return (
      <span className="inline-flex items-center gap-1.5 text-fg">
        <Check className="h-4 w-4 text-success" aria-hidden />
        <span>{text.included}</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-fg-muted">
      <Minus className="h-4 w-4" aria-hidden />
      <span>{text.notIncluded}</span>
    </span>
  );
}

function ContactLink() {
  return (
    <a
      href={`mailto:${OPERATOR.contactEmail}`}
      className="text-info hover:underline"
    >
      {OPERATOR.contactEmail}
    </a>
  );
}

function ComparisonTable({ catalog, locale, text }: SectionProps) {
  const table = text.pricingPage.table;
  const tag = INTL_TAGS[locale];
  const perMonth = text.plans.perMonth;
  const { plans, extra_user } = catalog;
  const extraPriceText =
    extra_user.price_usd_cents !== null
      ? `${formatUsdFromCents(extra_user.price_usd_cents, tag)} ${perMonth}`
      : text.pricingPage.extra.ask;

  return (
    <section className="border-t border-glass py-16">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="max-w-2xl space-y-2">
          <h2 className="text-balance font-display text-3xl leading-tight text-fg sm:text-4xl">
            {table.title}
          </h2>
          <p className="text-sm text-fg-muted">
            {table.text}
          </p>
        </div>

        <div className="glass-card mt-8 rounded-panel">
          {/* The scroll goes inside: the card's glow sticks out of the card,
              and would get scrollbars of its own. */}
          <div className="overflow-x-auto rounded-[inherit]">
            <table className="w-full min-w-[640px] border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-glass bg-surface-2/80 text-fg-muted">
                  <th scope="col" className="px-5 py-3.5 font-medium">
                    {table.concept}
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
                    {table.price}
                  </th>
                  {plans.map((plan) => (
                    <td
                      key={plan.slug}
                      className="px-5 py-3.5 font-numeric font-medium tabular-nums text-fg"
                    >
                      {formatUsdFromCents(plan.price_usd_cents, tag)} {perMonth}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.trial}
                  </th>
                  {plans.map((plan) => (
                    <td key={plan.slug} className="px-5 py-3.5 text-fg-muted">
                      {plan.trial_days
                        ? fill(table.trialDays, {
                            days: plan.trial_days,
                            count: formatCount(catalog.ai_credits.trial, tag),
                          })
                        : table.noTrial}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.users}
                  </th>
                  {plans.map((plan) => (
                    <td
                      key={plan.slug}
                      className="px-5 py-3.5 font-numeric tabular-nums text-fg"
                    >
                      {fill(table.usersCount, { count: plan.included_users })}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.extraUser}
                  </th>
                  {plans.map((plan) => (
                    <td key={plan.slug} className="px-5 py-3.5 text-fg-muted">
                      {extraPriceText}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.inbox}
                  </th>
                  {plans.map((plan) => (
                    <td key={plan.slug} className="px-5 py-3.5 text-fg-muted">
                      {plan.inbox_channels
                        .map((channel) => catalogText(text, channel))
                        .join(", ")}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.networks}
                  </th>
                  {plans.map((plan) => (
                    <td key={plan.slug} className="px-5 py-3.5 text-fg-muted">
                      {plan.publishing_networks.join(", ")}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.calls}
                  </th>
                  {plans.map((plan) => (
                    <td key={plan.slug} className="px-5 py-3.5">
                      <BoolCell enabled={plan.whatsapp_calls} text={table} />
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.forecasts}
                  </th>
                  {plans.map((plan) => (
                    <td key={plan.slug} className="px-5 py-3.5">
                      <BoolCell enabled={plan.forecasts} text={table} />
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {text.plans.writingAssist}
                  </th>
                  {plans.map((plan) => (
                    <td key={plan.slug} className="px-5 py-3.5">
                      <BoolCell enabled={plan.writing_assist} text={table} />
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.aiCap}
                  </th>
                  {plans.map((plan) => (
                    <td
                      key={plan.slug}
                      className="px-5 py-3.5 font-numeric font-medium tabular-nums text-fg"
                    >
                      {fill(text.pricingPage.credits.count, {
                        count: formatCount(
                          (plan.ai_usage_cap_usd_cents / 100) * catalog.ai_credits.per_ai_usd,
                          tag,
                        ),
                      })}{" "}
                      {perMonth}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.documents}
                  </th>
                  {plans.map((plan) => (
                    <td
                      key={plan.slug}
                      className="px-5 py-3.5 font-numeric tabular-nums text-fg"
                    >
                      {fill(table.documentsCount, {
                        count: formatCount(plan.knowledge.documents, tag),
                      })}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.storage}
                  </th>
                  {plans.map((plan) => (
                    <td
                      key={plan.slug}
                      className="px-5 py-3.5 font-numeric tabular-nums text-fg"
                    >
                      {formatStorageMb(plan.knowledge.mb, tag)}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.media}
                  </th>
                  {plans.map((plan) => (
                    <td
                      key={plan.slug}
                      className="px-5 py-3.5 font-numeric tabular-nums text-fg"
                    >
                      {fill(table.mediaCount, {
                        count: formatCount(plan.knowledge.minutes, tag),
                      })}
                    </td>
                  ))}
                </tr>

                <tr>
                  <th scope="row" className="px-5 py-3.5 font-medium text-fg">
                    {table.rest}
                  </th>
                  {plans.map((plan) => (
                    <td key={plan.slug} className="px-5 py-3.5">
                      <BoolCell enabled text={table} />
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}

function AiCreditsSection({ catalog, locale, text }: SectionProps) {
  const { extra, credits } = text.pricingPage;
  const tag = INTL_TAGS[locale];
  const { ai_credits, extra_user } = catalog;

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
                <h2 className="text-xl font-semibold text-fg">
                  {extra.title}
                </h2>
              </div>

              <p className="text-sm leading-relaxed text-fg-muted">
                {catalogText(text, extra_user.note)}
              </p>

              <div className="rounded-md border border-glass bg-field px-4 py-3">
                <p className="text-xs uppercase tracking-[0.08em] text-fg-muted">
                  {extra.priceLabel}
                </p>
                {extra_user.price_usd_cents !== null ? (
                  <p className="mt-1 font-numeric text-2xl font-semibold tabular-nums text-fg">
                    {formatUsdFromCents(extra_user.price_usd_cents, tag)}{" "}
                    <span className="text-sm font-normal text-fg-muted">
                      {extra.unit}
                    </span>
                  </p>
                ) : (
                  <p className="mt-1 text-lg font-medium text-fg">
                    {extra.ask}{" "}
                    <span className="text-sm font-normal text-fg-muted">
                      {extra.askNote}
                    </span>
                  </p>
                )}
              </div>
            </div>

            <p className="text-xs text-fg-muted">
              {rich(extra.contact, { email: <ContactLink /> })}
            </p>
          </article>

          {/* AI credits card */}
          <article className="glass-card flex flex-col justify-between gap-5 rounded-panel p-6">
            <div className="space-y-3">
              <div className="flex items-center gap-2.5">
                <span className="flex h-9 w-9 items-center justify-center rounded-control border border-electrode/40 bg-electrode/15 text-electrode">
                  <Sparkles className="h-4 w-4" aria-hidden />
                </span>
                <h2 className="text-xl font-semibold text-fg">
                  {credits.title}
                </h2>
              </div>

              <p className="text-sm leading-relaxed text-fg-muted">
                {rich(ai_credits.expires ? credits.textExpires : credits.text, {
                  amount: (
                    <strong className="font-numeric tabular-nums text-fg">
                      USD {ai_credits.minimum_usd}
                    </strong>
                  ),
                })}
              </p>

              <div className="overflow-hidden rounded-md border border-glass bg-field">
                <table className="w-full border-collapse text-left text-xs sm:text-sm">
                  <thead>
                    <tr className="border-b border-glass bg-surface-2/80 text-fg-muted">
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        {credits.load}
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        {credits.credited}
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-glass">
                    {[ai_credits.minimum_usd, 20, 100].map((usd) => (
                      <tr key={usd}>
                        <td className="px-4 py-2.5 font-numeric tabular-nums text-fg">
                          {formatUsdFromCents(usd * 100, tag)}
                        </td>
                        <td className="px-4 py-2.5 font-numeric font-medium tabular-nums text-electrode">
                          {fill(credits.count, {
                            count: formatCount(usd * ai_credits.per_usd_paid, tag),
                          })}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <p className="text-xs text-fg-muted">
              {credits.note}
            </p>
          </article>
        </div>
      </div>
    </section>
  );
}

/**
 * Public pricing page (`/precios`, and `/en/precios`… in a fixed
 * language). Reads plans, included users, AI caps, F19 knowledge limits and AI credit
 * tiers from the single backend source of truth (`GET /api/v1/billing/plans/public`).
 */
export default async function PreciosPage() {
  const [catalog, locale, urlLocale] = await Promise.all([
    getPublicPlans(),
    getLocale(),
    getUrlLocale(),
  ]);
  const text = LANDING[locale];
  const page = text.pricingPage;

  return (
    <PublicPage>
      <PublicHeader
        active="pricing"
        locale={locale}
        urlLocale={urlLocale}
        text={text.chrome}
      />

      <main id="main-content">
        <section className="mx-auto max-w-6xl px-4 pb-16 pt-12 sm:px-6 sm:pt-16">
          <div className="mx-auto max-w-3xl text-center">
            <h1 className="neon-sign text-balance text-4xl leading-[1.15] sm:text-5xl">
              {page.title}
            </h1>
            <p className="mx-auto mt-4 max-w-2xl text-base leading-relaxed text-fg-muted">
              {page.text}
            </p>
            <p className="mt-3 text-sm text-fg-muted">
              {page.note}
            </p>
          </div>

          <div className="mt-12">
            {catalog ? (
              <PlansGrid
                catalog={catalog}
                locale={locale}
                text={text}
                mode="full"
              />
            ) : (
              <div
                role="status"
                className="glass-card mx-auto max-w-2xl space-y-4 rounded-panel p-8 text-center"
              >
                <h2 className="text-xl font-medium text-fg">
                  {page.unavailableTitle}
                </h2>
                <p className="text-sm text-fg-muted">
                  {rich(page.unavailableText, { email: <ContactLink /> })}
                </p>
                <div className="flex justify-center gap-3 pt-2">
                  <Link
                    href="/registro"
                    className={buttonVariants({ variant: "primary", size: "md" })}
                  >
                    {text.chrome.signup}
                  </Link>
                  <Link
                    href={publicHref(urlLocale, "/")}
                    className={buttonVariants({ variant: "secondary", size: "md" })}
                  >
                    {page.backHome}
                  </Link>
                </div>
              </div>
            )}
          </div>
        </section>

        {catalog ? (
          <>
            <AiCreditsSection catalog={catalog} locale={locale} text={text} />
            <ComparisonTable catalog={catalog} locale={locale} text={text} />

            {/* Common features included in every tier */}
            <section className="border-t border-glass bg-surface/35 py-16">
              <div className="mx-auto max-w-6xl px-4 sm:px-6">
                <h2 className="max-w-2xl text-balance font-display text-3xl leading-tight text-fg sm:text-4xl">
                  {page.commonTitle}
                </h2>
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
                      <span>{catalogText(text, feature)}</span>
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
            <h2 className="text-balance font-display text-3xl leading-tight text-fg sm:text-4xl">
              {page.faqTitle}
            </h2>

            <div className="mt-8 space-y-3">
              {page.faqs.map((item) => (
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
                    {rich(item.a, {
                      rates: (
                        <a
                          href={META_WHATSAPP_RATES_URL}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-info hover:underline"
                        >
                          {page.whatsappRates}
                        </a>
                      ),
                    })}
                  </p>
                </details>
              ))}
            </div>

            <div className="glass-panel mt-12 flex flex-col items-start justify-between gap-4 rounded-panel p-6 sm:flex-row sm:items-center sm:p-8">
              <div className="space-y-1">
                <h3 className="text-lg font-medium text-fg">
                  {page.ctaTitle}
                </h3>
                <p className="text-sm text-fg-muted">
                  {page.ctaText}
                </p>
              </div>
              <Link
                href="/registro"
                className={cn(
                  buttonVariants({ variant: "primary", size: "md" }),
                  "shrink-0",
                )}
              >
                {text.chrome.signup}
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter locale={locale} urlLocale={urlLocale} text={text.chrome} />
    </PublicPage>
  );
}
