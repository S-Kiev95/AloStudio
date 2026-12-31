import type { MetadataRoute } from "next";

import { publicAlternates } from "@/lib/i18n/public-url";
import { getPublicOrigin } from "@/lib/i18n/server";

/** The public pages, in every language they have an address for (each page
 *  says which are its other languages). */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const origin = await getPublicOrigin();
  return [
    ...Object.values(publicAlternates(null, "/").languages),
    ...Object.values(publicAlternates(null, "/precios").languages),
    "/privacidad",
    "/terminos",
    "/eliminacion-de-datos",
  ].map((path) => ({ url: new URL(path, origin).href }));
}
