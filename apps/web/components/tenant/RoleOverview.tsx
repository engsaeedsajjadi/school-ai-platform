"use client";

import { useCallback, type ReactNode } from "react";
import {
  AlertTriangle,
  BookOpen,
  CalendarClock,
  CalendarX,
  ClipboardList,
  Clock,
  Eye,
  FileQuestion,
  GraduationCap,
  School as SchoolIcon,
  UserMinus,
  UserRoundCheck,
  Users,
  Video,
} from "lucide-react";

import { formatJalaliDateTime, isoDateIn, toPersianDigits } from "@/lib/date";
import { activeLocale, tr } from "@/lib/i18n";
import { live, type MyLiveSession } from "@/lib/live";
import { weekdayLabels } from "@/lib/messages";
import { attendance, portal, type AttendanceRecord, type ChildOverview } from "@/lib/notify";
import {
  academics,
  api,
  assessment,
  exams,
  planning,
  type Child,
  type MyAssignmentRow,
  type MyClass,
  type MyExamRow,
  type MyTimetableEntry,
  type ReportOverview,
} from "@/lib/api";

import { Badge, Card } from "../ui";
import { EmptyState, ErrorState, Skeleton } from "../ds/feedback";
import { StatCard } from "../ds/data";
import { useLoad, type Load } from "./shared";

const n = (v: number) => (activeLocale() === "fa" ? toPersianDigits(v) : String(v));

/** The figures each role starts its day with, all read from the API; nothing here is invented. */
export function RoleOverview({
  tenantId,
  roles,
  can,
  visible,
}: {
  tenantId: string;
  roles: string[];
  can: (permission: string) => boolean;
  /** Section keys this person sees; a figure links to its section only when the section is there. */
  visible: ReadonlySet<string>;
}) {
  const link = (key: string) => (visible.has(key) ? `#ws-${key}` : undefined);
  const isStudent = roles.includes("student");
  const isTeacher = roles.includes("teacher");
  const isGuardian = can("guardian.children.read");
  const manages = can("reports.read");
  const readOnly = roles.length > 0 && roles.every((r) => r === "auditor");
  const parts: ReactNode[] = [];
  if (manages) parts.push(<SchoolFigures key="school" tenantId={tenantId} link={link} />);
  if (isTeacher) parts.push(<TeacherDay key="teacher" tenantId={tenantId} link={link} />);
  if (isStudent) parts.push(<StudentWork key="student" tenantId={tenantId} link={link} />);
  if (isGuardian) parts.push(<ChildrenGlance key="children" tenantId={tenantId} link={link} />);
  if (!parts.length && !readOnly) return null;
  return (
    <Card
      title={tr("خلاصه امروز", "Today at a glance")}
      icon={<CalendarClock />}
      description={tr("از داده‌های همین فضا، برای نقش‌های شما.", "From this space's own data, for your roles.")}
    >
      <div className="flex flex-col gap-6">
        {readOnly ? (
          <p className="flex items-start gap-2 rounded-[var(--radius-md)] bg-info-bg px-3 py-2 text-body-sm text-info">
            <Eye aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            {tr(
              "دسترسی شما برای مشاهده و بررسی است؛ هیچ تغییری از این حساب ممکن نیست.",
              "Your access is for viewing and review; this account cannot change anything.",
            )}
          </p>
        ) : null}
        {parts}
      </div>
    </Card>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-h4 text-text">{title}</h3>
      {children}
    </div>
  );
}

function Loaded<T>({ load, label, children }: { load: Load<T>; label: string; children: (data: T) => ReactNode }) {
  if (load.kind === "loading") return <Skeleton lines={2} label={tr("در حال بارگذاری…", "Loading…")} />;
  if (load.kind === "error") return <ErrorState title={tr(`${label} بارگذاری نشد`, `${label} did not load`)} message={load.msg} retryLabel={tr("تلاش دوباره", "Try again")} />;
  return <>{children(load.data)}</>;
}

const grid = "grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4";
const go = tr("رفتن به بخش", "Go to section");

