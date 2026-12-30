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
import { NetworkRelay } from "@/components/public/network-relay";
import { PlansGrid } from "@/components/public/plans-grid";
import { PublicFooter, PublicHeader } from "@/components/public/public-chrome";
import { PublicPage } from "@/components/public/public-page";
import { VoiceAgentSection } from "@/components/public/voice-agent-section";
import { buttonVariants } from "@/components/ui/button";
import { getAuthTokens } from "@/lib/auth/session";
import { getPublicPlans } from "@/lib/billing/public-plans";
import { INTL_TAGS } from "@/lib/i18n/config";
import { LANDING } from "@/lib/i18n/landing";
import { publicAlternates, publicHref } from "@/lib/i18n/public-url";
import { rich } from "@/lib/i18n/rich";
import { getLocale, getPublicOrigin, getUrlLocale } from "@/lib/i18n/server";
import { cn } from "@/lib/utils";
import { getLandingChat } from "@/lib/web-chat/settings";
import { GLASS_SEQUENCE, GlassIcon } from "@/components/ui/glass-icon";

export async function generateMetadata(): Promise<Metadata> {
  const [locale, urlLocale, metadataBase] = await Promise.all([
    getLocale(),
    getUrlLocale(),
    getPublicOrigin(),
  ]);
  const text = LANDING[locale].meta;
  return {
    metadataBase,
    title: text.title,
    description: text.description,
    alternates: publicAlternates(urlLocale, "/"),
    openGraph: {
      title: text.ogTitle,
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
    twitter: {
      card: "summary",
      title: text.ogTitle,
      description: text.twitterDescription,
      images: ["/brand/alostudio-icon-512.png"],
    },
  };
}

/** Icons of `text.highlights`, in order. */
const HIGHLIGHT_ICONS = [Users, PhoneCall, Database, Bot] as const;

/** The feature modules in order; their texts are `text.features.blocks[id]`. */
const FEATURE_BLOCKS = [
  { id: "bandeja", icon: Inbox, aiAccent: false },
  { id: "ia", icon: Sparkles, aiAccent: true },
  { id: "crm", icon: Users, aiAccent: false },
  { id: "redes", icon: CalendarDays, aiAccent: false },
  { id: "campanas", icon: Megaphone, aiAccent: false },
  { id: "conector", icon: Plug, aiAccent: true },
] as const;

/** Icons of `text.data.items`, in order. */
const OPERATIONAL_ICONS = [ClipboardList, BarChart3, Download] as const;

/** Section titles: Tilt Neon lettering left unlit, so the hero stays the one sign. */
const SECTION_TITLE =
  "text-balance font-display text-3xl leading-tight text-fg sm:text-4xl";

/**
 * Public landing page (`/`, and `/en`, `/pt`… in a fixed language).
 * Signed-in users go straight to `/accounts`. Anonymous visitors (including
 * Google and Meta brand/API verifiers) see the complete product overview,
 * YouTube/Google data usage statement, pricing summary and legal links.
 */
export default async function Home() {
  const tokens = await getAuthTokens();
  if (tokens) redirect("/accounts");

  const [catalog, locale, urlLocale, chat] = await Promise.all([
    getPublicPlans(),
    getLocale(),
    getUrlLocale(),
    getLandingChat(),
  ]);
  const text = LANDING[locale];
  const pricingHref = publicHref(urlLocale, "/precios");
  const features = FEATURE_BLOCKS.map((block) => ({
    ...block,
    ...text.features.blocks[block.id],
  }));

  return (
    <PublicPage>
      <PublicHeader
        active="home"
        locale={locale}
        urlLocale={urlLocale}
        text={text.chrome}
      />

      <main id="main-content">
        <section
          aria-labelledby="hero-title"
          className="relative isolate overflow-hidden"
        >
          <div className="relative z-10 mx-auto max-w-6xl px-4 pb-16 pt-10 sm:px-6 sm:pt-14 lg:pb-24 lg:pt-16">
            <h1 id="hero-title" className="text-center leading-none">
              <NeonWordmark
                as="span"
                // At 72px it needs 347px: narrower phones cut its last letter.
                className="text-[min(72px,20vw)] sm:text-[104px] lg:text-[136px]"
              />
            </h1>

            <DeviceShowcase
              label={text.hero.devices}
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
                text={text.hero.text}
                animateBy="words"
                direction="top"
                trigger="load"
                // Japanese goes character by character: many more pieces.
                delay={locale === "ja" ? 14 : 40}
                className="neon-text mx-auto max-w-2xl justify-center text-base leading-relaxed sm:text-lg"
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
                  {text.chrome.signup}
                  <ArrowRight className="h-4 w-4" aria-hidden />
                </Link>
                <Link
                  href={pricingHref}
                  className={cn(
                    buttonVariants({ variant: "secondary", size: "md" }),
                    "h-11 px-6 text-sm",
                  )}
                >
                  {text.hero.pricing}
                </Link>
              </div>
              <p className="text-balance text-center text-xs text-fg-muted">
                {text.hero.note}
              </p>
            </div>

            <AnimatedContent
              as="ul"
              distance={40}
              stagger={0.08}
              className="glass-card mx-auto mt-12 grid max-w-5xl divide-y divide-glass rounded-panel lg:grid-cols-4 lg:divide-x lg:divide-y-0"
            >
              {text.highlights.map((item, i) => {
                const Icon = HIGHLIGHT_ICONS[i] ?? Users;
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
            <div className="grid items-center gap-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
              <div className="max-w-2xl">
                <h2 id="funciones-title" className={SECTION_TITLE}>
                  {text.features.title}
                </h2>
                <p className="mt-4 text-sm leading-relaxed text-fg-muted sm:text-base">
                  {text.features.text}
                </p>
              </div>
              <NetworkRelay
                text={text.relay}
                networks={text.carousel}
                className="mx-auto w-full max-w-2xl"
              />
            </div>

            <div className="mt-12 lg:grid lg:grid-cols-[240px_minmax(0,1fr)] lg:gap-16">
              <div className="hidden lg:sticky lg:top-24 lg:block lg:self-start">
                <FeatureIndex
                  label={text.features.modules}
                  items={features.map((feature, i) => {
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
                {features.map((feature, i) => {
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
                        <ChannelCarousel text={text.carousel} className="mt-6" />
                      )}
                    </AnimatedContent>
                  );
                })}
              </div>
            </div>
          </div>
        </section>

        <VoiceAgentSection text={text.voice} chat={chat} />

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
              {text.how.title}
            </h2>

            {/* Each stop draws the tube to the next one: down on phones, across on desktop. */}
            <AnimatedContent
              as="ol"
              distance={50}
              stagger={0.12}
              className="mt-12 grid gap-10 lg:grid-cols-4 lg:gap-8"
            >
              {text.how.steps.map((step, i) => (
                <li
                  key={step.title}
                  className="relative pl-16 after:absolute after:left-5 after:top-10 after:h-full after:w-px after:bg-glass after:content-[''] last:after:hidden lg:pl-0 lg:pt-16 lg:after:left-10 lg:after:top-5 lg:after:h-px lg:after:w-[calc(100%-0.5rem)]"
                >
                  <span className="absolute left-0 top-0 flex h-10 w-10 items-center justify-center rounded-pill border border-glass bg-bg font-display text-lg tabular-nums text-lit">
                    {i + 1}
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
                  {text.pricing.title}
                </h2>
                <p className="mt-4 text-sm leading-relaxed text-fg-muted sm:text-base">
                  {text.pricing.text}
                </p>
              </div>
              <Link
                href={pricingHref}
                className={cn(
                  buttonVariants({ variant: "secondary", size: "md" }),
                  "shrink-0 self-start whitespace-nowrap sm:self-auto",
                )}
              >
                {text.pricing.compare}
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            </div>

            <AnimatedContent distance={60} className="mt-10">
              {catalog ? (
                <PlansGrid
                  catalog={catalog}
                  locale={locale}
                  text={text}
                  mode="summary"
                />
              ) : (
                <div className="glass-card flex flex-col items-start justify-between gap-4 rounded-panel p-6 sm:flex-row sm:items-center">
                  <div className="space-y-1">
                    <p className="text-base font-medium text-fg">
                      {text.pricing.fallbackTitle}
                    </p>
                    <p className="text-sm text-fg-muted">
                      {text.pricing.fallbackText}
                    </p>
                  </div>
                  <Link
                    href={pricingHref}
                    className={buttonVariants({
                      variant: "primary",
                      size: "md",
                    })}
                  >
                    {text.pricing.fallbackLink}
                  </Link>
                </div>
              )}
            </AnimatedContent>
          </div>
        </section>

        {/* Transparency, YouTube / Google & Data Privacy (required for Google & Meta verification) */}
        <section
          aria-label={text.data.label}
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
                  {text.data.youtube}
                </p>
                <p className="max-w-[65ch] text-sm leading-relaxed text-fg-muted sm:text-base">
                  {text.data.youtubeAssistants}
                </p>
                <p className="max-w-[65ch] text-sm leading-relaxed text-fg-muted sm:text-base">
                  {text.data.calendar}
                </p>
              </article>

              <article className="space-y-4">
                <div className="flex items-center gap-3">
                  <ShieldCheck
                    className="h-6 w-6 shrink-0 text-neon"
                    aria-hidden
                  />
                  <h2 className="font-display text-2xl leading-tight text-fg">
                    {text.data.title}
                  </h2>
                </div>
                <p className="max-w-[65ch] text-sm leading-relaxed text-fg-muted sm:text-base">
                  {text.data.use}
                </p>
                <p className="max-w-[65ch] text-sm leading-relaxed text-fg-muted sm:text-base">
                  {rich(text.data.control, {
                    privacy: (
                      <Link href="/privacidad" className="text-info hover:underline">
                        {text.data.privacy}
                      </Link>
                    ),
                    terms: (
                      <Link href="/terminos" className="text-info hover:underline">
                        {text.data.terms}
                      </Link>
                    ),
                    deletion: (
                      <Link
                        href="/eliminacion-de-datos"
                        className="text-info hover:underline"
                      >
                        {text.data.deletion}
                      </Link>
                    ),
                  })}
                </p>
                {/* Google and Meta reviewers read this one in any language. */}
                {locale !== "en" ? (
                <p
                  className="max-w-[65ch] text-xs leading-relaxed text-fg-muted"
                  lang="en"
                >
                  AloStudio is an omnichannel customer service, CRM and social
                  publishing workspace for businesses. Each business connects
                  only its own accounts.
                </p>
                ) : null}
              </article>
            </AnimatedContent>

            <AnimatedContent
              as="ul"
              distance={40}
              stagger={0.1}
              className="mt-14 grid gap-6 border-t border-glass pt-10 sm:grid-cols-3"
            >
              {text.data.items.map((item, i) => {
                const Icon = OPERATIONAL_ICONS[i] ?? Download;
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

        <AboutSection text={text.about} titleClassName={SECTION_TITLE} />

        {/* FAQ */}
        <section
          id="preguntas"
          aria-labelledby="preguntas-title"
          className="scroll-mt-24 border-t border-glass bg-surface/35 py-20 sm:py-24"
        >
          <div className="mx-auto max-w-4xl px-4 sm:px-6">
            <h2 id="preguntas-title" className={SECTION_TITLE}>
              {text.faq.title}
            </h2>

            <AnimatedContent
              distance={50}
              className="glass-card mt-10 divide-y divide-glass rounded-panel"
            >
              {text.faq.items.map((item) => (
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
                {text.closing.title}
              </h2>
              <p className="mx-auto mt-4 max-w-xl text-sm leading-relaxed text-fg-muted sm:text-base">
                {text.closing.text}
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                <Link
                  href="/registro"
                  className={buttonVariants({ variant: "primary", size: "md" })}
                >
                  {text.chrome.signup}
                  <ArrowRight className="h-4 w-4" aria-hidden />
                </Link>
                <Link
                  href={pricingHref}
                  className={buttonVariants({
                    variant: "secondary",
                    size: "md",
                  })}
                >
                  {text.closing.plans}
                </Link>
              </div>
            </AnimatedContent>
          </div>
        </section>
      </main>

      <PublicFooter locale={locale} urlLocale={urlLocale} text={text.chrome} />
    </PublicPage>
  );
}
