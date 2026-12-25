import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "AloStudio",
    short_name: "AloStudio",
    description: "AloStudio — Bandeja omnicanal, publicaciones y CRM",
    start_url: "/",
    display: "standalone",
    background_color: "#060912",
    // No theme_color: Safari up to iOS 18 would paint the strip by the clock
    // with it, in either theme. Without it, the strip takes the page's color.
    icons: [
      {
        src: "/brand/alostudio-icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/brand/alostudio-icon-512.png",
        sizes: "512x512",
        type: "image/png",
      },
    ],
  };
}
