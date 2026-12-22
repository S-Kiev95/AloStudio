"use client";

import { Network, Package, Pencil, Plus, Trash2, X } from "lucide-react";
import { useState } from "react";

import { MetaCatalogCard, useProductCatalogState } from "@/components/crm/meta-catalog-card";
import { RelationsCard } from "@/components/data-graph/relations-card";
import { PageHeader } from "@/components/shell/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import { SegmentedControl } from "@/components/ui/segmented-control";
import {
  type Product,
  type ProductInput,
  useCreateProduct,
  useDeleteProduct,
  useProducts,
  useUpdateProduct,
} from "@/lib/api/products";
import { useMetaCatalog } from "@/lib/api/crm";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { cn } from "@/lib/utils";

import { ProductForm } from "./product-form";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { useConfirm } from "@/components/ui/confirm-dialog";

const FILTERS: { value: "all" | "active" | "inactive"; label: MessageKey }[] = [
  { value: "all", label: "products.filters.all" },
  { value: "active", label: "products.filters.active" },
  { value: "inactive", label: "products.filters.inactive" },
];

export function ProductsView({ accountId }: { accountId: string }) {
  const t = useT();
  const [filter, setFilter] = useState<"all" | "active" | "inactive">("all");
  const [editing, setEditing] = useState<Product | null>(null);
  const [creating, setCreating] = useState(false);
  const [related, setRelated] = useState<Product | null>(null);

  const enabled =
    filter === "all" ? undefined : filter === "active" ? true : false;
  const { data, isLoading, isError } = useProducts(accountId, { enabled });
  const create = useCreateProduct(accountId);
  const update = useUpdateProduct(accountId);
  const isAdmin = useIsAccountAdmin(accountId);
  const catalog = useMetaCatalog(accountId);
  const catalogConnected = catalog.data?.connected ?? false;

  async function handleCreate(input: ProductInput) {
    await create.mutateAsync(input);
    setCreating(false);
  }

  async function handleUpdate(input: ProductInput) {
    if (!editing) return;
    await update.mutateAsync({ id: editing.id, patch: input });
    setEditing(null);
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title={t("products.title")}
        actions={
          !creating && !editing ? (
            <Button size="sm" onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" aria-hidden />
              {t("products.new")}
            </Button>
          ) : undefined
        }
      />

      {creating ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("products.new")}</CardTitle>
          </CardHeader>
          <CardContent>
            <ProductForm
              catalogConnected={catalogConnected}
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
            <CardTitle>{t("products.edit")}</CardTitle>
          </CardHeader>
          <CardContent>
            <ProductForm
              initial={editing}
              catalogConnected={catalogConnected}
              submitting={update.isPending}
              onSubmit={handleUpdate}
              onCancel={() => setEditing(null)}
            />
          </CardContent>
        </Card>
      ) : null}

      {related ? (
        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <p className="truncate text-sm font-medium text-fg">{related.name}</p>
            <button
              type="button"
              aria-label={t("actions.close")}
              title={t("actions.close")}
              onClick={() => setRelated(null)}
              className="rounded-md p-1.5 text-fg-muted hover:bg-hover-glass hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
            >
              <X className="h-4 w-4" aria-hidden />
            </button>
          </div>
          <RelationsCard key={related.id} accountId={accountId} kind="product" id={related.id} />
        </div>
      ) : null}

      {isAdmin && catalog.data ? (
        <MetaCatalogCard accountId={accountId} catalog={catalog.data} />
      ) : null}

      <SegmentedControl
        ariaLabel={t("products.filterLabel")}
        size="sm"
        value={filter}
        onValueChange={setFilter}
        options={FILTERS.map((o) => ({ ...o, label: t(o.label) }))}
      />

      <div className="overflow-hidden rounded-md border border-glass bg-surface">
        {isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("products.loadFailed")}
          />
        ) : (data?.length ?? 0) === 0 ? (
          <p className="p-8 text-center text-sm text-fg-muted">
            {t("products.empty")}
          </p>
        ) : (
          <ul className="divide-y divide-glass">
            {data?.map((p) => (
              <ProductRow
                key={p.id}
                accountId={accountId}
                product={p}
                inCatalog={catalogConnected}
                onEdit={() => {
                  setCreating(false);
                  setEditing(p);
                }}
                onRelations={() => setRelated(p)}
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function ProductRow({
  accountId,
  product,
  inCatalog,
  onEdit,
  onRelations,
}: {
  accountId: string;
  product: Product;
  inCatalog: boolean;
  onEdit: () => void;
  onRelations: () => void;
}) {
  const confirm = useConfirm();
  const t = useT();
  const catalogState = useProductCatalogState();
  const state = inCatalog ? catalogState(product) : null;
  const del = useDeleteProduct(accountId);
  const [error, setError] = useState<string | null>(null);

  async function onDelete() {
    if (!(await confirm(t("products.deleteConfirm", { name: product.name })))) return;
    setError(null);
    try {
      await del.mutateAsync(product.id);
    } catch (e) {
      setError((e as { message?: string })?.message ?? t("actions.deleteFailed"));
    }
  }

  const priceLabel =
    product.price != null
      ? `${product.price}${product.currency ? ` ${product.currency}` : ""}`
      : "—";

  return (
    <li className="flex items-center gap-3 px-4 py-3 transition-colors hover:bg-hover-glass">
      <div className="grid h-12 w-12 shrink-0 place-items-center overflow-hidden rounded-md border border-glass bg-surface-2 text-fg-muted">
        {product.image_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={product.image_url}
            alt=""
            loading="lazy"
            className="h-full w-full object-cover"
          />
        ) : (
          <Package className="h-5 w-5" aria-hidden />
        )}
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium text-fg">{product.name}</p>
        <p className="font-numeric text-xs tabular-nums text-fg-muted">
          {priceLabel}
          {product.sku ? ` · SKU ${product.sku}` : ""}
        </p>
        {state ? (
          <p
            title={state.detail}
            className={cn(
              "truncate text-xs",
              state.tone === "ok" ? "text-success" : state.tone === "warn" ? "text-warning" : "text-fg-muted",
            )}
          >
            {state.label}
            {state.detail ? `: ${state.detail}` : ""}
          </p>
        ) : null}
        {error ? (
          <p role="alert" className="text-xs text-danger">
            {error}
          </p>
        ) : null}
      </div>
      <span
        className={cn(
          "rounded-pill px-2 py-0.5 text-xs font-medium",
          product.enabled
            ? "bg-success/10 text-success"
            : "bg-surface-2 text-fg-muted",
        )}
      >
        {product.enabled ? t("products.active") : t("products.inactive")}
      </span>
      <button
        type="button"
        aria-label={t("products.relations")}
        title={t("products.relations")}
        onClick={onRelations}
        className="rounded-md p-1.5 text-fg-muted hover:bg-hover-glass hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
      >
        <Network className="h-4 w-4" aria-hidden />
      </button>
      <button
        type="button"
        aria-label={t("actions.edit")}
        title={t("actions.edit")}
        onClick={onEdit}
        className="rounded-md p-1.5 text-fg-muted hover:bg-hover-glass hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
      >
        <Pencil className="h-4 w-4" aria-hidden />
      </button>
      <button
        type="button"
        aria-label={t("actions.delete")}
        title={t("actions.delete")}
        onClick={onDelete}
        disabled={del.isPending}
        className="rounded-md p-1.5 text-fg-muted hover:bg-hover-glass hover:text-danger disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
      >
        <Trash2 className="h-4 w-4" aria-hidden />
      </button>
    </li>
  );
}
