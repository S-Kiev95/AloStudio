import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { HUES } from "@/components/ui/avatar";

const css = readFileSync(join(__dirname, "globals.css"), "utf8");

type Rgb = number[];

/** Token values of a theme block (`:root` or `.dark`), as RGB. */
function theme(selector: string) {
  const start = css.indexOf(`\n${selector} {`);
  const block = css.slice(start, css.indexOf("\n}", start));
  const raw = (name: string) =>
    block.match(new RegExp(`\\n\\s*--${name}: ([^;]+);`))![1];
  return {
    color: (name: string) => hex(raw(name)),
    ink: parseInt(raw("avatar-ink"), 10) / 100,
  };
}

const hex = (value: string): Rgb =>
  value.match(/[0-9a-f]{2}/gi)!.map((part) => parseInt(part, 16));

const mix = (a: Rgb, b: Rgb, amount: number): Rgb =>
  a.map((channel, i) => channel * amount + b[i] * (1 - amount));

function luminance(color: Rgb) {
  const [r, g, b] = color.map((channel) => {
    const c = channel / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: Rgb, b: Rgb) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const AA = 4.5;
const WHITE = [255, 255, 255];

describe.each([
  ["claro", theme(":root")],
  ["oscuro", theme(".dark")],
])("contraste AA en el tema %s", (_, { color, ink }) => {
  it("botón principal, con y sin el mouse encima, y burbuja enviada", () => {
    expect(contrast(WHITE, color("neon-core"))).toBeGreaterThanOrEqual(AA);
    expect(contrast(WHITE, color("neon-core-hover"))).toBeGreaterThanOrEqual(AA);
    expect(contrast(color("primary-fg"), color("primary"))).toBeGreaterThanOrEqual(AA);
  });

  it("botón de IA", () => {
    expect(contrast(color("neon-backdrop"), color("neon-electrode"))).toBeGreaterThanOrEqual(AA);
  });

  it("texto naranja, también sobre su propio fondo", () => {
    for (const surface of ["surface", "surface-2", "bg"]) {
      for (const amount of [0, 0.1, 0.15]) {
        const tint = mix(color("warning"), color(surface), amount);
        expect(contrast(color("warning"), tint)).toBeGreaterThanOrEqual(AA);
      }
      const ai = mix(color("neon-electrode"), color(surface), 0.1);
      expect(contrast(color("neon-electrode-ink"), ai)).toBeGreaterThanOrEqual(AA);
    }
  });

  it("números del menú, también en la sección actual", () => {
    expect(contrast(color("info"), color("surface"))).toBeGreaterThanOrEqual(AA);
    expect(contrast(color("info"), color("neon-focused-glass"))).toBeGreaterThanOrEqual(AA);
  });

  it("iniciales de los avatares, en todos los tonos", () => {
    for (const hue of HUES.map(hex)) {
      const background = mix(hue, color("neon-focused-glass"), 0.2);
      const initials = mix(hue, color("fg"), ink);
      expect(contrast(initials, background)).toBeGreaterThanOrEqual(AA);
    }
  });
});
