import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/errors";
import type { FlowAction, FlowBlock, FlowStart } from "@/lib/api/flows";
import { createTranslate } from "@/lib/i18n/translate";

import {
  blockName,
  blockText,
  exitName,
  forbidden,
  problemText,
  refusalText,
  startText,
  waitTime,
} from "./describe";
import { message, start } from "./test-flow";

const t = createTranslate("es");
const tag = "es-UY";
const names = {
  stages: new Map([["new", "🌱 Nuevo"]]),
  people: new Map([[9, "Ana Pérez"]]),
  teams: new Map([[4, "ventas"]]),
};
const says = (data: Partial<FlowStart>) => startText(t, tag, { ...start.data, ...data });
const does = (data: FlowAction) =>
  blockText(t, tag, names, { id: "a", kind: "action", x: 0, y: 0, data });

describe("lo que arranca un flujo", () => {
  it("dice las palabras, hasta tres", () => {
    expect(says({ words: ["hola"] })).toBe("Escriben «hola»");
    expect(says({ words: ["a", "b", "c", "d", "e"] })).toBe("Escriben «a», «b», «c» o 2 más");
    expect(says({ words: [] })).toBe("Escriben «…»");
    expect(says({ on: "any_message" })).toBe("Llega cualquier mensaje");
  });

  it("de un comentario, dónde y con qué palabras", () => {
    expect(says({ on: "comment", post: "any", words: [] })).toBe("Comentan cualquier publicación");
    expect(says({ on: "comment", post: "179", words: ["precio", "info"] })).toBe(
      "Comentan una publicación y dicen «precio» o «info»",
    );
  });
});

describe("lo que hace cada bloque", () => {
  it("nombra las etapas, las personas y los equipos de la cuenta", () => {
    expect(does({ do: "set_stage", value: "new" })).toBe("Pasa a la etapa «🌱 Nuevo»");
    expect(does({ do: "assign_agent", value: 9 })).toBe("Asigna a Ana Pérez");
    expect(does({ do: "assign_team", value: 4 })).toBe("Asigna al equipo ventas");
    // Somebody that isn't in the account any more, or not chosen yet.
    expect(does({ do: "assign_agent", value: 77 })).toBe("Asigna a …");
  });

  it("un mensaje sin texto y uno largo para un menú", () => {
    expect(blockText(t, tag, names, message("m", { text: "" }))).toBe("Mensaje sin texto");
    expect(blockText(t, tag, names, message("m", { text: "", image: "x" }))).toBe("Imagen");
    const name = blockName(t, tag, names, message("m", { text: "Hola\n\n" + "a".repeat(80) }));
    expect(name).toHaveLength(43);
    expect(name).toMatch(/^Hola a+…$/);
  });

  it("las salidas llevan el texto de su botón", () => {
    const block: FlowBlock = message("m", { buttons: [{ id: "a1", title: "Precios" }, { id: "a2", title: "" }] });
    expect([exitName(t, block, "a1"), exitName(t, block, "a2"), exitName(t, block, "next")]).toEqual([
      "Precios",
      "…",
      "Después",
    ]);
  });

  it("las esperas, en horas y minutos", () => {
    expect([1, 45, 60, 90, 1380].map((minutes) => waitTime(tag, minutes))).toEqual([
      "1 minuto",
      "45 minutos",
      "1 hora",
      "1 hora 30 minutos",
      "23 horas",
    ]);
  });
});

describe("lo que falta y lo que no se pudo", () => {
  it("un problema que el panel no conoce también se avisa", () => {
    expect(problemText(t, { node: "m", code: "text_too_long", max: 640 })).toBe(
      "El texto puede tener hasta 640 caracteres.",
    );
    expect(problemText(t, { node: "m", code: "algo_nuevo" })).toBe("Hay algo para corregir.");
    const flow = { id: 1, name: "Precios" };
    expect(problemText(t, { node: "start", code: "taken", flow, word: "info" })).toBe(
      "El flujo «Precios» ya usa la palabra «info».",
    );
  });

  it("sin respuesta es la conexión; con una, lo que dijo el servidor", () => {
    expect(refusalText(t, new TypeError("Failed to fetch"))).toBe(t("apiErrors.serverUnreachable"));
    expect(refusalText(t, new ApiError(422, "x", { code: "no_name" }))).toBe("Poné un nombre.");
    expect(refusalText(t, new ApiError(500, "Se rompió", null))).toBe("Se rompió");
    expect([401, 403, 404].map((status) => forbidden(new ApiError(status, "", null)))).toEqual([
      true,
      true,
      false,
    ]);
  });
});
