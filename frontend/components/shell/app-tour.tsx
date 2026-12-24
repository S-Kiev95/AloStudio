"use client";

import { X } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { type MouseEvent, useEffect, useId, useLayoutEffect, useRef, useState } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import { useInboxes } from "@/lib/api/inboxes";
import { useSaveTourSeen } from "@/lib/api/profile";
import { useT } from "@/lib/i18n/provider";
import type { Translate } from "@/lib/i18n/translate";
import { prefersReducedMotion } from "@/lib/motion/neon-motion";
import { cn } from "@/lib/utils";

type Box = { x: number; y: number; w: number; h: number };
type Size = { w: number; h: number };

type Step = {
  title: string;
  text: string;
  /** `data-tour` of what it points at. Without one the card sits in the middle. */
  target?: string;
  /** That target is a row of the menu: the tour opens it. */
  inMenu?: boolean;
};

/** Between the card and what it points at, and between it and the screen's edge. */
const GAP = 14;
const EDGE = 12;

/** Where the card goes: beside a row of the menu if it fits, else under the
 *  target, else over it. Always inside the screen. */
export function placeCard(target: Box | null, card: Size, view: Size, beside = false): { x: number; y: number } {
  const inside = (value: number, size: number, limit: number) =>
    Math.max(EDGE, Math.min(value, limit - size - EDGE));
  if (!target) return { x: (view.w - card.w) / 2, y: Math.max(EDGE, (view.h - card.h) / 2) };
  if (beside && target.x + target.w + GAP + card.w + EDGE <= view.w) {
    return { x: target.x + target.w + GAP, y: inside(target.y + (target.h - card.h) / 2, card.h, view.h) };
  }
  const under = target.y + target.h + GAP;
  const fitsUnder = under + card.h + EDGE <= view.h;
  return {
    x: inside(target.x + (target.w - card.w) / 2, card.w, view.w),
    y: inside(fitsUnder ? under : target.y - GAP - card.h, card.h, view.h),
  };
}

const find = (target: string) => document.querySelector<HTMLElement>(`[data-tour="${target}"]`);

function boxOf(step: Step): Box | null {
  const el = step.target ? find(step.target) : null;
  if (!el) return null;
  const { left, top, width, height } = el.getBoundingClientRect();
  if (!step.inMenu) return { x: left - 4, y: top - 4, w: width + 8, h: height + 8 };
  // Where the row ends up, not where it is while the menu slides in: the
  // open menu rests on the left edge.
  const slid = el.closest(".sm-panel")?.getBoundingClientRect().left ?? 0;
  return { x: left - slid, y: top, w: width, h: height };
}

function stops(t: Translate, isAdmin: boolean): Step[] {
  const all: Step[] = [
    { target: "menu", title: t("shell.menuWord"), text: t("tour.menu") },
    { target: "calendar", inMenu: true, title: t("nav.calendar"), text: t("tour.calendar") },
    { target: "agent", inMenu: true, title: t("nav.agent"), text: t("tour.agent") },
    { target: "conversations", inMenu: true, title: t("nav.conversations"), text: t("tour.conversations") },
    { target: "crm", inMenu: true, title: t("nav.crm"), text: t("tour.crm") },
    {
      target: "settings",
      inMenu: true,
      title: t("nav.settings"),
      text: t(isAdmin ? "tour.settings" : "tour.settingsAgent"),
    },
    { target: "help", title: t("helpAssistant.title"), text: t("tour.help") },
  ];
  // The «?» is not there while the account has no AI set up.
  return all.filter((step) => step.target && find(step.target));
}

/** On the first visit, once the page under it can be seen (an account
 *  without a plan chooses one first): starts the tour. */
export function FirstVisit({ onStart }: { onStart: () => void }) {
  useEffect(onStart, [onStart]);
  return null;
}

/**
 * The tour of the app: a welcome, the main sections one by one in the menu,
 * and a first thing to do. A modal dialog over everything (what is behind
 * can't be clicked meanwhile) with a ring that glides from one stop to the
 * next. Styles: app/globals.css under `.app-tour`.
 */
