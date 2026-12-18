import { describe, expect, it } from "vitest";

import type { DataGraph } from "@/lib/api/data-graph";

import { layout } from "./relations-card";

const graph: DataGraph = {
  truncated: false,
  nodes: [
    { id: "product:1", kind: "product", ref: 1, label: "Curso de Excel", detail: null, root: true },
    { id: "conversation:7", kind: "conversation", ref: 7, label: "#7", detail: "WhatsApp", display_id: 7 },
    { id: "opportunity:3", kind: "opportunity", ref: 3, label: "Inscripción", detail: null },
    { id: "contact:5", kind: "contact", ref: 5, label: "Ana", detail: null },
  ],
  edges: [
    { source: "conversation:7", target: "product:1", relation: "shown_product" },
    { source: "opportunity:3", target: "product:1", relation: "for_product" },
    { source: "contact:5", target: "conversation:7", relation: "conversation" },
  ],
};

describe("layout", () => {
  it("puts the root in the middle, neighbours on a ring and the second hop outside", () => {
    const placed = layout(graph);
    const by = new Map(placed.map((n) => [n.id, n]));
    expect(placed).toHaveLength(4);
    expect(by.get("product:1")?.level).toBe(0);
    expect(by.get("conversation:7")?.level).toBe(1);
    expect(by.get("opportunity:3")?.level).toBe(1);
    expect(by.get("contact:5")?.level).toBe(2);
    const root = by.get("product:1")!;
    const dist = (id: string) => {
      const n = by.get(id)!;
      return Math.hypot(n.x - root.x, n.y - root.y);
    };
    expect(dist("contact:5")).toBeGreaterThan(dist("conversation:7"));
  });

  it("is empty without nodes", () => {
    expect(layout({ nodes: [], edges: [], truncated: false })).toEqual([]);
  });
});
