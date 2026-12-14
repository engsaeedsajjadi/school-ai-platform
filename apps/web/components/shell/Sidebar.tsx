"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { GraduationCap, PanelRightClose, PanelRightOpen } from "lucide-react";

import { tr } from "@/lib/i18n";

import type { NavGroup, NavItem } from "./context";

/**
 * Which `#section` of the page is on screen. Watches the anchors the navigation links to, so the
 * sidebar marks the section being read without any change to the sections themselves.
 */
export function useActiveSection(ids: string[]) {
  const [active, setActive] = useState<string | null>(null);
  const key = ids.join("|");
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined" || !ids.length) return;
    const visible = new Map<string, number>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) visible.set(e.target.id, e.boundingClientRect.top);
          else visible.delete(e.target.id);
        }
        // The topmost section that is on screen.
        const top = [...visible.entries()].sort((a, b) => a[1] - b[1])[0];
        if (top) setActive(top[0]);
      },
      { rootMargin: "-72px 0px -55% 0px" },
    );
    let tries = 0;
    let timer = 0;
    const attach = () => {
      let found = 0;
      for (const id of ids) {
        const el = document.getElementById(id);
        if (el) {
          observer.observe(el);
          found++;
        }
      }
      // Sections appear after their data loads; look again for a short while.
      if (found < ids.length && tries++ < 10) timer = window.setTimeout(attach, 400);
    };
    attach();
    return () => {
      window.clearTimeout(timer);
      observer.disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return active;
}

function ItemLink({ item, current, collapsed, onNavigate }: { item: NavItem; current: boolean; collapsed: boolean; onNavigate?: () => void }) {
  const cls = `group/item relative flex min-h-11 items-center gap-3 rounded-[var(--radius-md)] px-3 text-body-sm font-medium transition-colors duration-[var(--motion-fast)] [&_svg]:size-[18px] [&_svg]:shrink-0 ${
    current ? "bg-sidebar-active text-sidebar-text" : "text-sidebar-muted hover:bg-sidebar-active/60 hover:text-sidebar-text"
  } ${collapsed ? "justify-center px-0" : ""}`;
  const inner = (
    <>
      {current ? <span aria-hidden="true" className="absolute inset-y-2 start-0 w-1 rounded-full bg-sidebar-text" /> : null}
      <span aria-hidden="true" className="inline-flex">
        {item.icon}
      </span>
      <span className={collapsed ? "sr-only" : "min-w-0 flex-1 truncate"}>{item.label}</span>
      {item.count ? (
        <span
          className={`numeric rounded-full bg-sidebar-text px-1.5 text-[11px] leading-5 font-bold text-sidebar ${collapsed ? "absolute end-1 top-1" : ""}`}
        >
          {item.count > 99 ? "99+" : item.count}
        </span>
      ) : null}
    </>
  );
  const common = {
    className: cls,
    "aria-current": current ? ("location" as const) : undefined,
    title: collapsed ? item.label : undefined,
    onClick: onNavigate,
  };
  if (item.href.startsWith("#") || item.fullLoad)
    return (
      <a href={item.href} {...common}>
        {inner}
      </a>
    );
  return (
    <Link href={item.href} {...common}>
      {inner}
    </Link>
  );
}

