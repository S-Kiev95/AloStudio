import { describe, expect, it } from "vitest";

import { LOCALES } from "../config";
import { WEB_CHAT } from "./index";

const placeholders = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();

describe("textos del chat para la web", () => {
  it.each(LOCALES)("%s tiene los mismos textos y datos variables que el español", (locale) => {
    const theirs = WEB_CHAT[locale];
    expect(Object.keys(theirs)).toEqual(Object.keys(WEB_CHAT.es));
    for (const [key, source] of Object.entries(WEB_CHAT.es)) {
      const text = theirs[key as keyof typeof theirs];
      expect(text.trim(), key).not.toBe("");
      expect(placeholders(text), key).toBe(placeholders(source));
    }
  });
});
