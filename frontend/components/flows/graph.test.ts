import { describe, expect, it } from "vitest";

import type { FlowBlock, FlowGraph, FlowLimits, FlowMessage } from "@/lib/api/flows";

import {
  type History,
  WIDTH,
  add,
  after,
  connect,
  disconnect,
  find,
  history,
  move,
  openHistory,
  ports,
  reachable,
  remove,
  setData,
  tell,
  textRoom,
  tidy,
} from "./graph";

const place = { x: 0, y: 0 };

function message(id: string, data: Partial<FlowMessage> = {}, at = place): FlowBlock {
  return {
    id,
    kind: "message",
    ...at,
    data: { text: id, image: "", buttons: [], options: [], ...data },
  };
}

const start: FlowBlock = {
  id: "start",
  kind: "start",
  ...place,
  data: { on: "keyword", words: ["hola"], post: "", public_replies: [] },
};

/** `lines`: "from.port>to". */
function graph(nodes: FlowBlock[], ...lines: string[]): FlowGraph {
  return {
    nodes: [start, ...nodes],
    edges: lines.map((line) => {
      const [, from, port, to] = line.match(/^(\w+)\.(\w+)>(\w+)$/) ?? [];
      return { from: from!, port: port!, to: to! };
    }),
    notice: false,
    locale: "es",
  };
}

const lines = (g: FlowGraph) => g.edges.map((e) => `${e.from}.${e.port}>${e.to}`).sort();
const buttons = (...ids: string[]) => ids.map((id) => ({ id, title: id }));

describe("los botones y sus salidas", () => {
  it("un botón con link no tiene salida, ni siquiera sin escribir", () => {
    expect(ports(message("m"))).toEqual(["next"]);
    expect(
      ports(message("m", { buttons: [{ id: "si", title: "Sí" }, { id: "w", title: "Web", url: "" }] })),
    ).toEqual(["si"]);
  });

  it("el primer botón sigue por donde seguía el mensaje, y al sacarlo vuelve", () => {
    const g = graph([message("m"), message("z")], "start.next>m", "m.next>z");
    const m = find(g, "m") as Extract<FlowBlock, { kind: "message" }>;
    const withTwo = setData(g, m, { ...m.data, buttons: buttons("a", "b") });
    expect(lines(withTwo)).toEqual(["m.a>z", "start.next>m"]);

    const again = find(withTwo, "m") as typeof m;
    expect(lines(setData(withTwo, again, { ...again.data, buttons: [] }))).toEqual(lines(g));
  });

  it("al sacar un botón, su camino no pasa a otro", () => {
    const g = graph([message("m", { buttons: buttons("a", "b") }), message("z")], "m.b>z");
    const m = find(g, "m") as Extract<FlowBlock, { kind: "message" }>;
    expect(lines(setData(g, m, { ...m.data, buttons: buttons("a") }))).toEqual([]);
  });

  it("pasar a la IA no tiene salida", () => {
    const action: FlowBlock = { id: "a", kind: "action", ...place, data: { do: "add_label", value: "" } };
    const g = graph([action, message("z")], "a.next>z");
    expect(lines(setData(g, action, { do: "hand_to_ai", value: "" }))).toEqual([]);
  });
});

describe("unir y agregar", () => {
  it("cada salida lleva a un solo bloque, y ninguna al arranque", () => {
    const g = graph([message("a"), message("b")], "start.next>a");
    expect(lines(connect(g, "start", "next", "b"))).toEqual(["start.next>b"]);
    expect(connect(g, "a", "next", "start")).toBe(g);
    expect(connect(g, "start", "next", "a")).toBe(g);
    expect(lines(disconnect(g, "start", "next"))).toEqual([]);
  });

  it("uno nuevo va en la columna de al lado, donde haya lugar", () => {
    const g = graph([message("a", {}, { x: 368, y: 0 })]);
    const made = add(g, "wait", "start", "next", { a: 200 });
    expect(made.id).toBe("n1");
    expect(find(made.graph, "n1")).toMatchObject({ kind: "wait", x: 368, y: 228 });
    expect(lines(made.graph)).toEqual(["start.next>n1"]);
  });

  it("entre dos bloques, corre los que siguen", () => {
    const g = graph(
      [message("a", {}, { x: 368, y: 40 }), message("b", {}, { x: 736, y: 0 })],
      "start.next>a",
      "a.next>b",
    );
    const { graph: made, id } = add(g, "condition", "start", "next");
    expect(lines(made)).toEqual(["a.next>b", `${id}.yes>a`, `start.next>${id}`]);
    expect(find(made, id)).toMatchObject({ x: 368, y: 40 });
    expect([find(made, "a")!.x, find(made, "b")!.x]).toEqual([736, 1104]);
  });

  it("donde lo sueltan", () => {
    const { graph: made, id } = add(graph([]), "message", "start", "next", {}, { x: 10.4, y: 99.6 });
    expect(find(made, id)).toMatchObject({ x: 10, y: 100 });
  });
});

