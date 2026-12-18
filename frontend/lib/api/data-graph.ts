import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/** F12, the data graph: how things in the account are related. */
export type GraphKind =
  | "contact"
  | "conversation"
  | "product"
  | "campaign"
  | "ad"
  | "agent"
  | "opportunity"
  | "appointment"
  | "company"
  | "label"
  | "post";

export type GraphNode = {
  id: string;
  kind: GraphKind;
  ref: number | string;
  label: string;
  detail: string | null;
  display_id?: number;
  root?: boolean;
};

export type GraphEdge = { source: string; target: string; relation: string };

export type DataGraph = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
};

export function useDataGraph(
  accountId: string,
  kind: GraphKind,
  id: number | string,
  depth: 1 | 2,
) {
  return useQuery({
    queryKey: ["data-graph", accountId, kind, String(id), depth],
    queryFn: () =>
      apiFetch<DataGraph>(
        `/api/v1/accounts/${accountId}/data_graph/${kind}/${encodeURIComponent(String(id))}?depth=${depth}`,
      ),
  });
}
