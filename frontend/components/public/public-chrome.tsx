import Image from "next/image";
import Link from "next/link";

import { PillNav } from "@/components/public/pill-nav";
import { PublicLanguage } from "@/components/public/public-language";
import { ThemeToggle } from "@/components/shell/theme-toggle";
import { buttonVariants } from "@/components/ui/button";
import type { Locale } from "@/lib/i18n/config";
import type { LandingText } from "@/lib/i18n/landing";
import { publicHref } from "@/lib/i18n/public-url";
import { OPERATOR } from "@/lib/legal/operator";
import { cn } from "@/lib/utils";

type PublicChromeProps = {
  locale: Locale;
  /** The language in the address (`/en`), which the links keep. */
  urlLocale: Locale | null;
  text: LandingText["chrome"];
};

const NAV_LINKS = [
  { path: "/#funciones", key: "features" },
  { path: "/#como-funciona", key: "how" },
  { path: "/precios", key: "pricing" },
  { path: "/#nosotros", key: "about" },
  { path: "/#preguntas", key: "faq" },
] as const;

/** Addresses registered in the Meta app; they only exist in Spanish. */
const LEGAL_LINKS = [
  { href: "/privacidad", key: "privacy" },
  { href: "/terminos", key: "terms" },
  { href: "/eliminacion-de-datos", key: "deletion" },
] as const;

/**
 * Public top navigation shared by the landing page and `/precios`: the
 * AloStudio mark and the section links in a cobalt PillNav (it folds into a
 * menu button when the links no longer fit), then language, theme and session
 * actions.
 */
export function PublicHeader({
  active = "home",
  locale,
  urlLocale,
  text,
}: PublicChromeProps & { active?: "home" | "pricing" }) {
  return (
    // The blur is a layer behind the content: on the header itself it keeps the
    // open menu's from reaching the page, and the sign shows through. The color
    // stays on the header: from iOS 26, Safari paints the strip by the clock
    // with it, and gets stuck on the first theme if the button in the middle
    // (the language's or the menu's, by width) has a blur of its own.
    <header className="sticky top-0 z-30 bg-bg/80 pb-px before:absolute before:inset-0 before:-z-10 before:border-b before:border-glass before:backdrop-blur-md before:content-['']">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-4 py-3 max-[359px]:px-3 max-[339px]:px-2 sm:gap-4 sm:px-6">
        <div className="min-w-0 flex-1">
          {/* Data only: the menu brings its own Link (see `linkComponent`). */}
          <PillNav
            items={NAV_LINKS.map(({ path, key }) => ({
              href: publicHref(urlLocale, path),
              label: text.nav[key],
            }))}
            logo={<Image src="/brand/alostudio-icon-192.png" unoptimized alt="" width={28} height={28} priority />}
            logoAlt={text.home}
            logoHref={publicHref(urlLocale, "/")}
            ariaLabel={text.navLabel}
            openLabel={text.openMenu}
            closeLabel={text.closeMenu}
            // Marks the page only: a section would stay marked while scrolling past it.
            activeHref={active === "pricing" ? publicHref(urlLocale, "/precios") : ""}
          />
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <PublicLanguage locale={locale} path={active === "pricing" ? "/precios" : "/"} />
          {/* Its icon has air of its own: on phones the menu button needs it.
              Under 320px it doesn't fit without covering the others. */}
          <div className="-mx-2 max-[319px]:hidden sm:mx-0">
            <ThemeToggle />
          </div>
          <Link
            href="/login"
            className={cn(
              buttonVariants({ variant: "secondary", size: "sm" }),
              "whitespace-nowrap px-3 max-[359px]:px-2 sm:px-4",
            )}
          >
            {text.login}
          </Link>
          <Link
            href="/registro"
            className={cn(
              buttonVariants({ variant: "primary", size: "sm" }),
              "hidden whitespace-nowrap sm:inline-flex",
            )}
          >
            {text.signup}
          </Link>
        </div>
      </div>
    </header>
  );
}

/**
 * Public footer shared by the landing page and `/precios`.
 * Always exposes the legal pages required by Google and Meta verification
 * plus the operator contact email.
 */
export function PublicFooter({ locale, urlLocale, text }: PublicChromeProps) {
  return (
    <footer className="border-t border-glass bg-surface/60">
      <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-3 sm:col-span-2">
            <div className="flex items-center gap-2.5">
              <Image
                src="/brand/alostudio-icon-192.png"
              unoptimized
                alt=""
                width={32}
                height={32}
                className="rounded-md"
              />
              <span className="font-display text-lg text-fg">AloStudio</span>
            </div>
            <p className="max-w-md text-sm leading-relaxed text-fg-muted">
              {text.about}
            </p>
            <p className="text-xs text-fg-muted">
              {text.operator} <strong className="text-fg">{OPERATOR.legalName}</strong>{" "}
              ({OPERATOR.address ? `${OPERATOR.address}, ${OPERATOR.country}` : OPERATOR.country}) ·{" "}
              <a
                href={`mailto:${OPERATOR.contactEmail}`}
                className="text-info hover:underline"
              >
                {OPERATOR.contactEmail}
              </a>
            </p>
          </div>

          <div className="space-y-3">
            <p className="text-xs font-medium uppercase tracking-[0.08em] text-fg-muted">
              {text.product}
            </p>
            <ul className="space-y-2 text-sm">
              <li>
                <Link href={publicHref(urlLocale, "/#funciones")} className="text-fg-muted hover:text-fg">
                  {text.nav.features}
                </Link>
              </li>
              <li>
                <Link href={publicHref(urlLocale, "/precios")} className="text-fg-muted hover:text-fg">
                  {text.plansAndPricing}
                </Link>
              </li>
              <li>
                <Link href="/registro" className="text-fg-muted hover:text-fg">
                  {text.signup}
                </Link>
              </li>
              <li>
                <Link href="/login" className="text-fg-muted hover:text-fg">
                  {text.login}
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-3">
            <p className="text-xs font-medium uppercase tracking-[0.08em] text-fg-muted">
              {text.legal}
            </p>
            <nav aria-label={text.legalLabel} className="flex flex-col space-y-2 text-sm">
              {LEGAL_LINKS.map((page) => (
                <Link
                  key={page.href}
                  href={page.href}
                  hrefLang="es"
                  className="text-info hover:underline"
                >
                  {text[page.key]}
                </Link>
              ))}
            </nav>
            {locale !== "es" ? (
              <p className="text-xs text-fg-muted">{text.legalNote}</p>
            ) : null}
          </div>
        </div>
      </div>
    </footer>
  );
}
