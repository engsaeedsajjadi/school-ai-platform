"use client";

import { ChartColumnBig } from "lucide-react";
import { useCallback } from "react";

import { api, type ReportCounts, type ReportOverview } from "@/lib/api";
import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { regionKindLabels } from "@/lib/messages";

import { Badge, Button, Card } from "../ui";
import { Loading, Table, td, useLoad } from "./shared";

const n = (v: number) => toPersianDigits(v);

const columns: { key: keyof ReportCounts; label: string }[] = [
  { key: "students", get label() {
      return tr("دانش‌آموز", "Students");
    },
  },
  { key: "teachers", get label() {
      return tr("معلم", "Teachers");
    },
  },
  { key: "classrooms", get label() {
      return tr("کلاس فعال", "Active classes");
    },
  },
  { key: "enrollments", get label() {
      return tr("ثبت‌نام فعال", "Active enrollments");
    },
  },
  { key: "unenrolled_students", get label() {
      return tr("بدون کلاس", "Without a class");
    },
  },
  { key: "classrooms_without_teacher", get label() {
      return tr("کلاس بدون معلم", "Classes without a teacher");
    },
  },
  { key: "guardians_verified", get label() {
      return tr("ولی تأییدشده", "Verified guardians");
    },
  },
  { key: "guardians_pending", get label() {
      return tr("ولی در انتظار", "Pending guardians");
    },
  },
];

// Gaps a manager should act on: highlighted when not zero.
const attention = new Set<keyof ReportCounts>(["unenrolled_students", "classrooms_without_teacher", "guardians_pending"]);

function Cells({ counts }: { counts: ReportCounts }) {
  return (
    <>
      {columns.map((c) => (
        <td key={c.key} className={`${td} tabular-nums`}>
          {attention.has(c.key) && counts[c.key] > 0 ? <Badge tone="danger">{n(counts[c.key])}</Badge> : n(counts[c.key])}
        </td>
      ))}
    </>
  );
}

/** Region path, e.g. «استان فارس › ناحیه ۱», from the regions in the report. */
function regionPath(report: ReportOverview, id: string): string {
  const byId = new Map(report.regions.map((r) => [r.region_id, r]));
  const parts: string[] = [];
  let node = byId.get(id);
  const seen = new Set<string>();
  while (node && !seen.has(node.region_id)) {
    seen.add(node.region_id);
    parts.unshift(node.name);
    node = node.parent_id ? byId.get(node.parent_id) : undefined;
  }
  return parts.join(" › ");
}

/** Aggregate counts per school, region and the whole organisation, within the caller's scope. */
/**
 * Students per school, from the same report as the table below (which is the chart's table
 * view). One series, so no legend: each bar has its school's name and its count as text, and
 * the bar itself is decorative. Drawn only for two schools or more, where a comparison exists.
 */
export function SchoolStudentsChart({ schools }: { schools: ReportOverview["schools"] }) {
  if (schools.length < 2) return null;
  const max = Math.max(1, ...schools.map((x) => x.counts.students));
  const rows = [...schools].sort((a, b) => b.counts.students - a.counts.students);
  return (
    <figure className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-border p-4">
      <figcaption className="text-sm font-bold">{tr("دانش‌آموزان هر مدرسه", "Students per school")}</figcaption>
      <ul className="flex flex-col gap-1">
        {rows.map((x) => {
          const pct = (x.counts.students / max) * 100;
          return (
            <li
              key={x.school_id}
              className="grid grid-cols-[minmax(6rem,12rem)_1fr_auto] items-center gap-3 rounded-[var(--radius-sm)] px-1 py-1.5 text-sm hover:bg-surface-muted"
              title={tr(
                `${x.name}: ${n(x.counts.students)} دانش‌آموز، ${n(x.counts.unenrolled_students)} بدون کلاس`,
                `${x.name}: ${n(x.counts.students)} students, ${n(x.counts.unenrolled_students)} without a class`,
              )}
            >
              <span className="truncate">{x.name}</span>
              <span aria-hidden="true" className="h-3 overflow-hidden">
                <span className="block h-full rounded-e-[4px] bg-primary" style={{ inlineSize: `${pct}%`, minInlineSize: x.counts.students > 0 ? "2px" : 0 }} />
              </span>
              <span className="min-w-8 text-end font-semibold tabular-nums">{n(x.counts.students)}</span>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}

export function ReportsSection({ tenantId }: { tenantId: string }) {
  const fetchReport = useCallback(() => api.reportOverview(tenantId), [tenantId]);
  const [report, reload] = useLoad<ReportOverview>(fetchReport);

  return (
    <Card
      title={tr("گزارش‌های مدیریتی", "Management reports")}
      icon={<ChartColumnBig />}
      actions={
        <Button variant="ghost" onClick={() => void reload()}>
          {tr("به‌روزرسانی", "Refresh")}
        </Button>
      }
    >
      <Loading state={report}>
        {(r) => (
          <div className="flex flex-col gap-5">
            <p className="text-sm text-text-muted">
              {r.tenant_wide ? tr("کل سازمان", "Whole organization") : tr("فقط مدارس در حوزه دسترسی شما", "Only the schools in your scope")} ·{" "}
              {tr("زمان تهیه:", "Generated:")} {formatJalaliDateTime(r.generated_at)}
            </p>
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {columns.map((c) => (
                <div key={c.key} className="rounded-[var(--radius-md)] border border-border bg-surface-muted p-3">
                  <dt className="text-xs text-text-muted">{c.label}</dt>
                  <dd className="mt-1 text-lg font-bold tabular-nums">{n(r.totals[c.key])}</dd>
                </div>
              ))}
            </dl>
            {r.regions.length > 0 ? (
              <Table caption={tr("گزارش مناطق", "Regions report")} head={[tr("منطقه", "Region"), tr("نوع", "Type"), tr("مدارس", "Schools"), ...columns.map((c) => c.label)]}>
                {r.regions.map((g) => (
                  <tr key={g.region_id}>
                    <th scope="row" className={`${td} text-start font-medium`}>
                      {regionPath(r, g.region_id)}
                    </th>
                    <td className={td}>{regionKindLabels[g.kind]}</td>
                    <td className={`${td} tabular-nums`}>{n(g.school_count)}</td>
                    <Cells counts={g.counts} />
                  </tr>
                ))}
              </Table>
            ) : null}
            <SchoolStudentsChart schools={r.schools} />
            {r.schools.length === 0 ? (
              <p className="text-sm text-text-muted">{tr("مدرسه‌ای در حوزه دسترسی شما نیست.", "No schools are in your scope.")}</p>
            ) : (
              <Table caption={tr("گزارش مدارس", "Schools report")} head={[tr("مدرسه", "School"), tr("سال تحصیلی فعال", "Active academic year"), ...columns.map((c) => c.label)]}>
                {r.schools.map((s) => (
                  <tr key={s.school_id}>
                    <th scope="row" className={`${td} text-start font-medium`}>
                      {s.name}
                    </th>
                    <td className={td}>{s.has_active_year ? tr("دارد", "Yes") : <Badge tone="danger">{tr("ندارد", "No")}</Badge>}</td>
                    <Cells counts={s.counts} />
                  </tr>
                ))}
              </Table>
            )}
          </div>
        )}
      </Loading>
    </Card>
  );
}
