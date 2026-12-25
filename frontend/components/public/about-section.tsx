"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

import { AnimatedContent } from "@/components/public/animated-content";
import { useStartTurn } from "@/lib/hooks/use-start-turn";
import type { LandingText } from "@/lib/i18n/landing/es";

// It brings three.js along, which the page can open without.
const Lanyard = dynamic(() => import("@/components/public/lanyard").then((module) => module.Lanyard), {
  ssr: false,
});

/**
 * «Sobre nosotros»: the team, each person as an ID card hanging from a cobalt
 * band printed with the AloStudio mark, that visitors can drag, throw and
 * click to flip. Until the real card artwork arrives every card shows the
 * AloStudio mark; swap `front` / `back` per person (files in /public/team).
 */

type Member = {
  front: string;
  back?: string;
};

const PLACEHOLDER = "/brand/alostudio-icon-1024.png";

const TEAM: Member[] = [
  { front: PLACEHOLDER },
  { front: PLACEHOLDER },
  { front: PLACEHOLDER },
];

/** How far a swinging card may travel past its column before it is clipped. */
const CARD_BLEED = 180;

/**
 * Paints one repeat of the band print: the round app icon and the
 * «AloStudio» script wordmark, white on cobalt. The image's height spans the
 * band's width and the Lanyard repeats it along the band.
 */
function useStrapPrint() {
  const [print, setPrint] = useState<string>();

  useEffect(() => {
    let alive = true;
    const icon = new Image();
    icon.src = "/brand/alostudio-icon-192.png";
    const family =
      getComputedStyle(document.documentElement).getPropertyValue("--font-script").trim() || "cursive";

    const draw = async () => {
      await Promise.all([
        icon.decode().catch(() => undefined),
        document.fonts?.load(`120px ${family}`).catch(() => undefined),
      ]);
      if (!alive) return;
      const canvas = document.createElement("canvas");
      canvas.width = 720;
      canvas.height = 160;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.fillStyle = "#2f5bf0";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      // Woven edges, a shade darker.
      ctx.fillStyle = "rgba(10, 25, 90, 0.35)";
      ctx.fillRect(0, 0, canvas.width, 10);
      ctx.fillRect(0, canvas.height - 10, canvas.width, 10);
      if (icon.naturalWidth) {
        ctx.save();
        ctx.beginPath();
        ctx.arc(110, 80, 50, 0, Math.PI * 2);
        ctx.clip();
        ctx.drawImage(icon, 60, 30, 100, 100);
        ctx.restore();
      }
      ctx.fillStyle = "#ffffff";
      ctx.textBaseline = "middle";
      ctx.font = `96px ${family}`;
      ctx.fillText("AloStudio", 190, 88);
      setPrint(canvas.toDataURL("image/png"));
    };
    void draw();
    return () => {
      alive = false;
    };
  }, []);

  return print;
}

export function AboutSection({
  text,
  titleClassName,
}: {
  text: LandingText["about"];
  titleClassName: string;
}) {
  const strapPrint = useStrapPrint();
  const sectionRef = useRef<HTMLElement>(null);
  const started = useStartTurn(sectionRef);

  return (
    <section
      ref={sectionRef}
      id="nosotros"
      aria-labelledby="nosotros-title"
      className="scroll-mt-24 overflow-x-clip border-t border-glass py-20 sm:py-24"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="max-w-2xl">
          <h2 id="nosotros-title" className={titleClassName}>
            {text.title}
          </h2>
          <p className="mt-4 text-pretty text-base leading-relaxed text-fg-muted">
            {text.text}
          </p>
        </div>

        <AnimatedContent
          distance={60}
          stagger={0.12}
          className="mt-6 grid gap-2 sm:grid-cols-2 lg:grid-cols-3"
        >
          {TEAM.map((member, i) => (
            <div key={i}
              role="img"
              // The card itself is a canvas: this is for screen readers.
              aria-label={text.card.replace("{n}", String(i + 1))}
              className="h-[440px] sm:h-[520px]"
            >
              {started ? (
                <Lanyard
                  frontImage={member.front}
                  backImage={member.back}
                  imageFit="contain"
                  cardColor="#0b1024"
                  strapColor="#2f5bf0"
                  strapImage={strapPrint}
                  strapWidth={0.9}
                  finish="glossy"
                  size={0.62}
                  strapLength={0.45}
                  bleed={CARD_BLEED}
                />
              ) : null}
            </div>
          ))}
        </AnimatedContent>
      </div>
    </section>
  );
}