export function AppTour({
  accountId,
  name,
  isAdmin,
  first,
  onMenu,
  onClose,
}: {
  accountId: string;
  /** The person's full name, for the welcome. */
  name: string;
  isAdmin: boolean;
  /** It came up on its own: once closed, it doesn't again. */
  first: boolean;
  /** Opens or closes the menu behind. */
  onMenu: (open: boolean) => void;
  onClose: () => void;
}) {
  const t = useT();
  const id = useId();
  const inboxes = useInboxes(accountId);
  const saveSeen = useSaveTourSeen();
  // Before the first stop, the welcome; after the last one, the goodbye.
  const [steps, setSteps] = useState<Step[]>([]);
  const [at, setAt] = useState(-1);
  const step = steps[at];
  const welcome = at < 0;

  const dialogRef = useRef<HTMLDialogElement>(null);
  const ringRef = useRef<HTMLDivElement>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const drawn = useRef<{ ring: Box; card: { x: number; y: number } } | null>(null);

  const next = () => {
    if (welcome) setSteps(stops(t, isAdmin));
    setAt((n) => n + 1);
  };
  const back = () => setAt((n) => Math.max(0, n - 1));
  const close = () => {
    if (first) saveSeen();
    onClose();
  };

  // Before anything is measured: a closed dialog has no size.
  useLayoutEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
    // Keys stay here: the menu behind listens on the document, and would
    // take Tab for itself while it is open.
    const keep = (e: KeyboardEvent) => e.stopPropagation();
    dialog.addEventListener("keydown", keep);
    return () => {
      dialog.removeEventListener("keydown", keep);
      if (typeof dialog.close === "function") dialog.close();
    };
  }, []);

  const inMenu = Boolean(step?.inMenu);
  useEffect(() => onMenu(inMenu), [inMenu, onMenu]);

  useEffect(() => {
    if (step?.target) find(step.target)?.scrollIntoView?.({ block: "center" });
    cardRef.current?.querySelector<HTMLElement>("[data-main]")?.focus({ preventScroll: true });
  }, [step, at]);

  // The ring and the card follow their target frame by frame, so they keep
  // up with the menu opening, the screen turning or the page scrolling.
  useLayoutEffect(() => {
    const dialog = dialogRef.current;
    const ring = ringRef.current;
    const card = cardRef.current;
    if (!dialog || !ring || !card) return;
    const still = prefersReducedMotion();
    let frame = 0;
    let last = performance.now();
    const draw = (now: number) => {
      const size = { w: card.offsetWidth, h: card.offsetHeight };
      const view = { w: dialog.clientWidth, h: dialog.clientHeight };
      const target = step ? boxOf(step) : null;
      const spot = placeCard(target, size, view, step?.inMenu);
      // With nothing to point at, the ring hides behind the card.
      const goal = target ?? { x: spot.x + size.w / 2, y: spot.y + size.h / 2, w: 0, h: 0 };
      const from = drawn.current;
      const k = !from || still ? 1 : 1 - Math.exp(-Math.max(0, now - last) / 75);
      const mix = (a: number, b: number) => (Math.abs(b - a) < 0.3 ? b : a + (b - a) * k);
      const shown = from
        ? {
            ring: {
              x: mix(from.ring.x, goal.x),
              y: mix(from.ring.y, goal.y),
              w: mix(from.ring.w, goal.w),
              h: mix(from.ring.h, goal.h),
            },
            card: { x: mix(from.card.x, spot.x), y: mix(from.card.y, spot.y) },
          }
        : { ring: goal, card: spot };
      drawn.current = shown;
      ring.style.transform = `translate(${shown.ring.x}px, ${shown.ring.y}px)`;
      ring.style.width = `${shown.ring.w}px`;
      ring.style.height = `${shown.ring.h}px`;
      card.style.transform = `translate(${Math.round(shown.card.x)}px, ${Math.round(shown.card.y)}px)`;
      last = now;
      frame = requestAnimationFrame(draw);
    };
    draw(last);
    return () => cancelAnimationFrame(frame);
  }, [step]);

  // What the ring lights up can be pressed to go on.
  function onClick(e: MouseEvent<HTMLDialogElement>) {
    const target = e.target === e.currentTarget && step ? boxOf(step) : null;
    if (!target) return;
    const across = e.clientX >= target.x && e.clientX <= target.x + target.w;
    if (across && e.clientY >= target.y && e.clientY <= target.y + target.h) next();
  }

  // Someone who signed up without a name has their email there.
  const firstName = name.includes("@") ? "" : (name.trim().split(/\s+/)[0] ?? "");
  const connect = isAdmin && !inboxes.data?.length;
  const title = step
    ? step.title
    : welcome
      ? firstName
        ? t("tour.welcome.titleNamed", { name: firstName })
        : t("tour.welcome.title")
      : t("tour.ready.title");
  const text = step
    ? step.text
    : welcome
      ? t("tour.welcome.text")
      : t(connect ? "tour.ready.connect" : "tour.ready.again");

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-text`}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={onClick}
      className="app-tour"
    >
      <div ref={ringRef} className="app-tour-ring" data-lit={step ? "" : undefined} aria-hidden />
      {/* Solid, not glass like the other dialogs: over that much darkness the
          light theme's white turns grey and its text falls short of AA. */}
      <div
        ref={cardRef}
        className={cn(
          "absolute left-0 top-0 max-h-[calc(100dvh-1.5rem)] max-w-[calc(100vw-1.5rem)] overflow-y-auto rounded-panel border border-glass bg-surface text-fg shadow-menu",
          step ? "w-80 p-4" : "w-[26rem] p-6",
        )}
      >
        <div aria-live="polite">
          {welcome ? (
            <Image
              src="/brand/alostudio-icon-192.png"
              unoptimized
              alt=""
              width={56}
              height={56}
              className="mb-4 h-14 w-14 rounded-full"
            />
          ) : null}
          <h2
            id={`${id}-title`}
            className={cn(
              "font-medium leading-snug text-fg text-balance",
              step ? "text-base" : "text-xl",
              !welcome && "pr-9",
            )}
          >
            {title}
          </h2>
          <p id={`${id}-text`} className="mt-1.5 text-sm leading-relaxed text-fg-muted text-pretty">
            {text}
          </p>
        </div>
        <button
          type="button"
          aria-label={t("tour.close")}
          onClick={close}
          className="absolute right-1.5 top-1.5 inline-flex h-11 w-11 items-center justify-center rounded-control text-fg-muted transition-colors hover:bg-hover-glass hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-neon"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>

        {step ? (
          <div className="mt-4 flex items-center gap-2">
            <p className="flex-1 text-xs tabular-nums text-fg-muted">
              {t("tour.step", { at: at + 1, total: steps.length })}
            </p>
            {at > 0 ? (
              <Button type="button" variant="ghost" size="sm" onClick={back}>
                {t("tour.back")}
              </Button>
            ) : null}
            <Button type="button" size="sm" onClick={next} data-main>
              {t("tour.next")}
            </Button>
          </div>
        ) : (
          <div className="mt-6 flex flex-wrap-reverse justify-end gap-2 max-sm:[&>*]:grow">
            <Button type="button" variant="secondary" onClick={close}>
              {t(welcome ? "tour.welcome.later" : "tour.ready.explore")}
            </Button>
            {welcome ? (
              <Button type="button" onClick={next} data-main>
                {t("tour.welcome.start")}
              </Button>
            ) : (
              <Link
                data-main
                href={`/accounts/${accountId}/${connect ? "settings/inboxes/new" : "conversations"}`}
                onClick={close}
                className={buttonVariants()}
              >
                {t(connect ? "tour.ready.connectButton" : "overview.openInbox")}
              </Link>
            )}
          </div>
        )}
      </div>
    </dialog>
  );
}
