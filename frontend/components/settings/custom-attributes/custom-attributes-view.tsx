"use client";

import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import { SegmentedControl } from "@/components/ui/segmented-control";
import {
  ATTRIBUTE_DISPLAY_TYPES,
  type AttributeModel,
  type CustomAttribute,
  type CustomAttributeInput,
  useCreateCustomAttribute,
  useCustomAttributes,
  useDeleteCustomAttribute,
  useUpdateCustomAttribute,
} from "@/lib/api/custom-attributes";
import { cn } from "@/lib/utils";

import { CustomAttributeForm } from "./custom-attribute-form";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { useConfirm } from "@/components/ui/confirm-dialog";

const MODEL_FILTERS: { value: AttributeModel | undefined; label: MessageKey }[] = [
  { value: undefined, label: "helpCenter.filters.all" },
  { value: "conversation_attribute", label: "conversations.tabs.conversations" },
  { value: "contact_attribute", label: "conversations.reports.contacts" },
];

const TYPE_LABEL: Record<string, MessageKey> = Object.fromEntries(
  ATTRIBUTE_DISPLAY_TYPES.map((dt) => [dt.value, dt.label]),
);

export function CustomAttributesView({ accountId }: { accountId: string }) {
  const t = useT();
  const [model, setModel] = useState<AttributeModel | undefined>(undefined);
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<CustomAttribute | null>(null);

  const { data, isLoading, isError } = useCustomAttributes(accountId, model);
  const create = useCreateCustomAttribute(accountId);
  const update = useUpdateCustomAttribute(accountId);

  async function handleCreate(input: CustomAttributeInput) {
    await create.mutateAsync(input);
    setCreating(false);
  }

  async function handleUpdate(input: CustomAttributeInput) {
    if (!editing) return;
    await update.mutateAsync({ id: editing.id, patch: input });
    setEditing(null);
  }

  return (
    <div className="max-w-3xl space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-medium text-fg">
          {t("settings.items.custom_attributes")}
        </h2>
        {!creating && !editing ? (
          <Button size="sm" onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" aria-hidden />
            {t("settingsAttrs.new")}
          </Button>
        ) : null}
      </div>

      {creating ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("settingsAttrs.new")}</CardTitle>
          </CardHeader>
          <CardContent>
            <CustomAttributeForm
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
            <CardTitle>{t("settingsAttrs.edit")}</CardTitle>
          </CardHeader>
          <CardContent>
            <CustomAttributeForm
              initial={editing}
              submitting={update.isPending}
              onSubmit={handleUpdate}
              onCancel={() => setEditing(null)}
            />
          </CardContent>
        </Card>
      ) : null}

      <SegmentedControl
        size="sm"
        ariaLabel={t("settingsAttrs.model")}
        value={model}
        onValueChange={setModel}
        options={MODEL_FILTERS.map((o) => ({ ...o, label: t(o.label) }))}
      />

      <div className="glass-card overflow-hidden rounded-md">
        {isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("settingsAttrs.loadFailed")}
          />
        ) : (data?.length ?? 0) === 0 ? (
          <p className="p-8 text-center text-sm text-fg-muted">
            {t("settingsAttrs.empty")}
          </p>
        ) : (
          <ul className="divide-y divide-glass">
            {data?.map((a) => (
              <AttrRow
                key={a.id}
                accountId={accountId}
                attribute={a}
                onEdit={() => {
                  setCreating(false);
                  setEditing(a);
                }}
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function AttrRow({
  accountId,
  attribute,
  onEdit,
}: {
  accountId: string;
  attribute: CustomAttribute;
  onEdit: () => void;
}) {
  const confirm = useConfirm();
  const t = useT();
  const del = useDeleteCustomAttribute(accountId);
  const [error, setError] = useState<string | null>(null);

  async function onDelete() {
    if (!(await confirm(t("settingsAttrs.deleteConfirm", { name: attribute.attribute_display_name }))))
      return;
    setError(null);
    try {
      await del.mutateAsync(attribute.id);
    } catch (e) {
      setError((e as { message?: string })?.message ?? t("actions.deleteFailed"));
    }
  }

  return (
    <li className="flex items-center gap-3 px-4 py-3 transition-colors hover:bg-hover-glass">
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium text-fg">
          {attribute.attribute_display_name}
        </p>
        <p className="text-xs text-fg-muted">
          <code>{attribute.attribute_key}</code> ·{" "}
          {TYPE_LABEL[attribute.attribute_display_type]
            ? t(TYPE_LABEL[attribute.attribute_display_type])
            : attribute.attribute_display_type}
          {attribute.attribute_description
            ? ` · ${attribute.attribute_description}`
            : ""}
        </p>
        {error ? (
          <p role="alert" className="text-xs text-danger">
            {error}
          </p>
        ) : null}
      </div>
      <span
        className={cn(
          "rounded-sm px-2 py-0.5 text-xs font-medium",
          attribute.attribute_model === "conversation_attribute"
            ? "bg-focused text-lit"
            : "bg-surface-2 text-fg-muted",
        )}
      >
        {attribute.attribute_model === "conversation_attribute"
          ? t("conversations.tabs.conversations")
          : t("conversations.reports.contacts")}
      </span>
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
