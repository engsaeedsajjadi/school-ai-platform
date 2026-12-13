"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { messageFor } from "@/lib/messages";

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
  if (state.kind === "loading") return <p className="text-sm text-text-muted">{tr("در حال بارگذاری…", "Loading…")}</p>;
  if (state.kind === "error") return <Alert>{state.msg}</Alert>;
  if (empty?.(state.data)) return <p className="text-sm text-text-muted">{tr("موردی ثبت نشده است.", "Nothing recorded yet.")}</p>;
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
    <div ref={box} className="overflow-x-auto" {...(scrolls ? { role: "group", tabIndex: 0, "aria-label": label } : {})}>
      {children}
    </div>
  );
}

export function Table({ caption, head, children }: { caption: string; head: string[]; children: React.ReactNode }) {
  return (
    <ScrollX label={caption}>
      <table className="w-full text-start text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="text-text-muted">
          <tr>
            {head.map((h) => (
              <th key={h} scope="col" className="px-2 py-2 text-start font-medium whitespace-nowrap">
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

export const td = "border-t border-border px-2 py-2 align-middle";
