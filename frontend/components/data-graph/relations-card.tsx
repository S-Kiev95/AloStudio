"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import { SegmentedControl } from "@/components/ui/segmented-control";
import {
  type DataGraph,
  type GraphKind,
  type GraphNode,
  useDataGraph,
} from "@/lib/api/data-graph";
import { useT } from "@/lib/i18n/provider";

/** One color per kind; readable on the dark and the light theme. */
const KIND_COLOR: Record<GraphKind, string> = {
  contact: "#3ddc97",
  conversation: "#5b8def",
  product: "#f0b90b",
  campaign: "#e86cc0",
  ad: "#f6465d",
  agent: "#9b7bff",
  opportunity: "#21c7d9",
  appointment: "#ff9f43",
  company: "#8fa3b8",
  label: "#c9a227",
  post: "#ff6f91",
};

const KIND_ORDER: GraphKind[] = [
  "contact",
  "conversation",
  "product",
  "opportunity",
  "appointment",
  "campaign",
  "ad",
  "agent",
  "company",
  "label",
  "post",
];

const W = 560;
const H = 420;
const R1 = 120;
const R2 = 195;

type Placed = GraphNode & { x: number; y: number; level: number };

function hrefFor(accountId: string, node: GraphNode): string | null {
  const base = `/accounts/${accountId}`;
  switch (node.kind) {
    case "contact":
      return `${base}/contacts/${node.ref}`;
    case "conversation":
      return node.display_id ? `${base}/conversations/${node.display_id}` : null;
    case "company":
      return `${base}/companies/${node.ref}`;
    default:
      return null;
  }
}

/** Root in the middle, its neighbours on a ring, the second hop on an outer
 * ring next to the neighbour that reached it. */
export function layout(graph: DataGraph): Placed[] {
  const root = graph.nodes.find((n) => n.root) ?? graph.nodes[0];
  if (!root) return [];
  const adj = new Map<string, string[]>();
  for (const e of graph.edges) {
    adj.set(e.source, [...(adj.get(e.source) ?? []), e.target]);
    adj.set(e.target, [...(adj.get(e.target) ?? []), e.source]);
  }
  const level = new Map<string, number>([[root.id, 0]]);
  const parent = new Map<string, string>();
  const queue = [root.id];
  while (queue.length) {
    const id = queue.shift() as string;
    for (const next of adj.get(id) ?? []) {
      if (level.has(next)) continue;
      level.set(next, (level.get(id) ?? 0) + 1);
      parent.set(next, id);
      queue.push(next);
    }
  }
  const byId = new Map(graph.nodes.map((n) => [n.id, n]));
  const kindRank = (n: GraphNode) => KIND_ORDER.indexOf(n.kind);
  const first = graph.nodes
    .filter((n) => level.get(n.id) === 1)
    .sort((a, b) => kindRank(a) - kindRank(b) || a.label.localeCompare(b.label));
  const cx = W / 2;
  const cy = H / 2;
  const placed: Placed[] = [{ ...root, x: cx, y: cy, level: 0 }];
  const angle = new Map<string, number>();
  const step = (2 * Math.PI) / Math.max(first.length, 1);
  first.forEach((n, i) => {
    const a = -Math.PI / 2 + i * step;
    angle.set(n.id, a);
    placed.push({ ...n, x: cx + R1 * Math.cos(a), y: cy + R1 * Math.sin(a), level: 1 });
  });
  const children = new Map<string, GraphNode[]>();
  for (const n of graph.nodes) {
    if (level.get(n.id) !== 2) continue;
    const p = parent.get(n.id) as string;
    children.set(p, [...(children.get(p) ?? []), n]);
  }
  for (const [p, kids] of children) {
    const base = angle.get(p) ?? 0;
    const spread = Math.min(step * 0.9, 0.18 * kids.length);
    kids.forEach((n, i) => {
      const a = base - spread / 2 + (kids.length > 1 ? (spread * i) / (kids.length - 1) : 0);
      placed.push({ ...n, x: cx + R2 * Math.cos(a), y: cy + R2 * Math.sin(a), level: 2 });
    });
  }
  // Nodes not reached from the root (shouldn't happen) are left out.
  return placed.filter((n) => byId.has(n.id));
}

