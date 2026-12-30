"use client";

import { Languages } from "lucide-react";

import { Listbox } from "@/components/ui/listbox";
import { LOCALE_NAMES, LOCALES, type Locale } from "@/lib/i18n/config";
import { useT } from "@/lib/i18n/provider";
import { publicHref, type PublicPath } from "@/lib/i18n/public-url";

const OPTIONS = LOCALES.map((code) => ({
  value: code,
  label: LOCALE_NAMES[code],
  lang: code,
}));

/**
 * Language picker of the public site. Each language has its own address, so
 * it goes there with a full load: the root layout (`<html lang>`, the
 * dictionary) is not rendered again on a client navigation. The middleware
 * remembers the choice.
 */
export function PublicLanguage({ locale, path }: { locale: Locale; path: PublicPath }) {
  const t = useT();
  return (
    <Listbox
      value={locale}
      onChange={(next) => window.location.assign(publicHref(next, path) + window.location.hash)}
      options={OPTIONS}
      variant="compact"
      // On the header's glass already (see PublicHeader for the iPhone).
      className="backdrop-filter-none max-[339px]:gap-1 max-[339px]:px-1.5"
      align="end"
      aria-label={`${t("auth.language")}: ${LOCALE_NAMES[locale]}`}
      triggerLabel={locale.toUpperCase()}
      leadingIcon={<Languages className="hidden h-4 w-4 shrink-0 xl:block" aria-hidden />}
    />
  );
}
