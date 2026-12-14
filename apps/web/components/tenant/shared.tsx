"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { messageFor } from "@/lib/messages";

import { Inbox, Loader2 } from "lucide-react";

import { Alert } from "../ui";

export type Load<T> = { kind: "loading" } | { kind: "error"; msg: string } | { kind: "ok"; data: T };
export type Notice = { tone: "danger" | "success"; text: string } | null;

export const errorText = (err: unknown) => messageFor(err instanceof ApiError ? err.code : "internal_error");

/** Load data with a reload function; state is only set from promise callbacks. */
export function useLoad<T>(fetcher: () => Promise<T>): [Load<T>, () => Promise<void>] {
  const [state, setState] = useState<Load<T>>({ kind: "loading" });
  const reload = useCallback(
    () =>
      fetcher().then(
        (data) => setState({ kind: "ok", data }),
        (err: unknown) => setState({ kind: "error", msg: errorText(err) }),
      ),
    [fetcher],
  );
  useEffect(() => {
    void reload();
  }, [reload]);
  return [state, reload];
}

export function Loading<T>({ state, empty, children }: { state: Load<T>; empty?: (d: T) => boolean; children: (d: T) => React.ReactNode }) {
  if (state.kind === "loading")
    return (
      <div role="status" className="flex flex-col gap-2.5 py-1">
        <p className="flex items-center gap-2 text-body-sm text-text-muted">
          <Loader2 aria-hidden="true" className="size-4 animate-spin" />
          {tr("در حال بارگذاری…", "Loading…")}
        </p>
        <span aria-hidden="true" className="skeleton block h-3 w-11/12 rounded-full" />
        <span aria-hidden="true" className="skeleton block h-3 w-3/4 rounded-full" />
      </div>
    );
  if (state.kind === "error") return <Alert>{state.msg}</Alert>;
  if (empty?.(state.data))
    return (
      <p className="flex items-center gap-2 rounded-[var(--radius-md)] border border-dashed border-border px-3 py-4 text-body-sm text-text-muted">
        <Inbox aria-hidden="true" className="size-4 shrink-0" />
        {tr("موردی ثبت نشده است.", "Nothing recorded yet.")}
      </p>
    );
  return <>{children(state.data)}</>;
}

/**
 * A box that scrolls sideways when its table is wider than the screen. Only then does it take
 * the keyboard focus, so arrow keys can scroll it without adding a tab stop to every table.
 */
export function ScrollX({ label, children }: { label: string; children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const [scrolls, setScrolls] = useState(false);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => setScrolls(el.scrollWidth > el.clientWidth));
    observer.observe(el);
    if (el.firstElementChild) observer.observe(el.firstElementChild);
    return () => observer.disconnect();
  }, []);
  return (
    <div ref={box} className="scroll-shadow overflow-x-auto rounded-[var(--radius-md)] border border-border" {...(scrolls ? { role: "group", tabIndex: 0, "aria-label": label } : {})}>
      {children}
    </div>
  );
}

export function Table({ caption, head, children }: { caption: string; head: string[]; children: React.ReactNode }) {
  return (
    <ScrollX label={caption}>
      <table className="w-full text-start text-body-sm tabular-nums [&_tbody_tr:hover]:bg-surface-muted/60 [&_tbody_tr]:transition-colors">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-surface-muted text-caption font-semibold text-text-muted">
          <tr>
            {head.map((h) => (
              <th key={h} scope="col" className="px-3 py-2.5 text-start font-semibold whitespace-nowrap">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </ScrollX>
  );
}

export const td = "border-t border-border px-3 py-2.5 align-middle";
