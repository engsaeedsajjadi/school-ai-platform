"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { CornerDownLeft, Search } from "lucide-react";

import { tr } from "@/lib/i18n";

import type { NavGroup, NavItem } from "./context";

/** Persian and Arabic letter forms and digits compared as one, so "ي" finds "ی". */
export function normalize(s: string) {
  return s
    .toLowerCase()
    .replace(/[يى]/g, "ی")
    .replace(/ك/g, "ک")
    .replace(/[ً-ٰٟ‌]/g, "")
    .replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
    .trim();
}

export function matches(item: NavItem, query: string) {
  const q = normalize(query);
  if (!q) return true;
  const hay = normalize(`${item.label} ${item.keywords ?? ""}`);
  return q.split(/\s+/).every((w) => hay.includes(w));
}

/**
 * Quick access to every page and section this user can open (Ctrl+K or ⌘K). It searches the
 * navigation the server's permissions produced, not records: there is no global search API.
 */
export function CommandPalette({ open, onClose, global, groups }: { open: boolean; onClose: () => void; global: NavItem[]; groups: NavGroup[] }) {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const listId = useId();
  const all = useMemo(
    () => [
      { key: "pages", label: tr("صفحه‌ها", "Pages"), items: global },
      ...groups,
    ],
    [global, groups],
  );
  const results = useMemo(
    () => all.map((g) => ({ ...g, items: g.items.filter((i) => matches(i, query)) })).filter((g) => g.items.length),
    [all, query],
  );
  const flat = results.flatMap((g) => g.items);

  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal?.();
      setQuery("");
      setIndex(0);
      window.setTimeout(() => input.current?.focus(), 0);
    }
    if (!open && d.open) d.close();
  }, [open]);
  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    const cancel = (e: Event) => {
      e.preventDefault();
      onClose();
    };
    d.addEventListener("cancel", cancel);
    return () => d.removeEventListener("cancel", cancel);
  }, [onClose]);

  const go = (item: NavItem) => {
    onClose();
    if (item.href.startsWith("#")) {
      // The workspace scrolls to and focuses a section when the hash changes.
      if (window.location.hash === item.href) window.dispatchEvent(new HashChangeEvent("hashchange"));
      else window.location.hash = item.href;
    } else if (item.fullLoad) window.location.assign(item.href);
    else router.push(item.href);
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setIndex((i) => Math.min(flat.length - 1, i + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setIndex((i) => Math.max(0, i - 1));
    } else if (e.key === "Enter" && flat[index]) {
      e.preventDefault();
      go(flat[index]!);
    }
  };

  let n = -1;
  return (
    <dialog
      ref={dialog}
      aria-label={tr("رفتن سریع به صفحه یا بخش", "Go to a page or section")}
      onClick={(e) => e.target === dialog.current && onClose()}
      className="mx-auto mt-[12dvh] w-[calc(100%-2rem)] max-w-xl rounded-[var(--radius-xl)] border border-border bg-surface-elevated p-0 text-text shadow-[var(--shadow-lg)] backdrop:bg-overlay open:animate-rise-in"
    >
      {open ? (
        <div className="flex max-h-[70dvh] flex-col">
          <div className="flex items-center gap-2 border-b border-border px-4">
            <Search aria-hidden="true" className="size-5 shrink-0 text-text-muted" />
            <input
              ref={input}
              role="combobox"
              aria-expanded="true"
              aria-controls={listId}
              aria-autocomplete="list"
              aria-activedescendant={flat[index] ? `${listId}-${flat[index]!.key}` : undefined}
              aria-label={tr("جست‌وجوی صفحه یا بخش", "Search pages and sections")}
              placeholder={tr("جست‌وجوی صفحه یا بخش…", "Search pages and sections…")}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setIndex(0);
              }}
              onKeyDown={onKey}
              className="min-h-14 w-full min-w-0 bg-transparent text-body-lg outline-none placeholder:text-text-muted"
            />
            <kbd className="hidden rounded border border-border px-1.5 text-caption text-text-muted sm:inline">Esc</kbd>
          </div>
          <div id={listId} role="listbox" aria-label={tr("نتیجه‌ها", "Results")} className="overflow-y-auto p-2">
            {results.length === 0 ? (
              <p role="status" className="px-3 py-6 text-center text-body-sm text-text-muted">
                {tr("صفحه یا بخشی با این نام نیست.", "No page or section has that name.")}
              </p>
            ) : (
              results.map((g) => (
                <div key={g.key} role="group" aria-label={g.label} className="pb-1">
                  <p aria-hidden="true" className="px-3 pt-2 pb-1 text-caption font-semibold text-text-muted">
                    {g.label}
                  </p>
                  {g.items.map((item) => {
                    n++;
                    const selected = n === index;
                    const at = n;
                    return (
                      <div
                        key={item.key}
                        id={`${listId}-${item.key}`}
                        role="option"
                        aria-selected={selected}
                        onMouseEnter={() => setIndex(at)}
                        onClick={() => go(item)}
                        className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-[var(--radius-md)] px-3 text-body-sm [&_svg]:size-[18px] ${
                          selected ? "bg-primary-soft text-primary" : "text-text"
                        }`}
                      >
                        <span aria-hidden="true" className="inline-flex text-text-muted">
                          {item.icon}
                        </span>
                        <span className="min-w-0 flex-1 truncate">{item.label}</span>
                        {selected ? <CornerDownLeft aria-hidden="true" className="text-text-muted ltr:-scale-x-100" /> : null}
                      </div>
                    );
                  })}
                </div>
              ))
            )}
          </div>
          <p className="border-t border-border px-4 py-2 text-caption text-text-muted">
            {tr("این جست‌وجو صفحه‌ها و بخش‌هایی را می‌یابد که به آن‌ها دسترسی دارید.", "This finds the pages and sections you have access to.")}
          </p>
        </div>
      ) : null}
    </dialog>
  );
}
