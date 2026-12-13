import type { MetadataRoute } from "next";

/**
 * Public crawl policy.
 *
 * The landing page, pricing, legal pages and public Help Center (/hc/*) are
 * indexable. Auth screens, the dashboard (/accounts) and the BFF (/api/*)
 * stay out of search indexes.
 */
export default function robots(): MetadataRoute.Robots {
  return {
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
