"use client";

import Link from "next/link";
import { useParams } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { LiveRoomView } from "@/components/live/LiveRoom";
import { tr } from "@/lib/i18n";

export default function LiveClassPage() {
  const { tenantId, sessionId } = useParams<{ tenantId: string; sessionId: string }>();
  return (
    <AppShell>
      {() => (
        <>
          <nav aria-label={tr("مسیر", "Breadcrumb")} className="mx-auto max-w-7xl px-4 pt-4 text-sm">
            <Link href={`/t/${encodeURIComponent(tenantId)}`} className="text-accent underline">
              {tr("بازگشت به فضای مدرسه", "Back to the school space")}
            </Link>
          </nav>
          <LiveRoomView key={sessionId} tenantId={tenantId} sessionId={sessionId} />
        </>
      )}
    </AppShell>
  );
}
