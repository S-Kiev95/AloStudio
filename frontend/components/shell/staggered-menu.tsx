"use client";

// After React Bits «StaggeredMenu» (https://reactbits.dev): colored layers
// slide in one after another, then the panel, then its rows rise into place.
// Here it is AloStudio's navigation: the panel holds whatever the shell puts
// in it (the same nav as before), the layers use the theme's cobalt, and the
// toggle is the round icon with ">>" to open and "<<" to close. Styles: app/globals.css under `.sm-`.

import { gsap } from "gsap";
import { ChevronsLeft, ChevronsRight } from "lucide-react";
import Image from "next/image";
import { type ReactNode, type RefObject, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

const useIsomorphicLayoutEffect = typeof window !== "undefined" ? useLayoutEffect : useEffect;
const reduced = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/** Closed: AloStudio's round icon with ">>" opens the menu. Open (inside the
 *  panel): "<<" closes it. Same component both ways, driven by `open`. */
export function MenuToggle({
  open,
  onClick,
  buttonRef,
  className,
}: {
  open: boolean;
  onClick: () => void;
  buttonRef?: RefObject<HTMLButtonElement | null>;
  className?: string;
}) {
  const t = useT();
  return (
    <button
      ref={buttonRef}
      type="button"
      onClick={onClick}
      aria-expanded={open}
      aria-controls="staggered-menu-panel"
      aria-label={open ? t("shell.closeMenu") : t("shell.openMenu")}
      title={open ? t("shell.closeMenu") : t("shell.openMenu")}
      className={cn(
        "sm-toggle group inline-flex h-11 shrink-0 items-center gap-1 rounded-full px-1.5 text-fg-muted transition-colors hover:bg-hover-glass hover:text-fg",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
        className,
      )}
    >
      {open ? (
        <ChevronsLeft className="h-5 w-5 transition-transform group-hover:-translate-x-0.5" aria-hidden />
      ) : (
        <>
          <Image
            src="/brand/alostudio-icon-192.png"
            unoptimized
            alt=""
            width={36}
            height={36}
            className="h-9 w-9 rounded-full shadow-[0_0_14px_rgba(80,120,255,0.45)]"
          />
          <ChevronsRight className="h-5 w-5 transition-transform group-hover:translate-x-0.5" aria-hidden />
        </>
      )}
    </button>
  );
}

/**
 * The panel itself, fixed on the left. Kept mounted so it can slide out;
 * while closed it is `inert`. Rows to stagger carry `data-sm-item` inside a
 * `.sm-item-wrap` (see SidebarNav's `staggered`).
 */
export function StaggeredMenu({
  open,
  onClose,
  header,
  children,
  returnFocusRef,
}: {
  open: boolean;
  onClose: () => void;
  /** The top of the panel, left of its own close toggle (the brand). */
  header?: ReactNode;
  children: ReactNode;
  returnFocusRef?: RefObject<HTMLElement | null>;
}) {
  const t = useT();
  const rootRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const [shown, setShown] = useState(open);
  const wasOpen = useRef(open);

  const layers = useCallback(() => Array.from(rootRef.current?.querySelectorAll<HTMLElement>(".sm-prelayer") ?? []), []);

  useIsomorphicLayoutEffect(() => {
    const panel = panelRef.current;
    if (!panel) return;
    gsap.set([...layers(), panel], { xPercent: -100 });
  }, [layers]);

  useIsomorphicLayoutEffect(() => {
    const panel = panelRef.current;
    const root = rootRef.current;
    if (!panel || !root || open === wasOpen.current) return;
    wasOpen.current = open;
    const items = Array.from(panel.querySelectorAll<HTMLElement>("[data-sm-item]"));
    const backdrop = root.querySelector<HTMLElement>(".sm-backdrop");
    const motion = !reduced();
    let tl: gsap.core.Timeline | gsap.core.Tween;
    if (open) {
      setShown(true);
      delete panel.dataset.settled;
      const prelayers = layers();
      if (!motion) {
        gsap.set([...prelayers, panel], { xPercent: 0 });
        gsap.set(items, { yPercent: 0, rotate: 0, "--sm-num-opacity": 1 });
        if (backdrop) gsap.set(backdrop, { opacity: 1 });
        panel.dataset.settled = "";
        // With reduced motion app/globals.css gives every property a 0.01 ms
        // transition, `visibility` too: the panel can't take focus until
        // that is over.
        const focus = window.setTimeout(() => closeRef.current?.focus({ preventScroll: true }), 50);
        return () => window.clearTimeout(focus);
      }
      gsap.set(items, { yPercent: 140, rotate: 10, "--sm-num-opacity": 0 });
      const timeline = gsap.timeline({
        onComplete: () => {
          panel.dataset.settled = "";
        },
      });
      if (backdrop) timeline.fromTo(backdrop, { opacity: 0 }, { opacity: 1, duration: 0.4, ease: "power2.out" }, 0);
      prelayers.forEach((el, i) => {
        timeline.fromTo(el, { xPercent: -100 }, { xPercent: 0, duration: 0.5, ease: "power4.out" }, i * 0.07);
      });
      const panelAt = (prelayers.length - 1) * 0.07 + 0.08;
      timeline.fromTo(panel, { xPercent: -100 }, { xPercent: 0, duration: 0.65, ease: "power4.out" }, panelAt);
      const itemsAt = panelAt + 0.65 * 0.15;
      timeline.to(items, { yPercent: 0, rotate: 0, duration: 1, ease: "power4.out", stagger: 0.045 }, itemsAt);
      timeline.to(items, { "--sm-num-opacity": 1, duration: 0.6, ease: "power2.out", stagger: 0.04 }, itemsAt + 0.1);
      tl = timeline;
      closeRef.current?.focus({ preventScroll: true });
    } else {
      delete panel.dataset.settled;
      const done = () => {
        setShown(false);
        returnFocusRef?.current?.focus({ preventScroll: true });
      };
      if (!motion) {
        gsap.set([...layers(), panel], { xPercent: -100 });
        done();
        return;
      }
      tl = gsap.to([...layers(), panel], {
        xPercent: -100,
        duration: 0.32,
        ease: "power3.in",
        overwrite: "auto",
        onComplete: done,
      });
      if (backdrop) gsap.to(backdrop, { opacity: 0, duration: 0.32, ease: "power2.in" });
    }
    return () => {
      tl.kill();
    };
  }, [open, layers, returnFocusRef]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      // Tab goes round inside the menu: the page behind is covered.
      if (e.key !== "Tab") return;
      const stops = Array.from(
        panelRef.current?.querySelectorAll<HTMLElement>("a[href], button:not([disabled])") ?? [],
      ).filter((el) => el.checkVisibility?.() ?? true);
      const first = stops[0];
      const last = stops[stops.length - 1];
      if (!first || !last) return;
      const at = document.activeElement;
      const inside = panelRef.current?.contains(at);
      if (!inside || at === (e.shiftKey ? first : last)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <div
      ref={rootRef}
      className="sm-root fixed inset-0 z-40"
      data-open={open ? "" : undefined}
      style={{ visibility: shown || open ? "visible" : "hidden" }}
      inert={!open}
    >
      <button type="button" tabIndex={-1} aria-label={t("shell.closeMenu")} className="sm-backdrop" onClick={onClose} />
      <div className="sm-prelayers" aria-hidden="true">
        <div className="sm-prelayer sm-prelayer-1" />
        <div className="sm-prelayer sm-prelayer-2" />
      </div>
      <aside id="staggered-menu-panel" ref={panelRef} className="sm-panel" aria-label={t("nav.main")}>
        <div className="flex items-center justify-between gap-2 px-[14px] pb-5 pt-[18px]">
          {header}
          <MenuToggle open={open} onClick={onClose} buttonRef={closeRef} />
        </div>
        {children}
      </aside>
    </div>
  );
}
