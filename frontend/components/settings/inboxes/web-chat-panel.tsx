"use client";

import { Check, Copy, ExternalLink, MessageCircle } from "lucide-react";
import Link from "next/link";
import { type FormEvent, type ReactNode, useEffect, useState } from "react";

import { WebVoiceCard } from "@/components/calls/web-voice-card";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { type ChatActions, ChatWindow } from "@/components/web-chat/chat-window";
import { ApiError } from "@/lib/api/errors";
import {
  type InboxDetail,
  type InboxUpdateInput,
  type PreChatField,
  useUpdateInbox,
} from "@/lib/api/inboxes";
import { useProfile } from "@/lib/api/profile";
import { type Locale, LOCALE_NAMES, LOCALES } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";
import type { WebChatText } from "@/lib/i18n/web-chat/es";
import { cn } from "@/lib/utils";
import type { ChatMessage } from "@/lib/web-chat/api";
import type { ChatView } from "@/lib/web-chat/chat";
import { type ChatField, type ChatSettings, inkOn, isFaint, isNeon } from "@/lib/web-chat/settings";

/**
 * Ajustes → Bandejas de entrada → a website's chat (F22): the line to paste
 * in the site, and how the chat looks and what it says. The preview is the
 * visitor's own window, not a drawing of it.
 */
export function WebChatPanel({ accountId, inbox }: { accountId: string; inbox: InboxDetail }) {
  return (
    <>
      <InstallCard script={inbox.web_widget_script ?? ""} token={inbox.website_token ?? ""} />
      {/* Another inbox starts from its own settings, not from this draft. */}
      <LookCard key={inbox.id} accountId={accountId} inbox={inbox} />
      <WebVoiceCard accountId={accountId} inboxId={inbox.id} />
    </>
  );
}

// --- The code ----------------------------------------------------------------
function InstallCard({ script, token }: { script: string; token: string }) {
  const t = useT();
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(script);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Without permission for the clipboard, a click selects the whole line.
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{t("settingsWebChat.installTitle")}</CardTitle>
        <CardDescription>{t("settingsWebChat.installHint")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <code className="block select-all break-all rounded-control border border-glass bg-field px-3.5 py-3 font-mono text-xs leading-relaxed text-fg">
          {script}
        </code>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => void copy()}>
            {copied ? (
              <Check className="h-4 w-4" aria-hidden />
            ) : (
              <Copy className="h-4 w-4" aria-hidden />
            )}
            {copied ? t("settingsMcp.copied") : t("settingsMcp.copy")}
          </Button>
          <a
            href={`/widget/${token}`}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonVariants({ variant: "secondary", size: "sm" })}
          >
            <ExternalLink className="h-4 w-4" aria-hidden />
            {t("settingsWebChat.tryIt")}
          </a>
        </div>
        <details className="text-sm">
          <summary className="cursor-pointer text-fg-muted hover:text-fg">
            {t("settingsWebChat.where")}
          </summary>
          <dl className="mt-3 space-y-3 text-fg-muted">
            {/* i18n-ignore-start: product names */}
            <Place name="WordPress">{t("settingsWebChat.wordpress")}</Place>
            <Place name="Shopify">{t("settingsWebChat.shopify")}</Place>
            <Place name="Wix">{t("settingsWebChat.wix")}</Place>
            <Place name="Google Tag Manager">{t("settingsWebChat.tagManager")}</Place>
            {/* i18n-ignore-end */}
          </dl>
        </details>
      </CardContent>
    </Card>
  );
}

function Place({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="font-medium text-fg">{name}</dt>
      <dd>{children}</dd>
    </div>
  );
}

// --- What is chosen ----------------------------------------------------------
type Ask = "no" | "optional" | "required";

type Draft = Pick<ChatSettings, "color" | "theme" | "position" | "locale"> & {
  title: string;
  tagline: string;
  greeting: string;
  launcherText: string;
  ask: Record<ChatField["name"], Ask>;
  attachments: boolean;
  endConversation: boolean;
  away: string;
  domains: string;
};

/** The API's name (Chatwoot's) of each thing to ask. */
const ASKABLE: Record<ChatField["name"], PreChatField["name"]> = {
  name: "fullName",
  email: "emailAddress",
  phone_number: "phoneNumber",
};
const ASKABLE_NAMES = Object.keys(ASKABLE) as ChatField["name"][];

