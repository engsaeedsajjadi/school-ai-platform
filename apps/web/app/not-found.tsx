"use client";

import Link from "next/link";

import { tr } from "@/lib/i18n";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 px-4 py-10">
      <p className="text-sm font-semibold text-primary">{tr("خطای ۴۰۴", "Error 404")}</p>
      <h1 className="text-2xl font-extrabold">{tr("این صفحه پیدا نشد", "This page was not found")}</h1>
      <p className="text-sm text-text-muted">
        {tr("ممکن است نشانی اشتباه باشد یا صفحه جابه‌جا شده باشد.", "The address may be wrong, or the page may have moved.")}
      </p>
      <Link href="/" className="inline-flex min-h-11 items-center self-start rounded-[var(--radius-md)] bg-primary px-4 text-sm font-semibold text-on-primary hover:bg-primary-strong">
        {tr("رفتن به پیشخوان", "Go to the dashboard")}
      </Link>
    </main>
  );
}
