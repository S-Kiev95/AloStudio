"use client";

import { ErrorState } from "@/components/ui/error-state";
import { useKnowledgeBases, useKnowledgeDocuments } from "@/lib/api/knowledge";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { useT } from "@/lib/i18n/provider";

import { DocumentRow, UploadForm } from "./knowledge-settings-view";

/** The contact's card → «Documentos» (F19): this customer's own documents
 *  (their contract, their receipts), for the agents that talk with them. */
export function ContactDocumentsPanel({
  accountId,
  contactId,
  contactName,
}: {
  accountId: string;
  contactId: number;
  contactName: string;
}) {
  const t = useT();
  const isAdmin = useIsAccountAdmin(accountId);
  const docs = useKnowledgeDocuments(accountId, contactId);
  const bases = useKnowledgeBases(accountId);

  return (
    <div className="space-y-6">
      <p className="text-sm text-fg-muted">{t("knowledge.contactIntro")}</p>
      {docs.isLoading ? (
        <p className="text-sm text-fg-muted">{t("common.loading")}</p>
      ) : docs.isError ? (
        <ErrorState
          bare
          className="items-start"
          message={t("knowledge.loadFailed")}
        />
      ) : (docs.data ?? []).length === 0 ? (
        <p className="text-sm text-fg-muted">{t("knowledge.contactEmpty")}</p>
      ) : (
        <ul className="divide-y divide-glass">
          {(docs.data ?? []).map((doc) => (
            <DocumentRow key={doc.id} accountId={accountId} doc={doc} bases={bases.data ?? []} isAdmin={isAdmin} />
          ))}
        </ul>
      )}
      {isAdmin ? (
        <div className="border-t border-glass pt-4">
          <UploadForm accountId={accountId} contact={{ id: contactId, name: contactName }} />
        </div>
      ) : null}
    </div>
  );
}
