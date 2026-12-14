"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, LogOut, Menu, Search } from "lucide-react";

import type { User } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { roleLabels } from "@/lib/messages";

import { Avatar, Breadcrumb } from "../ds";
import { IconButton } from "../ds/controls";
import { PreferencesMenu } from "../PreferencesMenu";
import type { PageChrome } from "./context";

export function Header({
  user,
  chrome,
  onMenu,
  onSearch,
  onSignOut,
  leaving,
}: {
  user: User;
  chrome: PageChrome;
  onMenu: () => void;
  onSearch: () => void;
  onSignOut: () => void;
  leaving: boolean;
}) {
  const [mac, setMac] = useState(false);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMac(/Mac|iPhone|iPad/.test(navigator.platform));
  }, []);
  const role = user.platform_role ? roleLabels[user.platform_role] ?? user.platform_role : null;
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-surface/90 backdrop-blur supports-[backdrop-filter]:bg-surface/80">
      <div className="mx-auto flex h-[var(--header-height)] max-w-[90rem] items-center gap-2 px-3 sm:px-5">
        <IconButton label={tr("باز کردن منو", "Open menu")} icon={<Menu />} onClick={onMenu} className="lg:hidden" />
        <div className="min-w-0 flex-1">
          {chrome.breadcrumb?.length ? (
            <div className="hidden md:block [&_nav]:mb-0">
              <Breadcrumb items={chrome.breadcrumb} label={tr("مسیر صفحه", "Breadcrumb")} />
            </div>
          ) : null}
          <MobileTitle chrome={chrome} />
        </div>
        <button
          type="button"
          onClick={onSearch}
          aria-keyshortcuts={mac ? "Meta+K" : "Control+K"}
          className="inline-flex min-h-11 items-center gap-2 rounded-[var(--radius-md)] border border-border bg-surface-muted px-3 text-body-sm text-text-muted transition-colors hover:border-border-strong/60 max-md:w-11 max-md:justify-center max-md:px-0 md:min-w-56"
        >
          <Search aria-hidden="true" className="size-4 shrink-0" />
          <span className="sr-only md:not-sr-only md:flex-1 md:text-start">{tr("رفتن به صفحه یا بخش", "Go to page or section")}</span>
          <kbd aria-hidden="true" className="hidden rounded border border-border bg-surface px-1.5 font-sans text-caption md:inline" dir="ltr">
            {mac ? "⌘K" : "Ctrl K"}
          </kbd>
        </button>
        {chrome.headerSlot}
        <PreferencesMenu compact />
        <div className="ms-1 hidden items-center gap-2 border-s border-border ps-3 xl:flex">
          <Avatar name={user.display_name} size="sm" decorative />
          <span className="max-w-40 leading-tight">
            <span className="block truncate text-body-sm font-semibold">{user.display_name}</span>
            {role ? <span className="block truncate text-caption text-text-muted">{role}</span> : null}
          </span>
        </div>
        <IconButton
          label={tr("خروج", "Sign out")}
          icon={<LogOut className="ltr:-scale-x-100" />}
          onClick={onSignOut}
          disabled={leaving}
          aria-busy={leaving}
        />
      </div>
    </header>
  );
}

/** Below md the breadcrumb gives way to the page's name, with a way back to the page above it. */
function MobileTitle({ chrome }: { chrome: PageChrome }) {
  const crumbs = chrome.breadcrumb ?? [];
  const title = chrome.context ?? crumbs.at(-1)?.label;
  const parent = crumbs.length > 1 ? crumbs.at(-2) : undefined;
  if (!title) return null;
  const back = parent?.href ? (
    <>
      <ChevronRight aria-hidden="true" className="size-4 rtl:block ltr:hidden" />
      <ChevronLeft aria-hidden="true" className="size-4 rtl:hidden ltr:block" />
    </>
  ) : null;
  const backLabel = parent ? tr(`بازگشت به ${parent.label}`, `Back to ${parent.label}`) : "";
  const backClass = "inline-flex size-9 shrink-0 items-center justify-center rounded-[var(--radius-md)] text-text-muted hover:bg-surface-muted hover:text-text";
  return (
    <div className="flex min-w-0 items-center gap-1 md:hidden">
      {back && parent?.href ? (
        parent.fullLoad ? (
          <a href={parent.href} aria-label={backLabel} title={backLabel} className={backClass}>
            {back}
          </a>
        ) : (
          <Link href={parent.href} aria-label={backLabel} title={backLabel} className={backClass}>
            {back}
          </Link>
        )
      ) : null}
      <p className="truncate text-body-sm font-semibold text-text">{title}</p>
    </div>
  );
}
