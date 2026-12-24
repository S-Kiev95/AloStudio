import { afterEach, describe, expect, it } from "vitest";

import { LOCALE_COOKIE } from "@/lib/i18n/config";

import { inOurLanguage } from "./billing";

describe("inOurLanguage", () => {
  afterEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; max-age=0; path=/`;
  });

  it("asks Polar for the panel's language and keeps the rest of the address", () => {
    document.cookie = `${LOCALE_COOKIE}=pt; path=/`;
    expect(inOurLanguage("https://polar.sh/portal?customer_session_token=a%2Bb")).toBe(
      "https://polar.sh/portal?customer_session_token=a%2Bb&locale=pt",
    );
  });
});
