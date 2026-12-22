"use client";

import { ArrowLeft, GitMerge, Mail, Phone } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ContactAppointmentsCard } from "@/components/agenda/contact-appointments-card";
import { ContactActivitiesCard } from "@/components/crm/contact-activities-card";
import { ContactCompanyCard } from "@/components/crm/contact-company-card";
import { ContactOriginCard } from "@/components/crm/contact-origin-card";
import { ContactOpportunitiesCard } from "@/components/crm/contact-opportunities-card";
import { ContactStatementCard } from "@/components/crm/contact-statement-card";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ContactDocumentsPanel } from "@/components/knowledge/contact-documents-panel";
import { ContactStage } from "@/components/lifecycle/contact-stage";
import { RelationsCard } from "@/components/data-graph/relations-card";
import {
  type ContactInput,
  useContact,
  useUpdateContact,
} from "@/lib/api/contacts";

import { ContactForm } from "./contact-form";
import { ContactPhoto } from "./contact-photo";
import { ContactableInboxesPanel } from "./contactable-inboxes-panel";
import { MergeDialog } from "./merge-dialog";
import { NotesPanel } from "./notes-panel";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

type Tab = "info" | "notes" | "documents" | "inboxes" | "relations";

const TABS: { value: Tab; label: MessageKey }[] = [
  { value: "info", label: "contacts.tabs.info" },
  { value: "notes", label: "contacts.tabs.notes" },
  { value: "documents", label: "contacts.tabs.documents" },
  { value: "inboxes", label: "contacts.tabs.inboxes" },
  { value: "relations", label: "contacts.tabs.relations" },
];

export function ContactDetailView({
  accountId,
  contactId,
}: {
  accountId: string;
  contactId: number;
}) {
  const t = useT();
  const router = useRouter();
  const { data: contact, isLoading, isError } = useContact(
    accountId,
    contactId,
  );
  const update = useUpdateContact(accountId);
  const [tab, setTab] = useState<Tab>("info");
  const [mergeOpen, setMergeOpen] = useState(false);

  async function handleUpdate(input: ContactInput) {
    await update.mutateAsync({ id: contactId, patch: input });
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Link
        href={`/accounts/${accountId}/contacts`}
        className="inline-flex items-center gap-1 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t("contacts.back")}
      </Link>

      {isLoading ? (
        <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
      ) : isError || !contact ? (
        <ErrorState
          bare
          className="items-center p-8 text-center"
          message={t("conversations.contact.loadFailed")}
        />
      ) : (
        <>
          <div className="flex items-center gap-3">
            <ContactPhoto
              accountId={accountId}
              contact={contact}
              name={contact.name?.trim() || contact.email?.trim() || contact.phone_number?.trim() || "?"}
            />
            <div className="min-w-0 flex-1">
              <h2 className="truncate text-xl font-medium text-fg">
                {contact.name?.trim() ||
                  contact.email?.trim() ||
                  contact.phone_number?.trim() ||
                  t("conversations.contact.fallbackName", { id: contact.id })}
              </h2>
              <p className="flex flex-wrap items-center gap-3 text-xs text-fg-muted">
                {contact.email ? (
                  <span className="flex items-center gap-1">
                    <Mail className="h-3 w-3" aria-hidden />
                    {contact.email}
                  </span>
                ) : null}
                {contact.phone_number ? (
                  <span className="flex items-center gap-1 font-numeric tabular-nums">
                    <Phone className="h-3 w-3" aria-hidden />
                    {contact.phone_number}
                  </span>
                ) : null}
                {contact.identifier ? `id ${contact.identifier}` : null}
              </p>
            </div>
            {contact.blocked ? (
              <span className="rounded-pill bg-danger/10 px-2 py-0.5 text-xs font-medium text-danger">
                {t("conversations.contact.blocked")}
              </span>
            ) : null}
            {contact.campaigns_opted_out_at != null ? (
              <span className="rounded-pill border border-glass px-2 py-0.5 text-xs font-medium text-fg-muted">
                {t("contacts.optedOutBadge")}
              </span>
            ) : null}
            <div className="w-56 shrink-0">
              <ContactStage accountId={accountId} contactId={contact.id} compact />
            </div>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setMergeOpen(true)}
            >
              <GitMerge className="h-4 w-4" aria-hidden />
              {t("contacts.merge")}
            </Button>
          </div>

          <MergeDialog
            accountId={accountId}
            base={contact}
            open={mergeOpen}
            onClose={() => setMergeOpen(false)}
            onMerged={() => {
              // Post-merge the base contact stays put — just bounce back
              // to the list since the form state is stale by then.
              router.push(`/accounts/${accountId}/contacts`);
            }}
          />

          <ContactCompanyCard accountId={accountId} contactId={contact.id} />

          <ContactOriginCard accountId={accountId} contact={contact} />

          <ContactOpportunitiesCard accountId={accountId} contact={contact} />

          <ContactStatementCard accountId={accountId} contact={contact} />

          <ContactActivitiesCard accountId={accountId} contact={contact} />

          <ContactAppointmentsCard accountId={accountId} contact={contact} />

          <Tabs value={tab} onValueChange={(v) => setTab(v as Tab)}>
            <TabsList>
              {TABS.map((tab) => (
                <TabsTrigger key={tab.value} value={tab.value}>
                  {t(tab.label)}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>

          {tab === "info" ? (
            <Card>
              <CardHeader>
                <CardTitle>{t("contacts.details")}</CardTitle>
              </CardHeader>
              <CardContent>
                <ContactForm
                  accountId={accountId}
                  initial={contact}
                  submitting={update.isPending}
                  onSubmit={handleUpdate}
                  onCancel={() =>
                    router.push(`/accounts/${accountId}/contacts`)
                  }
                />
              </CardContent>
            </Card>
          ) : tab === "notes" ? (
            <Card>
              <CardHeader>
                <CardTitle>{t("contacts.tabs.notes")}</CardTitle>
              </CardHeader>
              <CardContent>
                <NotesPanel accountId={accountId} contactId={contactId} />
              </CardContent>
            </Card>
          ) : tab === "documents" ? (
            <Card>
              <CardHeader>
                <CardTitle>{t("knowledge.contactTitle")}</CardTitle>
              </CardHeader>
              <CardContent>
                <ContactDocumentsPanel
                  accountId={accountId}
                  contactId={contactId}
                  contactName={contact.name ?? ""}
                />
              </CardContent>
            </Card>
          ) : tab === "relations" ? (
            <RelationsCard accountId={accountId} kind="contact" id={contactId} />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>{t("contacts.accessibleInboxes")}</CardTitle>
              </CardHeader>
              <CardContent>
                <ContactableInboxesPanel
                  accountId={accountId}
                  contactId={contactId}
                />
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
