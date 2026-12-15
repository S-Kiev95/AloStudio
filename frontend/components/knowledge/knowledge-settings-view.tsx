"use client";

import {
  BookOpen,
  FileAudio,
  History,
  FileImage,
  FileText,
  FileVideo,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  Users,
} from "lucide-react";
import { type DragEvent, useEffect, useRef, useState } from "react";

import { ContactPicker, type PickedContact } from "@/components/crm/contact-picker";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAgents } from "@/lib/api/account";
import {
  KNOWLEDGE_ACCEPT,
  type KnowledgeDocument,
  type KnowledgeQueryRow,
  type KnowledgeResult,
  type KnowledgeSearchAs,
  type KnowledgeStatus,
  useDeleteKnowledge,
  useKnowledgeDocuments,
  useKnowledgeQueries,
  useKnowledgeSearch,
  useKnowledgeText,
  useKnowledgeUsage,
  knowledgeMaxBytes,
  useReprocessKnowledge,
  useUpdateKnowledge,
  useUploadKnowledge,
} from "@/lib/api/knowledge";
import { formatBytes } from "@/lib/api/media";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { useTeams } from "@/lib/api/teams";
import { INTL_TAGS } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

import {
  AudienceFields,
  type AudienceValue,
  EMPTY_AUDIENCE,
  audiencePayload,
  audienceProblem,
} from "./audience-fields";
import { FOLDER_MAX_PAGES, type FolderPage, PaperFolder } from "./paper-folder";

const STATUS: Record<KnowledgeStatus, { key: MessageKey; tone: string }> = {
  pending: { key: "knowledge.status.pending", tone: "text-fg-muted border-glass" },
  processing: { key: "knowledge.status.processing", tone: "text-info border-info/40" },
  ready: { key: "knowledge.status.ready", tone: "text-success border-success/40" },
  failed: { key: "knowledge.status.failed", tone: "text-danger border-danger/40" },
};

function errorMessage(err: unknown, fallback: string): string {
  const message = (err as { message?: unknown })?.message;
  return typeof message === "string" && message.trim() ? message : fallback;
}

/** Ajustes → Base de conocimiento (F19): each account's documents for its
 *  AI agents, who may use each one, and a search to check it. */
export function KnowledgeSettingsView({ accountId }: { accountId: string }) {
  const t = useT();
  const isAdmin = useIsAccountAdmin(accountId);
  const docs = useKnowledgeDocuments(accountId);

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <BookOpen className="h-4 w-4 text-fg-muted" aria-hidden />
            {t("knowledge.title")}
          </CardTitle>
          <p className="mt-1 text-sm text-fg-muted">{t("knowledge.intro")}</p>
          <UsageLine accountId={accountId} />
        </CardHeader>
        {isAdmin ? (
          <CardContent>
            <UploadForm accountId={accountId} />
          </CardContent>
        ) : null}
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{t("knowledge.documents")}</CardTitle>
        </CardHeader>
        <CardContent>
          {docs.isLoading ? (
            <p className="text-sm text-fg-muted">{t("common.loading")}</p>
          ) : docs.isError ? (
            <p role="alert" className="text-sm text-danger">
              {t("knowledge.loadFailed")}
            </p>
          ) : (
            <>
              <KnowledgeFolder accountId={accountId} docs={docs.data ?? []} isAdmin={isAdmin} />
              {(docs.data ?? []).length === 0 ? (
                <p className="mt-4 text-sm text-fg-muted">{t("knowledge.empty")}</p>
              ) : (
                <ul className="mt-4 divide-y divide-glass">
                  {(docs.data ?? []).map((doc) => (
                    <DocumentRow key={doc.id} accountId={accountId} doc={doc} isAdmin={isAdmin} />
                  ))}
                </ul>
              )}
            </>
          )}
        </CardContent>
      </Card>

      <SearchCard accountId={accountId} isAdmin={isAdmin} />
    </div>
  );
}

/** Whether a dragged file's name is one the knowledge base takes. */
function accepted(filename: string): boolean {
  const name = filename.toLowerCase();
  return KNOWLEDGE_ACCEPT.split(",").some((ext) => name.endsWith(ext));
}

/** The newest documents as pages in a folder: an admin drags a page out to
 *  delete it (after a confirmation) and drops files on it to upload them,
 *  for the whole team and no customers, like the form's defaults. */