/** Head counts and the gaps that need someone: students without a class, classes without a teacher. */
function SchoolFigures({ tenantId, link }: { tenantId: string; link: (k: string) => string | undefined }) {
  const [report] = useLoad<ReportOverview>(useCallback(() => api.reportOverview(tenantId), [tenantId]));
  return (
    <Part title={tr("وضعیت مدارس", "Schools")}>
      <Loaded load={report} label={tr("وضعیت مدارس", "School figures")}>
        {(r) => {
          const t = r.totals;
          return (
            <div className={grid}>
              <StatCard label={tr("دانش‌آموزان", "Students")} value={n(t.students)} icon={<GraduationCap />} href={link("members")} hrefLabel={go} />
              <StatCard label={tr("معلمان", "Teachers")} value={n(t.teachers)} icon={<Users />} tone="info" href={link("members")} hrefLabel={go} />
              <StatCard label={tr("کلاس‌ها", "Classes")} value={n(t.classrooms)} icon={<SchoolIcon />} tone="neutral" href={link("academics")} hrefLabel={go} />
              <StatCard
                label={tr("دانش‌آموز بدون کلاس", "Students without a class")}
                value={n(t.unenrolled_students)}
                icon={<UserMinus />}
                tone={t.unenrolled_students ? "warning" : "success"}
                href={t.unenrolled_students ? link("academics") : undefined}
                hrefLabel={go}
              />
              <StatCard
                label={tr("کلاس بدون معلم", "Classes without a teacher")}
                value={n(t.classrooms_without_teacher)}
                icon={<AlertTriangle />}
                tone={t.classrooms_without_teacher ? "warning" : "success"}
                href={t.classrooms_without_teacher ? link("academics") : undefined}
                hrefLabel={go}
              />
              <StatCard
                label={tr("اولیای در انتظار تأیید", "Guardians awaiting approval")}
                value={n(t.guardians_pending)}
                icon={<UserRoundCheck />}
                tone={t.guardians_pending ? "warning" : "success"}
                hint={tr(`${n(t.guardians_verified)} تأییدشده`, `${t.guardians_verified} verified`)}
                href={t.guardians_pending ? (link("link-review") ?? link("guardians")) : undefined}
                hrefLabel={go}
              />
            </div>
          );
        }}
      </Loaded>
      <p className="text-caption text-text-muted">
        {tr("به‌روز تا", "As of")} {report.kind === "ok" ? formatJalaliDateTime(report.data.generated_at) : "…"}
      </p>
    </Part>
  );
}

/** Saturday is 0 in the school week; JavaScript counts from Sunday. */
export function schoolWeekday(isoDate: string) {
  return (new Date(`${isoDate}T00:00:00Z`).getUTCDay() + 1) % 7;
}

/** Next live class that has not ended: the one in progress first, then the earliest scheduled. */
export function nextLive(rows: MyLiveSession[], now = Date.now()) {
  return rows
    .filter((s) => s.status === "live" || (s.status === "scheduled" && Date.parse(s.scheduled_end_at) > now))
    .sort((a, b) => (a.status === "live" ? -1 : b.status === "live" ? 1 : Date.parse(a.scheduled_start_at) - Date.parse(b.scheduled_start_at)))[0];
}

function NextLive({ tenantId, link }: { tenantId: string; link: (k: string) => string | undefined }) {
  const [rows] = useLoad<MyLiveSession[]>(useCallback(() => live.mine(tenantId), [tenantId]));
  if (rows.kind !== "ok") return <StatCard label={tr("کلاس زنده بعدی", "Next live class")} value="…" icon={<Video />} tone="info" />;
  const s = nextLive(rows.data);
  return (
    <StatCard
      label={tr("کلاس زنده بعدی", "Next live class")}
      value={s ? (s.status === "live" ? tr("در حال برگزاری", "Live now") : formatJalaliDateTime(s.scheduled_start_at)) : "—"}
      hint={s ? `${s.subject_name} · ${s.classroom_name}` : tr("کلاس زنده‌ای در برنامه نیست", "No live class scheduled")}
      icon={<Video />}
      tone={s?.status === "live" ? "success" : "info"}
      href={s ? link("my-live") : undefined}
      hrefLabel={go}
    />
  );
}

