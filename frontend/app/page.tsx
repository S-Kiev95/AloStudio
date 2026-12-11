import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { redirect } from "next/navigation";

import { getAuthTokens } from "@/lib/auth/session";
import { LEGAL_PAGES, OPERATOR } from "@/lib/legal/operator";

export const metadata: Metadata = {
  title: "AloStudio · Atención al cliente y redes sociales en un solo lugar",
  description:
    "AloStudio reúne los mensajes de WhatsApp, Instagram, Facebook y otros canales, y programa publicaciones en las redes del propio negocio.",
};

const FEATURES = [
  {
    title: "Bandeja de entrada unificada",
    text: "Los mensajes de WhatsApp, Instagram, Facebook Messenger, correo, SMS, Telegram y el chat web llegan a una sola bandeja, donde el equipo los responde y los asigna.",
  },
  {
    title: "Publicación en las redes del negocio",
    text: "El negocio conecta sus propias cuentas de Facebook, Instagram, Threads, YouTube, TikTok, LinkedIn y X, programa publicaciones en un calendario, responde comentarios y ve sus estadísticas.",
  },
  {
    title: "YouTube",
    text: "Con permiso del dueño del canal, AloStudio sube los videos que el negocio programa, lee y responde los comentarios de esos videos y muestra las estadísticas del canal. Nunca actúa sin una acción del negocio.",
  },
  {
    title: "Agenda y CRM",
    text: "Contactos, turnos y tareas del equipo, con la opción de llevar los turnos al Google Calendar de cada persona.",
  },
] as const;

/**
 * Root. Signed-in users go to their dashboard; everyone else sees what
 * AloStudio is. Google's brand verification reads this page anonymously:
 * it has to describe the app and link the privacy policy, so it can't be
 * a bare redirect to the login.
 */
export default async function Home() {
  const tokens = await getAuthTokens();
  if (tokens) redirect("/accounts");

  return (
    <main className="mx-auto max-w-3xl px-6 py-16">
      <header className="space-y-6 border-b border-border pb-10">
        <div className="flex items-center gap-3">
          <Image
            src="/brand/alostudio-icon-192.png"
            alt=""
            width={48}
            height={48}
            className="rounded-xl"
            priority
          />
          <p className="text-2xl font-semibold tracking-tight">AloStudio</p>
        </div>
        <h1 className="text-3xl font-semibold tracking-tight">
          Atención al cliente y redes sociales en un solo lugar
        </h1>
        <p className="text-base leading-relaxed text-fg-muted">
          AloStudio es un panel para pequeños negocios: reúne los mensajes de
          sus clientes de todos los canales y le permite publicar en sus propias
          redes sociales, con un equipo trabajando sobre la misma información.
        </p>
        <p className="text-sm leading-relaxed text-fg-muted" lang="en">
          AloStudio is a customer service and social publishing dashboard for
          small businesses. Each business connects only its own accounts.
        </p>
        <div className="flex flex-wrap gap-3">
          <Link
            href="/login"
            className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-fg hover:opacity-90"
          >
            Entrar
          </Link>
          <Link
            href="/registro"
            className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-surface-2"
          >
            Crear una cuenta
          </Link>
        </div>
      </header>

      <div className="space-y-8 py-10">
        {FEATURES.map((feature) => (
          <section key={feature.title} className="space-y-2">
            <h2 className="text-xl font-semibold tracking-tight">
              {feature.title}
            </h2>
            <p className="text-sm leading-relaxed text-fg-muted">
              {feature.text}
            </p>
          </section>
        ))}
        <section className="space-y-2">
          <h2 className="text-xl font-semibold tracking-tight">Tus datos</h2>
          <p className="text-sm leading-relaxed text-fg-muted">
            AloStudio usa los datos de las cuentas conectadas sólo para prestar
            el servicio al negocio que las conectó: no los vende, no los usa
            para publicidad y no entrena modelos con ellos. El detalle, incluido
            el uso de los datos de Google y YouTube, está en la{" "}
            <Link href="/privacidad" className="text-info hover:underline">
              política de privacidad
            </Link>
            .
          </p>
        </section>
      </div>

      <footer className="space-y-2 border-t border-border pt-8 text-sm text-fg-muted">
        <p>
          Contacto:{" "}
          <a
            href={`mailto:${OPERATOR.contactEmail}`}
            className="text-info hover:underline"
          >
            {OPERATOR.contactEmail}
          </a>
        </p>
        <nav className="flex flex-wrap gap-4 pt-2">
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
      </footer>
    </main>
  );
}
