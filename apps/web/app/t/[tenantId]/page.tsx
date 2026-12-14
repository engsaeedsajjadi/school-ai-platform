"use client";

import { useParams } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { TenantWorkspace } from "@/components/tenant/TenantWorkspace";

export default function TenantPage() {
  const { tenantId } = useParams<{ tenantId: string }>();
  return (
    <AppShell>
      {/* The workspace puts its own breadcrumb, sections and bell in the frame. */}
      {() => <TenantWorkspace tenantId={tenantId} />}
    </AppShell>
  );
}