function KnowledgeFolder({
  accountId,
  docs,
  isAdmin,
}: {
  accountId: string;
  docs: KnowledgeDocument[];
  isAdmin: boolean;
}) {
  const t = useT();
  const confirm = useConfirm();
  const remove = useDeleteKnowledge(accountId);
  const upload = useUploadKnowledge(accountId);
  const deskRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState(1);
  const [over, setOver] = useState(false);
  const [pending, setPending] = useState<{ key: string; title: string }[]>([]);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    const desk = deskRef.current;
    if (!desk || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) =>
      setSize(Math.min(1.2, Math.max(0.7, entry.contentRect.width / 600))),
    );
    observer.observe(desk);
    return () => observer.disconnect();
  }, []);

  const shown = docs.slice(0, Math.max(0, FOLDER_MAX_PAGES - pending.length));
  const pages: FolderPage[] = [
    ...shown.map((doc) => ({
      key: `doc-${doc.id}`,
      title: doc.title,
      description: `${doc.filename.split(".").pop()?.toUpperCase() ?? ""} · ${formatBytes(doc.size_bytes)}`,
      busy: doc.status === "pending" || doc.status === "processing",
    })),
    // New files go last so they drop in behind the others, sticking out on top.
    ...pending.map((p) => ({ key: p.key, title: p.title, description: t("knowledge.folderUploading"), busy: true })),
  ];

  async function takeOut(page: FolderPage): Promise<boolean> {
    const doc = shown.find((d) => `doc-${d.id}` === page.key);
    if (!doc) return false;
    const ok = await confirm({
      message: t("knowledge.deleteConfirm", { title: doc.title }),
      destructive: true,
      confirmLabel: t("knowledge.delete"),
    });
    if (!ok) return false;
    try {
      await remove.mutateAsync(doc.id);
      setProblem(null);
      return true;
    } catch (err) {
      setProblem(errorMessage(err, t("knowledge.saveFailed")));
      return false;
    }
  }

  async function add(files: File[]) {
    setProblem(null);
    for (const file of files) {
      if (!accepted(file.name)) {
        setProblem(t("knowledge.folderNotAccepted", { name: file.name }));
        continue;
      }
      const limit = knowledgeMaxBytes(file.name);
      if (file.size > limit) {
        setProblem(t("knowledge.tooBig", { mb: limit / (1024 * 1024) }));
        continue;
      }
      const key = `new-${file.name}-${Date.now()}`;
      setPending((list) => [...list, { key, title: file.name }]);
      try {
        await upload.mutateAsync({ file, title: "", ...audiencePayload(EMPTY_AUDIENCE) });
      } catch (err) {
        setProblem(errorMessage(err, t("knowledge.saveFailed")));
      } finally {
        setPending((list) => list.filter((p) => p.key !== key));
      }
    }
  }

  const hasFiles = (e: DragEvent) => isAdmin && Array.from(e.dataTransfer.types).includes("Files");

  return (
    <div className="space-y-2">
      <div
        ref={deskRef}
        data-over={over ? "" : undefined}
        className="knowledge-desk relative flex items-end justify-center overflow-hidden rounded-md border border-dashed border-glass transition-colors"
        style={{ height: 410 * size, paddingBottom: 24 * size }}
        onDragEnter={(e) => {
          if (!hasFiles(e)) return;
          e.preventDefault();
          setOver(true);
        }}
        onDragOver={(e) => {
          if (!hasFiles(e)) return;
          e.preventDefault();
          e.dataTransfer.dropEffect = "copy";
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false);
        }}
        onDrop={(e) => {
          if (!hasFiles(e)) return;
          e.preventDefault();
          setOver(false);
          void add(Array.from(e.dataTransfer.files));
        }}
      >
        <PaperFolder
          pages={pages}
          label={t("knowledge.folderLabel")}
          folderLabel={t("knowledge.folderAria")}
          color="#3d6bff"
          size={size}
          draggable={isAdmin}
          receiving={over}
          onItemOut={takeOut}
        />
      </div>
      <p className="text-xs text-fg-muted">
        {isAdmin ? t("knowledge.folderHint") : t("knowledge.folderHintReadOnly")}
        {docs.length > shown.length ? ` ${t("knowledge.folderMore", { n: docs.length - shown.length })}` : ""}
      </p>
      {problem ? (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      ) : null}
    </div>
  );
}

/** What the account uses of the knowledge base, against the plan's caps
 *  when it has them. */
