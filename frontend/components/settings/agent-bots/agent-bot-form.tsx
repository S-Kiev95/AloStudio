"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  type AgentBot,
  type AgentBotInput,
  type AiBotMode,
  type AiBotRespondWhen,
  SLOT_MINUTES,
  aiBotConfig,
} from "@/lib/api/agent-bots";
import { useKnowledgeBases } from "@/lib/api/knowledge";
import { useT } from "@/lib/i18n/provider";

const CHECK =
  "h-4 w-4 rounded border-glass accent-neon focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export function AgentBotForm({
  accountId,
  initial,
  submitting,
  onSubmit,
  onCancel,
}: {
  accountId: string;
  initial?: AgentBot;
  submitting?: boolean;
  onSubmit: (input: AgentBotInput) => Promise<void> | void;
  onCancel: () => void;
}) {
  const t = useT();
  const [name, setName] = useState(initial?.name ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [outgoingUrl, setOutgoingUrl] = useState(initial?.outgoing_url ?? "");
  // The type is chosen on create; AloStudio's AI has its own settings.
  const [kind, setKind] = useState<"webhook" | "ai">(initial?.bot_type ?? "webhook");
  const startConfig = aiBotConfig(initial);
  const [instructions, setInstructions] = useState(startConfig.instructions);
  const [mode, setMode] = useState<AiBotMode>(startConfig.mode);
  const [respondWhen, setRespondWhen] = useState<AiBotRespondWhen>(startConfig.respond_when);
  const [canBook, setCanBook] = useState(startConfig.can_book);
  const [slotMinutes, setSlotMinutes] = useState(startConfig.slot_minutes);
  const [canUpdateCrm, setCanUpdateCrm] = useState(startConfig.can_update_crm);
  // The knowledge bases it searches (null: all, the ones made later too).
  const [baseIds, setBaseIds] = useState<number[] | null>(startConfig.knowledge_base_ids);
  const bases = useKnowledgeBases(accountId);
  const [error, setError] = useState<string | null>(null);
  const ai = kind === "ai";

  async function submit() {
    setError(null);
    if (!name.trim()) return setError(t("profile.nameRequired"));
    try {
      await onSubmit({
        name: name.trim(),
        description: description.trim() || null,
        ...(ai
          ? {
              bot_config: {
                instructions: instructions.trim(),
                mode,
                respond_when: respondWhen,
                can_book: canBook,
                slot_minutes: slotMinutes,
                can_update_crm: canUpdateCrm,
                knowledge_base_ids: baseIds,
              },
            }
          : { outgoing_url: outgoingUrl.trim() || null }),
        ...(initial ? {} : { bot_type: kind }),
      });
    } catch (e) {
      setError(
        (e as { message?: string })?.message ?? t("settingsBots.saveFailed"),
      );
    }
  }

  return (
    <div className="space-y-4">
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}

      {!initial ? (
        <div className="space-y-1.5">
          <Label htmlFor="ab-type">{t("aiAgent.typeLabel")}</Label>
          <Select
            id="ab-type"
            value={kind}
            onChange={(e) => setKind(e.target.value as "webhook" | "ai")}
            className="max-w-xs"
          >
            <option value="webhook">{t("aiAgent.typeWebhook")}</option>
            <option value="ai">{t("aiAgent.typeAi")}</option>
          </Select>
        </div>
      ) : null}

      <div className="space-y-1.5">
        <Label htmlFor="ab-name" required>
          {t("profile.name")}
        </Label>
        <Input
          id="ab-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="ab-desc">{t("products.description")}</Label>
        <Textarea
          id="ab-desc"
          rows={2}
          value={description ?? ""}
          onChange={(e) => setDescription(e.target.value)}
        />
      </div>

      {ai ? (
        <>
          <div className="space-y-1.5">
            <Label htmlFor="ab-instructions">{t("aiAgent.instructions")}</Label>
            <Textarea
              id="ab-instructions"
              rows={6}
              maxLength={4000}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
            />
            <p className="text-xs text-fg-muted">{t("aiAgent.instructionsHint")}</p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="ab-mode">{t("aiAgent.mode")}</Label>
            <Select
              id="ab-mode"
              value={mode}
              onChange={(e) => setMode(e.target.value as AiBotMode)}
              className="max-w-xs"
            >
              <option value="shadow">{t("aiAgent.modeShadow")}</option>
              <option value="live">{t("aiAgent.modeLive")}</option>
            </Select>
            <p className="text-xs text-fg-muted">
              {mode === "shadow" ? t("aiAgent.modeShadowHint") : t("aiAgent.modeLiveHint")}
            </p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="ab-when">{t("aiAgent.respondWhen")}</Label>
            <Select
              id="ab-when"
              value={respondWhen}
              onChange={(e) => setRespondWhen(e.target.value as AiBotRespondWhen)}
              className="max-w-sm"
            >
              <option value="always">{t("aiAgent.always")}</option>
              <option value="out_of_hours">{t("aiAgent.outOfHours")}</option>
              <option value="nobody_available">{t("aiAgent.nobodyAvailable")}</option>
            </Select>
            <p className="text-xs text-fg-muted">{t("aiAgent.respondWhenHint")}</p>
          </div>

          <fieldset className="space-y-2">
            <legend className="text-sm font-medium text-fg">{t("aiAgent.canDo")}</legend>
            <label className="flex items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                checked={canBook}
                onChange={(e) => setCanBook(e.target.checked)}
                className="h-4 w-4 rounded border-glass accent-neon focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              {t("aiAgent.canBook")}
            </label>
            {canBook ? (
              <div className="space-y-1.5 pl-6">
                <Label htmlFor="ab-slot">{t("aiAgent.slotMinutes")}</Label>
                <Select
                  id="ab-slot"
                  value={String(slotMinutes)}
                  onChange={(e) => setSlotMinutes(Number(e.target.value))}
                  className="max-w-[10rem]"
                >
                  {SLOT_MINUTES.map((m) => (
                    <option key={m} value={String(m)}>
                      {t("aiAgent.minutes", { n: m })}
                    </option>
                  ))}
                </Select>
                <p className="text-xs text-fg-muted">{t("aiAgent.canBookHint")}</p>
              </div>
            ) : null}
            <label className="flex items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                checked={canUpdateCrm}
                onChange={(e) => setCanUpdateCrm(e.target.checked)}
                className="h-4 w-4 rounded border-glass accent-neon focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              {t("aiAgent.canUpdateCrm")}
            </label>
            <p className="text-xs text-fg-muted">{t("aiAgent.canDoHint")}</p>
          </fieldset>

          {(bases.data ?? []).length > 0 ? (
            <fieldset className="space-y-2">
              <legend className="text-sm font-medium text-fg">{t("aiAgent.knowledgeBases")}</legend>
              <label className="flex items-center gap-2 text-sm text-fg">
                <input
                  type="radio"
                  name="ab-knowledge"
                  checked={baseIds === null}
                  onChange={() => setBaseIds(null)}
                  className={CHECK}
                />
                {t("aiAgent.knowledgeAll")}
              </label>
              <label className="flex items-center gap-2 text-sm text-fg">
                <input
                  type="radio"
                  name="ab-knowledge"
                  checked={baseIds !== null}
                  onChange={() => setBaseIds(baseIds ?? [])}
                  className={CHECK}
                />
                {t("aiAgent.knowledgeSome")}
              </label>
              {baseIds !== null ? (
                <div className="space-y-1.5 pl-6">
                  {(bases.data ?? []).map((b) => (
                    <label key={b.id} className="flex items-center gap-2 text-sm text-fg">
                      <input
                        type="checkbox"
                        checked={baseIds.includes(b.id)}
                        onChange={() =>
                          setBaseIds(baseIds.includes(b.id) ? baseIds.filter((id) => id !== b.id) : [...baseIds, b.id])
                        }
                        className={CHECK}
                      />
                      {b.name}
                    </label>
                  ))}
                </div>
              ) : null}
              <p className="text-xs text-fg-muted">{t("aiAgent.knowledgeHint")}</p>
            </fieldset>
          ) : null}

          <p className="text-xs text-fg-muted">{t("aiAgent.attachHint")}</p>
        </>
      ) : (
        <div className="space-y-1.5">
          <Label htmlFor="ab-url">{t("settingsBots.outgoingUrl")}</Label>
          <Input
            id="ab-url"
            type="url"
            value={outgoingUrl ?? ""}
            onChange={(e) => setOutgoingUrl(e.target.value)}
            placeholder="https://…"
          />
          <p className="text-xs text-fg-muted">
            {t("settingsBots.outgoingUrlHint")}
          </p>
        </div>
      )}

      <div className="flex gap-2">
        <Button onClick={submit} loading={submitting}>
          {initial ? t("common.saveChanges") : t("settingsBots.create")}
        </Button>
        <Button variant="ghost" onClick={onCancel} disabled={submitting}>
          {t("actions.cancel")}
        </Button>
      </div>
    </div>
  );
}