/** The navigation itself; the desktop sidebar and the phone drawer both render it. */
export function SidebarNav({
  global,
  groups,
  context,
  collapsed = false,
  onNavigate,
}: {
  global: NavItem[];
  groups: NavGroup[];
  context?: string;
  collapsed?: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const sectionIds = groups.flatMap((g) => g.items.filter((i) => i.href.startsWith("#")).map((i) => i.href.slice(1)));
  const active = useActiveSection(sectionIds);
  const isCurrentPage = (href: string) => {
    const path = href.split("?")[0]!;
    return path === "/" ? pathname === "/" : pathname === path;
  };
  return (
    <nav aria-label={tr("ناوبری اصلی", "Main navigation")} className="flex flex-col gap-5 px-3 pb-6">
      <ul className="flex flex-col gap-0.5">
        {global.map((item) => (
          <li key={item.key}>
            <ItemLink item={item} current={isCurrentPage(item.href)} collapsed={collapsed} onNavigate={onNavigate} />
          </li>
        ))}
      </ul>
      {groups.length ? (
        <div className="flex flex-col gap-4">
          {context && !collapsed ? (
            <p className="truncate px-3 text-caption font-semibold text-sidebar-text">{context}</p>
          ) : null}
          {groups.map((g) => (
            <div key={g.key} role="group" aria-label={g.label}>
              {collapsed ? (
                <span aria-hidden="true" className="mx-auto mb-1 block h-px w-6 bg-sidebar-active" />
              ) : (
                <p aria-hidden="true" className="mb-1 px-3 text-[11px] font-bold tracking-wide text-sidebar-muted uppercase">
                  {g.label}
                </p>
              )}
              <ul className="flex flex-col gap-0.5">
                {g.items.map((item) => (
                  <li key={item.key}>
                    <ItemLink item={item} current={active === item.href.slice(1)} collapsed={collapsed} onNavigate={onNavigate} />
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      ) : null}
    </nav>
  );
}

export function Brand({ collapsed }: { collapsed?: boolean }) {
  return (
    <Link href="/" className="flex min-h-11 items-center gap-3 rounded-[var(--radius-md)] px-2">
      <span aria-hidden="true" className="inline-flex size-9 shrink-0 items-center justify-center rounded-[var(--radius-md)] bg-sidebar-text text-sidebar">
        <GraduationCap className="size-5" />
      </span>
      <span className={collapsed ? "sr-only" : "min-w-0 leading-tight"}>
        <span className="block truncate text-body-sm font-bold text-sidebar-text">{tr("پلتفرم هوشمند مدرسه", "School AI Platform")}</span>
        <span className="block truncate text-caption text-sidebar-muted">{tr("مدیریت و یادگیری", "Management and learning")}</span>
      </span>
    </Link>
  );
}

/** The desktop sidebar: expanded or collapsed to icons; the choice is kept on this device. */
export function Sidebar({ global, groups, context }: { global: NavItem[]; groups: NavGroup[]; context?: string }) {
  const [collapsed, setCollapsed] = useState(false);
  useEffect(() => {
    // Read after mount so the server and first client render agree.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCollapsed(window.localStorage.getItem("shell.sidebar") === "collapsed");
  }, []);
  const toggle = () => {
    const next = !collapsed;
    setCollapsed(next);
    window.localStorage.setItem("shell.sidebar", next ? "collapsed" : "expanded");
  };
  const label = collapsed ? tr("باز کردن نوار کناری", "Expand sidebar") : tr("جمع کردن نوار کناری", "Collapse sidebar");
  return (
    <aside
      data-collapsed={collapsed || undefined}
      className={`sticky top-0 hidden h-dvh shrink-0 flex-col bg-sidebar text-sidebar-text transition-[width] duration-[var(--motion-base)] ease-[var(--ease-standard)] lg:flex ${
        collapsed ? "w-[var(--sidebar-width-collapsed)]" : "w-[var(--sidebar-width)]"
      }`}
    >
      <div className={`flex h-[var(--header-height)] shrink-0 items-center px-3 ${collapsed ? "justify-center" : ""}`}>
        <Brand collapsed={collapsed} />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain pt-2 [scrollbar-width:thin]">
        <SidebarNav global={global} groups={groups} context={context} collapsed={collapsed} />
      </div>
      <div className="border-t border-sidebar-active p-3">
        <button
          type="button"
          onClick={toggle}
          aria-label={label}
          title={label}
          className={`flex min-h-11 w-full items-center gap-3 rounded-[var(--radius-md)] px-3 text-body-sm text-sidebar-muted hover:bg-sidebar-active hover:text-sidebar-text [&_svg]:size-[18px] ${collapsed ? "justify-center px-0" : ""}`}
        >
          <span aria-hidden="true" className="inline-flex ltr:-scale-x-100">
            {collapsed ? <PanelRightOpen /> : <PanelRightClose />}
          </span>
          {collapsed ? null : <span aria-hidden="true">{tr("جمع کردن", "Collapse")}</span>}
        </button>
      </div>
    </aside>
  );
}