function UsageLine({ accountId }: { accountId: string }) {
  const t = useT();
  const usage = useKnowledgeUsage(accountId);
  if (!usage.data) return null;
  const { documents, bytes, minutes, limits } = usage.data;
  const mb = Math.ceil(bytes / (1024 * 1024));
  const parts = [
    limits.documents === null
      ? t("knowledge.usageDocuments", { n: documents })
      : t("knowledge.usageDocumentsOf", { n: documents, max: limits.documents }),
    limits.mb === null ? t("knowledge.usageMb", { n: mb }) : t("knowledge.usageMbOf", { n: mb, max: limits.mb }),
    limits.minutes === 0
      ? t("knowledge.usageNoMedia")
      : limits.minutes === null
        ? t("knowledge.usageMinutes", { n: minutes })
        : t("knowledge.usageMinutesOf", { n: minutes, max: limits.minutes }),
  ];
  const full =
    (limits.documents !== null && documents >= limits.documents) ||
    (limits.mb !== null && bytes >= limits.mb * 1024 * 1024) ||
    (limits.minutes !== null && limits.minutes > 0 && minutes >= limits.minutes);
  return (
    <p className={cn("mt-2 text-xs", full ? "text-warning" : "text-fg-muted")} aria-label={t("knowledge.usage")}>
      {parts.join(" · ")}
    </p>
  );
}

/** The upload form; on a contact's card (`contact`) the document is that
 *  customer's and only the team part is chosen. */
export function UploadForm({ accountId, contact }: { accountId: string; contact?: PickedContact }) {
  const t = useT();
  const upload = useUploadKnowledge(accountId);
  const fileRef = useRef<HTMLInputElement>(null);
  const initial: AudienceValue = contact ? { ...EMPTY_AUDIENCE, customers: "contact", contact } : EMPTY_AUDIENCE;
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [audience, setAudience] = useState<AudienceValue>(initial);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit() {
    setDone(false);
    if (!file) return setProblem(t("knowledge.needFile"));
    const limit = knowledgeMaxBytes(file.name);
    if (file.size > limit) return setProblem(t("knowledge.tooBig", { mb: limit / (1024 * 1024) }));
    const missing = audienceProblem(audience);
    if (missing) return setProblem(t(missing as MessageKey));
    setProblem(null);
    try {
      await upload.mutateAsync({ file, title: title.trim(), ...audiencePayload(audience) });
      setDone(true);
      setFile(null);
      setTitle("");
      setAudience(initial);
      if (fileRef.current) fileRef.current.value = "";
    } catch (err) {
      setProblem(errorMessage(err, t("knowledge.saveFailed")));
    }
  }

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-medium text-fg">{t("knowledge.uploadTitle")}</h3>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="kb-file">{t("knowledge.file")}</Label>
          <input
            ref={fileRef}
            id="kb-file"
            type="file"
            accept={KNOWLEDGE_ACCEPT}
            onChange={(e) => {
              setDone(false);
              setFile(e.target.files?.[0] ?? null);
            }}
            className="block w-full text-sm text-fg file:mr-3 file:rounded-control file:border file:border-glass file:bg-surface-2 file:px-3 file:py-1.5 file:text-sm file:text-fg hover:file:bg-hover-glass"
          />
          <p className="text-xs text-fg-muted">{t("knowledge.fileHint")}</p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="kb-title">{t("knowledge.docTitle")}</Label>
          <Input
            id="kb-title"
            value={title}
            maxLength={255}
            placeholder={t("knowledge.docTitlePlaceholder")}
            onChange={(e) => setTitle(e.target.value)}
          />
        </div>
      </div>
      <AudienceFields
        accountId={accountId}
        idPrefix="kb-new"
        value={audience}
        onChange={setAudience}
        lockCustomer={contact !== undefined}
      />
      {problem ? (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      ) : null}
      {done ? (
        <p role="status" className="text-sm text-success">
          {t("knowledge.uploaded")}
        </p>
      ) : null}
      <div className="flex justify-end">
        <Button onClick={() => void submit()} loading={upload.isPending}>
          <Upload className="h-4 w-4" aria-hidden />
          {t("knowledge.upload")}
        </Button>
      </div>
    </div>
  );
}