describe("borrar", () => {
  it("une lo que venía antes con lo que seguía", () => {
    const g = graph([message("a"), message("b")], "start.next>a", "a.next>b", "b.next>a");
    expect(lines(remove(g, ["a"]))).toEqual(["b.next>b", "start.next>b"]);
  });

  it("si tenía varias salidas, el camino queda cortado", () => {
    const g = graph(
      [message("a", { buttons: buttons("x", "y") }), message("b")],
      "start.next>a",
      "a.x>b",
    );
    expect(lines(remove(g, ["a"]))).toEqual([]);
  });

  it("el arranque queda siempre", () => {
    const g = graph([message("a")], "start.next>a");
    expect(remove(g, ["start", "nada"])).toBe(g);
    expect(remove(g, ["start", "a"]).nodes.map((n) => n.id)).toEqual(["start"]);
  });
});

describe("contarlo y ordenarlo", () => {
  const menu = graph(
    [message("m", { buttons: buttons("a", "b") }), message("x"), message("y"), message("loose")],
    "start.next>m",
    "m.a>x",
    "m.b>y",
    "y.next>m",
  );

  it("nombra lo que ya contó, sin dar vueltas", () => {
    const m = tell(menu)!.exits[0]!.to!;
    expect(m.exits.map((e) => [e.port, e.to?.block.id])).toEqual([
      ["a", "x"],
      ["b", "y"],
    ]);
    expect(m.exits[1]!.to!.exits[0]).toMatchObject({ to: null, again: { id: "m" } });
    expect([...reachable(menu)].sort()).toEqual(["m", "start", "x", "y"]);
  });

  it("lo que sigue, a la derecha; cada salida, debajo de la anterior", () => {
    const heights = { start: 100, m: 260, x: 120, y: 90, loose: 80 };
    const tidied = tidy(menu, heights);
    const at = (id: string) => find(tidied, id)!;
    expect([at("start").x, at("m").x, at("x").x, at("y").x]).toEqual([0, 368, 736, 736]);
    expect([at("x").y, at("y").y]).toEqual([0, 148]);
    expect(at("loose").y).toBeGreaterThanOrEqual(at("m").y + 260);
    // None on top of another.
    for (const a of tidied.nodes) {
      for (const b of tidied.nodes) {
        if (a.id >= b.id || Math.abs(a.x - b.x) >= WIDTH) continue;
        const [top, under] = a.y < b.y ? [a, b] : [b, a];
        expect(under.y).toBeGreaterThanOrEqual(top.y + heights[top.id as keyof typeof heights]);
      }
    }
  });
});

describe("deshacer", () => {
  const go = (state: History, x: number, about?: string) =>
    history(state, { do: "change", to: (g) => move(g, new Map([["start", { x, y: 0 }]])), about });
  const at = (state: History) => find(state.now, "start")!.x;

  it("vuelve cambio por cambio, y escribir en un campo es uno solo", () => {
    let state = openHistory(graph([]));
    state = go(state, 1);
    state = go(state, 2, "texto");
    state = go(state, 3, "texto");
    state = go(state, 4, "otro");
    state = history(state, { do: "undo" });
    expect(at(state)).toBe(3);
    state = history(state, { do: "undo" });
    expect(at(state)).toBe(1);
    state = history(state, { do: "redo" });
    expect(at(state)).toBe(3);
    // Another change after undoing: what was undone is gone.
    state = go(state, 9, "texto");
    expect(history(state, { do: "redo" })).toBe(state);
    expect(at(history(state, { do: "undo" }))).toBe(3);
  });

  it("lo que no cambia nada no cuenta", () => {
    const state = openHistory(graph([]));
    expect(history(state, { do: "change", to: (g) => remove(g, ["start"]) })).toBe(state);
    expect(history(state, { do: "undo" })).toBe(state);
  });
});

describe("el largo del texto", () => {
  const limits: FlowLimits = {
    text: 1000,
    text_with_image: 900,
    text_with_options: 800,
    text_with_buttons: 640,
    notice_room: 40,
    wait: 1380,
  };
  const says = (data: Partial<FlowMessage>) =>
    (message("m", data) as Extract<FlowBlock, { kind: "message" }>).data;

  it("depende de lo que va con él y del aviso", () => {
    expect(textRoom(says({ text: " hola " }), "whatsapp", limits, false)).toEqual({ used: 4, max: 1000 });
    expect(textRoom(says({ image: "x" }), "whatsapp", limits, true)?.max).toBe(860);
    expect(textRoom(says({ options: buttons("a") }), "whatsapp", limits, false)?.max).toBe(800);
    expect(textRoom(says({ text: "x" }), null, limits, false)).toBeNull();
  });

  it("Instagram cuenta bytes, salvo con botones", () => {
    expect(textRoom(says({ text: "añ😀" }), "instagram", limits, false)?.used).toBe(7);
    expect(
      textRoom(says({ text: "añ😀", buttons: buttons("a") }), "instagram", limits, false),
    ).toEqual({ used: 3, max: 640 });
  });
});

it("after no encuentra lo que no está", () => {
  expect(after(graph([]), "start", "next")).toBeUndefined();
});
