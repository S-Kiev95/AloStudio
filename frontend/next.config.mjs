const PUBLIC_LOCALES = "es|en|pt|fr|de|ja|ko";

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Standalone server output — minimal runtime image for the Docker
  // recipe in DEPLOY.md. No effect on Vercel (which uses its own
  // adapter) or on `npm run dev`.
  output: "standalone",
  // The dashboard talks to the FastAPI backend through the same-origin
  // BFF proxy at /api/backend/* (see app/api/backend) so httpOnly auth
  // cookies are attached server-side and never exposed to the browser.
  // ops/frontend-deploy.sh builds aside, so the running panel keeps its files.
  distDir: process.env.NEXT_DIST_DIR || ".next",
  // No screen uses Next's image optimizer: its public address stays off
  // (`/_next/image` answers 404).
  images: { unoptimized: true },
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Strict-Transport-Security", value: "max-age=31536000" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
      // No other site may show ours in a frame. Two have a policy of their
      // own, which this one would replace: the window of the website chat
      // (pages/widget/[token].tsx) and the files the backend serves.
      {
        source: "/((?!api/|widget/).*)",
        headers: [{ key: "Content-Security-Policy", value: "frame-ancestors 'self'" }],
      },
    ];
  },
  async rewrites() {
    const backend = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";
    return [
      // TikTok verifies the site's URL prefix with a signature file served
      // at its root; the backend serves it (Ajustes → Instalación).
      {
        source: "/:file(tiktok[A-Za-z0-9_-]+\.txt)",
        destination: `${backend}/public/:file`,
      },
      // The public pages with their language in the address (LOCALES); the
      // middleware passes the language on in a header.
      { source: `/:locale(${PUBLIC_LOCALES})`, destination: "/" },
      { source: `/:locale(${PUBLIC_LOCALES})/precios`, destination: "/precios" },
    ];
  },
};

export default nextConfig;
