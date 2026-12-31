import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { FlowGraph } from "@/lib/api/flows";

import Canvas from "./canvas";
import { find } from "./graph";
import { fakeScreen, fakeSizes } from "./test-canvas";
import { graph, message } from "./test-flow";

const names = { stages: new Map(), people: new Map(), teams: new Map() };

/** The canvas, and the flow as it leaves it. */
function open(first: FlowGraph) {
  const kept = { graph: first, selected: [] as string[], added: "" };
  function Editor() {
    const [now, setNow] = useState(first);
    const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
    [kept.graph, kept.selected] = [now, [...selected]];
    return (
      <Canvas
        accountId="1"
        graph={now}
        problems={new Map([["m", [{ node: "m", code: "no_title" }]]])}
        names={names}
        selected={selected}
        onSelect={setSelected}
        onChange={setNow}
        onAdded={(id) => {
          kept.added = id;
        }}
        look={null}
        onUndo={null}
        onRedo={null}
      />
    );
  }
  render(<Editor />);
  return kept;
}

const lines = ({ edges }: FlowGraph) => edges.map((e) => `${e.from}.${e.port}>${e.to}`).sort();
const block = (name: string) => screen.getByLabelText(name, { selector: ".react-flow__node" });
const exit = (from: string, name: string) =>
  within(block(from)).getByRole("button", { name: `${name}: agregar lo que sigue` });

describe("Canvas", () => {
  beforeEach(() => {
    fakeScreen({ wide: true });
    fakeSizes();
  });
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  const menu = graph(
    [
      message("m", { text: "Hola", buttons: [{ id: "a", title: "Precios" }, { id: "b", title: "Horarios" }] }),
      message("p", { text: "Sale 10" }),
    ],
    "start.next>m",
    "m.a>p",
  );

  it("dibuja los bloques con lo que dicen, sus salidas y lo que les falta", () => {
    open(menu);
    const hola = block("Mensaje: Hola");
    expect(within(hola).getByRole("img", { name: "A un botón le falta el texto." })).toBeInTheDocument();
    // Only the exits that lead nowhere ask for what follows.
    expect(within(hola).getAllByRole("button").map((b) => b.getAttribute("aria-label"))).toEqual([
      "Horarios: agregar lo que sigue",
    ]);
    expect(screen.getByLabelText("Escriben «hola», Después: Hola")).toBeInTheDocument();
    expect(screen.getByLabelText("Hola, Precios: Sale 10")).toBeInTheDocument();
  });

  it("agrega un bloque nuevo en una salida", () => {
    const kept = open(menu);
    fireEvent.click(exit("Mensaje: Hola", "Horarios"));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: /^Espera/ }));
    expect(find(kept.graph, kept.added)?.kind).toBe("wait");
    expect(lines(kept.graph)).toContain(`m.b>${kept.added}`);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("o sigue en uno que ya está, y se cierra con Escape", () => {
    const kept = open(menu);
    fireEvent.click(exit("Mensaje: Hola", "Horarios"));
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(exit("Mensaje: Hola", "Horarios"));
    // Neither the start nor the block itself.
    const others = within(screen.getByRole("dialog")).getAllByRole("button").slice(4);
    expect(others.map((b) => b.textContent)).toEqual(["Sale 10"]);
    fireEvent.click(others[0]!);
    expect(lines(kept.graph)).toEqual(["m.a>p", "m.b>p", "start.next>m"]);
  });

  it("una línea elegida se corta o recibe un bloque en el medio", () => {
    const kept = open(menu);
    const line = () => screen.getByLabelText("Hola, Precios: Sale 10");
    fireEvent.click(line());
    fireEvent.click(screen.getByRole("button", { name: "Agregar un bloque en esta línea" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: /^Acción/ }));
    expect(lines(kept.graph)).toEqual([`m.a>${kept.added}`, `${kept.added}.next>p`, "start.next>m"].sort());

    fireEvent.click(screen.getByLabelText("Escriben «hola», Después: Hola"));
    fireEvent.click(screen.getByRole("button", { name: "Cortar esta línea" }));
    expect(lines(kept.graph)).not.toContain("start.next>m");
  });

  it("Suprimir borra lo elegido: el bloque o la línea", () => {
    const kept = open(menu);
    fireEvent.click(screen.getByLabelText("Hola, Precios: Sale 10"));
    fireEvent.keyDown(screen.getByLabelText("Hola, Precios: Sale 10"), { key: "Delete" });
    expect(lines(kept.graph)).toEqual(["start.next>m"]);
    expect(kept.graph.nodes).toHaveLength(3);

    fireEvent.click(block("Mensaje: Sale 10"));
    expect(kept.selected).toEqual(["p"]);
    fireEvent.keyDown(block("Mensaje: Sale 10"), { key: "Backspace" });
    expect(kept.graph.nodes.map((n) => n.id)).toEqual(["start", "m"]);
    // The start always stays.
    fireEvent.click(block("Arranque: Escriben «hola»"));
    fireEvent.keyDown(block("Arranque: Escriben «hola»"), { key: "Delete" });
    expect(kept.graph.nodes.map((n) => n.id)).toEqual(["start", "m"]);
  });

  it("lo marca cuando nadie llega hasta ahí", () => {
    open(graph([message("solo")]));
    expect(block("Mensaje: solo").firstElementChild).toHaveClass("border-dashed");
    expect(block("Arranque: Escriben «hola»").firstElementChild).not.toHaveClass("border-dashed");
  });
});
