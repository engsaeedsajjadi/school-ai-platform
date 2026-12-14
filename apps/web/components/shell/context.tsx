"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import type { BreadcrumbItem } from "../ds";

export type NavItem = {
  key: string;
  label: string;
  /** `#anchor` for a section of this page, a path for another page. */
  href: string;
  icon: ReactNode;
  /** A path that must load as a full page (the workspace sets its own Permissions-Policy). */
  fullLoad?: boolean;
  /** A real count from the server, e.g. unread notifications. Never a placeholder. */
  count?: number;
  /** Extra words the command palette matches, e.g. the English name. */
  keywords?: string;
};

export type NavGroup = { key: string; label: string; items: NavItem[] };

/** What the page in view tells the frame: its sections, its title and its own header controls. */
export type PageChrome = {
  /** Where the user is: the organization or school name, shown above the page's sections. */
  context?: string;
  groups?: NavGroup[];
  breadcrumb?: BreadcrumbItem[];
  /** Controls for the header, e.g. the notification bell of this workspace. */
  headerSlot?: ReactNode;
};

type Ctx = { chrome: PageChrome; setChrome: (c: PageChrome) => void };

const ShellContext = createContext<Ctx | null>(null);

export function ShellProvider({ children }: { children: ReactNode }) {
  const [chrome, setChrome] = useState<PageChrome>({});
  const value = useMemo(() => ({ chrome, setChrome }), [chrome]);
  return <ShellContext.Provider value={value}>{children}</ShellContext.Provider>;
}

export function useChrome(): PageChrome {
  return useContext(ShellContext)?.chrome ?? {};
}

/**
 * A page sets its sections and header controls with this; they are cleared when it unmounts.
 * Pass a memoized value: a new object on every render would update the frame every render.
 * One setter per page: a second one replaces the first, so put every part in one value.
 */
export function usePageChrome(chrome: PageChrome | null) {
  const set = useContext(ShellContext)?.setChrome;
  useEffect(() => {
    if (!set || !chrome) return;
    set(chrome);
    return () => set({});
  }, [set, chrome]);
}

/** For a page that only needs a breadcrumb in the header: sets it from plain values. */
export function ShellBreadcrumb({ items }: { items: BreadcrumbItem[] }) {
  const key = items.map((i) => `${i.label}\u0000${i.href ?? ""}`).join("\u0001");
  // Rebuilt only when a label or address changes.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const chrome = useMemo<PageChrome>(() => ({ breadcrumb: items }), [key]);
  usePageChrome(chrome);
  return null;
}
