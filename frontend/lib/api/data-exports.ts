import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/** ----------------------------------------------------------------------- */
/* Types — mirror app/domains/data_export/router.py (F19)                    */
/** ----------------------------------------------------------------------- */
export type DataExportStatus = "pending" | "processing" | "ready" | "failed" | "expired";

export type DataExport = {
  id: number;
  status: DataExportStatus;
  include_files: boolean;
  /** Why it failed: ``too_big``, ``stopped`` or ``failed``. */
  error: string | null;
  filename: string | null;
  size_bytes: number | null;
  /** Files the store could not hand over (listed in the ZIP's README). */
  missing_files: number;
  requested_by_id: number | null;
  requested_by_name: string | null;
  downloads: number;
  /** Ready and within its days: it can be downloaded. */
  available: boolean;
  /** Unix seconds. */
  created_at: number | null;
  started_at: number | null;
  finished_at: number | null;
  expires_at: number | null;
  last_downloaded_at: number | null;
};

export type DataExportIndex = {
  exports: DataExport[];
  kept_days: number;
  per_day: number;
};

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/data_exports`;
}

export function inProgress(item: Pick<DataExport, "status">): boolean {
  return item.status === "pending" || item.status === "processing";
}

/** The latest exports. While one is being prepared it asks again every few
 *  seconds, so the row turns into «Descargar» on its own. */
export function useDataExports(accountId: string, { enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: ["data-exports", accountId],
    queryFn: () => apiFetch<DataExportIndex>(base(accountId)),
    enabled,
    refetchInterval: (query) => (query.state.data?.exports.some(inProgress) ? 5_000 : false),
  });
}

function invalidate(qc: ReturnType<typeof useQueryClient>, accountId: string) {
  qc.invalidateQueries({ queryKey: ["data-exports", accountId] });
}

export function useRequestDataExport(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { include_files: boolean }) =>
      apiFetch<DataExport>(base(accountId), {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => invalidate(qc, accountId),
  });
}

export function useDeleteDataExport(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<DataExport>(`${base(accountId)}/${id}`, {
        method: "DELETE",
      }),
    onSuccess: () => invalidate(qc, accountId),
  });
}

/**
 * Same-origin BFF URL for the ZIP. Used as an ``<a href download>`` target
 * so the httpOnly auth cookie rides along (the proxy re-attaches devise
 * headers) and the browser streams it to disk.
 */
export function dataExportDownloadUrl(accountId: string, exportId: number): string {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";
  return `${apiBase}${base(accountId)}/${exportId}/download`;
}
