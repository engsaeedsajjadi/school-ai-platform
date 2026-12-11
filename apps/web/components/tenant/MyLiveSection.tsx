"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { live, type MyLiveSession } from "@/lib/live";
import { liveStatusLabels } from "@/lib/messages";

import { Badge, Button, Card } from "../ui";
import { liveRoomHref } from "./LiveSection";
import { Loading, Table, td, useLoad } from "./shared";

/** A member's live classes: what is on now or coming up, and the way in. */
export function MyLiveSection({ tenantId }: { tenantId: string }) {
  const [past, setPast] = useState(false);
  const [rows, reload] = useLoad<MyLiveSession[]>(useCallback(() => live.mine(tenantId, past), [tenantId, past]));
  return (
    <Card
      title={tr("کلاس‌های زنده من", "My live classes")}
      actions={
        <Button variant="ghost" onClick={() => void reload()}>
          {tr("به‌روزرسانی", "Refresh")}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" checked={past} onChange={(e) => setPast(e.target.checked)} />
          {tr("نمایش کلاس‌های گذشته", "Show past classes")}
        </label>
        <Loading state={rows} empty={(d) => d.length === 0}>
          {(list) => (
            <Table
              caption={tr("کلاس‌های زنده من", "My live classes")}
              head={[tr("عنوان", "Title"), tr("درس", "Subject"), tr("زمان", "When"), tr("وضعیت", "Status"), tr("ورود", "Join")]}
            >
              {list.map((r) => (
                <tr key={r.id}>
                  <td className={td}>{r.title}</td>
                  <td className={td}>{`${r.classroom_name} · ${r.subject_name} · ${r.teacher_name}`}</td>
                  <td className={td}>{formatJalaliDateTime(r.scheduled_start_at)}</td>
                  <td className={td}>
                    <Badge tone={r.status === "live" ? "success" : r.status === "cancelled" ? "danger" : "neutral"}>{liveStatusLabels[r.status]}</Badge>
                  </td>
                  <td className={td}>
                    {r.status === "scheduled" || r.status === "live" ? (
                      <Link href={liveRoomHref(tenantId, r.id)} className={r.can_join ? "font-semibold text-accent underline" : "text-text-muted underline"}>
                        {r.can_join ? tr("ورود به کلاس", "Join") : tr("صفحه کلاس", "Class page")}
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </div>
    </Card>
  );
}
