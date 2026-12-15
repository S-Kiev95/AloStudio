"use client";

import { useEffect, useState } from "react";

import { AnimatedContent } from "@/components/public/animated-content";
import { Lanyard } from "@/components/public/lanyard";

/**
 * «Sobre nosotros»: the team, each person as an ID card hanging from a cobalt
 * band printed with the AloStudio mark, that visitors can drag, throw and
 * click to flip. Until the real card artwork arrives every card shows the
 * AloStudio mark; swap `front` / `back` per person (files in /public/team).
 */

type Member = {
  /** Shown to screen readers; the card itself is a canvas. */
  label: string;
  front: string;
  back?: string;
};

const PLACEHOLDER = "/brand/alostudio-icon-1024.png";

const TEAM: Member[] = [
  { label: "Tarjeta del equipo 1", front: PLACEHOLDER },
  { label: "Tarjeta del equipo 2", front: PLACEHOLDER },
  { label: "Tarjeta del equipo 3", front: PLACEHOLDER },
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

export function AboutSection({ titleClassName }: { titleClassName: string }) {
  const strapPrint = useStrapPrint();

  return (
    <section
      id="nosotros"
      aria-labelledby="nosotros-title"
      className="scroll-mt-24 overflow-x-clip border-t border-glass py-20 sm:py-24"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="max-w-2xl">
          <h2 id="nosotros-title" className={titleClassName}>
            Sobre nosotros
          </h2>
          <p className="mt-4 text-pretty text-base leading-relaxed text-fg-muted">
            Las personas detrás de AloStudio. Agarrá una tarjeta, tirala o tocala para darla vuelta.
          </p>
        </div>

        <AnimatedContent
          distance={60}
          stagger={0.12}
          className="mt-6 grid gap-2 sm:grid-cols-2 lg:grid-cols-3"
        >
          {TEAM.map((member) => (
            <div key={member.label} role="img" aria-label={member.label} className="h-[440px] sm:h-[520px]">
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
            </div>
          ))}
        </AnimatedContent>
      </div>
    </section>
  );
}
