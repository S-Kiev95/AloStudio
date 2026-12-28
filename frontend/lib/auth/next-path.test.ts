import { describe, expect, it } from "vitest";

import { safeNextPath } from "./next-path";

describe("safeNextPath", () => {
  it.each(["/accounts/7", "/oauth/authorize?client_id=a&scope=read%20write#x", "/a//b"])(
    "goes back to %s",
    (path) => {
      expect(safeNextPath(path)).toBe(path);
    },
  );

  it.each([
    null,
    "",
    "accounts/7",
    "https://other.example",
    "javascript:alert(1)",
    "//other.example",
    "//",
    "/\\other.example",
    "/\t/other.example",
    "/\n\\other.example",
  ])("never leaves for %j", (path) => {
    expect(safeNextPath(path)).toBeNull();
  });
});
