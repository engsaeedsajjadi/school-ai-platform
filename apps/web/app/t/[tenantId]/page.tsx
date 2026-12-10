"use client";

import Link from "next/link";
import { useParams } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { TenantWorkspace } from "@/components/tenant/TenantWorkspace";

export default function TenantPage() {
  const { tenantId } = useParams<{ tenantId: string }>();
  return (
    <AppShell>
      {() => (
        <>
          <nav aria-label="مسیر" className="mx-auto max-w-5xl px-4 pt-4 text-sm">
            <Link href="/" className="text-accent underline">
              بازگشت به پیشخوان
            </Link>
          </nav>
          <TenantWorkspace tenantId={tenantId} />
        </>
      )}
    </AppShell>
  );
}
