"use client";

import { useParams, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { AppShell } from "@/components/AppShell";
import { ShellBreadcrumb } from "@/components/shell/context";
import { BillingPanel } from "@/components/billing/BillingPanel";
import { tr } from "@/lib/i18n";

function Billing() {
  const { tenantId } = useParams<{ tenantId: string }>();
  const query = useSearchParams();
  return (
    <AppShell>
      {() => (
        <>
          <ShellBreadcrumb
            items={[
              { label: tr("پیشخوان", "Dashboard"), href: "/" },
              { label: tr("فضای سازمان", "Organization"), href: `/t/${tenantId}`, fullLoad: true },
              { label: tr("اشتراک و صورت‌حساب", "Plan and billing") },
            ]}
          />
          <BillingPanel tenantId={tenantId} payment={query.get("payment")} invoiceId={query.get("invoice")} />
        </>
      )}
    </AppShell>
  );
}

export default function BillingPage() {
  return (
    <Suspense>
      <Billing />
    </Suspense>
  );
}
