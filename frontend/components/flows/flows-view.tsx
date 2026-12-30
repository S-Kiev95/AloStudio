"use client";

import { Copy, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, type ReactNode, useState } from "react";

import { ChannelBadge } from "@/components/conversations/channel-badge";
import { PageHeader } from "@/components/shell/page-header";
import { Button, buttonVariants } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import {
  FLOW_NAME_MAX,
  type FlowSummary,
  flowInboxes,
  useCreateFlow,
  useDeleteFlow,
  useDuplicateFlow,
  useFlows,
  useSwitchFlow,
} from "@/lib/api/flows";
import { type Inbox, useInboxes } from "@/lib/api/inboxes";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

import { forbidden, pauseQuestion, refusalText, startText } from "./describe";
import { Field } from "./fields";
import { FlowStatusChip } from "./status-chip";

/** The account's flows: what starts each one, whether it is answering and
 *  how many times it did. */
export function FlowsView({ accountId }: { accountId: string }) {
  const t = useT();
  const flows = useFlows(accountId);
  const inboxes = useInboxes(accountId);
  const channels = flowInboxes(inboxes.data);
  const nowhere = inboxes.isSuccess && channels.length === 0;
  const [creating, setCreating] = useState(false);

  if (forbidden(flows.error)) {
    return (
      <div className="mx-auto max-w-3xl">
        <PageHeader title={t("flows.title")} description={t("flows.adminOnly")} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <PageHeader
        title={t("flows.title")}
        description={t("flows.intro")}
        className="sm:flex-nowrap"
        actions={
          creating || channels.length === 0 ? null : (
            <Button
              type="button"
              size="sm"
              className="whitespace-nowrap"
              onClick={() => setCreating(true)}
            >
              <Plus className="h-4 w-4" aria-hidden />
              {t("flows.new")}
            </Button>
          )
        }
      />

      {creating ? (
        <NewFlowForm
          accountId={accountId}
          channels={channels}
          onCancel={() => setCreating(false)}
        />
      ) : null}
      {nowhere ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-glass bg-surface p-4">
          <p className="text-sm text-fg">{t("flows.connectFirst")}</p>
          <Link
            href={`/accounts/${accountId}/settings/inboxes/new`}
            className={buttonVariants({ size: "sm" })}
          >
            {t("flows.connect")}
          </Link>
        </div>
      ) : null}

      {nowhere && flows.data?.length === 0 ? null : (
        <div className="overflow-hidden rounded-md border border-glass bg-surface">
          {flows.isPending ? (
            <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
          ) : flows.isError ? (
            <ErrorState
              bare
              className="items-center p-8 text-center"
              message={t("flows.listFailed")}
            />
          ) : flows.data.length === 0 ? (
            <p className="p-8 text-center text-sm text-fg-muted">{t("flows.empty")}</p>
          ) : (
            <ul className="divide-y divide-glass">
              {flows.data.map((flow) => (
                <FlowRow
                  key={flow.id}
                  accountId={accountId}
                  flow={flow}
                  inbox={inboxes.data?.find((inbox) => inbox.id === flow.inbox_id)}
                />
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

function NewFlowForm({
  accountId,
  channels,
  onCancel,
}: {
  accountId: string;
  channels: Inbox[];
  onCancel: () => void;
}) {
  const t = useT();
  const router = useRouter();
  const create = useCreateFlow(accountId);
  const [name, setName] = useState("");
  const [inboxId, setInboxId] = useState(channels[0]?.id ?? null);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    create.mutate(
      { name: name.trim(), inbox_id: inboxId },
      { onSuccess: ({ id }) => router.push(`/accounts/${accountId}/flows/${id}`) },
    );
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4 rounded-md border border-glass bg-surface p-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("flows.name")}>
          {(ids) => (
            <Input
              {...ids}
              autoFocus
              required
              maxLength={FLOW_NAME_MAX}
              value={name}
              placeholder={t("flows.namePlaceholder")}
              onChange={(e) => setName(e.target.value)}
            />
          )}
        </Field>
        <Field label={t("flows.channel")}>
          {(ids) => (
            <Select
              {...ids}
              value={inboxId ?? ""}
              onChange={(e) => setInboxId(Number(e.target.value))}
            >
              {channels.map((inbox) => (
                <option key={inbox.id} value={inbox.id}>
                  {inbox.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </div>
      {create.isError ? (
        <p role="alert" className="text-sm text-danger">
          {refusalText(t, create.error)}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          {t("actions.cancel")}
        </Button>
        <Button
          type="submit"
          size="sm"
          disabled={!name.trim()}
          loading={create.isPending || create.isSuccess}
        >
          {t("flows.create")}
        </Button>
      </div>
    </form>
  );
}

function FlowRow({
  accountId,
  flow,
  inbox,
}: {
  accountId: string;
  flow: FlowSummary;
  inbox: Inbox | undefined;
}) {
  const t = useT();
  const tag = useIntlTag();
  const confirm = useConfirm();
  const turn = useSwitchFlow(accountId);
  const duplicate = useDuplicateFlow(accountId);
  const remove = useDeleteFlow(accountId);
  const [error, setError] = useState<string | null>(null);
  const on = flow.status === "active";

  async function run(what: () => Promise<unknown>) {
    setError(null);
    try {
      await what();
    } catch (err) {
      setError(refusalText(t, err));
    }
  }

  async function onSwitch() {
    if (on && !(await confirm(pauseQuestion(t, flow.name)))) return;
    await run(() => turn.mutateAsync({ id: flow.id, on: !on }));
  }

  async function onDelete() {
    if (!(await confirm(t("flows.deleteConfirm", { name: flow.name })))) return;
    await run(() => remove.mutateAsync(flow.id));
  }

  return (
    <li className="flex flex-wrap items-center gap-x-1 pr-2 transition-colors hover:bg-hover-glass sm:flex-nowrap">
      <Link
        href={`/accounts/${accountId}/flows/${flow.id}`}
        className="min-w-0 flex-1 basis-full space-y-1 px-4 py-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring sm:basis-0"
      >
        <span className="flex items-center gap-2">
          <ChannelBadge channel={inbox?.channel_type} />
          <span className="truncate text-sm font-medium text-fg">{flow.name}</span>
          <FlowStatusChip status={flow.status} />
        </span>
        {flow.start ? (
          <span className="block truncate text-xs text-fg-muted">{startText(t, tag, flow.start)}</span>
        ) : null}
        <span className="block text-xs tabular-nums text-fg-muted">
          {countsText(t, flow)}
          {flow.changed && flow.status !== "draft" ? (
            <span className="text-warning"> · {t("flows.changed")}</span>
          ) : null}
        </span>
        {error ? (
          <span role="alert" className="block text-xs text-danger">
            {error}
          </span>
        ) : null}
      </Link>
      <span className="ml-auto flex items-center max-sm:pb-1">
        {flow.status === "draft" ? null : (
          <button
            type="button"
            role="switch"
            aria-checked={on}
            aria-label={`${t(on ? "flows.pause" : "flows.resume")}: ${flow.name}`}
            title={t(on ? "flows.pause" : "flows.resume")}
            onClick={() => void onSwitch()}
            disabled={turn.isPending}
            className={cn(
              "relative mx-1.5 h-6 w-10 shrink-0 rounded-pill border border-glass p-0.5 transition-colors after:absolute after:-inset-2.5 disabled:opacity-50",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
              on ? "bg-focused" : "bg-field",
            )}
          >
            <span
              className={cn(
                "block h-4 w-4 rounded-pill transition-transform",
                on ? "translate-x-4 bg-neon" : "translate-x-0 bg-fg-muted",
              )}
            />
          </button>
        )}
        <RowButton
          label={`${t("flows.duplicate")}: ${flow.name}`}
          title={t("flows.duplicate")}
          disabled={duplicate.isPending}
          onClick={() =>
            void run(() =>
              duplicate.mutateAsync({
                id: flow.id,
                name: t("flows.copyOf", { name: flow.name }).slice(0, FLOW_NAME_MAX),
              }),
            )
          }
        >
          <Copy className="h-4 w-4" aria-hidden />
        </RowButton>
        <RowButton
          label={`${t("flows.delete")}: ${flow.name}`}
          title={t("flows.delete")}
          className="hover:text-danger"
          disabled={remove.isPending}
          onClick={() => void onDelete()}
        >
          <Trash2 className="h-4 w-4" aria-hidden />
        </RowButton>
      </span>
    </li>
  );
}

function RowButton({
  label,
  title,
  className,
  children,
  ...props
}: {
  label: string;
  title: string;
  className?: string;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={title}
      className={cn(
        "inline-flex h-11 w-11 items-center justify-center rounded-md text-fg-muted hover:bg-surface-2 hover:text-fg disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}

function countsText(t: ReturnType<typeof useT>, { started, answered }: FlowSummary): string {
  if (started === 0) return t("flows.unused");
  const times = started === 1 ? t("flows.startedOne") : t("flows.started", { count: started });
  return answered > 0 ? `${times} · ${t("flows.answered", { count: answered })}` : times;
}
