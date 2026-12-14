"use client";

import { useParams, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { AppShell } from "@/components/AppShell";
import { BillingPanel } from "@/components/billing/BillingPanel";
import { tr } from "@/lib/i18n";

function Billing() {
  const { tenantId } = useParams<{ tenantId: string }>();
  const query = useSearchParams();
  return (
    <AppShell>
      {() => (
        <>
          <nav aria-label={tr("مسیر", "Breadcrumb")} className="mx-auto max-w-5xl px-4 pt-4 text-sm">
            {/* A full page load, so the workspace gets its own Permissions-Policy (microphone). */}
            <a href={`/t/${tenantId}`} className="text-accent underline">
              {tr("بازگشت به فضای سازمان", "Back to the organization")}
            </a>
          </nav>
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
