"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import { openBillingPortal, useBillingStatus } from "@/lib/api/billing";
import { usePublicInstallation } from "@/lib/api/installation";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { INTL_TAGS } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";

import { PlanPicker } from "./plan-picker";

/**
 * F2 multitenant: an account without an active or trialing plan sees
 * "Elegí un plan" instead of the page (the API answers it 402 anyway).
 * Ajustes → Facturación stays reachable, to pay or check the state, and
 * Ajustes → Exportar datos (F19), to take the account's data anyway.
 * Does nothing on a single-tenant install (CTC, Enterprise).
 */
export function SubscriptionGate({
  accountId,
  children,
}: {
  accountId: string;
  children: ReactNode;
}) {
  const t = useT();
  const pathname = usePathname() ?? "";
  const installation = usePublicInstallation();
  const multitenant = Boolean(installation.data?.multitenant);
  // Back from paying: Polar's webhook may land a few seconds later.
  const paid = Boolean(useSearchParams()?.get("checkout_id"));
  const status = useBillingStatus(accountId, { enabled: multitenant, untilPaid: paid });

  const open = ["billing", "data_export"].map((s) => `/accounts/${accountId}/settings/${s}`);
  if (open.some((href) => pathname === href || pathname.startsWith(`${href}/`))) {
    return <>{children}</>;
  }
  // Until we know, show nothing: the page would fire requests that a
  // multitenant account without a plan answers 402.
  if (installation.isLoading || (multitenant && status.isLoading)) {
    return <p className="text-sm text-fg-muted">{t("common.loading")}</p>;
  }
  if (!multitenant || !status.data || status.data.has_access) {
    const until = multitenant ? status.data?.access_until : null;
    return (
      <>
        {until ? <PastDueBanner accountId={accountId} until={until} /> : null}
        {children}
      </>
    );
  }
  if (status.data.status === "past_due") return <PastDueBlocked accountId={accountId} />;
  if (paid) return <Confirming accountId={accountId} />;
  return <ChoosePlan accountId={accountId} />;
}

/** Not the plans again: choosing one now would charge a second time. */
function Confirming({ accountId }: { accountId: string }) {
  const t = useT();
  return (
    <div className="mx-auto max-w-xl space-y-2">
      <p role="status" className="text-fg">
        {t("billing.confirming")}
      </p>
      <Link
        href={`/accounts/${accountId}/settings/billing`}
        className="text-sm text-lit underline-offset-2 hover:underline"
      >
        {t("billing.title")}
      </Link>
    </div>
  );
}

/** A renewal charge failed: the account stays open for a few days while
 *  Polar retries; the admin updates the card in Polar's portal. */
function PastDueBanner({ accountId, until }: { accountId: string; until: number }) {
  const t = useT();
  const locale = useLocale();
  const isAdmin = useIsAccountAdmin(accountId);
  const [opening, setOpening] = useState(false);
  const date = new Date(until * 1000).toLocaleDateString(INTL_TAGS[locale], {
    day: "numeric",
    month: "long",
  });

  return (
    <div
      role="alert"
      className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-control border border-warning bg-surface-2 px-4 py-3 text-sm text-fg"
    >
      <span>{t(isAdmin ? "billing.pastDue.admin" : "billing.pastDue.agent", { date })}</span>
      {isAdmin ? (
        <Button
          type="button"
          size="sm"
          loading={opening}
          onClick={() => {
            setOpening(true);
            void openBillingPortal(accountId).catch(() => setOpening(false));
          }}
        >
          {t("billing.pastDue.update")}
        </Button>
      ) : null}
    </div>
  );
}

/** The grace ran out while Polar still retries the renewal: paying it (the
 *  card in Polar's portal) opens the account again; a new plan would be a
 *  second subscription, so the plans are not offered. */
function PastDueBlocked({ accountId }: { accountId: string }) {
  const t = useT();
  const isAdmin = useIsAccountAdmin(accountId);
  const [opening, setOpening] = useState(false);

  return (
    <div className="mx-auto max-w-xl space-y-4">
      <div className="space-y-1">
        <h2 className="text-xl font-medium text-fg">{t("billing.pastDue.blockedTitle")}</h2>
        <p className="text-sm text-fg-muted">
          {t(isAdmin ? "billing.pastDue.blockedAdmin" : "billing.pastDue.blockedAgent")}
        </p>
      </div>
      {isAdmin ? (
        <Button
          type="button"
          loading={opening}
          onClick={() => {
            setOpening(true);
            void openBillingPortal(accountId).catch(() => setOpening(false));
          }}
        >
          {t("billing.pastDue.update")}
        </Button>
      ) : null}
      {isAdmin ? <ExportDataLink accountId={accountId} /> : null}
    </div>
  );
}

function ChoosePlan({ accountId }: { accountId: string }) {
  const t = useT();
  const isAdmin = useIsAccountAdmin(accountId);
  const params = useSearchParams();
  // Until its payment opens, or can't: then the plans, to choose here.
  const [wanted, setWanted] = useState(() => params?.get("plan") ?? null);

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      {wanted ? (
        <p role="status" className="text-fg">
          {t("billing.choose.going")}
        </p>
      ) : null}
      <div className={wanted ? "hidden" : "space-y-1"}>
        <h2 className="text-xl font-medium text-fg">{t("billing.choose.title")}</h2>
        <p className="text-sm text-fg-muted">
          {isAdmin ? t("billing.choose.subtitle") : t("billing.choose.notAdmin")}
        </p>
      </div>
      {isAdmin ? (
        <PlanPicker accountId={accountId} wanted={wanted} onStay={() => setWanted(null)} />
      ) : null}
      {isAdmin && !wanted ? <ExportDataLink accountId={accountId} /> : null}
    </div>
  );
}

/** F19: without a plan, an administrator can still take the account's data. */
function ExportDataLink({ accountId }: { accountId: string }) {
  const t = useT();
  return (
    <p className="text-sm">
      <Link
        href={`/accounts/${accountId}/settings/data_export`}
        className="text-lit underline-offset-2 hover:underline"
      >
        {t("billing.exportData")}
      </Link>
    </p>
  );
}
