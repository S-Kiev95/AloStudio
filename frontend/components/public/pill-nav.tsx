"use client";

import Link from "next/link";
import {
  type CSSProperties,
  type ElementType,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
  type FocusEvent as ReactFocusEvent,
  type ReactNode,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

/**
 * PillNav — a pill-shaped navigation bar with a round logo bubble beside it
 * (React Bits «PillNav»). Hovering an item rises a cobalt circle through its
 * pill as the label rolls over; a small dot slides to the current page. When
 * the links no longer fit they fold into a menu button with a panel.
 *
 * Colors come from the theme tokens in globals.css (`.pill-nav` block), so it
 * follows the light and dark themes; the highlight is the brand cobalt.
 */

export type PillNavItem = {
  label: string;
  href?: string;
  icon?: ReactNode;
  ariaLabel?: string;
};

type Size = "sm" | "md" | "lg";

const SIZES: Record<Size, Record<string, string>> = {
  sm: {
    "--pn-h": "36px",
    "--pn-pad": "3px",
    "--pn-inner": "30px",
    "--pn-x": "12px",
    "--pn-font": "13px",
    "--pn-gap": "6px",
    "--pn-mark": "22px",
  },
  md: {
    "--pn-h": "44px",
    "--pn-pad": "4px",
    "--pn-inner": "36px",
    "--pn-x": "16px",
    "--pn-font": "14px",
    "--pn-gap": "8px",
    "--pn-mark": "28px",
  },
  lg: {
    "--pn-h": "52px",
    "--pn-pad": "5px",
    "--pn-inner": "42px",
    "--pn-x": "20px",
    "--pn-font": "15px",
    "--pn-gap": "10px",
    "--pn-mark": "32px",
  },
};

const EASE_OUT = "cubic-bezier(0.22, 1, 0.36, 1)";

const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));

const readVar = (element: Element, name: string) =>
  parseFloat(getComputedStyle(element).getPropertyValue(name)) || 0;

const reducedMotion = () =>
  typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

type Engine = {
  enter: (index: number, event?: ReactPointerEvent) => void;
  leave: () => void;
  focus: (index: number, event?: ReactFocusEvent) => void;
  blur: () => void;
  press: (event?: ReactPointerEvent) => void;
  release: () => void;
  refresh: () => void;
};

type PillNavProps = {
  items: PillNavItem[];
  logo?: ReactNode;
  logoAlt?: string;
  logoHref?: string;
  /** Marks the item with this href as current. Leave out to track clicks. */
  activeHref?: string;
  defaultActiveIndex?: number;
  onItemClick?: (item: PillNavItem, index: number, event: ReactMouseEvent) => void;
  /**
   * What draws the links; Next's `Link` unless told otherwise. A Server
   * Component must not pass a component here: it reaches the menu as a
   * reference to its module, and when that code is still loading as the
   * page's data arrives, React redoes the element around the menu while
   * hydrating, matches it against this <nav> and redraws the whole page
   * (minified React error #418).
   */
  linkComponent?: ElementType;
  size?: Size;
  bounce?: number;
  intro?: boolean;
  collapse?: "auto" | "always" | "never";
  ariaLabel?: string;
  openLabel?: string;
  closeLabel?: string;
  className?: string;
  style?: CSSProperties;
};