function AudienceSummary({ accountId, doc }: { accountId: string; doc: KnowledgeDocument }) {
  const t = useT();
  const agents = useAgents(accountId);
  const teams = useTeams(accountId);
  const customers =
    doc.customers === "all"
      ? t("knowledge.summaryCustomersAll")
      : doc.customers === "contact"
        ? t("knowledge.summaryCustomersContact", {
            name: doc.contact_name || t("conversations.contact.fallbackName", { id: doc.contact_id ?? 0 }),
          })
        : t("knowledge.summaryCustomersNone");
  let team = t("knowledge.summaryTeamAll");
  if (doc.team === "admins") team = t("knowledge.summaryTeamAdmins");
  if (doc.team === "some") {
    const names = [
      ...doc.team_ids.map((id) => teams.data?.find((x) => x.id === id)?.name),
      ...doc.user_ids.map((id) => {
        const agent = agents.data?.find((x) => x.id === id);
        return agent ? agent.available_name || agent.name : undefined;
      }),
    ].filter(Boolean);
    team = t("knowledge.summaryTeamSome", { names: names.join(", ") || "—" });
  }
  return (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-fg-muted">
      <span className="inline-flex items-center gap-1">
        <Users className="h-3 w-3" aria-hidden />
        {customers}
      </span>
      <span>{team}</span>
    </p>
  );
}

/** The kind of file at a glance: a recording, a picture or a document. */
function DocIcon({ filename }: { filename: string }) {
  const name = filename.toLowerCase();
  const Icon = /\.(mp3|m4a|wav|ogg|oga|opus|aac|flac)$/.test(name)
    ? FileAudio
    : /\.(mp4|mov|m4v|webm|mkv|avi)$/.test(name)
      ? FileVideo
      : /\.(png|jpe?g|webp|tiff?|bmp)$/.test(name)
        ? FileImage
        : FileText;
  return <Icon className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />;
}

export function DocumentRow({
  accountId,
  doc,
  isAdmin,
}: {
  accountId: string;
  doc: KnowledgeDocument;
  isAdmin: boolean;
}) {
  const t = useT();
  const confirm = useConfirm();
  const update = useUpdateKnowledge(accountId);
  const remove = useDeleteKnowledge(accountId);
  const reprocess = useReprocessKnowledge(accountId);
  const [showText, setShowText] = useState(false);
  const [showQueries, setShowQueries] = useState(false);
  const [editing, setEditing] = useState<AudienceValue | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const text = useKnowledgeText(accountId, showText ? doc.id : null);
  const status = STATUS[doc.status];

  function startEditing() {
    setProblem(null);
    setEditing({
      customers: doc.customers,
      contact:
        doc.contact_id !== null ? ({ id: doc.contact_id, name: doc.contact_name } as PickedContact) : null,
      team: doc.team,
      userIds: doc.user_ids,
      teamIds: doc.team_ids,
    });
  }

  async function save() {
    if (!editing) return;
    const missing = audienceProblem(editing);
    if (missing) return setProblem(t(missing as MessageKey));
    try {
      await update.mutateAsync({ id: doc.id, ...audiencePayload(editing) });
      setEditing(null);
      setProblem(null);
    } catch (err) {
      setProblem(errorMessage(err, t("knowledge.saveFailed")));
    }
  }

  async function destroy() {
    if (
      !(await confirm({
        message: t("knowledge.deleteConfirm", { title: doc.title }),
        destructive: true,
        confirmLabel: t("knowledge.delete"),
      }))
    ) {
      return;
    }
    remove.mutate(doc.id);
  }

  return (
    <li className="space-y-2 py-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-fg">
            <DocIcon filename={doc.filename} />
            <span className="truncate">{doc.title}</span>
            <span className={cn("rounded-pill border px-2 py-0.5 text-[11px] font-medium", status.tone)}>
              {t(status.key)}
            </span>
          </p>
          <p className="text-xs text-fg-muted">
            {doc.filename} · {formatBytes(doc.size_bytes)}
            {doc.duration_seconds
              ? ` · ${t("knowledge.minutes", { n: Math.max(1, Math.round(doc.duration_seconds / 60)) })}`
              : ""}
            {doc.status === "ready" ? ` · ${t("knowledge.pieces", { n: doc.chunks_count })}` : ""}
          </p>
          <AudienceSummary accountId={accountId} doc={doc} />
          {doc.status === "failed" && doc.error ? (
            <p role="alert" className="text-xs text-danger">
              {doc.error}
            </p>
          ) : null}
          {doc.status === "ready" && doc.error ? <p className="text-xs text-warning">{doc.error}</p> : null}
        </div>
        <div className="flex flex-wrap gap-1">
          {doc.status === "ready" ? (
            <Button size="sm" variant="ghost" onClick={() => setShowText((v) => !v)} aria-expanded={showText}>
              {showText ? t("knowledge.hideText") : t("knowledge.showText")}
            </Button>
          ) : null}
          {isAdmin ? (
            <>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setShowQueries((v) => !v)}
                aria-expanded={showQueries}
                aria-label={t("knowledge.queries")}
                title={t("knowledge.queries")}
              >
                <History className="h-4 w-4" aria-hidden />
              </Button>
              <Button size="sm" variant="ghost" onClick={startEditing}>
                {t("knowledge.editAudience")}
              </Button>
              {doc.status === "ready" || doc.status === "failed" ? (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => reprocess.mutate(doc.id)}
                  aria-label={t("knowledge.reprocess")}
                  title={t("knowledge.reprocess")}
                >
                  <RefreshCw className="h-4 w-4" aria-hidden />
                </Button>
              ) : null}
              <Button
                size="sm"
                variant="ghost"
                onClick={() => void destroy()}
                aria-label={t("knowledge.deleteNamed", { title: doc.title })}
                title={t("knowledge.delete")}
              >
                <Trash2 className="h-4 w-4" aria-hidden />
              </Button>
            </>
          ) : null}
        </div>
      </div>

      {editing ? (
        <div className="space-y-3 rounded-md border border-glass bg-surface-2/40 p-3">
          <AudienceFields
            accountId={accountId}
            idPrefix={`kb-${doc.id}`}
            value={editing}
            onChange={setEditing}
          />
          {problem ? (
            <p role="alert" className="text-sm text-danger">
              {problem}
            </p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>
              {t("knowledge.cancel")}
            </Button>
            <Button size="sm" onClick={() => void save()} loading={update.isPending}>
              {t("knowledge.save")}
            </Button>
          </div>
        </div>
      ) : null}

      {showQueries ? <QueriesList accountId={accountId} documentId={doc.id} /> : null}

      {showText ? (
        <div className="max-h-80 space-y-3 overflow-y-auto rounded-md border border-glass bg-surface-2/40 p-3 text-sm">
          {text.isLoading ? (
            <p className="text-fg-muted">{t("knowledge.textLoading")}</p>
          ) : (
            (text.data ?? []).map((piece) => (
              <div key={piece.position} className="space-y-1">
                {piece.source ? (
                  <p className="text-[11px] font-medium uppercase tracking-wide text-fg-muted">
                    {piece.source}
                  </p>
                ) : null}
                <p className="whitespace-pre-wrap text-fg">{piece.content}</p>
              </div>
            ))
          )}
        </div>
      ) : null}
    </li>
  );
}

