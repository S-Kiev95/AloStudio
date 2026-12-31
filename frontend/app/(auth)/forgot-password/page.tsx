"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { messageFromBody } from "@/lib/api/errors";
import { errorKey, type ForgotInput, forgotSchema } from "@/lib/auth/schemas";
import { useHydrated } from "@/lib/hooks/use-hydrated";
import { useT } from "@/lib/i18n/provider";

export default function ForgotPasswordPage() {
  const [sentTo, setSentTo] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const t = useT();
  const hydrated = useHydrated();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotInput>({ resolver: zodResolver(forgotSchema) });

  async function onSubmit(values: ForgotInput) {
    setFormError(null);
    const res = await fetch("/api/auth/forgot-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      setFormError(messageFromBody(body, t("apiErrors.requestFailed")));
      return;
    }
    setSentTo(values.email);
  }

  return (
    <div className="space-y-6">
      <div>
        <div className="neon-sign">
          <h1 className="text-[28px] leading-[1.2]">{t("auth.forgot.title")}</h1>
        </div>
        <p className="mt-1.5 text-sm text-fg-muted">
          {t("auth.forgot.subtitle")}
        </p>
      </div>

      {sentTo ? (
        <div className="space-y-4">
          <p
            role="status"
            className="break-words rounded-control border border-success/40 bg-success/10 px-3.5 py-2.5 text-sm text-success"
          >
            {t("auth.forgot.sent", { email: sentTo })}
          </p>
          <Link href="/login" className="inline-block text-sm text-info hover:underline">
            {t("auth.forgot.backToLogin")}
          </Link>
        </div>
      ) : (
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
            <Label htmlFor="email" required>
              {t("common.email")}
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
          <Button type="submit" className="w-full" disabled={!hydrated} loading={isSubmitting}>
            {t("auth.forgot.submit")}
          </Button>
          <Link
            href="/login"
            className="block pt-1 text-center text-sm text-info hover:underline"
          >
            {t("auth.forgot.backToLogin")}
          </Link>
        </form>
      )}
    </div>
  );
}
