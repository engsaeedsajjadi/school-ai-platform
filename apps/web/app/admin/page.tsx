"use client";

import { AppShell } from "@/components/AppShell";
import { PlatformBilling } from "@/components/platform/PlatformBilling";
import { PageHeader } from "@/components/ds";
import { ShellBreadcrumb } from "@/components/shell/context";
import { Alert } from "@/components/ui";
import { tr } from "@/lib/i18n";

export default function PlatformAdminPage() {
  return (
    <AppShell>
      {(user) => (
        <main className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-3 py-5 sm:px-5 lg:px-8 lg:py-7">
          <ShellBreadcrumb items={[{ label: tr("پیشخوان", "Dashboard"), href: "/" }, { label: tr("مدیریت پلتفرم", "Platform admin") }]} />
          <PageHeader
            title={tr("مدیریت پلتفرم", "Platform admin")}
            description={tr("اشتراک‌ها، طرح‌ها و صورت‌حساب‌های همه سازمان‌ها.", "Subscriptions, plans and invoices of every organization.")}
          />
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
