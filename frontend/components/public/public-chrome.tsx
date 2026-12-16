import Image from "next/image";
import Link from "next/link";

import { PillNav } from "@/components/public/pill-nav";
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
  { href: "/#nosotros", label: "Nosotros", key: "about" },
  { href: "/#preguntas", label: "Preguntas", key: "faq" },
] as const;

/**
 * Public top navigation shared by the landing page and `/precios`: the
 * AloStudio mark and the section links in a cobalt PillNav (it folds into a
 * menu button when the links no longer fit), then theme and session actions.
 */
export function PublicHeader({ active = "home" }: PublicHeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-glass bg-bg/80 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-4 py-3 sm:gap-4 sm:px-6">
        <div className="min-w-0 flex-1">
          {/* Data only: the menu brings its own Link (see `linkComponent`). */}
          <PillNav
            items={NAV_LINKS.map(({ href, label }) => ({ href, label }))}
            logo={<Image src="/brand/alostudio-icon-192.png" unoptimized alt="" width={28} height={28} priority />}
            logoAlt="AloStudio — Inicio"
            logoHref="/"
            activeHref={active === "pricing" ? "/precios" : undefined}
            defaultActiveIndex={-1}
          />
        </div>

        <div className="flex shrink-0 items-center gap-2">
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
              unoptimized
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