/** Who searched what and got this document: the latest ones. */
function QueriesList({ accountId, documentId }: { accountId: string; documentId: number }) {
  const t = useT();
  const locale = useLocale();
  const agents = useAgents(accountId);
  const queries = useKnowledgeQueries(accountId, documentId);

  function who(q: KnowledgeQueryRow): string {
    const parts: string[] = [t(`knowledge.via.${q.via}` as MessageKey)];
    if (q.user_id !== null) {
      const agent = agents.data?.find((x) => x.id === q.user_id);
      if (agent) parts.push(agent.available_name || agent.name);
    }
    if (q.contact_id !== null) {
      parts.push(
        t("knowledge.forContact", {
          name: q.contact_name || t("conversations.contact.fallbackName", { id: q.contact_id }),
        }),
      );
    }
    return parts.join(" · ");
  }

  return (
    <div className="space-y-2 rounded-md border border-glass bg-surface-2/40 p-3 text-sm">
      <p className="text-xs text-fg-muted">{t("knowledge.queriesHint")}</p>
      {queries.isLoading ? (
        <p className="text-fg-muted">{t("common.loading")}</p>
      ) : queries.isError ? (
        <p role="alert" className="text-danger">
          {t("knowledge.queriesFailed")}
        </p>
      ) : (queries.data ?? []).length === 0 ? (
        <p className="text-fg-muted">{t("knowledge.queriesEmpty")}</p>
      ) : (
        <ul className="max-h-64 space-y-2 overflow-y-auto" aria-label={t("knowledge.queries")}>
          {(queries.data ?? []).map((q) => (
            <li key={q.id} className="space-y-0.5">
              <p className="text-fg">«{q.query}»</p>
              <p className="text-xs text-fg-muted">
                {who(q)}
                {q.created_at
                  ? ` · ${new Date(q.created_at * 1000).toLocaleString(INTL_TAGS[locale], {
                      dateStyle: "short",
                      timeStyle: "short",
                    })}`
                  : ""}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

type AsKind = KnowledgeSearchAs["kind"];

function SearchCard({ accountId, isAdmin }: { accountId: string; isAdmin: boolean }) {
  const t = useT();
  const agents = useAgents(accountId);
  const search = useKnowledgeSearch(accountId);
  const [q, setQ] = useState("");
  const [kind, setKind] = useState<AsKind>("me");
  const [userId, setUserId] = useState("");
  const [contact, setContact] = useState<PickedContact | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [results, setResults] = useState<KnowledgeResult[] | null>(null);

  async function run() {
    if (!q.trim()) return;
    let as: KnowledgeSearchAs = { kind: "me" };
    if (kind === "user") {
      if (!userId) return setProblem(t("knowledge.pickUser"));
      as = { kind: "user", userId: Number(userId) };
    } else if (kind === "contact") {
      if (!contact) return setProblem(t("knowledge.needContact"));
      as = { kind: "contact", contactId: contact.id };
    } else if (kind === "anyCustomer") {
      as = { kind: "anyCustomer" };
    }
    setProblem(null);
    try {
      setResults(await search.mutateAsync({ q: q.trim(), as }));
    } catch (err) {
      setResults(null);
      setProblem(errorMessage(err, t("knowledge.saveFailed")));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Search className="h-4 w-4 text-fg-muted" aria-hidden />
          {t("knowledge.searchTitle")}
        </CardTitle>
        <p className="mt-1 text-sm text-fg-muted">{t("knowledge.searchHint")}</p>
      </CardHeader>
      <CardContent className="space-y-3">
        <form
          className="flex flex-col gap-2 md:flex-row md:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            void run();
          }}
        >
          <div className="min-w-0 flex-1 space-y-1.5">
            <Label htmlFor="kb-q">{t("knowledge.question")}</Label>
            <Input
              id="kb-q"
              value={q}
              maxLength={300}
              placeholder={t("knowledge.searchPlaceholder")}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          {isAdmin ? (
            <div className="space-y-1.5 md:w-52">
              <Label htmlFor="kb-as">{t("knowledge.searchAs")}</Label>
              <Select id="kb-as" value={kind} onChange={(e) => setKind(e.target.value as AsKind)}>
                <option value="me">{t("knowledge.asMe")}</option>
                <option value="user">{t("knowledge.asUser")}</option>
                <option value="contact">{t("knowledge.asContact")}</option>
                <option value="anyCustomer">{t("knowledge.asAnyCustomer")}</option>
              </Select>
            </div>
          ) : null}
          <Button type="submit" loading={search.isPending} disabled={!q.trim()}>
            {t("knowledge.search")}
          </Button>
        </form>
        {isAdmin && kind === "user" ? (
          <div className="space-y-1.5 md:w-72">
            <Label htmlFor="kb-as-user">{t("knowledge.asUser")}</Label>
            <Select id="kb-as-user" value={userId} onChange={(e) => setUserId(e.target.value)}>
              <option value="">{t("knowledge.pickUser")}</option>
              {(agents.data ?? []).map((agent) => (
                <option key={agent.id} value={String(agent.id)}>
                  {agent.available_name || agent.name}
                </option>
              ))}
            </Select>
          </div>
        ) : null}
        {isAdmin && kind === "contact" ? (
          <ContactPicker
            accountId={accountId}
            inputId="kb-as-contact"
            value={contact}
            onChange={setContact}
            pickLabel={t("knowledge.pickContact")}
          />
        ) : null}
        {problem ? (
          <p role="alert" className="text-sm text-danger">
            {problem}
          </p>
        ) : null}
        {results !== null ? (
          results.length === 0 ? (
            <p role="status" className="text-sm text-fg-muted">
              {t("knowledge.noResults")}
            </p>
          ) : (
            <ol className="space-y-2" aria-label={t("knowledge.results")}>
              {results.map((r, i) => (
                <li key={`${r.document_id}-${i}`} className="rounded-md border border-glass bg-surface-2/40 p-3">
                  <p className="text-sm font-medium text-fg">
                    {r.title}
                    {r.source ? <span className="font-normal text-fg-muted"> · {r.source}</span> : null}
                  </p>
                  <p className="mt-1 line-clamp-4 text-sm text-fg-muted">{r.content}</p>
                </li>
              ))}
            </ol>
          )
        ) : null}
      </CardContent>
    </Card>
  );
}
