"use client";

import Link from "next/link";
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
            <Link href={`/t/${tenantId}`} className="text-accent underline">
              {tr("بازگشت به فضای سازمان", "Back to the organization")}
            </Link>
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