function draftOf(inbox: InboxDetail): Draft {
  const flags = inbox.selected_feature_flags ?? [];
  const asked = (name: ChatField["name"]): Ask => {
    const field = inbox.pre_chat_form_options?.pre_chat_fields?.find(
      (f) => f.name === ASKABLE[name],
    );
    if (!inbox.pre_chat_form_enabled || !field?.enabled) return "no";
    return field.required ? "required" : "optional";
  };
  return {
    title: inbox.welcome_title ?? "",
    tagline: inbox.welcome_tagline ?? "",
    greeting: inbox.greeting_enabled ? (inbox.greeting_message ?? "") : "",
    color: inbox.widget_color ?? "",
    theme: inbox.appearance?.theme ?? "light",
    position: inbox.appearance?.position ?? "right",
    launcherText: inbox.appearance?.launcher_text ?? "",
    locale: inbox.appearance?.locale ?? "auto",
    ask: { name: asked("name"), email: asked("email"), phone_number: asked("phone_number") },
    attachments: flags.includes("attachments"),
    endConversation: flags.includes("end_conversation"),
    away: inbox.out_of_office_message ?? "",
    domains: (inbox.allowed_domains ?? "").replace(/,/g, "\n"),
  };
}

function patchOf(draft: Draft, inbox: InboxDetail): InboxUpdateInput {
  // The rest of Chatwoot's flags stay as they are.
  const flags = new Set(inbox.selected_feature_flags ?? []);
  for (const [flag, on] of [
    ["attachments", draft.attachments],
    ["end_conversation", draft.endConversation],
  ] as const) {
    if (on) flags.add(flag);
    else flags.delete(flag);
  }
  const greeting = draft.greeting.trim();
  return {
    greeting_enabled: greeting !== "",
    greeting_message: greeting,
    out_of_office_message: draft.away.trim(),
    channel: {
      welcome_title: draft.title.trim(),
      welcome_tagline: draft.tagline.trim(),
      widget_color: draft.color,
      allowed_domains: draft.domains,
      selected_feature_flags: [...flags],
      pre_chat_form_enabled: ASKABLE_NAMES.some((name) => draft.ask[name] !== "no"),
      pre_chat_form_options: {
        pre_chat_fields: ASKABLE_NAMES.map((name) => ({
          name: ASKABLE[name],
          enabled: draft.ask[name] !== "no",
          required: draft.ask[name] === "required",
        })),
      },
      appearance: {
        position: draft.position,
        launcher_text: draft.launcherText.trim(),
        locale: draft.locale,
        theme: draft.theme,
      },
    },
  };
}

const HEX = /^#[0-9a-f]{6}$/i;

