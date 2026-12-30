import { describe, expect, it } from "vitest";

import { linkProgram } from "./webgl";

const LINK_STATUS = 1;
const COMPLETION_STATUS_KHR = 2;

/** Una placa que termina de compilar a la tercera vez que se le pregunta. */
function fakeGl({ parallel = true, linked = true } = {}) {
  const calls: string[] = [];
  const gl = {
    LINK_STATUS,
    getExtension: () => {
      calls.push("pide el aviso");
      return parallel ? { COMPLETION_STATUS_KHR } : null;
    },
    linkProgram: () => calls.push("enlaza"),
    getProgramParameter: (_program: WebGLProgram, name: number) => {
      calls.push(name === LINK_STATUS ? "¿quedó bien?" : "¿terminó?");
      return name === LINK_STATUS ? linked : calls.filter((call) => call === "¿terminó?").length >= 3;
    },
  };
  return { gl: gl as unknown as WebGL2RenderingContext, calls };
}

describe("linkProgram", () => {
  it("pide el aviso antes de enlazar y no pregunta cómo quedó hasta que terminó", async () => {
    const { gl, calls } = fakeGl();

    await expect(linkProgram(gl, {})).resolves.toBe(true);
    expect(calls).toEqual([
      "pide el aviso",
      "enlaza",
      "¿terminó?",
      "¿terminó?",
      "¿terminó?",
      "¿quedó bien?",
    ]);
  });

  it("si el navegador no sabe avisar, pregunta enseguida", async () => {
    const { gl, calls } = fakeGl({ parallel: false, linked: false });

    await expect(linkProgram(gl, {})).resolves.toBe(false);
    expect(calls).toEqual(["pide el aviso", "enlaza", "¿quedó bien?"]);
  });
});