function short(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

/** The root's name under it; a neighbour's outside the ring, on its side,
 * so labels on the same row don't run into each other. */
function NodeLabel({ node, r }: { node: Placed; r: number }) {
  if (node.level === 0) {
    return (
      <text
        x={node.x}
        y={node.y + r + 15}
        textAnchor="middle"
        className="fill-current text-fg"
        fontSize={13}
        fontWeight={600}
      >
        {short(node.label, 30)}
      </text>
    );
  }
  const dx = node.x - W / 2;
  const dy = node.y - H / 2;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len;
  const uy = dy / len;
  const anchor = ux > 0.3 ? "start" : ux < -0.3 ? "end" : "middle";
  return (
    <text
      x={node.x + ux * (r + 5)}
      y={node.y + uy * (r + 5) + (anchor === "middle" ? (uy > 0 ? 10 : -2) : 4)}
      textAnchor={anchor}
      className="fill-current text-fg"
      fontSize={11}
    >
      {short(node.label, 18)}
    </text>
  );
}

export function RelationsCard({
  accountId,
  kind,
  id,
}: {
  accountId: string;
  kind: GraphKind;
  id: number | string;
}) {
  const t = useT();
  const router = useRouter();
  const [depth, setDepth] = useState<1 | 2>(1);
  const { data, isLoading, isError } = useDataGraph(accountId, kind, id, depth);
  const placed = useMemo(() => (data ? layout(data) : []), [data]);
  const at = useMemo(() => new Map(placed.map((n) => [n.id, n])), [placed]);
  const others = placed.filter((n) => n.level > 0);
  const groups = KIND_ORDER.map((k) => ({
    kind: k,
    nodes: others.filter((n) => n.kind === k),
  })).filter((g) => g.nodes.length > 0);

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle>{t("dataGraph.title")}</CardTitle>
        <SegmentedControl
          ariaLabel={t("dataGraph.depthLabel")}
          size="sm"
          value={depth}
          onValueChange={(v) => setDepth(v)}
          options={[
            { value: 1 as const, label: t("dataGraph.depth1") },
            { value: 2 as const, label: t("dataGraph.depth2") },
          ]}
        />
      </CardHeader>
      <CardContent className="space-y-4">
        <p className="text-sm text-fg-muted">{t("dataGraph.intro")}</p>
        {isLoading ? (
          <p className="text-sm text-fg-muted">{t("common.loading")}</p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-start"
            message={t("dataGraph.loadFailed")}
          />
        ) : others.length === 0 ? (
          <p className="text-sm text-fg-muted">{t("dataGraph.empty")}</p>
        ) : (
          <>
            <svg
              viewBox={`0 0 ${W} ${H}`}
              role="img"
              aria-label={t("dataGraph.graphLabel")}
              className="mx-auto h-auto w-full max-w-2xl"
            >
              {(data?.edges ?? []).map((e) => {
                const a = at.get(e.source);
                const b = at.get(e.target);
                if (!a || !b) return null;
                return (
                  <line
                    key={`${e.source}-${e.target}-${e.relation}`}
                    x1={a.x}
                    y1={a.y}
                    x2={b.x}
                    y2={b.y}
                    className="stroke-fg-muted"
                    strokeOpacity={a.level + b.level > 2 ? 0.25 : 0.45}
                    strokeWidth={1.2}
                  />
                );
              })}
              {placed.map((n) => {
                const href = hrefFor(accountId, n);
                const r = n.level === 0 ? 18 : n.level === 1 ? 11 : 7;
                return (
                  <g
                    key={n.id}
                    onClick={href ? () => router.push(href) : undefined}
                    className={href ? "cursor-pointer" : undefined}
                  >
                    <title>
                      {`${t(`dataGraph.kinds.${n.kind}`)}: ${n.label}${n.detail ? ` · ${n.detail}` : ""}`}
                    </title>
                    <circle cx={n.x} cy={n.y} r={r} fill={KIND_COLOR[n.kind]} />
                    {n.level < 2 ? <NodeLabel node={n} r={r} /> : null}
                  </g>
                );
              })}
            </svg>
            {data?.truncated ? (
              <p className="text-xs text-warning">{t("dataGraph.truncated")}</p>
            ) : null}
            <div className="grid gap-3 sm:grid-cols-2">
              {groups.map((g) => (
                <div key={g.kind}>
                  <p className="mb-1 flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-fg-muted">
                    <span
                      className="inline-block h-2.5 w-2.5 rounded-full"
                      style={{ background: KIND_COLOR[g.kind] }}
                      aria-hidden
                    />
                    {t(`dataGraph.kinds.${g.kind}`)} · {g.nodes.length}
                  </p>
                  <ul className="space-y-0.5 text-sm">
                    {g.nodes.map((n) => {
                      const href = hrefFor(accountId, n);
                      return (
                        <li key={n.id} className="truncate">
                          {href ? (
                            <Link href={href} className="text-fg hover:underline">
                              {n.label}
                            </Link>
                          ) : (
                            <span className="text-fg">{n.label}</span>
                          )}
                          {n.detail ? (
                            <span className="text-fg-muted"> · {n.detail}</span>
                          ) : null}
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ))}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
