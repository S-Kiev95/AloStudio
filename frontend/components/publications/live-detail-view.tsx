"use client";

import { ArrowLeft, ExternalLink, Eye, EyeOff } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { PageHeader } from "@/components/shell/page-header";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import {
  type LiveDetail,
  useDeleteLive,
  useEndLive,
  useLive,
  useLiveStreamKey,
  useSendLiveChat,
} from "@/lib/api/lives";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { parsePublicationError } from "@/lib/api/publications";
import { useT } from "@/lib/i18n/provider";

import { LiveForm } from "./live-form";
import { LiveStateBadge, useLiveDate } from "./lives-view";

const CHAT_TEXT_MAX = 200;

function CopyField({ label, value, secret }: { label: string; value: string; secret?: boolean }) {
  const t = useT();
  const [shown, setShown] = useState(!secret);
  const [copied, setCopied] = useState(false);
  return (
    <div className="space-y-1.5">
      <p className="text-xs text-fg-muted">{label}</p>
      <div className="flex items-center gap-2">
        <Input
          readOnly
          aria-label={label}
          type={shown ? "text" : "password"}
          autoComplete="off"
          value={value}
          className="min-w-0 flex-1 font-mono text-xs"
        />
        {secret ? (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            aria-label={shown ? t("lives.hideKey") : t("lives.showKey")}
            onClick={() => setShown((s) => !s)}
          >
            {shown ? (
              <EyeOff className="h-4 w-4" aria-hidden />
            ) : (
              <Eye className="h-4 w-4" aria-hidden />
            )}
          </Button>
        ) : null}
        <Button
          type="button"
          size="sm"
          variant="secondary"
          onClick={() =>
            void navigator.clipboard.writeText(value).then(
              () => setCopied(true),
              () => setShown(true),
            )
          }
        >
          {copied ? t("lives.copied") : t("lives.copy")}
        </Button>
      </div>
    </div>
  );
}

/** Where OBS sends the video: asked for on purpose, never loaded alone. */
function StreamKeyPanel({ accountId, live }: { accountId: string; live: LiveDetail }) {
  const t = useT();
  const key = useLiveStreamKey(accountId, live.id);
  return (
    <section
      aria-labelledby="live-obs-title"
      className="space-y-3 rounded-md border border-glass bg-surface p-5"
    >
      <h2 id="live-obs-title" className="text-base font-medium text-fg">
        {t("lives.obsTitle")}
      </h2>
      <p className="text-sm text-fg-muted">{t("lives.obsSteps")}</p>
      {key.data?.address && key.data.key ? (
        <>
          <CopyField label={t("lives.server")} value={key.data.address} />
          <CopyField label={t("lives.key")} value={key.data.key} secret />
          <p className="text-xs text-warning">{t("lives.keyWarning")}</p>
        </>
      ) : (
        <Button
          type="button"
          size="sm"
          variant="secondary"
          loading={key.isPending}
          onClick={() => key.mutate()}
        >
          {t("lives.showObs")}
        </Button>
      )}
      {key.error ? (
        <p role="alert" className="text-sm text-danger">
          {parsePublicationError(key.error).message}
        </p>
      ) : null}
      <p role="status" className={live.receiving ? "text-sm text-success" : "text-sm text-fg-muted"}>
        {live.receiving ? t("lives.receiving") : t("lives.notReceiving")}
      </p>
    </section>
  );
}

function ChatPanel({
  accountId,
  live,
  canWrite,
}: {
  accountId: string;
  live: LiveDetail;
  canWrite: boolean;
}) {
  const t = useT();
  const [text, setText] = useState("");
  const send = useSendLiveChat(accountId, live.id);
  const listRef = useRef<HTMLUListElement>(null);
  const atEnd = useRef(true);
  const { messages, open } = live.chat;
  const lastId = messages.at(-1)?.id;

  // Follow the chat, unless the person scrolled up to read.
  useEffect(() => {
    const list = listRef.current;
    if (list && atEnd.current) list.scrollTop = list.scrollHeight;
  }, [lastId]);

  return (
    <section
      aria-labelledby="live-chat-title"
      className="flex flex-col gap-3 rounded-md border border-glass bg-surface p-5"
    >
      <h2 id="live-chat-title" className="text-base font-medium text-fg">
        {t("lives.chat")}
      </h2>
      {messages.length === 0 ? (
        <p className="text-sm text-fg-muted">
          {live.state === "scheduled"
            ? t("lives.chatBefore")
            : open
              ? t("lives.chatEmpty")
              : t("lives.chatClosed")}
        </p>
      ) : (
        <ul
          ref={listRef}
          tabIndex={0}
          aria-label={t("lives.chat")}
          className="max-h-96 space-y-2 overflow-y-auto"
          onScroll={(e) => {
            const el = e.currentTarget;
            atEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
          }}
        >
          {messages.map((m) => (
            <li key={m.id} className="break-words text-sm text-fg">
              <span className={m.from_channel ? "font-medium text-lit" : "font-medium text-fg-muted"}>
                {m.author ?? "—"}
              </span>{" "}
              {m.text}
            </li>
          ))}
        </ul>
      )}
      {canWrite && open ? (
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (!text.trim()) return;
            send.mutate(text, { onSuccess: () => setText("") });
          }}
        >
          <Input
            value={text}
            maxLength={CHAT_TEXT_MAX}
            aria-label={t("lives.chatPlaceholder")}
            placeholder={t("lives.chatPlaceholder")}
            className="min-w-0 flex-1"
            onChange={(e) => setText(e.target.value)}
          />
          <Button type="submit" loading={send.isPending} disabled={!text.trim()}>
            {t("actions.send")}
          </Button>
        </form>
      ) : null}
      {send.error ? (
        <p role="alert" className="text-sm text-danger">
          {parsePublicationError(send.error).message}
        </p>
      ) : null}
    </section>
  );
}

