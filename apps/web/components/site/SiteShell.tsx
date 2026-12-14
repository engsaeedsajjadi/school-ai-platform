"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { tr } from "@/lib/i18n";

import { PreferencesMenu } from "../PreferencesMenu";

/** The public site's frame: product name, the main pages, sign-in, and the legal footer. */
export function SiteShell({ children }: { children: ReactNode }) {
  const nav = [
    { href: "/welcome#features", label: tr("امکانات", "Features") },
    { href: "/pricing", label: tr("قیمت‌ها", "Pricing") },
    { href: "/guide", label: tr("راهنمای شروع", "Get started") },
    { href: "/support", label: tr("پشتیبانی", "Support") },
  ];
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#content" className="sr-only focus:not-sr-only focus:absolute focus:start-2 focus:top-2 focus:rounded focus:bg-surface focus:px-3 focus:py-2">
        {tr("رفتن به محتوا", "Skip to content")}
      </a>
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <Link href="/welcome" className="flex items-center gap-2">
            <span aria-hidden className="grid size-9 place-items-center rounded-[var(--radius-md)] bg-primary text-lg font-extrabold text-on-primary">
              {tr("م", "S")}
            </span>
            <span className="text-sm font-extrabold">{tr("پلتفرم هوشمند مدرسه", "School AI Platform")}</span>
          </Link>
          <nav aria-label={tr("صفحه‌های اصلی", "Main pages")} className="order-3 w-full sm:order-none sm:w-auto">
            <ul className="flex flex-wrap gap-1 text-sm">
              {nav.map((i) => (
                <li key={i.href}>
                  <Link href={i.href} className="inline-flex min-h-11 items-center rounded-[var(--radius-md)] px-3 hover:bg-surface-muted">
                    {i.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
          <div className="flex items-center gap-2">
            <PreferencesMenu />
            <Link href="/login" className="inline-flex min-h-11 items-center rounded-[var(--radius-md)] border border-border px-4 text-sm font-semibold hover:bg-surface-muted">
              {tr("ورود", "Sign in")}
            </Link>
            <Link href="/demo" className="hidden min-h-11 items-center rounded-[var(--radius-md)] bg-primary px-4 text-sm font-semibold text-on-primary hover:bg-primary-strong sm:inline-flex">
              {tr("درخواست دمو", "Request a demo")}
            </Link>
          </div>
        </div>
      </header>
      <div id="content" className="flex-1">
        {children}
      </div>
      <footer className="border-t border-border bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-6 text-sm text-text-muted">
          <span>{tr("پلتفرم هوشمند مدرسه", "School AI Platform")}</span>
          <ul className="flex flex-wrap gap-4">
            <li>
              <Link href="/privacy" className="hover:underline">{tr("حریم خصوصی", "Privacy")}</Link>
            </li>
            <li>
              <Link href="/terms" className="hover:underline">{tr("شرایط استفاده", "Terms")}</Link>
            </li>
            <li>
              <Link href="/signup" className="hover:underline">{tr("ثبت‌نام مدرسه", "School signup")}</Link>
            </li>
            <li>
              <Link href="/feedback" className="hover:underline">{tr("ارسال بازخورد", "Send feedback")}</Link>
            </li>
          </ul>
        </div>
      </footer>
    </div>
  );
}

export function PageHeading({ eyebrow, title, lead }: { eyebrow?: string; title: string; lead?: string }) {
  return (
    <div className="flex flex-col gap-2">
      {eyebrow ? <p className="text-sm font-semibold text-primary">{eyebrow}</p> : null}
      <h1 className="text-2xl font-extrabold sm:text-3xl">{title}</h1>
      {lead ? <p className="max-w-2xl text-text-muted">{lead}</p> : null}
    </div>
  );
}
