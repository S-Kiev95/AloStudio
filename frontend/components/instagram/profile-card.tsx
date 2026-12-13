"use client";

import { Plus, X } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/lib/api/errors";
import {
  ICE_BREAKERS_MAX,
  type MenuItem,
  MENU_MAX,
  MENU_TITLE_MAX,
  QUESTION_MAX,
  useInstagramProfile,
  useSaveInstagramProfile,
} from "@/lib/api/instagram-profile";
import { useT } from "@/lib/i18n/provider";

/** Ice breakers and the persistent menu of an Instagram inbox (F21). */
export function InstagramProfileCard({
  accountId,
  inboxId,
}: {
  accountId: string;
  inboxId: number;
}) {
  const t = useT();
  const profile = useInstagramProfile(accountId, inboxId);
  const save = useSaveInstagramProfile(accountId, inboxId);
  const [questions, setQuestions] = useState<string[]>([]);
  const [menu, setMenu] = useState<MenuItem[]>([]);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (profile.data) {
      setQuestions(profile.data.ice_breakers);
      setMenu(profile.data.menu);
    }
  }, [profile.data]);

  function changed() {
    setSaved(false);
    save.reset();
  }

  function submit() {
    save.mutate(
      { ice_breakers: questions, menu },
      { onSuccess: () => setSaved(true) },
    );
  }

  const loadError =
    profile.error instanceof ApiError ? profile.error.message : profile.error ? t("instagram.profile.loadFailed") : null;
  const saveError =
    save.error instanceof ApiError ? save.error.message : save.error ? t("instagram.profile.saveFailed") : null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{t("instagram.profile.title")}</CardTitle>
        <p className="mt-1 text-sm text-fg-muted">{t("instagram.profile.hint")}</p>
      </CardHeader>
      <CardContent className="space-y-5">
        {profile.isLoading ? <p className="text-sm text-fg-muted">{t("instagram.profile.loading")}</p> : null}
        {loadError ? (
          <p role="alert" className="text-sm text-danger">
            {loadError}
          </p>
        ) : null}

        <section className="space-y-2" aria-labelledby="ig-ice-breakers">
          <h3 id="ig-ice-breakers" className="text-sm font-semibold text-fg">
            {t("instagram.profile.iceBreakers")}
          </h3>
          <p className="text-xs text-fg-muted">{t("instagram.profile.iceBreakersHint")}</p>
          {questions.map((q, i) => (
            <div key={i} className="flex items-center gap-2">
              <Input
                value={q}
                maxLength={QUESTION_MAX}
                aria-label={t("instagram.profile.question", { n: i + 1 })}
                placeholder={t("instagram.profile.questionPlaceholder")}
                onChange={(e) => {
                  changed();
                  setQuestions(questions.map((x, j) => (j === i ? e.target.value : x)));
                }}
              />
              <button
                type="button"
                onClick={() => {
                  changed();
                  setQuestions(questions.filter((_, j) => j !== i));
                }}
                aria-label={t("instagram.profile.removeQuestion", { n: i + 1 })}
                className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
              >
                <X className="h-4 w-4" aria-hidden />
              </button>
            </div>
          ))}
          {questions.length < ICE_BREAKERS_MAX ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                changed();
                setQuestions([...questions, ""]);
              }}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden />
              {t("instagram.profile.addQuestion")}
            </Button>
          ) : null}
        </section>

        <section className="space-y-2" aria-labelledby="ig-menu">
          <h3 id="ig-menu" className="text-sm font-semibold text-fg">
            {t("instagram.profile.menu")}
          </h3>
          <p className="text-xs text-fg-muted">{t("instagram.profile.menuHint")}</p>
          {menu.map((m, i) => (
            <div key={i} className="flex items-center gap-2">
              <Input
                value={m.title}
                maxLength={MENU_TITLE_MAX}
                aria-label={t("instagram.profile.option", { n: i + 1 })}
                placeholder={t("instagram.profile.optionPlaceholder")}
                onChange={(e) => {
                  changed();
                  setMenu(menu.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)));
                }}
              />
              <Input
                type="url"
                value={m.url}
                aria-label={t("instagram.profile.optionLink", { n: i + 1 })}
                placeholder={t("instagram.profile.optionLinkPlaceholder")}
                onChange={(e) => {
                  changed();
                  setMenu(menu.map((x, j) => (j === i ? { ...x, url: e.target.value } : x)));
                }}
              />
              <button
                type="button"
                onClick={() => {
                  changed();
                  setMenu(menu.filter((_, j) => j !== i));
                }}
                aria-label={t("instagram.profile.removeOption", { n: i + 1 })}
                className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
              >
                <X className="h-4 w-4" aria-hidden />
              </button>
            </div>
          ))}
          {menu.length < MENU_MAX ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                changed();
                setMenu([...menu, { title: "", url: "" }]);
              }}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden />
              {t("instagram.profile.addOption")}
            </Button>
          ) : null}
        </section>

        <div className="flex items-center gap-3">
          <Button type="button" onClick={submit} disabled={save.isPending || profile.isLoading}>
            {save.isPending ? t("instagram.profile.saving") : t("instagram.profile.save")}
          </Button>
          {saved ? <span className="text-sm text-success">{t("instagram.profile.saved")}</span> : null}
        </div>
        {saveError ? (
          <p role="alert" className="text-sm text-danger">
            {saveError}
          </p>
        ) : null}
        <p className="text-xs text-fg-muted">{t("instagram.profile.refreshNote")}</p>
      </CardContent>
    </Card>
  );
}
