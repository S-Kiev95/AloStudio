"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import {
  useAskNewEmail,
  useConfirmNewEmail,
  useProfile,
} from "@/lib/api/profile";
import { useT } from "@/lib/i18n/provider";

const NOTHING = { email: "", password: "", challenge: "", code: "" };

/** The email they sign in with. A new one takes its place once they write
 *  here the code that reached it. */
export function EmailCard() {
  const t = useT();
  const router = useRouter();
  const profile = useProfile();
  const ask = useAskNewEmail();
  const confirm = useConfirmNewEmail();
  const [changing, setChanging] = useState(false);
  const [form, setForm] = useState(NOTHING);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  function show(open: boolean) {
    setChanging(open);
    setForm(NOTHING);
    setError(null);
    setDone(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      if (!form.challenge) {
        const challenge = await ask.mutateAsync({
          email: form.email.trim(),
          current_password: form.password,
        });
        setForm({ ...form, password: "", challenge });
        return;
      }
      await confirm.mutateAsync({ challenge: form.challenge, code: form.code });
      show(false);
      setDone(true);
      // Theirs is another session now, and so is the live channel.
      router.refresh();
    } catch (err) {
      setError(
        (err as { message?: string })?.message ?? t("profile.updateFailed"),
      );
    }
  }

  if (!profile.data) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("common.email")}</CardTitle>
      </CardHeader>
      <CardContent>
        {changing ? (
          <form onSubmit={submit} className="space-y-4">
            {error ? (
              <p role="alert" className="text-sm text-danger">
                {error}
              </p>
            ) : null}
            {form.challenge ? (
              <div className="space-y-1.5">
                <Label htmlFor="e-code" required>
                  {t("profile.emailCode")}
                </Label>
                <Input
                  key="code"
                  id="e-code"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  autoFocus
                  required
                  pattern="\d{6}"
                  title={t("profile.emailCode")}
                  aria-describedby="e-code-note"
                  className="sm:max-w-xs"
                  value={form.code}
                  // Copied from the mail, the numbers come with spaces.
                  onChange={(e) =>
                    setForm({
                      ...form,
                      code: e.target.value.replace(/\D/g, "").slice(0, 6),
                    })
                  }
                />
                <p id="e-code-note" className="text-xs text-fg-muted">
                  {t("profile.emailCodeSent", { email: form.email.trim() })}
                </p>
              </div>
            ) : (
              <>
                <div className="space-y-1.5">
                  <Label htmlFor="e-new" required>
                    {t("profile.newEmail")}
                  </Label>
                  <Input
                    key="email"
                    id="e-new"
                    type="email"
                    autoComplete="email"
                    autoFocus
                    required
                    aria-describedby="e-new-note"
                    value={form.email}
                    onChange={(e) => setForm({ ...form, email: e.target.value })}
                  />
                  <p id="e-new-note" className="text-xs text-fg-muted">
                    {t("profile.emailChangeNote")}
                  </p>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="e-password" required>
                    {t("settingsSecurity.current")}
                  </Label>
                  <PasswordInput
                    id="e-password"
                    autoComplete="current-password"
                    required
                    value={form.password}
                    onChange={(e) =>
                      setForm({ ...form, password: e.target.value })
                    }
                  />
                </div>
              </>
            )}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" loading={ask.isPending || confirm.isPending}>
                {form.challenge ? t("actions.confirm") : t("profile.sendCode")}
              </Button>
              <Button type="button" variant="ghost" onClick={() => show(false)}>
                {t("actions.cancel")}
              </Button>
            </div>
          </form>
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="min-w-0 break-words text-sm text-fg">
                {profile.data.email}
              </p>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => show(true)}
              >
                {t("profile.changeEmail")}
              </Button>
            </div>
            {done ? (
              <p role="status" className="text-sm text-success">
                {t("profile.emailChanged")}
              </p>
            ) : null}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
