import type { MetadataRoute } from "next";

import { getPublicOrigin } from "@/lib/i18n/server";

/**
 * Public crawl policy.
 *
 * The landing page, pricing, legal pages and public Help Center (/hc/*) are
 * indexable. Auth screens, the dashboard (/accounts), the BFF (/api/*) and
 * the customers' website chats (/widget/*) stay out of search indexes.
 */
export default async function robots(): Promise<MetadataRoute.Robots> {
  return {
    sitemap: new URL("/sitemap.xml", await getPublicOrigin()).href,
    rules: [
      {
        userAgent: "*",
        allow: [
          "/",
          "/precios",
          "/hc/",
          "/privacidad",
          "/terminos",
          "/eliminacion-de-datos",
        ],
        disallow: [
          "/accounts/",
          "/api/",
          "/widget/",
          "/login",
          "/registro",
          "/forgot-password",
          "/reset-password",
          "/confirm",
        ],
      },
    ],
  };
}
