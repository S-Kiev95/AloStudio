import Link from "next/link";

import { FloatingLogos } from "@/components/brand/floating-logos";
import { buttonVariants } from "@/components/ui/button";
import { FuzzyText } from "@/components/ui/fuzzy-text";
import { getT } from "@/lib/i18n/server";

/**
 * 404: "404" and the title in the AloStudio script, as cobalt neon that
 * fuzzes like a lost signal (FuzzyText), harder under the pointer.
 */
export default async function NotFound() {
  const t = await getT();
  return (
    <div className="min-h-dvh text-fg">
      <div className="relative flex min-h-dvh items-center justify-center overflow-hidden p-6">
        <FloatingLogos />
        <div
          data-bounce
          className="relative z-10 mx-auto flex max-w-xl flex-col items-center gap-2 text-center"
        >
          <h1 className="flex flex-col items-center">
            <FuzzyText
              fontSize="clamp(6rem, 22vw, 13rem)"
              fontWeight={400}
              baseIntensity={0.14}
              hoverIntensity={0.45}
              fuzzRange={26}
              intro
              className="fuzzy-neon font-script text-lit"
            >
              404
            </FuzzyText>
            <FuzzyText
              fontSize="clamp(2.4rem, 7vw, 4.25rem)"
              fontWeight={400}
              baseIntensity={0.1}
              hoverIntensity={0.4}
              fuzzRange={18}
              intro
              introDuration={1800}
              className="fuzzy-neon -mt-2 font-script text-lit"
            >
              {t("errors.notFoundTitle")}
            </FuzzyText>
          </h1>
          <p className="max-w-sm text-sm text-fg-muted">{t("errors.notFoundBody")}</p>
          <Link href="/" className={`${buttonVariants({ variant: "primary", size: "sm" })} mt-3`}>
            {t("errors.goHome")}
          </Link>
        </div>
      </div>
    </div>
  );
}
