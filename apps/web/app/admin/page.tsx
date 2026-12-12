"use client";

import Link from "next/link";

import { AppShell } from "@/components/AppShell";
import { PlatformBilling } from "@/components/platform/PlatformBilling";
import { Alert } from "@/components/ui";
import { tr } from "@/lib/i18n";

export default function PlatformAdminPage() {
  return (
    <AppShell>
      {(user) => (
        <main className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-6">
          <nav aria-label={tr("مسیر", "Breadcrumb")} className="text-sm">
            <Link href="/" className="text-accent underline">
              {tr("بازگشت به پیشخوان", "Back to dashboard")}
            </Link>
          </nav>
          <h1 className="text-xl font-extrabold">{tr("مدیریت پلتفرم", "Platform admin")}</h1>
          {user.permissions.includes("platform.billing.read") ? (
            <PlatformBilling canManage={user.permissions.includes("platform.billing.manage")} />
          ) : (
            <Alert>{tr("اجازه دسترسی به این بخش را ندارید.", "You are not allowed to open this section.")}</Alert>
          )}
        </main>
      )}
    </AppShell>
  );
}