/** Today's periods from the weekly timetable, the teacher's classes and the next live class. */
function TeacherDay({ tenantId, link }: { tenantId: string; link: (k: string) => string | undefined }) {
  const [entries] = useLoad<MyTimetableEntry[]>(useCallback(() => planning.myTimetable(tenantId), [tenantId]));
  const [classes] = useLoad<MyClass[]>(useCallback(() => academics.myClasses(tenantId), [tenantId]));
  const today = schoolWeekday(isoDateIn());
  return (
    <Part title={tr("روز کاری من", "My teaching day")}>
      <div className={grid}>
        <StatCard
          label={tr("کلاس‌های من", "My classes")}
          value={classes.kind === "ok" ? n(classes.data.filter((c) => c.role === "teacher").length) : "…"}
          icon={<BookOpen />}
          href={link("my-classes")}
          hrefLabel={go}
        />
        <StatCard
          label={tr("زنگ‌های امروز", "Periods today")}
          value={entries.kind === "ok" ? n(entries.data.filter((e) => e.role === "teacher" && e.weekday === today).length) : "…"}
          hint={weekdayLabels[String(today)]}
          icon={<Clock />}
          tone="info"
          href={link("my-timetable")}
          hrefLabel={go}
        />
        <NextLive tenantId={tenantId} link={link} />
      </div>
      <Loaded load={entries} label={tr("برنامه امروز", "Today's timetable")}>
        {(rows) => {
          const todays = rows.filter((e) => e.role === "teacher" && e.weekday === today).sort((a, b) => a.starts_at.localeCompare(b.starts_at));
          return todays.length ? (
            <ol className="flex flex-col divide-y divide-border rounded-[var(--radius-md)] border border-border" aria-label={tr("زنگ‌های امروز", "Today's periods")}>
              {todays.map((e) => (
                <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5">
                  <span className="text-body-sm font-semibold">
                    {e.subject_name} · {e.classroom_name}
                  </span>
                  <span className="numeric text-caption text-text-muted" dir="ltr">
                    {e.starts_at.slice(0, 5)}–{e.ends_at.slice(0, 5)}
                  </span>
                </li>
              ))}
            </ol>
          ) : (
            <EmptyState title={tr("امروز زنگی در برنامه هفتگی شما نیست", "No periods on your weekly timetable today")} />
          );
        }}
      </Loaded>
    </Part>
  );
}

export function studentCounts(work: MyAssignmentRow[], tests: MyExamRow[]) {
  const open = work.filter((a) => a.status === "published" && a.work_status === "not_submitted" && a.can_submit);
  return {
    due: open.length,
    late: work.filter((a) => a.work_status === "not_submitted" && a.late).length,
    examsOpen: tests.filter((e) => e.state === "open" && e.can_start).length,
    examsUpcoming: tests.filter((e) => e.state === "upcoming").length,
  };
}

/** Work that waits on the student, exams, absences and the next live class. No scores or ranks. */
function StudentWork({ tenantId, link }: { tenantId: string; link: (k: string) => string | undefined }) {
  const [work] = useLoad<MyAssignmentRow[]>(useCallback(() => assessment.mine(tenantId), [tenantId]));
  const [tests] = useLoad<MyExamRow[]>(useCallback(() => exams.mine(tenantId), [tenantId]));
  const [marks] = useLoad<AttendanceRecord[]>(useCallback(() => attendance.mine(tenantId, 30), [tenantId]));
  const c = work.kind === "ok" && tests.kind === "ok" ? studentCounts(work.data, tests.data) : null;
  const absences = marks.kind === "ok" ? marks.data.filter((m) => m.status === "absent").length : null;
  const failed = [work, tests, marks].find((l) => l.kind === "error");
  return (
    <Part title={tr("کارهای من", "My work")}>
      {failed && failed.kind === "error" ? (
        <ErrorState title={tr("بخشی از کارهای شما بارگذاری نشد", "Part of your work did not load")} message={failed.msg} retryLabel={tr("تلاش دوباره", "Try again")} />
      ) : null}
      <div className={grid}>
        <StatCard
          label={tr("تکلیف برای تحویل", "Assignments to hand in")}
          value={c ? n(c.due) : "…"}
          hint={c && c.late ? tr(`${n(c.late)} با تأخیر`, `${c.late} late`) : undefined}
          icon={<ClipboardList />}
          tone={c && c.late ? "warning" : "primary"}
          href={link("my-assignments")}
          hrefLabel={go}
        />
        <StatCard
          label={tr("آزمون باز", "Exams open now")}
          value={c ? n(c.examsOpen) : "…"}
          hint={c ? tr(`${n(c.examsUpcoming)} آزمون پیش رو`, `${c.examsUpcoming} upcoming`) : undefined}
          icon={<FileQuestion />}
          tone={c && c.examsOpen ? "success" : "info"}
          href={link("my-exams")}
          hrefLabel={go}
        />
        <StatCard
          label={tr("غیبت در ۳۰ روز اخیر", "Absences, last 30 days")}
          value={absences === null ? "…" : n(absences)}
          icon={<CalendarX />}
          tone={absences ? "warning" : "success"}
          href={link("my-attendance")}
          hrefLabel={go}
        />
        <NextLive tenantId={tenantId} link={link} />
      </div>
    </Part>
  );
}

