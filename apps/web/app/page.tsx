"use client";

import Link from "next/link";
import { ArrowLeft, Building2, ShieldCheck, UserRound } from "lucide-react";

import { AccountForm } from "@/components/AccountForm";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/components/AuthProvider";
import { HealthCard } from "@/components/HealthCard";
import { MfaCard } from "@/components/MfaCard";
import { PasswordCard } from "@/components/PasswordCard";
import { TenantAdmin } from "@/components/TenantAdmin";
import { PageHeader } from "@/components/ds";
import { Badge, Card, buttonClass } from "@/components/ui";
import type { Membership } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { roleLabels } from "@/lib/messages";

export default function HomePage() {
  const { updateUser } = useAuth();
  return (
    <AppShell>
      {(user) => (
      <main className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="lg:col-span-2">
          <PageHeader
            eyebrow={user.display_name ? tr(`سلام، ${user.display_name}`, `Hello, ${user.display_name}`) : undefined}
            title={tr("پیشخوان", "Dashboard")}
            description={tr(
              "فضای کاری مدرسه‌هایتان، تنظیمات حساب و امنیت ورود در این صفحه است.",
              "Your schools' workspaces, account settings and sign-in security are here.",
            )}
          />
        </div>
        <div className="flex flex-col gap-5">
          <Card title={tr("حساب من", "My account")} icon={<UserRound />}>
            <dl className="grid gap-2 text-sm sm:grid-cols-[8rem_1fr]">
              <dt className="text-text-muted">{tr("ایمیل", "Email")}</dt>
              <dd dir="ltr" className="text-start">{user.email}</dd>
              <dt className="text-text-muted">{tr("نقش پلتفرم", "Platform role")}</dt>
              <dd>{user.platform_role ? roleLabels[user.platform_role] ?? user.platform_role : "—"}</dd>
            </dl>
            <AccountForm user={user} onUserChange={updateUser} />
            <h3 className="mt-6 mb-2 text-sm font-bold">{tr("عضویت‌ها", "Memberships")}</h3>
            {user.memberships.length === 0 ? (
              <p className="text-sm text-text-muted">{tr("شما هنوز عضو هیچ مدرسه یا سازمانی نیستید.", "You are not a member of any school or organization yet.")}</p>
            ) : (
              <ul className="grid gap-2 sm:grid-cols-2">
                {groupByTenant(user.memberships).map((g) => (
                  <li key={g.tenantId}>
                    {/* A full page load, not <Link>: the workspace page allows the microphone for voice
                        questions in its Permissions-Policy header, and a client-side navigation would
                        keep this document's policy, which closes it. */}
                    <a
                      href={`/t/${g.tenantId}`}
                      className="group flex h-full items-start gap-3 rounded-[var(--radius-md)] border border-border bg-surface-muted p-3 text-sm transition-colors duration-[var(--motion-fast)] hover:border-primary hover:bg-surface"
                    >
                      <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-[var(--radius-md)] bg-primary-soft text-primary [&_svg]:size-5">
                        <Building2 />
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col gap-1.5">
                        <span className="font-semibold text-text">{g.tenantName}</span>
                        <span className="flex flex-wrap gap-1">
                          {g.roles.map((r) => (
                            <Badge key={r}>{roleLabels[r] ?? r}</Badge>
                          ))}
                        </span>
                      </span>
                      <ArrowLeft aria-hidden="true" className="mt-1 size-4 shrink-0 text-text-muted transition-transform group-hover:-translate-x-0.5 group-hover:text-primary ltr:rotate-180" />
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <MfaCard user={user} onUserChange={updateUser} />
          <PasswordCard onUserChange={updateUser} />
          {user.permissions.includes("platform.billing.read") ? (
            <Card
              title={tr("مدیریت پلتفرم", "Platform admin")}
              icon={<ShieldCheck />}
              description={tr("پلن‌ها، اشتراک‌ها، پرداخت‌ها، گزارش‌های تجاری و درخواست‌های مدارس.", "Plans, subscriptions, payments, business reports and school requests.")}
            >
              <Link href="/admin" className={buttonClass("primary")}>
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
