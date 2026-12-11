"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { HealthCard } from "@/components/HealthCard";
import { TenantAdmin } from "@/components/TenantAdmin";
import { Button, Card } from "@/components/ui";
import { roleLabels } from "@/lib/messages";

export default function HomePage() {
  const { status, user, signOut, retry } = useAuth();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    if (status === "anonymous") router.replace("/login");
  }, [status, router]);

  if (status === "unavailable") {
    return (
      <main className="grid min-h-dvh place-items-center px-4">
        <div className="flex max-w-sm flex-col items-center gap-4 text-center" role="alert">
          <p className="text-sm">ارتباط با سرور برقرار نشد. ممکن است نشست شما هنوز معتبر باشد؛ دوباره تلاش کنید.</p>
          <Button onClick={retry}>تلاش دوباره</Button>
        </div>
      </main>
    );
  }

  if (status !== "authenticated") {
    return (
      <main className="grid min-h-dvh place-items-center" role="status">
        <p className="text-sm text-text-muted">در حال بارگذاری…</p>
      </main>
    );
  }

  const canManageTenants = user.permissions.includes("platform.tenants.create");

  return (
    <div className="min-h-dvh">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <div>
            <p className="text-xs font-semibold text-accent">پلتفرم هوشمند مدرسه</p>
            <p className="text-sm font-bold">{user.display_name}</p>
          </div>
          <Button
            variant="ghost"
            busy={leaving}
            onClick={async () => {
              setLeaving(true);
              await signOut();
            }}
          >
            خروج
          </Button>
        </div>
      </header>
      <main className="mx-auto grid max-w-5xl gap-5 px-4 py-6 lg:grid-cols-[1fr_20rem]">
        <div className="flex flex-col gap-5">
          <h1 className="text-xl font-extrabold">پیشخوان</h1>
          <Card title="حساب من">
            <dl className="grid gap-2 text-sm sm:grid-cols-[8rem_1fr]">
              <dt className="text-text-muted">ایمیل</dt>
              <dd dir="ltr" className="text-start">{user.email}</dd>
              <dt className="text-text-muted">نقش پلتفرم</dt>
              <dd>{user.platform_role ? roleLabels[user.platform_role] ?? user.platform_role : "—"}</dd>
            </dl>
            <h3 className="mt-5 mb-2 text-sm font-bold">عضویت‌ها</h3>
            {user.memberships.length === 0 ? (
              <p className="text-sm text-text-muted">شما هنوز عضو هیچ مدرسه یا سازمانی نیستید.</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {user.memberships.map((m) => (
                  <li
                    key={`${m.tenant_id}:${m.role}`}
                    className="flex items-center justify-between rounded-[var(--radius-md)] bg-surface-muted px-3 py-2 text-sm"
                  >
                    <span className="font-medium">{m.tenant_name}</span>
                    <span className="text-text-muted">{roleLabels[m.role] ?? m.role}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          {canManageTenants ? <TenantAdmin /> : null}
        </div>
        <aside>
          <HealthCard />
        </aside>
      </main>
    </div>
  );
}
