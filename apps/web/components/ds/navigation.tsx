"use client";

import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import { ChevronDown, ChevronLeft, ChevronRight } from "lucide-react";

export type TabItem = { id: string; label: string; count?: number; icon?: ReactNode };

/**
 * Tabs that follow the ARIA pattern: arrow keys move between tabs in the reading direction,
 * Home and End jump to the ends, and only the selected tab is in the tab order.
 */
export function Tabs({
  items,
  value,
  onChange,
  label,
  children,
}: {
  items: TabItem[];
  value: string;
  onChange: (id: string) => void;
  label: string;
  children: ReactNode;
}) {
  const base = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: KeyboardEvent, i: number) => {
    const rtl = getComputedStyle(e.currentTarget).direction === "rtl";
    const next = { ArrowLeft: rtl ? 1 : -1, ArrowRight: rtl ? -1 : 1 }[e.key as "ArrowLeft" | "ArrowRight"];
    let to: number | null = null;
    if (next) to = (i + next + items.length) % items.length;
    if (e.key === "Home") to = 0;
    if (e.key === "End") to = items.length - 1;
    if (to === null) return;
    e.preventDefault();
    onChange(items[to]!.id);
    refs.current[to]?.focus();
  };
  return (
    <div>
      <div role="tablist" aria-label={label} className="flex gap-1 overflow-x-auto border-b border-border">
        {items.map((t, i) => {
          const selected = t.id === value;
          return (
            <button
              key={t.id}
              ref={(el) => {
                refs.current[i] = el;
              }}
              type="button"
              role="tab"
              id={`${base}-tab-${t.id}`}
              aria-selected={selected}
              aria-controls={`${base}-panel`}
              tabIndex={selected ? 0 : -1}
              onClick={() => onChange(t.id)}
              onKeyDown={(e) => onKey(e, i)}
              className={`-mb-px inline-flex min-h-11 items-center gap-2 border-b-2 px-3 text-body-sm font-semibold whitespace-nowrap transition-colors [&_svg]:size-4 ${
                selected ? "border-primary text-primary" : "border-transparent text-text-muted hover:text-text"
              }`}
            >
              {t.icon ? <span aria-hidden="true" className="inline-flex">{t.icon}</span> : null}
              {t.label}
              {t.count !== undefined ? (
                <span className="numeric rounded-full bg-surface-muted px-2 text-caption text-text-muted">{t.count}</span>
              ) : null}
            </button>
          );
        })}
      </div>
      <div role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-tab-${value}`} className="pt-4">
        {children}
      </div>
    </div>
  );
}

/** A section that opens and closes, built on <details> so it works without script. */
export function Accordion({ title, children, defaultOpen = false }: { title: ReactNode; children: ReactNode; defaultOpen?: boolean }) {
  return (
    <details open={defaultOpen} className="group rounded-[var(--radius-md)] border border-border bg-surface">
      <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 px-4 py-2 text-body-sm font-semibold [&::-webkit-details-marker]:hidden">
        {title}
        <ChevronDown aria-hidden="true" className="size-4 shrink-0 text-text-muted transition-transform duration-[var(--motion-base)] group-open:rotate-180" />
      </summary>
      <div className="border-t border-border px-4 py-3">{children}</div>
    </details>
  );
}

/** Previous and next pages, with where the list stands. The arrows follow the reading direction. */
export function Pagination({
  page,
  pageCount,
  onPage,
  labels,
}: {
  page: number;
  pageCount: number;
  onPage: (p: number) => void;
  labels: { nav: string; previous: string; next: string; status: string };
}) {
  if (pageCount <= 1) return null;
  const btn =
    "inline-flex min-h-11 items-center gap-1 rounded-[var(--radius-md)] border border-border px-3 text-body-sm font-semibold hover:bg-surface-muted disabled:opacity-50";
  return (
    <nav aria-label={labels.nav} className="flex items-center justify-between gap-3 pt-3">
      <button type="button" className={btn} disabled={page <= 1} onClick={() => onPage(page - 1)}>
        <ChevronRight aria-hidden="true" className="size-4 ltr:hidden" />
        <ChevronLeft aria-hidden="true" className="size-4 rtl:hidden" />
        {labels.previous}
      </button>
      <span className="numeric text-caption text-text-muted" aria-live="polite">
        {labels.status}
      </span>
      <button type="button" className={btn} disabled={page >= pageCount} onClick={() => onPage(page + 1)}>
        {labels.next}
        <ChevronLeft aria-hidden="true" className="size-4 ltr:hidden" />
        <ChevronRight aria-hidden="true" className="size-4 rtl:hidden" />
      </button>
    </nav>
  );
}
