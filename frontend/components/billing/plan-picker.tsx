"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { formatMoney } from "@/components/crm/money";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import { ApiError } from "@/lib/api/errors";
import {
  type BillingPlan,
  startCheckout,
  useBillingPlans,
  useBillingStatus,
} from "@/lib/api/billing";
import { INTL_TAGS } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";

/** Polar's recurring products, cheapest first; choosing one opens Polar's
 *  payment page (the free trial, if the plan has one, starts there).
 *  `wanted`: already picked on the landing page, so its payment opens at
 *  once, and only once, with nothing shown here meanwhile. `onStay`: it
 *  didn't, or they came back from it, so the plans are to be seen. */
export function PlanPicker({
  accountId,
  wanted = null,
  onStay,
}: {
  accountId: string;
  wanted?: string | null;
  onStay?: () => void;
}) {
  const t = useT();
  const locale = useLocale();
  const plans = useBillingPlans(accountId);
  const users = useBillingStatus(accountId).data?.users;
  const extra = users ? users.count - users.included : 0;
  const [starting, setStarting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const choose = useCallback(
    async (plan: BillingPlan) => {
      setError(null);
      setStarting(plan.id);
      try {
        await startCheckout(accountId, plan.id);
      } catch (err) {
        setError(
          err instanceof ApiError ? err.message : t("billing.plans.checkoutFailed"),
        );
        setStarting(null);
        onStay?.();
      }
    },
    [accountId, t, onStay],
  );

  const went = useRef(false);
  const chosen = wanted ? plans.data?.find((p) => p.plan === wanted) : undefined;
  const missing = Boolean(wanted) && !plans.isLoading && !chosen;
  useEffect(() => {
    if (missing) onStay?.();
    if (!chosen || went.current) return;
    went.current = true;
    window.history.replaceState(null, "", window.location.pathname);
    void choose(chosen);
  }, [chosen, missing, choose, onStay]);

  // Back from the payment page the browser may show this one as it was left.
  useEffect(() => {
    const back = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      setStarting(null);
      onStay?.();
    };
    window.addEventListener("pageshow", back);
    return () => window.removeEventListener("pageshow", back);
  }, [onStay]);

  if (wanted) return null;

  if (plans.isLoading) {
    return <p className="text-sm text-fg-muted">{t("common.loading")}</p>;
  }
  if (plans.isError) {
    return (
      <ErrorState
        bare
        className="items-start"
        message={t("billing.plans.loadFailed")}
      />
    );
  }
  if (!plans.data?.length) {
    return <p className="text-sm text-fg-muted">{t("billing.plans.empty")}</p>;
  }

  return (
    <div className="space-y-3">
      {error ? (
        <p
          role="alert"
          className="rounded-md border border-danger/30 bg-danger/5 px-3 py-2 text-sm text-danger"
        >
          {error}
        </p>
      ) : null}
      {starting ? (
        <p role="status" className="text-sm text-fg">
          {t("billing.choose.going")}
        </p>
      ) : null}
      {users && extra > 0 ? (
        <p className="text-sm text-fg">
          {t("billing.plans.extraUsers", {
            count: users.count,
            extra,
            total: formatMoney(extra * users.extra_price, "USD", INTL_TAGS[locale]),
          })}
        </p>
      ) : null}
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {plans.data.map((plan) => (
          <li key={plan.id}>
            <PlanCard
              plan={plan}
              starting={starting === plan.id}
              disabled={starting !== null}
              onChoose={() => void choose(plan)}
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

function PlanCard({
  plan,
  starting,
  disabled,
  onChoose,
}: {
  plan: BillingPlan;
  starting: boolean;
  disabled: boolean;
  onChoose: () => void;
}) {
  const t = useT();
  const locale = useLocale();
  const price =
    plan.amount === null ? null : formatMoney(plan.amount, plan.currency, INTL_TAGS[locale]);
  return (
    <Card className="flex h-full flex-col gap-3 p-5">
      <div className="space-y-1">
        <h4 className="text-lg font-medium text-fg">{plan.name}</h4>
        {price ? (
          <p className="text-sm text-fg">
            {plan.interval === "year"
              ? t("billing.plans.perYear", { price })
              : t("billing.plans.perMonth", { price })}
          </p>
        ) : null}
        <p className="text-xs text-fg-muted">
          {plan.trial_days
            ? t("billing.plans.trial", { days: plan.trial_days })
            : t("billing.plans.noTrial")}
        </p>
      </div>
      {plan.description ? (
        <p className="flex-1 text-sm text-fg-muted">{plan.description}</p>
      ) : (
        <div className="flex-1" />
      )}
      <Button
        type="button"
        size="sm"
        loading={starting}
        disabled={disabled}
        onClick={onChoose}
      >
        {t("billing.plans.choose", { name: plan.name })}
      </Button>
    </Card>
  );
}
