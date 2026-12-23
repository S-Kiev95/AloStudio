"use client";

import {
  BookOpen,
  FileAudio,
  History,
  FileImage,
  FileText,
  FileVideo,
  Plus,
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
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAgents } from "@/lib/api/account";
import {
  KNOWLEDGE_ACCEPT,
  type KnowledgeBase,
  type KnowledgeBaseInput,
  type KnowledgeDocument,
  type KnowledgeQueryRow,
  type KnowledgeResult,
  type KnowledgeSearchAs,
  type KnowledgeStatus,
  useCreateKnowledgeBase,
  useDeleteKnowledge,
  useDeleteKnowledgeBase,
  useKnowledgeBases,
  useKnowledgeDocuments,
  useKnowledgeQueries,
  useKnowledgeSearch,
  useKnowledgeText,
  useKnowledgeUsage,
  knowledgeMaxBytes,
  useReprocessKnowledge,
  useUpdateKnowledge,
  useUpdateKnowledgeBase,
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
  audienceOf,
  audiencePayload,
  audienceProblem,
  hasBaseAudience,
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
 *  AI agents, in bases for different audiences, who may use each one, and
 *  a search to check it. */
export function KnowledgeSettingsView({ accountId }: { accountId: string }) {
  const t = useT();
  const isAdmin = useIsAccountAdmin(accountId);
  const docs = useKnowledgeDocuments(accountId);
  const bases = useKnowledgeBases(accountId);
  const [picked, setPicked] = useState<number | null>(null);
  const list = bases.data ?? [];
  // The picked base, or the first (also once the picked one is deleted).
  const current = list.find((b) => b.id === picked) ?? list[0] ?? null;
  const all = docs.data ?? [];
  const shown = current ? all.filter((d) => d.base_id === current.id) : all;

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
        <CardContent className="space-y-6">
          <BasesPanel
            accountId={accountId}
            isAdmin={isAdmin}
            bases={list}
            docs={all}
            current={current}
            onPick={setPicked}
          />
          {isAdmin && !bases.isLoading ? (
            // A new form for each base picked, but not when the first upload
            // makes «General»: it still says it was uploaded.
            <UploadForm key={picked ?? "first"} accountId={accountId} baseId={current?.id ?? null} />
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            {current ? t("knowledge.documentsOf", { name: current.name }) : t("knowledge.documents")}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {docs.isLoading ? (
            <p className="text-sm text-fg-muted">{t("common.loading")}</p>
          ) : docs.isError ? (
            <ErrorState
              bare
              className="items-start"
              message={t("knowledge.loadFailed")}
            />
          ) : (
            <>
              <KnowledgeFolder accountId={accountId} docs={shown} base={current} isAdmin={isAdmin} />
              {shown.length === 0 ? (
                <p className="mt-4 text-sm text-fg-muted">{t("knowledge.empty")}</p>
              ) : (
                <ul className="mt-4 divide-y divide-glass">
                  {shown.map((doc) => (
                    <DocumentRow key={doc.id} accountId={accountId} doc={doc} bases={list} isAdmin={isAdmin} />
                  ))}
                </ul>
              )}
            </>
          )}
        </CardContent>
      </Card>

      <SearchCard accountId={accountId} isAdmin={isAdmin} bases={list} />
    </div>
  );
}

/** The bases as chips: the picked one shows its documents and is where
 *  uploads go. An administrator makes, edits and deletes them. */
function BasesPanel({
  accountId,
  isAdmin,
  bases,
  docs,
  current,
  onPick,
}: {
  accountId: string;
  isAdmin: boolean;
  bases: KnowledgeBase[];
  docs: KnowledgeDocument[];
  current: KnowledgeBase | null;
  onPick: (id: number | null) => void;
}) {
  const t = useT();
  const confirm = useConfirm();
  const remove = useDeleteKnowledgeBase(accountId);
  const [form, setForm] = useState<"new" | "edit" | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const inBase = (id: number) => docs.filter((d) => d.base_id === id);
  const mine = current ? inBase(current.id) : [];
  const others = current ? mine.filter((d) => !hasBaseAudience(d, current)).length : 0;

  function open(next: "new" | "edit" | null) {
    setForm(next);
    setProblem(null);
  }

  async function destroy(base: KnowledgeBase) {
    const n = inBase(base.id).length;
    const ok = await confirm({
      message:
        n > 0
          ? t("knowledge.deleteBaseConfirm", { name: base.name, n })
          : t("knowledge.deleteBaseEmptyConfirm", { name: base.name }),
      destructive: true,
      confirmLabel: t("knowledge.deleteBase"),
    });
    if (!ok) return;
    try {
      await remove.mutateAsync(base.id);
      setProblem(null);
      onPick(null);
    } catch (err) {
      setProblem(errorMessage(err, t("knowledge.saveFailed")));
    }
  }

  return (
    <section className="space-y-3" aria-labelledby="kb-bases-title">
      <div className="space-y-1">
        <h3 id="kb-bases-title" className="text-sm font-medium text-fg">
          {t("knowledge.bases")}
        </h3>
        <p className="text-xs text-fg-muted">{t("knowledge.basesHint")}</p>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {bases.map((b) => {
          const on = current?.id === b.id;
          return (
            <button
              key={b.id}
              type="button"
              aria-pressed={on}
              onClick={() => {
                onPick(b.id);
                open(null);
              }}
              className={cn(
                "rounded-pill border px-3 py-1 text-sm transition-colors",
                on
                  ? "border-neon bg-focused font-medium text-lit"
                  : "border-glass bg-field text-fg-muted hover:bg-hover-glass",
              )}
            >
              {b.name} <span className="text-xs opacity-70">{inBase(b.id).length}</span>
            </button>
          );
        })}
        {isAdmin && form !== "new" ? (
          <Button size="sm" variant="ghost" onClick={() => open("new")}>
            <Plus className="h-4 w-4" aria-hidden />
            {t("knowledge.newBase")}
          </Button>
        ) : null}
      </div>
      {bases.length === 0 ? <p className="text-xs text-fg-muted">{t("knowledge.basesEmpty")}</p> : null}

      {form === "new" ? (
        <BaseForm
          accountId={accountId}
          onDone={(saved) => {
            open(null);
            if (saved) onPick(saved.id);
          }}
        />
      ) : current && form === "edit" ? (
        <BaseForm accountId={accountId} base={current} documents={mine.length} onDone={() => open(null)} />
      ) : current ? (
        <div className="flex flex-wrap items-start justify-between gap-3 rounded-md border border-glass bg-surface-2/40 p-3">
          <div className="min-w-0 space-y-1">
            <AudienceSummary accountId={accountId} audience={current} />
            <p className="text-xs text-fg-muted">{t("knowledge.baseHint")}</p>
            {others > 0 ? <p className="text-xs text-warning">{t("knowledge.baseMixed", { n: others })}</p> : null}
          </div>
          {isAdmin ? (
            <div className="flex flex-wrap gap-1">
              <Button size="sm" variant="ghost" onClick={() => open("edit")}>
                {t("knowledge.editBase")}
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => void destroy(current)}
                aria-label={t("knowledge.deleteBaseNamed", { name: current.name })}
                title={t("knowledge.deleteBase")}
              >
                <Trash2 className="h-4 w-4" aria-hidden />
              </Button>
            </div>
          ) : null}
        </div>
      ) : null}
      {problem ? (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      ) : null}
    </section>
  );
}

/** Make a base, or rename one and change who its documents are for. */
function BaseForm({
  accountId,
  base,
  documents = 0,
  onDone,
}: {
  accountId: string;
  base?: KnowledgeBase;
  documents?: number;
  onDone: (saved: KnowledgeBase | null) => void;
}) {
  const t = useT();
  const create = useCreateKnowledgeBase(accountId);
  const update = useUpdateKnowledgeBase(accountId);
  const [name, setName] = useState(base?.name ?? "");
  const [audience, setAudience] = useState<AudienceValue>(base ? audienceOf(base) : EMPTY_AUDIENCE);
  const [problem, setProblem] = useState<string | null>(null);
  const idPrefix = base ? `kb-base-${base.id}` : "kb-base-new";

  async function save() {
    if (!name.trim()) return setProblem(t("knowledge.needBaseName"));
    const missing = audienceProblem(audience);
    if (missing) return setProblem(t(missing as MessageKey));
    const { team, user_ids, team_ids } = audiencePayload(audience);
    const input: KnowledgeBaseInput = {
      name: name.trim(),
      customers: audience.customers === "all" ? "all" : "none",
      team,
      user_ids,
      team_ids,
    };
    try {
      onDone(base ? await update.mutateAsync({ id: base.id, ...input }) : await create.mutateAsync(input));
    } catch (err) {
      setProblem(errorMessage(err, t("knowledge.saveFailed")));
    }
  }

  return (
    <div className="space-y-3 rounded-md border border-glass bg-surface-2/40 p-3">
      <div className="space-y-1.5 md:max-w-sm">
        <Label htmlFor={`${idPrefix}-name`}>{t("knowledge.baseName")}</Label>
        <Input
          id={`${idPrefix}-name`}
          value={name}
          maxLength={120}
          placeholder={t("knowledge.baseNamePlaceholder")}
          onChange={(e) => setName(e.target.value)}
        />
      </div>
      <AudienceFields
        accountId={accountId}
        idPrefix={idPrefix}
        value={audience}
        onChange={setAudience}
        allowContact={false}
      />
      <p className="text-xs text-fg-muted">
        {base ? t("knowledge.baseAppliesTo", { n: documents }) : t("knowledge.baseHint")}
      </p>
      {problem ? (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button size="sm" variant="ghost" onClick={() => onDone(null)}>
          {t("knowledge.cancel")}
        </Button>
        <Button size="sm" onClick={() => void save()} loading={create.isPending || update.isPending}>
          {base ? t("knowledge.save") : t("knowledge.createBase")}
        </Button>
      </div>
    </div>
  );
}

/** Whether a dragged file's name is one the knowledge base takes. */
function accepted(filename: string): boolean {
  const name = filename.toLowerCase();
  return KNOWLEDGE_ACCEPT.split(",").some((ext) => name.endsWith(ext));
}

/** A base's name on the folder's tab, short enough to fit. */
function tabName(name: string): string {
  return name.length > 24 ? `${name.slice(0, 23)}…` : name;
}

/** The base's newest documents as pages in a folder: an admin drags a page
 *  out to delete it (after a confirmation) and drops files on it to upload
 *  them into the base, with its audience. */
function KnowledgeFolder({
  accountId,
  docs,
  base,
  isAdmin,
}: {
  accountId: string;
  docs: KnowledgeDocument[];
  base: KnowledgeBase | null;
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
        await upload.mutateAsync({
          file,
          title: "",
          base_id: base?.id ?? null,
          ...audiencePayload(base ? audienceOf(base) : EMPTY_AUDIENCE),
        });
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
          label={base ? tabName(base.name) : t("knowledge.folderLabel")}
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

/** The upload form. In Ajustes it uploads into the base shown (`baseId`;
 *  null when there is none yet: the first upload makes «General»). On a
 *  contact's card (`contact`) the document is that customer's, the base is
 *  chosen when there are several, and only the team part of who sees it. */
export function UploadForm({
  accountId,
  contact,
  baseId,
}: {
  accountId: string;
  contact?: PickedContact;
  baseId?: number | null;
}) {
  const bases = useKnowledgeBases(accountId);
  // Who sees it starts as its base's, so the form waits for the bases.
  if (bases.isLoading) return null;
  return <UploadFields accountId={accountId} contact={contact} baseId={baseId} bases={bases.data ?? []} />;
}

function UploadFields({
  accountId,
  contact,
  baseId,
  bases,
}: {
  accountId: string;
  contact?: PickedContact;
  baseId?: number | null;
  bases: KnowledgeBase[];
}) {
  const t = useT();
  const upload = useUploadKnowledge(accountId);
  const fileRef = useRef<HTMLInputElement>(null);
  const choosing = baseId === undefined;
  // On a contact's card the base is chosen here; on the settings page it is
  // the one picked above (also «General» once the first upload made it).
  const [chosen, setChosen] = useState<number | null>(bases[0]?.id ?? null);
  const target = choosing ? chosen : (baseId ?? null);
  const targetBase = bases.find((b) => b.id === target) ?? null;
  function audienceFor(id: number | null): AudienceValue {
    const found = bases.find((b) => b.id === id);
    const from = found ? audienceOf(found) : EMPTY_AUDIENCE;
    return contact ? { ...from, customers: "contact", contact } : from;
  }
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [audience, setAudience] = useState<AudienceValue>(() => audienceFor(target));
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
      await upload.mutateAsync({ file, title: title.trim(), base_id: target, ...audiencePayload(audience) });
      setDone(true);
      setFile(null);
      setTitle("");
      setAudience(audienceFor(target));
      if (fileRef.current) fileRef.current.value = "";
    } catch (err) {
      setProblem(errorMessage(err, t("knowledge.saveFailed")));
    }
  }

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-medium text-fg">
        {!choosing && targetBase ? t("knowledge.uploadTo", { name: targetBase.name }) : t("knowledge.uploadTitle")}
      </h3>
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
      {choosing && bases.length > 1 ? (
        <div className="space-y-1.5 md:max-w-xs">
          <Label htmlFor="kb-new-base">{t("knowledge.base")}</Label>
          <Select
            id="kb-new-base"
            value={String(target ?? "")}
            onChange={(e) => {
              const id = Number(e.target.value);
              setChosen(id);
              setAudience(audienceFor(id));
            }}
          >
            {bases.map((b) => (
              <option key={b.id} value={String(b.id)}>
                {b.name}
              </option>
            ))}
          </Select>
        </div>
      ) : null}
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

/** Who a document or a base is for. */
type Audience = Pick<KnowledgeDocument, "customers" | "team" | "user_ids" | "team_ids"> & {
  contact_id?: number | null;
  contact_name?: string | null;
};

function AudienceSummary({ accountId, audience: doc }: { accountId: string; audience: Audience }) {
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
  bases = [],
  isAdmin,
}: {
  accountId: string;
  doc: KnowledgeDocument;
  /** For moving it to another base; none: it stays. */
  bases?: KnowledgeBase[];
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
  const [moveTo, setMoveTo] = useState(doc.base_id);
  const [problem, setProblem] = useState<string | null>(null);
  const text = useKnowledgeText(accountId, showText ? doc.id : null);
  const status = STATUS[doc.status];

  /** Another base: it takes that base's audience (one customer's document
   *  stays theirs), which can still be changed before saving. */
  function pickBase(id: number) {
    setMoveTo(id);
    const target = bases.find((b) => b.id === id);
    if (!target || !editing) return;
    const from = audienceOf(target);
    setEditing(editing.customers === "contact" ? { ...from, customers: "contact", contact: editing.contact } : from);
  }

  function startEditing() {
    setProblem(null);
    setMoveTo(doc.base_id);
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
      await update.mutateAsync({
        id: doc.id,
        ...(moveTo !== doc.base_id ? { base_id: moveTo } : {}),
        ...audiencePayload(editing),
      });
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
          <AudienceSummary accountId={accountId} audience={doc} />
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
          {bases.length > 1 ? (
            <div className="space-y-1.5 md:max-w-xs">
              <Label htmlFor={`kb-${doc.id}-base`}>{t("knowledge.base")}</Label>
              <Select id={`kb-${doc.id}-base`} value={String(moveTo)} onChange={(e) => pickBase(Number(e.target.value))}>
                {bases.map((b) => (
                  <option key={b.id} value={String(b.id)}>
                    {b.name}
                  </option>
                ))}
              </Select>
              <p className="text-xs text-fg-muted">{t("knowledge.moveHint")}</p>
            </div>
          ) : null}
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
        <ErrorState
          bare
          className="items-start"
          message={t("knowledge.queriesFailed")}
        />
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

function SearchCard({
  accountId,
  isAdmin,
  bases,
}: {
  accountId: string;
  isAdmin: boolean;
  bases: KnowledgeBase[];
}) {
  const t = useT();
  const agents = useAgents(accountId);
  const search = useKnowledgeSearch(accountId);
  const [q, setQ] = useState("");
  const [baseId, setBaseId] = useState("");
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
      setResults(await search.mutateAsync({ q: q.trim(), as, baseId: baseId ? Number(baseId) : null }));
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
          {bases.length > 1 ? (
            <div className="space-y-1.5 md:w-52">
              <Label htmlFor="kb-search-base">{t("knowledge.base")}</Label>
              <Select id="kb-search-base" value={baseId} onChange={(e) => setBaseId(e.target.value)}>
                <option value="">{t("knowledge.allBases")}</option>
                {bases.map((b) => (
                  <option key={b.id} value={String(b.id)}>
                    {b.name}
                  </option>
                ))}
              </Select>
            </div>
          ) : null}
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
                    {bases.length > 1 && !baseId && r.base_id !== undefined ? (
                      <span className="font-normal text-fg-muted">
                        {" "}
                        · {bases.find((b) => b.id === r.base_id)?.name ?? ""}
                      </span>
                    ) : null}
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
