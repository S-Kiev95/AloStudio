// @vitest-environment node
import { unstable_getResponseFromNextConfig } from "next/experimental/testing/server";
import { describe, expect, it } from "vitest";

import nextConfig from "./next.config.mjs";

async function policyOf(path: string): Promise<string | null> {
  const res = await unstable_getResponseFromNextConfig({
    url: `https://app.example.com${path}`,
    nextConfig,
  });
  expect(res.headers.get("x-content-type-options")).toBe("nosniff");
  return res.headers.get("content-security-policy");
}

describe("cabeceras de las páginas", () => {
  it.each(["/", "/en/precios", "/login", "/accounts/1/conversations"])(
    "ningún otro sitio puede mostrar %s en un marco",
    async (path) => {
      expect(await policyOf(path)).toBe("frame-ancestors 'self'");
    },
  );

  it.each(["/widget/abc123", "/api/backend/api/v1/accounts/1/attachments/2"])(
    "%s lleva su propia regla",
    async (path) => {
      expect(await policyOf(path)).toBeNull();
    },
  );
});