/** One live: what OBS needs, its chat, and ending or deleting it. */
export function LiveDetailView({ accountId, liveId }: { accountId: string; liveId: number }) {
  const t = useT();
  const router = useRouter();
  const confirm = useConfirm();
  const date = useLiveDate();
  const isAdmin = useIsAccountAdmin(accountId);
  const [editing, setEditing] = useState(false);
  const query = useLive(accountId, liveId);
  const end = useEndLive(accountId, liveId);
  const remove = useDeleteLive(accountId, liveId);
  const list = `/accounts/${accountId}/publications/lives`;
  const live = query.data;

  if (!live) {
    return query.isError ? (
      <ErrorState
        message={t("lives.loadFailed")}
        onRetry={() => void query.refetch()}
        retrying={query.isFetching}
      />
    ) : (
      <p className="py-10 text-center text-sm text-fg-muted">{t("common.loading")}</p>
    );
  }

  const failure = end.error ?? remove.error;
  const pending = live.state === "scheduled" || live.state === "live";

  async function handleEnd() {
    if (await confirm(t("lives.endConfirm"))) end.mutate();
  }

  async function handleDelete() {
    const question =
      live?.state === "scheduled" ? t("lives.deleteConfirm") : t("lives.removeConfirm");
    if (await confirm(question)) remove.mutate(undefined, { onSuccess: () => router.push(list) });
  }

  return (
    <div className="space-y-4">
      <Link
        href={list}
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t("lives.pageTitle")}
      </Link>
      <PageHeader
        title={live.title}
        actions={
          isAdmin && !editing ? (
            <div className="flex flex-wrap gap-2">
              {live.state === "scheduled" ? (
                <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>
                  {t("actions.edit")}
                </Button>
              ) : null}
              {live.state === "live" ? (
                <Button size="sm" loading={end.isPending} onClick={() => void handleEnd()}>
                  {t("lives.end")}
                </Button>
              ) : (
                <Button
                  size="sm"
                  variant="ghost"
                  loading={remove.isPending}
                  onClick={() => void handleDelete()}
                >
                  {t("actions.delete")}
                </Button>
              )}
            </div>
          ) : null
        }
      />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-fg-muted">
        <LiveStateBadge state={live.state} />
        <span>{date(live.started_at ?? live.scheduled_for)}</span>
        <span>{t(`publications.youtube.privacy.${live.privacy_status}`)}</span>
        {live.state === "canceled" ? null : (
          <a
            href={live.permalink}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-lit underline"
          >
            {live.state === "ended" ? t("lives.watchRecording") : t("lives.watch")}
            <ExternalLink className="h-3.5 w-3.5" aria-hidden />
          </a>
        )}
      </div>

      {live.problem ? (
        <p role="status" className="text-sm text-warning">
          {live.problem}
        </p>
      ) : null}
      {failure ? (
        <p role="alert" className="text-sm text-danger">
          {parsePublicationError(failure).message}
        </p>
      ) : null}

      {editing && live.state === "scheduled" ? (
        <LiveForm
          accountId={accountId}
          channels={[]}
          live={live}
          onCancel={() => setEditing(false)}
          onDone={() => setEditing(false)}
        />
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
        {isAdmin && pending ? <StreamKeyPanel accountId={accountId} live={live} /> : null}
        {live.state === "canceled" ? (
          <p className="text-sm text-fg-muted">{t("lives.canceledHelp")}</p>
        ) : (
          <ChatPanel accountId={accountId} live={live} canWrite={isAdmin} />
        )}
      </div>
    </div>
  );
}