function LookCard({ accountId, inbox }: { accountId: string; inbox: InboxDetail }) {
  const t = useT();
  const update = useUpdateInbox(accountId);
  const profile = useProfile();
  const account = profile.data?.accounts?.find((a) => a.id === Number(accountId))?.name ?? "";

  const [saved, setSaved] = useState(inbox);
  const [draft, setDraft] = useState(() => draftOf(inbox));
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const dirty = JSON.stringify(draft) !== JSON.stringify(draftOf(saved));
  const colorOk = HEX.test(draft.color);
  const chat = useChatText(draft.locale);

  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((prev) => ({ ...prev, [key]: value }));
    setDone(false);
    setError(null);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const next = await update.mutateAsync({ id: inbox.id, patch: patchOf(draft, saved) });
      setSaved(next);
      setDraft(draftOf(next)); // As the server cleaned it.
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("settingsInboxes.saveFailed"));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{t("settingsWebChat.lookTitle")}</CardTitle>
      </CardHeader>
      <CardContent>
        {/* Side by side when both fit, whatever the screen leaves them. */}
        <div className="grid items-start gap-8 [grid-template-columns:repeat(auto-fit,minmax(min(100%,21rem),1fr))]">
          <form id="wc-look" onSubmit={save} className="space-y-5">
            <Field id="wc-title" label={t("settingsWebChat.title")}>
              <Input
                id="wc-title"
                value={draft.title}
                maxLength={60}
                placeholder={account}
                onChange={(e) => set("title", e.target.value)}
              />
            </Field>
            <Field id="wc-tagline" label={t("settingsWebChat.tagline")}>
              <Input
                id="wc-tagline"
                value={draft.tagline}
                maxLength={160}
                placeholder={t("settingsWebChat.taglinePlaceholder")}
                onChange={(e) => set("tagline", e.target.value)}
              />
            </Field>
            <Field id="wc-greeting" label={t("settingsWebChat.greeting")}>
              <Textarea
                id="wc-greeting"
                rows={2}
                value={draft.greeting}
                maxLength={1000}
                placeholder={chat?.text.greeting}
                onChange={(e) => set("greeting", e.target.value)}
              />
            </Field>

            <Field
              id="wc-color"
              label={t("settingsWebChat.color")}
              hint={
                !colorOk
                  ? t("settingsWebChat.colorInvalid")
                  : isFaint(draft.color)
                    ? t("settingsWebChat.colorFaint")
                    : undefined
              }
              warning
            >
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  aria-label={t("settingsWebChat.color")}
                  value={colorOk ? draft.color : saved.widget_color}
                  onChange={(e) => set("color", e.target.value)}
                  className="h-11 w-14 shrink-0 cursor-pointer rounded-control border border-glass bg-field p-1"
                />
                <Input
                  id="wc-color"
                  value={draft.color}
                  maxLength={7}
                  spellCheck={false}
                  aria-invalid={!colorOk}
                  onChange={(e) => {
                    const typed = e.target.value.trim();
                    set("color", HEX.test(`#${typed}`) ? `#${typed}` : typed);
                  }}
                  className="w-32 font-numeric"
                />
              </div>
            </Field>
            <Group label={t("settingsWebChat.theme")}>
              <SegmentedControl
                size="sm"
                value={draft.theme}
                onValueChange={(theme) => set("theme", theme)}
                options={[
                  { value: "light", label: t("settingsWebChat.themeLight") },
                  { value: "dark", label: t("settingsWebChat.themeDark") },
                  { value: "auto", label: t("settingsWebChat.themeAuto") },
                ]}
              />
            </Group>
            <Group label={t("settingsWebChat.position")}>
              <SegmentedControl
                size="sm"
                value={draft.position}
                onValueChange={(position) => set("position", position)}
                options={[
                  { value: "left", label: t("settingsWebChat.left") },
                  { value: "right", label: t("settingsWebChat.right") },
                ]}
              />
            </Group>
            <Field id="wc-launcher" label={t("settingsWebChat.launcherText")}>
              <Input
                id="wc-launcher"
                value={draft.launcherText}
                maxLength={30}
                placeholder={t("settingsWebChat.launcherPlaceholder")}
                onChange={(e) => set("launcherText", e.target.value)}
              />
            </Field>
            <Field id="wc-locale" label={t("settingsWebChat.language")}>
              <Select
                id="wc-locale"
                value={draft.locale}
                onChange={(e) => set("locale", e.target.value as Draft["locale"])}
              >
                <option value="auto">{t("settingsWebChat.languageAuto")}</option>
                {LOCALES.map((locale) => (
                  <option key={locale} value={locale}>
                    {LOCALE_NAMES[locale]}
                  </option>
                ))}
              </Select>
            </Field>

            <Group label={t("settingsWebChat.ask")}>
              {(
                [
                  ["name", t("settingsWebChat.askName")],
                  ["email", t("settingsWebChat.askEmail")],
                  ["phone_number", t("settingsWebChat.askPhone")],
                ] as const
              ).map(([name, label]) => (
                <div key={name} className="flex flex-wrap items-center justify-between gap-2">
                  <span aria-hidden className="text-sm text-fg">
                    {label}
                  </span>
                  <SegmentedControl
                    ariaLabel={label}
                    size="sm"
                    value={draft.ask[name]}
                    onValueChange={(ask) => set("ask", { ...draft.ask, [name]: ask })}
                    options={[
                      { value: "no", label: t("settingsWebChat.askNo") },
                      { value: "optional", label: t("settingsWebChat.askOptional") },
                      { value: "required", label: t("settingsWebChat.askRequired") },
                    ]}
                  />
                </div>
              ))}
            </Group>
            <Group label={t("settingsWebChat.allow")}>
              <Toggle
                label={t("settingsWebChat.attachments")}
                checked={draft.attachments}
                onChange={(on) => set("attachments", on)}
              />
              <Toggle
                label={t("settingsWebChat.endConversation")}
                checked={draft.endConversation}
                onChange={(on) => set("endConversation", on)}
              />
            </Group>

            <Field
              id="wc-away"
              label={t("settingsWebChat.away")}
              hint={
                <>
                  {inbox.working_hours_enabled
                    ? t("settingsWebChat.awayHint")
                    : t("settingsWebChat.awayOff")}{" "}
                  <Link
                    href={`/accounts/${accountId}/settings/working_hours`}
                    className="text-lit underline-offset-2 hover:underline"
                  >
                    {t("settings.items.working_hours")}
                  </Link>
                </>
              }
            >
              <Textarea
                id="wc-away"
                rows={2}
                value={draft.away}
                maxLength={1000}
                placeholder={chat?.text.away}
                onChange={(e) => set("away", e.target.value)}
              />
            </Field>
            <Field
              id="wc-domains"
              label={t("settingsWebChat.domains")}
              hint={t("settingsWebChat.domainsHint")}
            >
              <Textarea
                id="wc-domains"
                rows={2}
                value={draft.domains}
                spellCheck={false}
                placeholder="miempresa.com" // i18n-ignore
                onChange={(e) => set("domains", e.target.value)}
              />
            </Field>
          </form>

          {/* Outside the form: the visitor's window has its own. */}
          <div className="sticky top-4 space-y-4">
            {chat ? (
              <Preview
                {...chat}
                settings={{
                  title: draft.title.trim() || account,
                  tagline: draft.tagline.trim(),
                  color: colorOk ? draft.color : (saved.widget_color ?? ""),
                  greeting: draft.greeting.trim(),
                  ai: false,
                  voice_seconds: 0,
                  closed: false,
                  closed_message: draft.away.trim(),
                  fields: ASKABLE_NAMES.filter((name) => draft.ask[name] !== "no").map((name) => ({
                    name,
                    required: draft.ask[name] === "required",
                  })),
                  attachments: draft.attachments,
                  end_conversation: draft.endConversation,
                  allowed_domains: [],
                  position: draft.position,
                  launcher_text: draft.launcherText.trim(),
                  locale: draft.locale,
                  theme: draft.theme,
                }}
              />
            ) : null}
            {error ? (
              <p role="alert" className="text-sm text-danger">
                {error}
              </p>
            ) : null}
            <div className="flex flex-wrap items-center gap-3">
              <Button
                type="submit"
                form="wc-look"
                size="sm"
                loading={update.isPending}
                disabled={!dirty || !colorOk}
              >
                {t("actions.save")}
              </Button>
              {done && !dirty ? (
                <span role="status" className="text-sm text-success">
                  {t("settingsWebChat.saved")}
                </span>
              ) : null}
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function Field({
  id,
  label,
  hint,
  warning = false,
  children,
}: {
  id: string;
  label: string;
  hint?: ReactNode;
  warning?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {hint ? (
        <p className={cn("text-xs", warning ? "text-warning" : "text-fg-muted")}>{hint}</p>
      ) : null}
    </div>
  );
}

