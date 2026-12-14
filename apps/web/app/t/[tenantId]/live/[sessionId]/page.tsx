"use client";

import { useParams } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ShellBreadcrumb } from "@/components/shell/context";
import { LiveRoomView } from "@/components/live/LiveRoom";
import { tr } from "@/lib/i18n";

export default function LiveClassPage() {
  const { tenantId, sessionId } = useParams<{ tenantId: string; sessionId: string }>();
  return (
    <AppShell>
      {() => (
        <>
          <ShellBreadcrumb
            items={[
              { label: tr("پیشخوان", "Dashboard"), href: "/" },
              { label: tr("فضای مدرسه", "School space"), href: `/t/${encodeURIComponent(tenantId)}`, fullLoad: true },
              { label: tr("کلاس زنده", "Live class") },
            ]}
          />
          <LiveRoomView key={sessionId} tenantId={tenantId} sessionId={sessionId} />
        </>
      )}
    </AppShell>
  );
}
