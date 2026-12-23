"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useSaveWebVoice, useWebVoice } from "@/lib/api/calls";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

import { problemKey, Toggle, voiceLabel } from "./whatsapp-calls-card";

/** Ajustes → Bandejas → a website's chat: its visitors can talk to the AI
 *  that answers it (F22). Saved as it is chosen. */
export function WebVoiceCard({ accountId, inboxId }: { accountId: string; inboxId: number }) {
  const t = useT();
  const { data } = useWebVoice(accountId, inboxId);
  const save = useSaveWebVoice(accountId, inboxId);
  if (!data) return null;
  const missing = !data.ai_available
    ? t("settingsWebChat.voiceUnavailable")
    : !data.ai_answers
      ? t("settingsWebChat.voiceNoAi")
      : null;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{t("settingsWebChat.voiceTitle")}</CardTitle>
        <CardDescription>{t("settingsWebChat.voiceHint")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <Toggle
          checked={data.enabled}
          disabled={save.isPending || (!data.ai_available && !data.enabled)}
          label={t("settingsWebChat.voiceOn")}
          hint={t("settingsWebChat.voiceLimit", {
            minutes: Math.round(data.visitor_seconds / 60),
          })}
          onChange={() => save.mutate({ enabled: !data.enabled })}
        />
        {missing ? <p className="text-xs text-fg-muted">{missing}</p> : null}
        {data.enabled ? (
          <>
            <div className="space-y-1.5">
              <Label htmlFor="web-voice">{t("calls.settings.aiVoice")}</Label>
              <Select
                id="web-voice"
                value={data.ai_voice}
                disabled={save.isPending}
                onChange={(e) => save.mutate({ enabled: true, ai_voice: e.target.value })}
              >
                {data.ai_voices.map((name) => (
                  <option key={name} value={name}>
                    {voiceLabel(t, name)}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="web-voice-day">{t("settingsWebChat.voiceDay")}</Label>
              <Input
                key={data.daily_minutes ?? "none"}
                id="web-voice-day"
                type="number"
                inputMode="numeric"
                min={1}
                max={1440}
                className="max-w-40"
                defaultValue={data.daily_minutes ?? ""}
                disabled={save.isPending}
                aria-describedby="web-voice-day-hint"
                onBlur={(e) => {
                  if (!e.target.reportValidity()) return;
                  const minutes = e.target.value ? Number(e.target.value) : null;
                  if (minutes !== data.daily_minutes) {
                    save.mutate({ enabled: true, daily_minutes: minutes });
                  }
                }}
              />
              <p id="web-voice-day-hint" className="text-xs text-fg-muted">
                {t("settingsWebChat.voiceDayHint")}
              </p>
            </div>
            <p className="text-xs text-fg-muted">{t("calls.settings.aiCostHint")}</p>
          </>
        ) : null}
        {save.error ? (
          <p role="alert" className="text-sm text-danger">
            {t(problemKey(save.error) as MessageKey)}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
