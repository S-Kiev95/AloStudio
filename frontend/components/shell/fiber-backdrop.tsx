"use client";

import { useEffect, useState } from "react";

import { GhostFibers } from "@/components/ui/ghost-fibers";
import { useStartTurn } from "@/lib/hooks/use-start-turn";
import { PHONE_SCREEN } from "@/lib/phone";

type Look = { dark: boolean; core: string };

function readLook(): Look {
  const root = document.documentElement;
  const core = getComputedStyle(root).getPropertyValue("--neon-core-rgb").trim() || "61 107 255";
  return { dark: root.classList.contains("dark"), core: `rgb(${core})` };
}

/**
 * Site-wide background: cobalt GhostFibers ribbons on a fixed layer behind
 * every page (landing and panel). Glowing light in the dark theme, cobalt ink
 * in the light one; follows theme switches live. Phones keep the plain
 * background instead.
 */
export function FiberBackdrop() {
  const [look, setLook] = useState<Look | null>(null);
  const started = useStartTurn();

  useEffect(() => {
    const phone = window.matchMedia(PHONE_SCREEN);
    const update = () => setLook(phone.matches ? null : readLook());
    update();
    phone.addEventListener?.("change", update);
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => {
      phone.removeEventListener?.("change", update);
      observer.disconnect();
    };
  }, []);

  if (!look || !started) return null;
  return (
    <div aria-hidden className="fiber-backdrop">
      <GhostFibers
        key={look.dark ? "dark" : "light"}
        glowColor={look.core}
        lightMode={!look.dark}
        brightness={look.dark ? 0.9 : 0.55}
        threads={60}
        particles={0.4}
        pulseOnClick={false}
      />
    </div>
  );
}