/** Several controls under one name. */
function Group({ label, children }: { label: string; children: ReactNode }) {
  return (
    <fieldset className="min-w-0 space-y-2">
      <legend className="text-xs font-medium leading-[1.3] text-fg">{label}</legend>
      {children}
    </fieldset>
  );
}

function Toggle({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (on: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2 text-sm text-fg">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="h-4 w-4 rounded border-glass accent-neon"
      />
      {label}
    </label>
  );
}

// --- The preview -------------------------------------------------------------
/** One by one: importing the index would bring the seven languages. */
const TEXTS: Record<Locale, () => Promise<WebChatText>> = {
  es: () => import("@/lib/i18n/web-chat/es").then((m) => m.es),
  en: () => import("@/lib/i18n/web-chat/en").then((m) => m.en),
  pt: () => import("@/lib/i18n/web-chat/pt").then((m) => m.pt),
  fr: () => import("@/lib/i18n/web-chat/fr").then((m) => m.fr),
  de: () => import("@/lib/i18n/web-chat/de").then((m) => m.de),
  ja: () => import("@/lib/i18n/web-chat/ja").then((m) => m.ja),
  ko: () => import("@/lib/i18n/web-chat/ko").then((m) => m.ko),
};

/** What the visitor reads; on automatic, as if they spoke the panel's. */
function useChatText(choice: Draft["locale"]): { locale: Locale; text: WebChatText } | null {
  const own = useLocale();
  const locale = choice === "auto" ? own : choice;
  const [chat, setChat] = useState<{ locale: Locale; text: WebChatText } | null>(null);
  useEffect(() => {
    let wanted = true;
    void TEXTS[locale]().then((text) => {
      if (wanted) setChat({ locale, text });
    });
    return () => {
      wanted = false;
    };
  }, [locale]);
  return chat;
}

type Scene = "start" | "talk" | "away";

const nothing = async () => {};
/** Nobody can press them: the preview is `inert`. */
const NO_ACTIONS: ChatActions = {
  send: nothing,
  introduce: nothing,
  retry: nothing,
  discard: nothing,
  older: nothing,
  end: nothing,
  verification: { request: nothing, confirm: nothing, leave: nothing },
  close: nothing,
};

function Preview({
  settings,
  locale,
  text,
}: {
  settings: ChatSettings;
  locale: Locale;
  text: WebChatText;
}) {
  const t = useT();
  const [scene, setScene] = useState<Scene>("start");
  const [now] = useState(() => Math.floor(Date.now() / 1000));

  const said = (id: number, type: number, content: string): ChatMessage => ({
    id,
    content,
    message_type: type,
    created_at: now,
    sender: null,
    attachments: [],
  });
  const talking = scene === "talk";
  const view: ChatView = {
    open: false,
    visitor: talking ? "returning" : "new",
    verified: false,
    loading: false,
    messages: talking
      ? [
          said(1, 0, t("settingsWebChat.sampleQuestion")),
          said(2, 1, t("settingsWebChat.sampleAnswer")),
        ]
      : [],
    pending: [],
    status: talking ? "open" : null,
    hasOlder: false,
    typing: null,
  };

  return (
    <div className="space-y-3">
      <SegmentedControl
        ariaLabel={t("settingsInboxes.preview")}
        size="sm"
        value={scene}
        onValueChange={setScene}
        options={[
          { value: "start", label: t("settingsWebChat.sceneStart") },
          { value: "talk", label: t("settingsWebChat.sceneTalk") },
          { value: "away", label: t("settingsWebChat.sceneAway") },
        ]}
      />
      {/* Somebody else's page, so not in the panel's colors. */}
      <div
        inert
        className={cn(
          "flex flex-col gap-4 rounded-md border border-border bg-[#dfe2e7] p-4",
          settings.position === "left" ? "items-start" : "items-end",
        )}
      >
        <div className="h-[min(30rem,calc(100vh-19rem))] min-h-[22rem] w-full max-w-[22.5rem] overflow-hidden rounded-[18px] shadow-[0_0_0_1px_rgb(0_0_0/.06),0_12px_48px_rgb(0_0_0/.24)]">
          <ChatWindow
            settings={{ ...settings, closed: scene === "away" }}
            text={text}
            locale={locale}
            view={view}
            actions={NO_ACTIONS}
          />
        </div>
        <span
          style={
            isNeon(settings.color)
              ? undefined
              : { background: settings.color, color: inkOn(settings.color) }
          }
          className={cn(
            "inline-flex h-[60px] min-w-[60px] items-center justify-center gap-2.5 rounded-full text-base font-semibold",
            // The same as `.neon` and `.button` in chat.js.
            isNeon(settings.color)
              ? "border-2 border-[#4f7dff] bg-[#070b1c] text-[#dbe4ff] shadow-[0_0_12px_rgb(61_107_255/.6),inset_0_0_12px_rgb(61_107_255/.4),0_8px_24px_rgb(0_0_0/.28)] [&_svg]:[filter:drop-shadow(0_0_1.5px_#3d6bff)_drop-shadow(0_0_5px_#3d6bff)]"
              : "shadow-[0_1px_2px_rgb(0_0_0/.16),0_8px_24px_rgb(0_0_0/.2)]",
            settings.launcher_text && "pl-5 pr-6",
          )}
        >
          <MessageCircle size={28} aria-hidden />
          {settings.launcher_text}
        </span>
      </div>
    </div>
  );
}
