import Link from "next/link";

import type { Portal } from "@/lib/api/portals";
import { getT } from "@/lib/i18n/server";

/** Branded portal header. The portal's ``color`` becomes the accent. */
export async function PortalHeader({ portal }: { portal: Portal }) {
  const t = await getT();
  const accent = portal.color || "#1f93ff";
  return (
    <header
      className="border-b border-border"
      style={{ backgroundColor: `${accent}10` }}
    >
      <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-4 py-5 md:px-6">
        <Link
          href={`/hc/${portal.slug}`}
          className="flex items-center gap-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {portal.logo_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={portal.logo_url} alt="" className="h-9 max-w-40 shrink-0 object-contain" />
          ) : (
            <span
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full font-semibold text-white"
              style={{ backgroundColor: accent }}
            >
              {portal.name.slice(0, 1).toUpperCase()}
            </span>
          )}
          <span className="font-semibold text-fg">{portal.name}</span>
        </Link>
        {portal.homepage_link ? (
          <a
            href={portal.homepage_link}
            target="_blank"
            rel="noreferrer"
            className="text-sm text-fg-muted hover:text-fg"
          >
            {t("hc.backToSite")}
          </a>
        ) : null}
      </div>
    </header>
  );
}
