"use client";

import { useEffect, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

export type FeatureIndexItem = {
  id: string;
  label: string;
  icon: ReactNode;
};

/**
 * Index of the landing's feature modules. Like the settings sub-navigation,
 * the module being read is marked with Focused Glass and Lit Text, never a
 * halo, and the mark follows the visitor while they scroll.
 */
export function FeatureIndex({
  items,
}: {
  items: readonly FeatureIndexItem[];
}) {
  const [active, setActive] = useState<string | null>(null);

  useEffect(() => {
    const sections = items
      .map((item) => document.getElementById(item.id))
      .filter((el): el is HTMLElement => el !== null);
    // Without IntersectionObserver the index still works as plain links.
    if (sections.length === 0 || typeof IntersectionObserver === "undefined") {
      return;
    }
    // The module under a thin band near the top of the viewport is the
    // current one. The band sits just below where a link lands a module
    // (`scroll-mt-24`), so on a tall screen a short module is not passed over
    // for the next one.
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) setActive(entry.target.id);
        }
      },
      { rootMargin: "-20% 0px -79% 0px" },
    );
    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, [items]);

  return (
    <nav aria-label="Módulos">
      <ul className="space-y-1">
        {items.map((item) => {
          const current = item.id === active;
          return (
            <li key={item.id}>
              <a
                href={`#${item.id}`}
                aria-current={current ? "location" : undefined}
                className={cn(
                  "flex items-center gap-2.5 whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
                  current
                    ? "bg-focused text-lit"
                    : "text-fg-muted hover:bg-hover-glass hover:text-fg",
                )}
              >
                <span
                  className="flex h-4 w-4 shrink-0 items-center justify-center [&>svg]:h-4 [&>svg]:w-4"
                  aria-hidden
                >
                  {item.icon}
                </span>
                {item.label}
              </a>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
