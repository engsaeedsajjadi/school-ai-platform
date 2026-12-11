"use client";

import Link from "next/link";
import { useParams } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { TenantWorkspace } from "@/components/tenant/TenantWorkspace";
import { tr } from "@/lib/i18n";

export default function TenantPage() {
  const { tenantId } = useParams<{ tenantId: string }>();
  return (
    <AppShell>
      {() => (
        <>
          <nav aria-label={tr("مسیر", "Breadcrumb")} className="mx-auto max-w-5xl px-4 pt-4 text-sm">
            <Link href="/" className="text-accent underline">
              {tr("بازگشت به پیشخوان", "Back to dashboard")}
            </Link>
          </nav>
          <TenantWorkspace tenantId={tenantId} />
        </>
      )}
    </AppShell>
  );
}
