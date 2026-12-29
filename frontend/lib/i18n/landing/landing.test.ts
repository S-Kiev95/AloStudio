import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { LOCALES } from "../config";
import { parseLocaleUrl, publicHref } from "../public-url";
import { es } from "./es";
import { catalogText, LANDING } from "./index";

function texts(node: unknown, path = ""): [string, string][] {
  if (typeof node === "string") return [[path, node]];
  return Object.entries(node as object).flatMap(([k, v]) => texts(v, `${path}.${k}`));
}

const placeholders = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();
/** Las cantidades de tres cifras o más, sin el separador de miles (1.000 = 1,000
 *  = 1 000). Las chicas a veces van en letras: «cinco» es «5つ» en japonés. */
const amounts = (s: string) =>
  (s.match(/\d+(?:[.,\s]\d{3})*/g) ?? [])
    .map((n) => n.replace(/\D/g, ""))
    .filter((n) => n.length > 2)
    .sort()
    .join();

describe("textos de la landing", () => {
  it.each(LOCALES)("%s tiene los mismos textos y datos variables que el español", (locale) => {
    const source = texts(es);
    const other = texts(LANDING[locale]);
    expect(other.map(([path]) => path)).toEqual(source.map(([path]) => path));
    other.forEach(([path, text], i) => {
      expect(text.trim(), path).not.toBe("");
      expect(placeholders(text), path).toBe(placeholders(source[i]![1]));
    });
  });

  it.each(LOCALES)("%s dice las mismas cantidades que el español", (locale) => {
    const other = texts(LANDING[locale]);
    texts(es).forEach(([path, source], i) => {
      expect(amounts(other[i]![1]), path).toBe(amounts(source));
    });
  });

  it("conoce los textos que manda el backend en los planes", () => {
    // Si alguien cambia un texto en catalog.py, los otros idiomas volverían al español.
    const python = readFileSync(
      join(process.cwd(), "../app/domains/billing/catalog.py"),
      "utf8",
    ).replace(/"\s*\n\s*"/g, "");
    for (const text of es.catalog) expect(python).toContain(`"${text}"`);

    const features = python.split("COMMON_PLAN_FEATURES: tuple[str, ...] = (")[1]!.split("\n)")[0]!;
    const taglines = [...python.matchAll(/tagline="([^"]+)"/g)].map((m) => m[1]!);
    for (const text of [...features.matchAll(/"([^"]+)"/g)].map((m) => m[1]!).concat(taglines)) {
      expect(es.catalog).toContain(text);
    }
    expect(catalogText(LANDING.en, "Correo")).toBe("Email");
    expect(catalogText(LANDING.en, "Algo nuevo")).toBe("Algo nuevo");
  });
});

describe("direcciones por idioma", () => {
  it("arma y reconoce las públicas, y nada más", () => {
    expect(publicHref(null, "/#preguntas")).toBe("/#preguntas");
    expect(publicHref("en", "/#preguntas")).toBe("/en#preguntas");
    expect(publicHref("en", "/")).toBe("/en");
    expect(publicHref("ja", "/precios")).toBe("/ja/precios");
    expect(parseLocaleUrl("/ja/precios")).toEqual({ locale: "ja", path: "/precios" });
    expect(parseLocaleUrl("/en")).toEqual({ locale: "en", path: "/" });
    expect(parseLocaleUrl("/en/accounts")).toBeNull();
    expect(parseLocaleUrl("/accounts/1")).toBeNull();
  });
});
