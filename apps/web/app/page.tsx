"use client";

import Link from "next/link";

import { AccountForm } from "@/components/AccountForm";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/components/AuthProvider";
import { HealthCard } from "@/components/HealthCard";
import { MfaCard } from "@/components/MfaCard";
import { PasswordCard } from "@/components/PasswordCard";
import { TenantAdmin } from "@/components/TenantAdmin";
import { Card } from "@/components/ui";
import type { Membership } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { roleLabels } from "@/lib/messages";

export default function HomePage() {
  const { updateUser } = useAuth();
  return (
    <AppShell>
      {(user) => (
      <main className="mx-auto grid max-w-5xl grid-cols-[minmax(0,1fr)] gap-5 px-4 py-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex flex-col gap-5">
          <h1 className="text-xl font-extrabold">{tr("پیشخوان", "Dashboard")}</h1>
          <Card title={tr("حساب من", "My account")}>
            <dl className="grid gap-2 text-sm sm:grid-cols-[8rem_1fr]">
              <dt className="text-text-muted">{tr("ایمیل", "Email")}</dt>
              <dd dir="ltr" className="text-start">{user.email}</dd>
              <dt className="text-text-muted">{tr("نقش پلتفرم", "Platform role")}</dt>
              <dd>{user.platform_role ? roleLabels[user.platform_role] ?? user.platform_role : "—"}</dd>
            </dl>
            <AccountForm user={user} onUserChange={updateUser} />
            <h3 className="mt-5 mb-2 text-sm font-bold">{tr("عضویت‌ها", "Memberships")}</h3>
            {user.memberships.length === 0 ? (
              <p className="text-sm text-text-muted">{tr("شما هنوز عضو هیچ مدرسه یا سازمانی نیستید.", "You are not a member of any school or organization yet.")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {groupByTenant(user.memberships).map((g) => (
                  <li key={g.tenantId}>
                    {/* A full page load, not <Link>: the workspace page allows the microphone for voice
                        questions in its Permissions-Policy header, and a client-side navigation would
                        keep this document's policy, which closes it. */}
                    <a
                      href={`/t/${g.tenantId}`}
                      className="flex items-center justify-between gap-3 rounded-[var(--radius-md)] bg-surface-muted px-3 py-2 text-sm hover:bg-border"
                    >
                      <span className="font-medium">{g.tenantName}</span>
                      <span className="text-text-muted">{g.roles.map((r) => roleLabels[r] ?? r).join(tr("، ", ", "))}</span>
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <MfaCard user={user} onUserChange={updateUser} />
          <PasswordCard onUserChange={updateUser} />
          {user.permissions.includes("platform.billing.read") ? (
            <Card title={tr("مدیریت پلتفرم", "Platform admin")}>
              <p className="mb-3 text-sm text-text-muted">
                {tr("پلن‌ها، اشتراک‌ها، پرداخت‌ها، گزارش‌های تجاری و درخواست‌های مدارس.", "Plans, subscriptions, payments, business reports and school requests.")}
              </p>
              <Link href="/admin" className="text-sm font-semibold text-accent underline">
                {tr("ورود به مدیریت پلتفرم", "Open platform admin")}
              </Link>
            </Card>
          ) : null}
          {user.permissions.includes("platform.tenants.create") ? <TenantAdmin /> : null}
        </div>
        <aside>
          <HealthCard />
        </aside>
      </main>
      )}
    </AppShell>
  );
}

function groupByTenant(memberships: Membership[]) {
  const groups = new Map<string, { tenantId: string; tenantName: string; roles: string[] }>();
  for (const m of memberships) {
    const g = groups.get(m.tenant_id) ?? { tenantId: m.tenant_id, tenantName: m.tenant_name, roles: [] };
    if (!g.roles.includes(m.role)) g.roles.push(m.role);
    groups.set(m.tenant_id, g);
  }
  return [...groups.values()];
}
