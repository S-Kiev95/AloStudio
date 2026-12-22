"use client";

import { Pencil, Plus, Search, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import {
  type CannedResponse,
  type CannedResponseInput,
  useCannedResponses,
  useCreateCannedResponse,
  useDeleteCannedResponse,
  useUpdateCannedResponse,
} from "@/lib/api/canned-responses";

import { CannedResponseForm } from "./canned-response-form";
import { useT } from "@/lib/i18n/provider";
import { useConfirm } from "@/components/ui/confirm-dialog";

export function CannedResponsesView({ accountId }: { accountId: string }) {
  const t = useT();
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  useEffect(() => {
    const id = setTimeout(() => setDebouncedSearch(search.trim()), 300);
    return () => clearTimeout(id);
  }, [search]);

  const { data, isLoading, isError } = useCannedResponses(
    accountId,
    debouncedSearch || undefined,
  );
  const create = useCreateCannedResponse(accountId);
  const update = useUpdateCannedResponse(accountId);

  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<CannedResponse | null>(null);

  async function handleCreate(input: CannedResponseInput) {
    await create.mutateAsync(input);
    setCreating(false);
  }

  async function handleUpdate(input: CannedResponseInput) {
    if (!editing) return;
    await update.mutateAsync({ id: editing.id, patch: input });
    setEditing(null);
  }

  return (
    <div className="max-w-3xl space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-medium text-fg">{t("settings.items.canned_responses")}</h2>
        {!creating && !editing ? (
          <Button size="sm" onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" aria-hidden />
            {t("settingsCanned.new")}
          </Button>
        ) : null}
      </div>

      <div className="relative">
        <Search
          className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted"
          aria-hidden
        />
        <input
          type="search"
          aria-label={t("settingsCanned.search")}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder={t("settingsCanned.searchPlaceholder")}
          className="glass-field h-11 w-full rounded-control border border-glass bg-field pl-9 pr-9 text-sm text-fg placeholder:text-fg-muted"
        />
        {search ? (
          <button
            type="button"
            aria-label={t("conversations.list.clearSearch")}
            onClick={() => setSearch("")}
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        ) : null}
      </div>

      {creating ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("settingsCanned.new")}</CardTitle>
          </CardHeader>
          <CardContent>
            <CannedResponseForm
              submitting={create.isPending}
              onSubmit={handleCreate}
              onCancel={() => setCreating(false)}
            />
          </CardContent>
        </Card>
      ) : null}

      {editing ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("settingsCanned.edit")}</CardTitle>
          </CardHeader>
          <CardContent>
            <CannedResponseForm
              initial={editing}
              submitting={update.isPending}
              onSubmit={handleUpdate}
              onCancel={() => setEditing(null)}
            />
          </CardContent>
        </Card>
      ) : null}

      <div className="glass-card overflow-hidden rounded-md">
        {isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("settingsCanned.loadFailed")}
          />
        ) : (data?.length ?? 0) === 0 ? (
          <p className="p-8 text-center text-sm text-fg-muted">
            {debouncedSearch
              ? t("settingsCanned.noneFound")
              : t("settingsCanned.empty")}
          </p>
        ) : (
          <ul className="divide-y divide-glass">
            {data?.map((cr) => (
              <CannedRow
                key={cr.id}
                accountId={accountId}
                canned={cr}
                onEdit={() => {
                  setCreating(false);
                  setEditing(cr);
                }}
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function CannedRow({
  accountId,
  canned,
  onEdit,
}: {
  accountId: string;
  canned: CannedResponse;
  onEdit: () => void;
}) {
  const confirm = useConfirm();
  const t = useT();
  const del = useDeleteCannedResponse(accountId);
  const [error, setError] = useState<string | null>(null);

  async function onDelete() {
    if (!(await confirm(t("settingsCanned.deleteConfirm", { code: canned.short_code })))) return;
    setError(null);
    try {
      await del.mutateAsync(canned.id);
    } catch (e) {
      setError((e as { message?: string })?.message ?? t("actions.deleteFailed"));
    }
  }

  return (
    <li className="flex items-center gap-3 px-4 py-3 transition-colors hover:bg-hover-glass">
      <code className="shrink-0 rounded-sm bg-focused px-1.5 py-0.5 text-xs font-medium text-lit">
        /{canned.short_code}
      </code>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm text-fg">{canned.content}</p>
        {error ? (
          <p role="alert" className="text-xs text-danger">
            {error}
          </p>
        ) : null}
      </div>
      <button
        type="button"
        aria-label={t("actions.edit")}
        title={t("actions.edit")}
        onClick={onEdit}
        className="inline-flex h-11 w-11 items-center justify-center rounded-md text-fg-muted hover:bg-surface-2 hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Pencil className="h-4 w-4" aria-hidden />
      </button>
      <button
        type="button"
        aria-label={t("actions.delete")}
        title={t("actions.delete")}
        onClick={onDelete}
        disabled={del.isPending}
        className="inline-flex h-11 w-11 items-center justify-center rounded-md text-fg-muted hover:bg-surface-2 hover:text-danger disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Trash2 className="h-4 w-4" aria-hidden />
      </button>
    </li>
  );
}
