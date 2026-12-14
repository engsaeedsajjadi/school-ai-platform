"use client";

import { ChevronDown, ListTree } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { tr } from "@/lib/i18n";

/**
 * The workspace is one long page of sections. This sticky list jumps to any of them. It reads the
 * sections from the page when opened, so it always matches what this role sees.
 */
export function SectionIndex() {
  const nav = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const [items, setItems] = useState<{ title: string; el: HTMLElement }[] | null>(null);

  useEffect(() => {
    if (!items) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setItems(null);
      toggle.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [items]);

  const open = () => {
    // The page's own sections, also where they sit inside group wrappers; never one nested in another.
    const root = nav.current?.parentElement;
    const sections = [...(root?.querySelectorAll<HTMLElement>("section[aria-label]") ?? [])].filter(
      (el) => !el.parentElement?.closest("section[aria-label]") || !root?.contains(el.parentElement.closest("section[aria-label]")),
    );
    setItems(sections.map((el) => ({ title: el.getAttribute("aria-label") ?? "", el })));
  };
  const go = (el: HTMLElement) => {
    setItems(null);
    if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
    el.scrollIntoView({ block: "start" });
    el.focus({ preventScroll: true });
  };

  return (
    <nav
      ref={nav}
      data-section-index
      aria-label={tr("بخش‌های این صفحه", "Sections of this page")}
      className="sticky top-[var(--header-height)] z-20 -mx-3 bg-bg/95 px-3 py-2 backdrop-blur sm:-mx-5 sm:px-5 lg:hidden"
    >
      <button
        ref={toggle}
        type="button"
        aria-expanded={items !== null}
        onClick={() => (items ? setItems(null) : open())}
        className="inline-flex min-h-11 w-full items-center justify-between gap-2 rounded-[var(--radius-md)] border border-border bg-surface px-4 text-body-sm font-semibold shadow-[var(--shadow-xs)] transition-colors duration-[var(--motion-fast)] hover:bg-surface-muted"
      >
        <span className="inline-flex items-center gap-2">
          <ListTree aria-hidden="true" className="size-4 text-text-muted" />
          {tr("رفتن به بخش…", "Go to section…")}
        </span>
        <ChevronDown aria-hidden="true" className={`size-4 transition-transform duration-[var(--motion-fast)] ${items ? "rotate-180" : ""}`} />
      </button>
      {items ? (
        <ul className="animate-rise-in absolute inset-x-3 mt-1 grid max-h-[70dvh] gap-1 overflow-y-auto rounded-[var(--radius-lg)] border border-border bg-surface-elevated p-2 shadow-[var(--shadow-lg)] sm:inset-x-5 sm:grid-cols-2">
          {items.map((i) => (
            <li key={i.title}>
              <button type="button" onClick={() => go(i.el)} className="min-h-11 w-full rounded-[var(--radius-md)] px-3 text-start text-body-sm hover:bg-surface-muted">
                {i.title}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </nav>
  );
}
