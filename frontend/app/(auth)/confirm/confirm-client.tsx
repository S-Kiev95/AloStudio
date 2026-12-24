"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { buttonVariants } from "@/components/ui/button";
import { useT } from "@/lib/i18n/provider";

type Status = "working" | "error" | "missing";

/** `plan`: the one picked on the landing page, to go on to its payment. */
export function ConfirmClient({
  token,
  plan = null,
}: {
  token: string | null;
  plan?: string | null;
}) {
  const router = useRouter();
  const t = useT();
  const [status, setStatus] = useState<Status>(token ? "working" : "missing");
  const [message, setMessage] = useState<string | null>(null);
  const ran = useRef(false);

  useEffect(() => {
    if (!token || ran.current) return;
    ran.current = true; // StrictMode runs effects twice in dev — guard it.
    (async () => {
      const res = await fetch("/api/auth/confirmation", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token }),
      });
      const body = await res.json().catch(() => ({}));
      if (res.ok) {
        const pay = plan ? `?plan=${encodeURIComponent(plan)}` : "";
        router.push(
          body.accountId ? `/accounts/${body.accountId}${pay}` : "/accounts",
        );
        router.refresh();
        return;
      }
      setStatus("error");
      setMessage(body?.message ?? t("auth.confirm.failed"));
    })();
  }, [token, plan, router, t]);

  if (status === "working") {
    return (
      <p role="status" className="text-sm text-fg-muted">
        {t("auth.confirm.working")}
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <p role="alert" className="text-sm text-danger">
        {status === "missing"
          ? t("auth.confirm.missingToken")
          : message}
      </p>
      <Link
        href="/login"
        className={buttonVariants({ variant: "secondary", size: "sm" })}
      >
        {t("auth.confirm.goToLogin")}
      </Link>
    </div>
  );
}