export function PillNav({
  items,
  logo,
  logoAlt = "Logo",
  logoHref = "/",
  activeHref,
  defaultActiveIndex = 0,
  onItemClick,
  linkComponent: LinkComponent = Link,
  size = "md",
  bounce = 0.3,
  intro = true,
  collapse = "auto",
  ariaLabel = "Navegación principal",
  openLabel = "Abrir menú",
  closeLabel = "Cerrar menú",
  className = "",
  style,
}: PillNavProps) {
  const panelId = useId();
  const rootRef = useRef<HTMLElement>(null);
  const barRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const dotRef = useRef<HTMLSpanElement>(null);
  const logoRef = useRef<HTMLSpanElement>(null);
  const markRef = useRef<HTMLSpanElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const measureRef = useRef<HTMLDivElement>(null);
  const measureListRef = useRef<HTMLDivElement>(null);
  const slotRefs = useRef<(HTMLLIElement | null)[]>([]);
  const engineRef = useRef<Engine | null>(null);
  const introRef = useRef(intro);
  const slideRef = useRef(false);
  const pendingRef = useRef<boolean | null>(null);
  const [selected, setSelected] = useState(defaultActiveIndex);
  const [collapsed, setCollapsed] = useState(collapse === "always");
  const [open, setOpen] = useState(false);
  const [panelShown, setPanelShown] = useState(false);

  const controlled = activeHref !== undefined;
  const activeIndex = controlled ? items.findIndex((item) => item.href === activeHref) : selected;
  const hasLogo = Boolean(logo);

  const settingsRef = useRef({ activeIndex, bounce: clamp(bounce, 0, 1) });
  settingsRef.current = { activeIndex, bounce: clamp(bounce, 0, 1) };

  // Hover state and the sliding dot (spring-driven, one rAF loop while busy).
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return undefined;
    const reduce = reducedMotion();
    const state = {
      dotX: 0,
      dotVelocity: 0,
      dotAlpha: 0,
      hover: -1,
      focus: false,
      waiting: slideRef.current && !reduce,
    };
    slideRef.current = false;
    const rects: { left: number; width: number }[] = [];
    let raf = 0;
    let last = 0;

    const measure = () => {
      slotRefs.current.forEach((slot, index) => {
        if (!slot) return;
        rects[index] = { left: slot.offsetLeft, width: slot.offsetWidth };
        const reach = Math.ceil(2 * Math.sqrt((slot.offsetWidth / 2) ** 2 + slot.offsetHeight ** 2)) + 2;
        slot.style.setProperty("--pn-fill", `${reach}px`);
      });
    };

    const sync = () => {
      const s = settingsRef.current;
      slotRefs.current.forEach((slot, index) => {
        if (!slot) return;
        slot.toggleAttribute("data-hover", state.hover === index);
      });
      root.toggleAttribute("data-dot-lit", state.hover >= 0 && state.hover === s.activeIndex);
    };

    const render = () => {
      const dot = dotRef.current;
      if (!dot) return;
      const pull = clamp(Math.abs(state.dotVelocity) / 700, 0, 2.2);
      dot.style.transform = `translate3d(${state.dotX}px, 0, 0) scaleX(${1 + pull})`;
      dot.style.opacity = `${state.dotAlpha}`;
    };

    const tick = (now: number) => {
      raf = 0;
      const s = settingsRef.current;
      const dt = last ? Math.min(0.05, (now - last) / 1000) : 1 / 60;
      last = now;
      let busy = false;
      const target = rects[s.activeIndex];
      if (target && !state.waiting) {
        const center = target.left + target.width / 2;
        if (state.dotAlpha < 0.02) {
          state.dotX = center;
          state.dotVelocity = 0;
        }
        if (reduce) {
          state.dotX = center;
          state.dotVelocity = 0;
        } else {
          const k = 360;
          const steps = Math.ceil(dt / (1 / 240));
          const h = dt / steps;
          for (let i = 0; i < steps; i++) {
            state.dotVelocity +=
              (-k * (state.dotX - center) - 2 * (1 - 0.5 * s.bounce) * Math.sqrt(k) * state.dotVelocity) * h;
            state.dotX += state.dotVelocity * h;
          }
        }
        state.dotAlpha += (1 - state.dotAlpha) * (reduce ? 1 : 1 - Math.exp(-dt / 0.1));
        if (Math.abs(state.dotX - center) > 0.05 || Math.abs(state.dotVelocity) > 0.5 || state.dotAlpha < 0.999)
          busy = true;
      } else {
        state.dotAlpha += (0 - state.dotAlpha) * (reduce ? 1 : 1 - Math.exp(-dt / 0.1));
        if (state.dotAlpha > 0.002) busy = true;
        else state.dotAlpha = 0;
      }
      render();
      if (busy) raf = requestAnimationFrame(tick);
    };

    const wake = () => {
      if (!raf) {
        last = 0;
        raf = requestAnimationFrame(tick);
      }
    };

    const engine: Engine = {
      enter: (index, event) => {
        if (event?.pointerType === "touch") return;
        state.hover = index;
        state.focus = false;
        sync();
      },
      leave: () => {
        if (state.focus) return;
        state.hover = -1;
        sync();
      },
      focus: (index, event) => {
        const target = event?.target;
        const visible = target instanceof Element && target.matches(":focus-visible");
        state.focus = visible;
        state.hover = visible ? index : state.hover;
        sync();
      },
      blur: () => {
        if (!state.focus) return;
        state.focus = false;
        state.hover = -1;
        sync();
      },
      press: () => {},
      release: () => {},
      refresh: () => {
        measure();
        sync();
        wake();
      },
    };
    engineRef.current = engine;

    measure();
    sync();
    render();
    wake();

    let timer = 0;
    if (state.waiting) {
      timer = window.setTimeout(() => {
        state.waiting = false;
        wake();
      }, 420);
    }

    const resizeObserver =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(() => {
            measure();
            render();
            wake();
          });
    if (trackRef.current) resizeObserver?.observe(trackRef.current);
    document.fonts?.ready?.then(() => engine.refresh()).catch(() => {});

    return () => {
      cancelAnimationFrame(raf);
      window.clearTimeout(timer);
      resizeObserver?.disconnect();
      engineRef.current = null;
    };
  }, [collapsed, items.length]);

  useEffect(() => {
    engineRef.current?.refresh();
  });

  // Fold the links into a menu button when they no longer fit.
  useLayoutEffect(() => {
    const root = rootRef.current;
    const measureEl = measureRef.current;
    if (!root || !measureEl) return undefined;
    const evaluate = () => {
      if (collapse === "always" || collapse === "never") {
        setCollapsed(collapse === "always");
        return;
      }
      const parent = root.parentElement;
      if (!parent) return;
      const styles = getComputedStyle(parent);
      const available =
        parent.clientWidth - (parseFloat(styles.paddingLeft) || 0) - (parseFloat(styles.paddingRight) || 0);
      const listWidth = measureListRef.current?.offsetWidth ?? 0;
      const height = readVar(root, "--pn-h");
      const pad = readVar(root, "--pn-pad");
      const gap = readVar(root, "--pn-gap");
      const need = (hasLogo ? height + gap : 0) + listWidth + pad * 2;
      const next = need > available + 0.5;
      if (introRef.current && next !== collapsed) pendingRef.current = next;
      setCollapsed(next);
    };
    evaluate();
    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(evaluate);
    if (root.parentElement) observer.observe(root.parentElement);
    observer.observe(measureEl);
    return () => observer.disconnect();
  }, [collapse, collapsed, hasLogo, size]);

  // Intro: the logo pops in and the bar unrolls.
  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root || !introRef.current) return;
    if (pendingRef.current !== null && pendingRef.current !== collapsed) return;
    pendingRef.current = null;
    introRef.current = false;
    if (reducedMotion() || typeof Element.prototype.animate !== "function") return;
    const pop = (element: HTMLElement | null, delay: number) =>
      element?.animate(
        [
          { opacity: 0, transform: "scale(0.6)" },
          { opacity: 1, transform: "scale(1)" },
        ],
        { duration: 700, delay, easing: "cubic-bezier(0.34, 1.56, 0.64, 1)", fill: "backwards" },
      );
    pop(logoRef.current, 0);
    if (collapsed) {
      pop(toggleRef.current, 120);
      return;
    }
    slideRef.current = true;
    const bar = barRef.current;
    if (bar) {
      const width = bar.offsetWidth;
      const height = bar.offsetHeight;
      bar.animate(
        [
          { clipPath: `inset(0px ${Math.max(0, width - height)}px 0px 0px round ${height / 2}px)` },
          { clipPath: `inset(0px 0px 0px 0px round ${height / 2}px)` },
        ],
        { duration: 760, delay: 90, easing: EASE_OUT, fill: "backwards" },
      );
    }
    slotRefs.current.forEach((slot, index) => {
      slot?.animate(
        [
          { opacity: 0, transform: "translateX(-10px)" },
          { opacity: 1, transform: "translateX(0)" },
        ],
        { duration: 560, delay: 200 + index * 50, easing: EASE_OUT, fill: "backwards" },
      );
    });
  }, [collapsed]);

  useEffect(() => {
    if (!collapsed && open) setOpen(false);
  }, [collapsed, open]);

  // Folded menu: the panel grows out of the menu button.
  useLayoutEffect(() => {
    const panel = panelRef.current;
    if (!panel || typeof panel.animate !== "function") return undefined;
    const reduce = reducedMotion();
    const width = panel.offsetWidth;
    const height = panel.offsetHeight;
    const header = toggleRef.current?.offsetHeight ?? 44;
    const start = `inset(0px 0px ${Math.max(0, height - header)}px ${Math.max(0, width - header)}px round ${header / 2}px)`;
    const end = "inset(0px 0px 0px 0px round 24px)";
    const rows = panel.querySelectorAll("li");
    const running: Animation[] = [];
    if (open) {
      if (reduce) return undefined;
      running.push(panel.animate([{ clipPath: start }, { clipPath: end }], { duration: 560, easing: EASE_OUT }));
      rows.forEach((row, index) => {
        running.push(
          row.animate(
            [
              { opacity: 0, transform: "translateY(-8px)" },
              { opacity: 1, transform: "translateY(0)" },
            ],
            { duration: 420, delay: 90 + index * 40, easing: EASE_OUT, fill: "backwards" },
          ),
        );
      });
    } else {
      if (reduce) {
        setPanelShown(false);
        return undefined;
      }
      const morph = panel.animate([{ clipPath: end }, { clipPath: start }], {
        duration: 380,
        easing: "cubic-bezier(0.4, 0, 0.2, 1)",
        fill: "forwards",
      });
      morph.onfinish = () => setPanelShown(false);
      running.push(morph);
      rows.forEach((row) => {
        running.push(row.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 160, fill: "forwards" }));
      });
    }
    return () => {
      running.forEach((animation) => {
        animation.onfinish = null;
        animation.cancel();
      });
    };
  }, [open, panelShown]);

  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (target instanceof Node && rootRef.current?.contains(target)) return;
      setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      toggleRef.current?.focus();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const spin = (event: ReactPointerEvent) => {
    const mark = markRef.current;
    if (!mark || event.pointerType === "touch" || typeof mark.animate !== "function") return;
    if (mark.getAnimations().length || reducedMotion()) return;
    mark.animate([{ transform: "rotate(0deg)" }, { transform: "rotate(360deg)" }], {
      duration: 900,
      easing: "cubic-bezier(0.65, 0, 0.25, 1)",
    });
  };

  const choose = (item: PillNavItem, index: number, event: ReactMouseEvent) => {
    onItemClick?.(item, index, event);
    if (!controlled) setSelected(index);
  };

  const toggle = () => {
    const next = !open;
    if (next) setPanelShown(true);
    setOpen(next);
  };

  const link = (item: PillNavItem, props: Record<string, unknown>, children: ReactNode) => {
    if (!item.href) {
      return (
        <button type="button" {...props}>
          {children}
        </button>
      );
    }
    return (
      <LinkComponent href={item.href} {...props}>
        {children}
      </LinkComponent>
    );
  };

  const face = (item: PillNavItem) => (
    <>
      {item.icon}
      {item.label}
    </>
  );

  return (
    <nav
      ref={rootRef}
      className={["pill-nav", className].filter(Boolean).join(" ")}
      data-collapsed={collapsed ? "" : undefined}
      data-open={open ? "" : undefined}
      data-panel={panelShown ? "" : undefined}
      style={{ ...SIZES[size], ...style } as CSSProperties}
      aria-label={ariaLabel}
    >
      {logo ? (
        <span ref={logoRef} className="pill-nav__logo pill-nav__surface">
          <LinkComponent href={logoHref} className="pill-nav__logo-link" aria-label={logoAlt} onPointerEnter={spin}>
            <span ref={markRef} className="pill-nav__mark">
              {logo}
            </span>
          </LinkComponent>
          <span className="pill-nav__rim" />
        </span>
      ) : null}

      {!collapsed && (
        <div ref={barRef} className="pill-nav__bar pill-nav__surface">
          <div ref={trackRef} className="pill-nav__track" onPointerLeave={() => engineRef.current?.leave()}>
            <ul className="pill-nav__list">
              {items.map((item, index) => (
                <li
                  key={`${item.label}-${index}`}
                  ref={(element) => {
                    slotRefs.current[index] = element;
                  }}
                  className="pill-nav__slot"
                  onPointerEnter={(event) => engineRef.current?.enter(index, event)}
                  onFocus={(event) => engineRef.current?.focus(index, event)}
                  onBlur={() => engineRef.current?.blur()}
                >
                  {link(
                    item,
                    {
                      className: "pill-nav__item",
                      "aria-current": index === activeIndex ? "page" : undefined,
                      "aria-label": item.ariaLabel,
                      onClick: (event: ReactMouseEvent) => choose(item, index, event),
                    },
                    <>
                      <span className="pill-nav__fill" aria-hidden="true" />
                      <span className="pill-nav__face">{face(item)}</span>
                      <span className="pill-nav__face-alt" aria-hidden="true">
                        {face(item)}
                      </span>
                    </>,
                  )}
                </li>
              ))}
            </ul>
            <span ref={dotRef} className="pill-nav__dot" aria-hidden="true" />
          </div>
          <span className="pill-nav__rim" />
        </div>
      )}

      {collapsed && (
        <button
          ref={toggleRef}
          type="button"
          className="pill-nav__toggle pill-nav__surface"
          aria-expanded={open}
          aria-controls={panelId}
          aria-label={open ? closeLabel : openLabel}
          onClick={toggle}
        >
          <span className="pill-nav__burger" aria-hidden="true">
            <span className="pill-nav__line pill-nav__line--top" />
            <span className="pill-nav__line pill-nav__line--bottom" />
          </span>
          <span className="pill-nav__rim" />
        </button>
      )}

      {collapsed && panelShown && (
        <div ref={panelRef} id={panelId} className="pill-nav__panel pill-nav__surface">
          <ul className="pill-nav__menu">
            {items.map((item, index) => (
              <li key={`${item.label}-${index}`}>
                {link(
                  item,
                  {
                    className: "pill-nav__row",
                    "aria-current": index === activeIndex ? "page" : undefined,
                    tabIndex: open ? undefined : -1,
                    onClick: (event: ReactMouseEvent) => {
                      choose(item, index, event);
                      setOpen(false);
                    },
                  },
                  face(item),
                )}
              </li>
            ))}
          </ul>
          <span className="pill-nav__rim" />
        </div>
      )}

      <div ref={measureRef} className="pill-nav__measure" aria-hidden="true">
        <div ref={measureListRef} className="pill-nav__list">
          {items.map((item, index) => (
            <span key={`${item.label}-${index}`} className="pill-nav__ink-item">
              {face(item)}
            </span>
          ))}
        </div>
      </div>
    </nav>
  );
}
