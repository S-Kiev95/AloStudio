import Image from "next/image";
import Link from "next/link";

import { NeonWordmark } from "@/components/brand/neon-wordmark";
import { ThemeToggle } from "@/components/shell/theme-toggle";
import { buttonVariants } from "@/components/ui/button";
import { LEGAL_PAGES, OPERATOR } from "@/lib/legal/operator";
import { cn } from "@/lib/utils";

type PublicHeaderProps = {
  active?: "home" | "pricing";
};

const NAV_LINKS = [
  { href: "/#funciones", label: "Funciones", key: "features" },
  { href: "/#como-funciona", label: "Cómo funciona", key: "how" },
  { href: "/precios", label: "Precios", key: "pricing" },
  { href: "/#preguntas", label: "Preguntas", key: "faq" },
] as const;

/**
 * Public top navigation shared by the landing page and `/precios`.
 * Follows "The Hand-Bent Neon Room" (DESIGN.md): frosted cobalt-glass bar,
 * Neonderthaw wordmark only for the brand, Tilt Neon nav labels, and a single
 * lit-tube primary CTA.
 */
export function PublicHeader({ active = "home" }: PublicHeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-glass bg-bg/80 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-4 py-3 sm:gap-4 sm:px-6">
        <div className="flex items-center gap-3">
          <Link
            href="/"
            className="flex items-center gap-2.5 rounded-control focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon"
            aria-label="AloStudio — Inicio"
          >
            <Image
              src="/brand/alostudio-icon-192.png"
              alt=""
              width={32}
              height={32}
              className="rounded-md"
              priority
            />
            <NeonWordmark
              as="span"
              className="text-[24px] max-[359px]:hidden sm:text-[32px]"
            />
          </Link>
        </div>

        <nav
          aria-label="Navegación principal"
          className="hidden items-center gap-1 lg:flex"
        >
          {NAV_LINKS.map((item) => {
            const isCurrent = item.key === "pricing" && active === "pricing";
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={isCurrent ? "page" : undefined}
                className={cn(
                  "whitespace-nowrap rounded-control px-3 py-2 font-display text-[15px] transition-colors",
                  isCurrent
                    ? "bg-focused-glass text-lit"
                    : "text-fg-muted hover:bg-hover-glass hover:text-fg",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2">
          <ThemeToggle />
          <Link
            href="/login"
            className={cn(
              buttonVariants({ variant: "secondary", size: "sm" }),
              "whitespace-nowrap px-3 sm:px-4",
            )}
          >
            Iniciar sesión
          </Link>
          <Link
            href="/registro"
            className={cn(
              buttonVariants({ variant: "primary", size: "sm" }),
              "hidden whitespace-nowrap sm:inline-flex",
            )}
          >
            Crear cuenta
          </Link>
        </div>
      </div>

      {/* Compact secondary nav on mobile so pricing and sections stay one tap away */}
      <nav
        aria-label="Secciones"
        className="flex items-center gap-1 overflow-x-auto border-t border-glass/60 px-4 py-1.5 lg:hidden"
      >
        {NAV_LINKS.map((item) => {
          const isCurrent = item.key === "pricing" && active === "pricing";
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isCurrent ? "page" : undefined}
              className={cn(
                "shrink-0 rounded-md px-2.5 py-1 font-display text-sm transition-colors",
                isCurrent
                  ? "bg-focused-glass text-lit"
                  : "text-fg-muted hover:bg-hover-glass hover:text-fg",
              )}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>
    </header>
  );
}

/**
 * Public footer shared by the landing page and `/precios`.
 * Always exposes the legal pages required by Google and Meta verification
 * plus the operator contact email.
 */
export function PublicFooter() {
  return (
    <footer className="border-t border-glass bg-surface/60">
      <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-3 sm:col-span-2">
            <div className="flex items-center gap-2.5">
              <Image
                src="/brand/alostudio-icon-192.png"
                alt=""
                width={32}
                height={32}
                className="rounded-md"
              />
              <span className="font-display text-lg text-fg">AloStudio</span>
            </div>
            <p className="max-w-md text-sm leading-relaxed text-fg-muted">
              Atención al cliente, redes sociales, CRM e inteligencia artificial
              en un solo panel para equipos y negocios. Cada negocio conecta
              únicamente sus propias cuentas.
            </p>
            <p className="text-xs text-fg-muted">
              Responsable: <strong className="text-fg">{OPERATOR.legalName}</strong>{" "}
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
              Producto
            </p>
            <ul className="space-y-2 text-sm">
              <li>
                <Link href="/#funciones" className="text-fg-muted hover:text-fg">
                  Funciones
                </Link>
              </li>
              <li>
                <Link href="/precios" className="text-fg-muted hover:text-fg">
                  Planes y precios
                </Link>
              </li>
              <li>
                <Link href="/registro" className="text-fg-muted hover:text-fg">
                  Crear cuenta
                </Link>
              </li>
              <li>
                <Link href="/login" className="text-fg-muted hover:text-fg">
                  Iniciar sesión
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-3">
            <p className="text-xs font-medium uppercase tracking-[0.08em] text-fg-muted">
              Legal y datos
            </p>
            <nav aria-label="Enlaces legales" className="flex flex-col space-y-2 text-sm">
              {LEGAL_PAGES.map((page) => (
                <Link
                  key={page.href}
                  href={page.href}
                  className="text-info hover:underline"
                >
                  {page.label}
                </Link>
              ))}
            </nav>
          </div>
        </div>
      </div>
    </footer>
  );
}
