"use client";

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
    const sections = nav.current?.parentElement?.querySelectorAll<HTMLElement>(":scope > section[aria-label]") ?? [];
    setItems([...sections].map((el) => ({ title: el.getAttribute("aria-label") ?? "", el })));
  };
  const go = (el: HTMLElement) => {
    setItems(null);
    if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
    el.scrollIntoView({ block: "start" });
    el.focus({ preventScroll: true });
  };

  return (
    <nav ref={nav} data-section-index aria-label={tr("بخش‌های این صفحه", "Sections of this page")} className="sticky top-0 z-20 -mx-4 bg-bg px-4 py-2">
      <button
        ref={toggle}
        type="button"
        aria-expanded={items !== null}
        onClick={() => (items ? setItems(null) : open())}
        className="inline-flex min-h-11 w-full items-center justify-between rounded-[var(--radius-md)] border border-border bg-surface px-4 text-sm font-semibold hover:bg-surface-muted"
      >
        {tr("رفتن به بخش…", "Go to section…")}
        <span aria-hidden>{items ? "▴" : "▾"}</span>
      </button>
      {items ? (
        <ul className="absolute inset-x-4 mt-1 grid max-h-[70dvh] gap-1 overflow-y-auto rounded-[var(--radius-md)] border border-border bg-surface p-2 shadow-[var(--shadow-card)] sm:grid-cols-2 lg:grid-cols-3">
          {items.map((i) => (
            <li key={i.title}>
              <button type="button" onClick={() => go(i.el)} className="min-h-11 w-full rounded-[var(--radius-md)] px-3 text-start text-sm hover:bg-surface-muted">
                {i.title}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </nav>
  );
}
