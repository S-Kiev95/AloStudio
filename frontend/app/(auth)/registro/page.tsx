"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/ui/password-input";
import { Label } from "@/components/ui/label";
import { usePublicPlan } from "@/lib/api/billing";
import { messageFromBody } from "@/lib/api/errors";
import { usePublicInstallation } from "@/lib/api/installation";
import { safeNextPath } from "@/lib/auth/next-path";
import { signupError } from "@/lib/auth/signup-error";
import { formatUsdFromCents, type PublicPlanItem } from "@/lib/billing/public-plans";
import { useHydrated } from "@/lib/hooks/use-hydrated";
import { INTL_TAGS } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";
import { errorKey, type SignupInput, signupSchema } from "@/lib/auth/schemas";

export default function RegistroPage() {
  const t = useT();
  const router = useRouter();
  const installation = usePublicInstallation();
  const hydrated = useHydrated();
  const [formError, setFormError] = useState<string | null>(null);
  const [signupClosed, setSignupClosed] = useState(false);
  const [pendingEmail, setPendingEmail] = useState<string | null>(null);
  const [resending, setResending] = useState(false);
  const [resent, setResent] = useState(false);
  const [resendError, setResendError] = useState<string | null>(null);
  // Picked on the landing page. The confirmation link takes it along, and
  // from there straight to its payment.
  const [wanted, setWanted] = useState<string | null>(null);
  useEffect(() => {
    setWanted(new URLSearchParams(window.location.search).get("plan"));
  }, []);
  const plan =
    usePublicPlan(installation.data?.multitenant ? wanted : null).data ?? null;

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<SignupInput>({ resolver: zodResolver(signupSchema) });

  async function onSubmit(values: SignupInput) {
    setFormError(null);
    const res = await fetch("/api/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...values,
        passwordConfirmation: undefined, // Only for this form.
        plan: plan?.slug,
      }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 404) {
        setSignupClosed(true);
        return;
      }
      if (res.status === 429) {
        const msg =
          typeof (body as { message?: unknown })?.message === "string" &&
          (body as { message: string }).message
            ? (body as { message: string }).message
            : t("auth.signup.tooMany");
        setFormError(msg);
        return;
      }
      setFormError(signupError(body));
      return;
    }

    const emailOnly =
      typeof (body as { email?: unknown })?.email === "string" &&
      !(body as { accountId?: unknown })?.accountId &&
      !(body as { data?: unknown })?.data;
    if (emailOnly) {
      setPendingEmail((body as { email: string }).email);
      return;
    }

    const accountId =
      (body as { accountId?: number | null })?.accountId ??
      (body as { data?: { account_id?: number | null } })?.data?.account_id ??
      null;
    const next = safeNextPath(
      new URLSearchParams(window.location.search).get("next"),
    );
    router.push(next ?? (accountId ? `/accounts/${accountId}` : "/accounts"));
    router.refresh();
  }

  async function resendConfirmation() {
    if (!pendingEmail) return;
    setResending(true);
    setResent(false);
    setResendError(null);
    try {
      const res = await fetch("/api/auth/resend-confirmation", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: pendingEmail, plan: plan?.slug }),
      });
      if (res.ok) {
        setResent(true);
      } else {
        const body = await res.json().catch(() => ({}));
        setResendError(messageFromBody(body, t("apiErrors.requestFailed")));
      }
    } finally {
      setResending(false);
    }
  }

  if (installation.data?.signup_enabled === false || signupClosed) {
    return (
      <div className="space-y-6">
        <div>
          <div className="neon-sign">
            <h1 className="text-[28px] leading-[1.2]">{t("auth.signup.title")}</h1>
          </div>
        </div>
        <p
          role="alert"
          className="rounded-control border border-glass bg-surface-2 px-3.5 py-2.5 text-sm text-fg"
        >
          {t("auth.signup.closed")}
        </p>
        <Link
          href="/login"
          className="block text-center text-sm text-info hover:underline"
        >
          {t("auth.signup.goToLogin")}
        </Link>
      </div>
    );
  }

  if (pendingEmail) {
    return (
      <div className="space-y-6">
        <div>
          <div className="neon-sign">
            <h1 className="text-[28px] leading-[1.2]">{t("auth.signup.confirmTitle")}</h1>
          </div>
        </div>
        <p
          role="status"
          className="rounded-control border border-glass bg-surface-2 px-3.5 py-2.5 text-sm text-fg"
        >
          {t("auth.signup.sentTo", { email: pendingEmail })}
        </p>
        {resent ? (
          <p className="text-xs text-fg-muted">
            {t("auth.signup.resent")}
          </p>
        ) : null}
        {resendError ? (
          <p role="alert" className="text-xs text-danger">
            {resendError}
          </p>
        ) : null}
        <Button
          type="button"
          variant="secondary"
          className="w-full"
          loading={resending}
          onClick={() => void resendConfirmation()}
        >
          {t("auth.signup.resend")}
        </Button>
        <Link
          href="/login"
          className="block text-center text-sm text-info hover:underline"
        >
          {t("auth.signup.goToLogin")}
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <div className="neon-sign">
          <h1 className="text-[28px] leading-[1.2]">{t("auth.signup.title")}</h1>
        </div>
        <p className="mt-1.5 text-sm text-fg-muted">
          {t("auth.signup.subtitle")}
        </p>
      </div>

      {plan ? <ChosenPlan plan={plan} /> : null}

      <form method="post" onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        {formError ? (
          <p
            role="alert"
            className="rounded-control border border-danger bg-surface-2 px-3.5 py-2.5 text-sm text-danger"
          >
            {formError}
          </p>
        ) : null}

        <div className="space-y-1.5">
          <Label htmlFor="account_name" required>
            {t("auth.signup.accountName")}
          </Label>
          <Input
            id="account_name"
            type="text"
            autoComplete="organization"
            aria-invalid={Boolean(errors.account_name)}
            aria-describedby={
              errors.account_name ? "account_name-error" : undefined
            }
            {...register("account_name")}
          />
          {errors.account_name ? (
            <p
              id="account_name-error"
              role="alert"
              className="text-sm text-danger"
            >
              {t(errorKey(errors.account_name.message))}
            </p>
          ) : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="user_full_name" required>
            {t("auth.signup.fullName")}
          </Label>
          <Input
            id="user_full_name"
            type="text"
            autoComplete="name"
            aria-invalid={Boolean(errors.user_full_name)}
            aria-describedby={
              errors.user_full_name ? "user_full_name-error" : undefined
            }
            {...register("user_full_name")}
          />
          {errors.user_full_name ? (
            <p
              id="user_full_name-error"
              role="alert"
              className="text-sm text-danger"
            >
              {t(errorKey(errors.user_full_name.message))}
            </p>
          ) : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="email" required>
            {t("auth.signup.email")}
          </Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            aria-invalid={Boolean(errors.email)}
            aria-describedby={errors.email ? "email-error" : undefined}
            {...register("email")}
          />
          {errors.email ? (
            <p id="email-error" role="alert" className="text-sm text-danger">
              {t(errorKey(errors.email.message))}
            </p>
          ) : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="password" required>
            {t("auth.signup.password")}
          </Label>
          <PasswordInput
            id="password"
            autoComplete="new-password"
            aria-invalid={Boolean(errors.password)}
            aria-describedby={errors.password ? "password-error" : undefined}
            {...register("password")}
          />
          {errors.password ? (
            <p id="password-error" role="alert" className="text-sm text-danger">
              {t(errorKey(errors.password.message))}
            </p>
          ) : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="passwordConfirmation" required>
            {t("auth.reset.repeatPassword")}
          </Label>
          <PasswordInput
            id="passwordConfirmation"
            autoComplete="new-password"
            aria-invalid={Boolean(errors.passwordConfirmation)}
            aria-describedby={
              errors.passwordConfirmation ? "passwordConfirmation-error" : undefined
            }
            {...register("passwordConfirmation")}
          />
          {errors.passwordConfirmation ? (
            <p
              id="passwordConfirmation-error"
              role="alert"
              className="text-sm text-danger"
            >
              {t(errorKey(errors.passwordConfirmation.message))}
            </p>
          ) : null}
        </div>

        <Button type="submit" className="w-full" disabled={!hydrated} loading={isSubmitting}>
          {t("auth.signup.submit")}
        </Button>

        <Link
          href="/login"
          className="block pt-1 text-center text-sm text-info hover:underline"
        >
          {t("auth.signup.haveAccount")}
        </Link>
      </form>
    </div>
  );
}

function ChosenPlan({ plan }: { plan: PublicPlanItem }) {
  const t = useT();
  const price = formatUsdFromCents(plan.price_usd_cents, INTL_TAGS[useLocale()]);
  return (
    <div className="rounded-control border border-neon/40 bg-focused-glass px-3.5 py-3">
      <div className="flex items-baseline justify-between gap-3">
        <p className="font-medium text-lit">{plan.name}</p>
        <Link href="/precios" className="text-xs text-info hover:underline">
          {t("auth.signup.changePlan")}
        </Link>
      </div>
      <p className="text-sm text-fg">
        {t("billing.plans.perMonth", { price })}
        {" · "}
        {plan.trial_days
          ? t("billing.plans.trial", { days: plan.trial_days })
          : t("billing.plans.noTrial")}
      </p>
      <p className="mt-1 text-xs text-fg-muted">{t("auth.signup.planNext")}</p>
    </div>
  );
}