/** One line per linked child, read through the same guardian checks as the children section. */
function ChildrenGlance({ tenantId, link }: { tenantId: string; link: (k: string) => string | undefined }) {
  const [children] = useLoad<Child[]>(useCallback(() => api.myChildren(tenantId), [tenantId]));
  return (
    <Part title={tr("فرزندان من", "My children")}>
      <Loaded load={children} label={tr("فرزندان", "Children")}>
        {(list) =>
          list.length ? (
            <ul className="grid gap-3 md:grid-cols-2">
              {list.map((c) => (
                <ChildLine key={c.student_user_id} tenantId={tenantId} child={c} href={link("children")} />
              ))}
            </ul>
          ) : (
            <EmptyState
              title={tr("هنوز فرزندی به حساب شما وصل نشده است", "No child is linked to your account yet")}
              description={link("link-requests") ? tr("از بخش «درخواست اتصال به فرزند» درخواست بفرستید.", "Send a request from “Ask to link a child”.") : undefined}
            />
          )
        }
      </Loaded>
    </Part>
  );
}

function ChildLine({ tenantId, child, href }: { tenantId: string; child: Child; href?: string }) {
  const [o] = useLoad<ChildOverview>(useCallback(() => portal.overview(tenantId, child.student_user_id), [tenantId, child.student_user_id]));
  const body = (
    <>
      <span className="flex items-center justify-between gap-2">
        <span className="text-h4 text-text">{child.display_name}</span>
        {o.kind === "ok" && o.data.alerts ? <Badge tone="warning">{tr(`${n(o.data.alerts)} هشدار`, `${o.data.alerts} alerts`)}</Badge> : null}
      </span>
      {o.kind === "ok" ? (
        <span className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-body-sm text-text-muted">
          <span>{tr(`تکلیف باز: ${n(o.data.assignments_open)}`, `Open assignments: ${o.data.assignments_open}`)}</span>
          <span>{tr(`تحویل‌نشده: ${n(o.data.assignments_missing)}`, `Missing: ${o.data.assignments_missing}`)}</span>
          <span>{tr(`آزمون پیش رو: ${n(o.data.exams_upcoming)}`, `Upcoming exams: ${o.data.exams_upcoming}`)}</span>
          <span>{tr(`غیبت ۳۰ روز: ${n(o.data.absences_30d)}`, `Absences (30 days): ${o.data.absences_30d}`)}</span>
        </span>
      ) : o.kind === "error" ? (
        <span className="mt-2 block text-body-sm text-danger">{o.msg}</span>
      ) : (
        <span className="mt-2 block text-body-sm text-text-muted">{tr("در حال بارگذاری…", "Loading…")}</span>
      )}
    </>
  );
  const cls = "block rounded-[var(--radius-lg)] border border-border bg-surface p-4 shadow-[var(--shadow-xs)]";
  return <li>{href ? <a href={href} className={`${cls} transition-colors hover:border-primary/40`}>{body}</a> : <div className={cls}>{body}</div>}</li>;
}
