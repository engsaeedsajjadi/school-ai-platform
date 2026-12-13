"use client";

import { useCallback, useState, type FormEvent } from "react";

import {
  academics,
  planning,
  scheduleConflicts,
  type AcademicYear,
  type CalendarDay,
  type Course,
  type CurriculumUnit,
  type GradeLevel,
  type Holiday,
  type Schedule,
  type ScheduleConflict,
  type ScheduleEntry,
  type School,
  type Subject,
  type TeacherAssignment,
  type Term,
} from "@/lib/api";
import {
  formatClock,
  formatJalaliDay,
  formatJalaliMonth,
  jalaliDayOfMonth,
  jalaliMonthOf,
  jalaliMonthRange,
  shiftJalaliMonth,
  toPersianDigits,
} from "@/lib/date";
import { tr } from "@/lib/i18n";
import { conflictKindLabels, holidayKindLabels, scheduleStatusLabels, weekdayLabels } from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { Section, useSubmit } from "./AcademicsSection";
import { PrerequisitesEditor } from "./LearningSection";
import { parseWholeNumber, validateEntry, validateHoliday, type DatedForm, type EntryForm, type Errors } from "./forms";
import { Loading, ScrollX, Table, td, useLoad, type Load } from "./shared";

/** Academic planning of one school at a time: weekly schedules, holidays, calendar, courses. */
export function PlanningSection({ tenantId, schools, canManage }: { tenantId: string; schools: School[]; canManage: boolean }) {
  const [schoolId, setSchoolId] = useState("");
  const selected = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card title={tr("برنامه‌ریزی آموزشی", "Academic planning")}>
      {schools.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("هنوز مدرسه‌ای در دسترس شما نیست.", "No school is available to you yet.")}</p>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="max-w-sm">
            <Select id="planning-school" label={tr("مدرسه", "School")} value={selected?.id ?? ""} onChange={(e) => setSchoolId(e.target.value)}>
              {schools.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </div>
          {selected ? <SchoolPlanning key={selected.id} tenantId={tenantId} schoolId={selected.id} canManage={canManage} /> : null}
        </div>
      )}
    </Card>
  );
}

function SchoolPlanning({ tenantId, schoolId, canManage }: { tenantId: string; schoolId: string; canManage: boolean }) {
  const [years] = useLoad<AcademicYear[]>(useCallback(() => academics.listYears(tenantId, schoolId), [tenantId, schoolId]));
  const yearList = years.kind === "ok" ? years.data : [];
  return (
    <>
      <SchedulesPanel tenantId={tenantId} schoolId={schoolId} years={yearList} canManage={canManage} />
      <HolidaysPanel tenantId={tenantId} schoolId={schoolId} canManage={canManage} />
      <SchoolCalendar tenantId={tenantId} schoolId={schoolId} />
      <CoursesPanel tenantId={tenantId} schoolId={schoolId} years={yearList} canManage={canManage} />
    </>
  );
}

// --- Weekly grid ----------------------------------------------------------------------------

/** One list per weekday (Saturday first), each period with its time, subject and class. */
export function WeekView({
  entries,
  label,
  onDelete,
  showTeacher = true,
  headingLevel = 4,
}: {
  entries: ScheduleEntry[];
  label: string;
  onDelete?: (e: ScheduleEntry) => void;
  showTeacher?: boolean;
  headingLevel?: 3 | 4;
}) {
  const Heading = headingLevel === 3 ? "h3" : "h4";
  const days = [0, 1, 2, 3, 4, 5, 6].filter((d) => d < 6 || entries.some((e) => e.weekday === d));
  return (
    <div aria-label={label} role="group" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {days.map((d) => {
        const periods = entries.filter((e) => e.weekday === d).sort((a, b) => a.starts_at.localeCompare(b.starts_at));
        return (
          <section key={d} aria-label={weekdayLabels[d]} className="rounded-[var(--radius-md)] border border-border p-3">
            <Heading className="mb-2 text-sm font-bold">{weekdayLabels[d]}</Heading>
            {periods.length === 0 ? (
              <p className="text-xs text-text-muted">{tr("زنگی ندارد", "No periods")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {periods.map((p) => (
                  <li key={p.id} className="flex items-start justify-between gap-2 text-sm">
                    <span>
                      <span className="font-semibold" dir="ltr">
                        {formatClock(p.starts_at)}–{formatClock(p.ends_at)}
                      </span>{" "}
                      {p.subject_name} · {p.classroom_name}
                      {showTeacher ? <> · {p.teacher_name}</> : null}
                      {p.room ? <> · {p.room}</> : null}
                    </span>
                    {onDelete ? (
                      <button
                        type="button"
                        className="text-xs text-danger underline"
                        onClick={() => onDelete(p)}
                        aria-label={tr(
                          `حذف زنگ ${p.subject_name} ${p.classroom_name} ${weekdayLabels[d]} ${p.starts_at}`,
                          `Remove ${p.subject_name} ${p.classroom_name} ${weekdayLabels[d]} ${p.starts_at}`,
                        )}
                      >
                        {tr("حذف", "Remove")}
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}

function ConflictList({ conflicts }: { conflicts: ScheduleConflict[] }) {
  return (
    <div role="alert" className="rounded-[var(--radius-md)] bg-danger-bg px-3 py-2 text-sm text-danger">
      <p className="font-semibold">{tr("این زنگ با زنگ‌های زیر تداخل دارد:", "This period overlaps:")}</p>
      <ul className="mt-1 list-disc ps-5">
        {conflicts.map((c) => (
          <li key={`${c.kind}-${c.entry.id}`}>
            {conflictKindLabels[c.kind]}: {weekdayLabels[c.entry.weekday]}{" "}
            <span dir="ltr">
              {formatClock(c.entry.starts_at)}–{formatClock(c.entry.ends_at)}
            </span>{" "}
            {c.entry.subject_name} · {c.entry.classroom_name} · {c.entry.teacher_name}
            {c.entry.room ? ` · ${c.entry.room}` : ""}
          </li>
        ))}
      </ul>
    </div>
  );
}

// --- Schedules ------------------------------------------------------------------------------

function SchedulesPanel({
  tenantId,
  schoolId,
  years,
  canManage,
}: {
  tenantId: string;
  schoolId: string;
  years: AcademicYear[];
  canManage: boolean;
}) {
  const [schedules, reload] = useLoad<Schedule[]>(useCallback(() => planning.listSchedules(tenantId, schoolId), [tenantId, schoolId]));
  const [openId, setOpenId] = useState<string | null>(null);
  const { busy, notice, run } = useSubmit();
  const usableYears = years.filter((y) => y.status !== "archived");
  const [yearId, setYearId] = useState("");
  const year = usableYears.find((y) => y.id === yearId) ?? usableYears[0];
  const [termId, setTermId] = useState("");
  const [name, setName] = useState("");
  const [nameError, setNameError] = useState<string | undefined>();

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!name.trim()) {
      setNameError(tr("نام برنامه را وارد کنید.", "Enter the schedule name."));
      return;
    }
    setNameError(undefined);
    if (!year) return;
    const done = await run(async () => {
      const s = await planning.createSchedule(tenantId, schoolId, { academic_year_id: year.id, term_id: termId || null, name: name.trim() });
      setOpenId(s.id);
      return tr(`برنامه «${s.name}» ساخته شد.`, `Schedule "${s.name}" created.`);
    });
    if (done) {
      setName("");
      await reload();
    }
  }

  async function setStatus(s: Schedule, status: Schedule["status"]) {
    const msg =
      status === "active"
        ? tr(`«${s.name}» برنامه فعال شد.`, `"${s.name}" is now the active schedule.`)
        : tr(`«${s.name}» بایگانی شد.`, `"${s.name}" was archived.`);
    if (await run(async () => (await planning.setScheduleStatus(tenantId, schoolId, s.id, status), msg))) await reload();
  }

  async function remove(s: Schedule) {
    if (await run(async () => (await planning.deleteSchedule(tenantId, schoolId, s.id), tr(`«${s.name}» حذف شد.`, `"${s.name}" was deleted.`)))) {
      if (openId === s.id) setOpenId(null);
      await reload();
    }
  }

  const yearName = (id: string) => years.find((y) => y.id === id)?.name ?? "—";
  const open = schedules.kind === "ok" ? schedules.data.find((s) => s.id === openId) : undefined;

  return (
    <Section title={tr("برنامه هفتگی", "Weekly schedule")}>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={schedules} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("برنامه‌های هفتگی", "Weekly schedules")} head={[tr("نام", "Name"), tr("سال تحصیلی", "Academic year"), tr("وضعیت", "Status"), tr("اقدام", "Action")]}>
            {list.map((s) => (
              <tr key={s.id}>
                <td className={td}>{s.name}</td>
                <td className={td}>{yearName(s.academic_year_id)}</td>
                <td className={td}>
                  <Badge tone={s.status === "active" ? "success" : "neutral"}>{scheduleStatusLabels[s.status]}</Badge>
                </td>
                <td className={`${td} flex flex-wrap gap-2`}>
                  <Button variant="ghost" onClick={() => setOpenId(openId === s.id ? null : s.id)} aria-expanded={openId === s.id}>
                    {tr("زنگ‌ها", "Periods")}
                  </Button>
                  {canManage && s.status !== "active" ? (
                    <Button variant="ghost" busy={busy} onClick={() => void setStatus(s, "active")} aria-label={tr(`فعال‌سازی ${s.name}`, `Activate ${s.name}`)}>
                      {tr("فعال‌سازی", "Activate")}
                    </Button>
                  ) : null}
                  {canManage && s.status === "active" ? (
                    <Button variant="ghost" busy={busy} onClick={() => void setStatus(s, "archived")} aria-label={tr(`بایگانی ${s.name}`, `Archive ${s.name}`)}>
                      {tr("بایگانی", "Archive")}
                    </Button>
                  ) : null}
                  {canManage && s.status !== "active" ? (
                    <Button variant="ghost" busy={busy} onClick={() => void remove(s)} aria-label={tr(`حذف ${s.name}`, `Delete ${s.name}`)}>
                      {tr("حذف", "Delete")}
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {canManage && usableYears.length > 0 ? (
        <form onSubmit={create} noValidate aria-label={tr("ساخت برنامه هفتگی", "Create weekly schedule")} className="grid gap-4 sm:grid-cols-4">
          <Select id="schedule-year" label={tr("سال تحصیلی", "Academic year")} value={year?.id ?? ""} onChange={(e) => { setYearId(e.target.value); setTermId(""); }}>
            {usableYears.map((y) => (
              <option key={y.id} value={y.id}>
                {y.name}
              </option>
            ))}
          </Select>
          {year ? <TermSelect key={year.id} tenantId={tenantId} schoolId={schoolId} yearId={year.id} value={termId} onChange={setTermId} /> : null}
          <Field id="schedule-name" label={tr("نام برنامه", "Schedule name")} value={name} onChange={(e) => setName(e.target.value)} error={nameError} />
          <div className="flex items-end">
            <Button type="submit" busy={busy}>
              {tr("ساخت برنامه", "Create schedule")}
            </Button>
          </div>
        </form>
      ) : null}
      {canManage && usableYears.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("برای ساخت برنامه، ابتدا سال تحصیلی تعریف کنید.", "Create an academic year first.")}</p>
      ) : null}
      {open ? <ScheduleEditor key={open.id} tenantId={tenantId} schoolId={schoolId} schedule={open} canManage={canManage && open.status !== "archived"} /> : null}
    </Section>
  );
}

function TermSelect({
  tenantId,
  schoolId,
  yearId,
  value,
  onChange,
}: {
  tenantId: string;
  schoolId: string;
  yearId: string;
  value: string;
  onChange: (termId: string) => void;
}) {
  const [terms] = useLoad<Term[]>(useCallback(() => academics.listTerms(tenantId, schoolId, yearId), [tenantId, schoolId, yearId]));
  return (
    <Select id="schedule-term" label={tr("نیمسال (اختیاری)", "Term (optional)")} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{tr("کل سال", "Whole year")}</option>
      {(terms.kind === "ok" ? terms.data : []).map((t) => (
        <option key={t.id} value={t.id}>
          {t.name}
        </option>
      ))}
    </Select>
  );
}

const emptyEntry: EntryForm = { teacher_assignment_id: "", weekday: "0", starts_at: "", ends_at: "", room: "" };

function ScheduleEditor({ tenantId, schoolId, schedule, canManage }: { tenantId: string; schoolId: string; schedule: Schedule; canManage: boolean }) {
  const [entries, reload] = useLoad<ScheduleEntry[]>(
    useCallback(() => planning.listEntries(tenantId, schoolId, schedule.id), [tenantId, schoolId, schedule.id]),
  );
  const [assignments] = useLoad<TeacherAssignment[]>(useCallback(() => academics.listAssignments(tenantId, schoolId), [tenantId, schoolId]));
  const [classFilter, setClassFilter] = useState("");
  const [form, setForm] = useState<EntryForm>(emptyEntry);
  const [errors, setErrors] = useState<Errors<EntryForm>>({});
  const [conflicts, setConflicts] = useState<ScheduleConflict[]>([]);
  const { busy, notice, run } = useSubmit();

  const assignmentList = assignments.kind === "ok" ? assignments.data : [];
  const classes = [...new Map(assignmentList.map((a) => [a.classroom_id, a.classroom_name])).entries()];

  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const { errors: v, value } = validateEntry(form);
    setErrors(v);
    setConflicts([]);
    if (!value) return;
    const done = await run(async () => {
      try {
        await planning.createEntry(tenantId, schoolId, schedule.id, value);
      } catch (err) {
        setConflicts(scheduleConflicts(err));
        throw err;
      }
      return tr("زنگ به برنامه اضافه شد.", "The period was added.");
    });
    if (done) {
      setForm({ ...emptyEntry, weekday: form.weekday, teacher_assignment_id: form.teacher_assignment_id });
      await reload();
    }
  }

  async function remove(entry: ScheduleEntry) {
    if (await run(async () => (await planning.deleteEntry(tenantId, schoolId, schedule.id, entry.id), tr("زنگ حذف شد.", "The period was removed."))))
      await reload();
  }

  return (
    <div className="flex flex-col gap-4 rounded-[var(--radius-md)] border border-border p-4">
      <h4 className="text-sm font-bold">
        {tr("زنگ‌های", "Periods of")} «{schedule.name}»
      </h4>
      {notice && conflicts.length === 0 ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {conflicts.length > 0 ? <ConflictList conflicts={conflicts} /> : null}
      <div className="max-w-xs">
        <Select id="schedule-class-filter" label={tr("نمایش کلاس", "Show class")} value={classFilter} onChange={(e) => setClassFilter(e.target.value)}>
          <option value="">{tr("همه کلاس‌ها", "All classes")}</option>
          {classes.map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </Select>
      </div>
      <Loading state={entries}>
        {(list) => (
          <WeekView
            label={tr(`برنامه هفتگی ${schedule.name}`, `Weekly schedule ${schedule.name}`)}
            entries={classFilter ? list.filter((e) => e.classroom_id === classFilter) : list}
            onDelete={canManage ? (e) => void remove(e) : undefined}
          />
        )}
      </Loading>
      {canManage ? (
        assignmentList.length === 0 ? (
          <p className="text-sm text-text-muted">{tr("برای چیدن برنامه، ابتدا معلم هر درس را به کلاس اختصاص دهید.", "Assign teachers to classes first.")}</p>
        ) : (
          <form onSubmit={add} noValidate aria-label={tr("افزودن زنگ", "Add period")} className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <div className="sm:col-span-3 lg:col-span-2">
              <Select
                id="entry-assignment"
                label={tr("کلاس، درس و معلم", "Class, subject and teacher")}
                value={form.teacher_assignment_id}
                onChange={(e) => setForm({ ...form, teacher_assignment_id: e.target.value })}
                error={errors.teacher_assignment_id}
              >
                <option value="">{tr("انتخاب کنید", "Choose")}</option>
                {assignmentList.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.classroom_name} – {a.subject_name} – {a.teacher_name}
                  </option>
                ))}
              </Select>
            </div>
            <Select id="entry-weekday" label={tr("روز", "Day")} value={form.weekday} onChange={(e) => setForm({ ...form, weekday: e.target.value })} error={errors.weekday}>
              {[0, 1, 2, 3, 4, 5, 6].map((d) => (
                <option key={d} value={String(d)}>
                  {weekdayLabels[d]}
                </option>
              ))}
            </Select>
            <Field id="entry-start" label={tr("شروع", "Start")} placeholder="07:30" dir="ltr" inputMode="numeric" value={form.starts_at} onChange={(e) => setForm({ ...form, starts_at: e.target.value })} error={errors.starts_at} />
            <Field id="entry-end" label={tr("پایان", "End")} placeholder="08:15" dir="ltr" inputMode="numeric" value={form.ends_at} onChange={(e) => setForm({ ...form, ends_at: e.target.value })} error={errors.ends_at} />
            <Field id="entry-room" label={tr("مکان (اختیاری)", "Room (optional)")} value={form.room} onChange={(e) => setForm({ ...form, room: e.target.value })} error={errors.room} />
            <div className="flex items-end">
              <Button type="submit" busy={busy}>
                {tr("افزودن زنگ", "Add period")}
              </Button>
            </div>
          </form>
        )
      ) : null}
    </div>
  );
}

// --- Holidays -------------------------------------------------------------------------------

const emptyHoliday: DatedForm = { name: "", starts_on: "", ends_on: "" };

function HolidaysPanel({ tenantId, schoolId, canManage }: { tenantId: string; schoolId: string; canManage: boolean }) {
  const [holidays, reload] = useLoad<Holiday[]>(useCallback(() => planning.listHolidays(tenantId, schoolId), [tenantId, schoolId]));
  const [form, setForm] = useState<DatedForm>(emptyHoliday);
  const [kind, setKind] = useState<Holiday["kind"]>("school");
  const [errors, setErrors] = useState<Errors<DatedForm>>({});
  const { busy, notice, run } = useSubmit();

  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const { errors: v, value } = validateHoliday(form);
    setErrors(v);
    if (!value) return;
    const done = await run(async () => {
      const h = await planning.createHoliday(tenantId, schoolId, { ...value, kind });
      return tr(`تعطیلی «${h.name}» ثبت شد.`, `Holiday "${h.name}" recorded.`);
    });
    if (done) {
      setForm(emptyHoliday);
      await reload();
    }
  }

  async function remove(h: Holiday) {
    if (await run(async () => (await planning.deleteHoliday(tenantId, schoolId, h.id), tr(`«${h.name}» حذف شد.`, `"${h.name}" was removed.`))))
      await reload();
  }

  return (
    <Section title={tr("تعطیلات", "Holidays")}>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={holidays} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("تعطیلات", "Holidays")} head={[tr("نام", "Name"), tr("نوع", "Kind"), tr("از", "From"), tr("تا", "To"), tr("دامنه", "Applies to"), tr("اقدام", "Action")]}>
            {list.map((h) => (
              <tr key={h.id}>
                <td className={td}>{h.name}</td>
                <td className={td}>{holidayKindLabels[h.kind]}</td>
                <td className={td}>{formatJalaliDay(h.starts_on)}</td>
                <td className={td}>{formatJalaliDay(h.ends_on)}</td>
                <td className={td}>{h.school_id ? tr("این مدرسه", "This school") : tr("همه مدارس", "All schools")}</td>
                <td className={td}>
                  {canManage && h.school_id ? (
                    <Button variant="ghost" busy={busy} onClick={() => void remove(h)} aria-label={tr(`حذف ${h.name}`, `Remove ${h.name}`)}>
                      {tr("حذف", "Remove")}
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {canManage ? (
        <form onSubmit={add} noValidate aria-label={tr("ثبت تعطیلی", "Add holiday")} className="grid gap-4 sm:grid-cols-5">
          <Field id="holiday-name" label={tr("عنوان", "Title")} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} error={errors.name} />
          <Select id="holiday-kind" label={tr("نوع", "Kind")} value={kind} onChange={(e) => setKind(e.target.value as Holiday["kind"])}>
            <option value="school">{holidayKindLabels.school}</option>
            <option value="official">{holidayKindLabels.official}</option>
          </Select>
          <Field id="holiday-start" label={tr("از تاریخ (شمسی)", "From (Jalali)")} placeholder={tr("۱۴۰۵/۰۹/۲۵", "1405/09/25")} dir="ltr" inputMode="numeric" value={form.starts_on} onChange={(e) => setForm({ ...form, starts_on: e.target.value })} error={errors.starts_on} />
          <Field id="holiday-end" label={tr("تا تاریخ (اختیاری)", "To (optional)")} placeholder={tr("۱۴۰۵/۰۹/۲۵", "1405/09/25")} dir="ltr" inputMode="numeric" value={form.ends_on} onChange={(e) => setForm({ ...form, ends_on: e.target.value })} error={errors.ends_on} />
          <div className="flex items-end">
            <Button type="submit" busy={busy}>
              {tr("ثبت تعطیلی", "Add holiday")}
            </Button>
          </div>
        </form>
      ) : null}
    </Section>
  );
}

// --- Calendar -------------------------------------------------------------------------------

/** A Jalali month of the school's calendar: weekends, holidays and days outside any term. */
export function SchoolCalendar({ tenantId, schoolId, heading }: { tenantId: string; schoolId: string; heading?: string }) {
  const [month, setMonth] = useState(() => jalaliMonthOf());
  const { from, to } = jalaliMonthRange(month.year, month.month);
  const [days] = useLoad<CalendarDay[]>(useCallback(() => planning.calendar(tenantId, schoolId, from, to), [tenantId, schoolId, from, to]));
  const title = formatJalaliMonth(month.year, month.month);
  return (
    <Section title={heading ?? tr("تقویم مدرسه", "School calendar")}>
      <div className="flex items-center gap-3">
        <Button variant="ghost" onClick={() => setMonth(shiftJalaliMonth(month, -1))} aria-label={tr("ماه قبل", "Previous month")}>
          {tr("قبلی", "Previous")}
        </Button>
        <p className="min-w-32 text-center font-bold" aria-live="polite">
          {title}
        </p>
        <Button variant="ghost" onClick={() => setMonth(shiftJalaliMonth(month, 1))} aria-label={tr("ماه بعد", "Next month")}>
          {tr("بعدی", "Next")}
        </Button>
      </div>
      <Loading state={days}>{(list) => <MonthGrid days={list} title={title} />}</Loading>
    </Section>
  );
}

function MonthGrid({ days, title }: { days: CalendarDay[]; title: string }) {
  const lead = days[0]?.weekday ?? 0;
  const cells: (CalendarDay | null)[] = [...Array<null>(lead).fill(null), ...days];
  while (cells.length % 7) cells.push(null);
  const weeks = Array.from({ length: cells.length / 7 }, (_, i) => cells.slice(i * 7, i * 7 + 7));
  return (
    <ScrollX label={title}>
      <table className="w-full table-fixed text-sm">
        <caption className="sr-only">{title}</caption>
        <thead className="text-text-muted">
          <tr>
            {[0, 1, 2, 3, 4, 5, 6].map((d) => (
              <th key={d} scope="col" className="px-1 py-2 text-center text-xs font-medium">
                {weekdayLabels[d]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {weeks.map((week, i) => (
            <tr key={i}>
              {week.map((day, j) => (
                <td key={j} className="h-16 border-t border-border p-1 align-top">
                  {day ? <DayCell day={day} /> : null}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollX>
  );
}

function DayCell({ day }: { day: CalendarDay }) {
  const closed = day.weekend || day.holidays.length > 0;
  const state = day.holidays.length
    ? day.holidays.join(tr("، ", ", "))
    : day.weekend
      ? tr("تعطیل آخر هفته", "Weekend")
      : day.term_name ?? tr("خارج از نیمسال", "Outside term");
  return (
    <div
      className={`flex h-full flex-col rounded-[var(--radius-md)] px-1 ${closed ? "bg-danger-bg text-danger" : day.school_day ? "" : "text-text-muted"}`}
      title={`${formatJalaliDay(day.date)} — ${state}`}
    >
      <span className="font-semibold">{jalaliDayOfMonth(day.date)}</span>
      {day.holidays.length ? <span className="truncate text-[0.7rem]">{day.holidays[0]}</span> : null}
      <span className="sr-only">
        {formatJalaliDay(day.date)}: {state}
      </span>
    </div>
  );
}

// --- Courses and curriculum -----------------------------------------------------------------

function CoursesPanel({ tenantId, schoolId, years, canManage }: { tenantId: string; schoolId: string; years: AcademicYear[]; canManage: boolean }) {
  const [courses, reload] = useLoad<Course[]>(useCallback(() => planning.listCourses(tenantId, schoolId), [tenantId, schoolId]));
  const [grades] = useLoad<GradeLevel[]>(useCallback(() => academics.listGradeLevels(tenantId, schoolId), [tenantId, schoolId]));
  const [subjects] = useLoad<Subject[]>(useCallback(() => academics.listSubjects(tenantId, schoolId), [tenantId, schoolId]));
  const gradeList = grades.kind === "ok" ? grades.data : [];
  const subjectList = subjects.kind === "ok" ? subjects.data : [];
  const usableYears = years.filter((y) => y.status !== "archived");
  const [form, setForm] = useState({ year: "", grade: "", subject: "", title: "" });
  const [errors, setErrors] = useState<{ subject?: string; title?: string }>({});
  const [openId, setOpenId] = useState<string | null>(null);
  const { busy, notice, run } = useSubmit();

  const year = form.year || usableYears[0]?.id || "";
  const grade = form.grade || gradeList[0]?.id || "";
  const fitting = subjectList.filter((s) => s.grade_level_id === null || s.grade_level_id === grade);

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v: typeof errors = {};
    if (!form.subject) v.subject = tr("درس را انتخاب کنید.", "Choose the subject.");
    if (!form.title.trim()) v.title = tr("عنوان دوره را وارد کنید.", "Enter the course title.");
    setErrors(v);
    if (Object.keys(v).length || !year || !grade) return;
    const done = await run(async () => {
      const c = await planning.createCourse(tenantId, schoolId, {
        academic_year_id: year,
        grade_level_id: grade,
        subject_id: form.subject,
        title: form.title.trim(),
        description: null,
      });
      setOpenId(c.id);
      return tr(`دوره «${c.title}» ساخته شد.`, `Course "${c.title}" created.`);
    });
    if (done) {
      setForm({ ...form, subject: "", title: "" });
      await reload();
    }
  }

  const label = (list: { id: string; name: string }[], id: string) => list.find((x) => x.id === id)?.name ?? "—";
  const open = courses.kind === "ok" ? courses.data.find((c) => c.id === openId) : undefined;

  return (
    <Section title={tr("دوره‌ها و سرفصل‌ها", "Courses and curriculum")}>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={courses} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("دوره‌ها", "Courses")} head={[tr("عنوان", "Title"), tr("درس", "Subject"), tr("پایه", "Grade"), tr("سال تحصیلی", "Academic year"), tr("اقدام", "Action")]}>
            {list.map((c) => (
              <tr key={c.id}>
                <td className={td}>{c.title}</td>
                <td className={td}>{label(subjectList, c.subject_id)}</td>
                <td className={td}>{label(gradeList, c.grade_level_id)}</td>
                <td className={td}>{label(years, c.academic_year_id)}</td>
                <td className={td}>
                  <Button variant="ghost" onClick={() => setOpenId(openId === c.id ? null : c.id)} aria-expanded={openId === c.id}>
                    {tr("سرفصل‌ها", "Units")}
                  </Button>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {canManage && usableYears.length > 0 && gradeList.length > 0 ? (
        <form onSubmit={create} noValidate aria-label={tr("ساخت دوره", "Create course")} className="grid gap-4 sm:grid-cols-5">
          <Select id="course-year" label={tr("سال تحصیلی", "Academic year")} value={year} onChange={(e) => setForm({ ...form, year: e.target.value })}>
            {usableYears.map((y) => (
              <option key={y.id} value={y.id}>
                {y.name}
              </option>
            ))}
          </Select>
          <Select id="course-grade" label={tr("پایه", "Grade")} value={grade} onChange={(e) => setForm({ ...form, grade: e.target.value, subject: "" })}>
            {gradeList.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </Select>
          <Select id="course-subject" label={tr("درس", "Subject")} value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} error={errors.subject}>
            <option value="">{tr("انتخاب کنید", "Choose")}</option>
            {fitting.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
          <Field id="course-title" label={tr("عنوان دوره", "Course title")} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} error={errors.title} />
          <div className="flex items-end">
            <Button type="submit" busy={busy}>
              {tr("ساخت دوره", "Create course")}
            </Button>
          </div>
        </form>
      ) : null}
      {open ? <UnitsEditor key={open.id} tenantId={tenantId} schoolId={schoolId} course={open} canManage={canManage} /> : null}
    </Section>
  );
}

function UnitsEditor({ tenantId, schoolId, course, canManage }: { tenantId: string; schoolId: string; course: Course; canManage: boolean }) {
  const [units, reload] = useLoad<CurriculumUnit[]>(
    useCallback(() => planning.listUnits(tenantId, schoolId, course.id), [tenantId, schoolId, course.id]),
  );
  const [title, setTitle] = useState("");
  const [sessions, setSessions] = useState("");
  const [prereqOf, setPrereqOf] = useState<string | null>(null);
  const [errors, setErrors] = useState<{ title?: string; sessions?: string }>({});
  const { busy, notice, run } = useSubmit();

  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v: typeof errors = {};
    if (!title.trim()) v.title = tr("عنوان سرفصل را وارد کنید.", "Enter the unit title.");
    const planned = sessions.trim() ? parseWholeNumber(sessions) : null;
    if (sessions.trim() && (planned === null || planned < 1 || planned > 200))
      v.sessions = tr("عددی بین ۱ تا ۲۰۰ وارد کنید.", "Enter a number from 1 to 200.");
    setErrors(v);
    if (Object.keys(v).length) return;
    const done = await run(async () => {
      const u = await planning.createUnit(tenantId, schoolId, course.id, { title: title.trim(), objectives: null, planned_sessions: planned });
      return tr(`سرفصل «${u.title}» اضافه شد.`, `Unit "${u.title}" added.`);
    });
    if (done) {
      setTitle("");
      setSessions("");
      await reload();
    }
  }

  async function move(list: CurriculumUnit[], index: number, delta: number) {
    const ids = list.map((u) => u.id);
    const [moved] = ids.splice(index, 1);
    ids.splice(index + delta, 0, moved!);
    if (await run(async () => (await planning.reorderUnits(tenantId, schoolId, course.id, ids), tr("ترتیب سرفصل‌ها ذخیره شد.", "Unit order saved."))))
      await reload();
  }

  async function remove(u: CurriculumUnit) {
    if (await run(async () => (await planning.deleteUnit(tenantId, schoolId, course.id, u.id), tr(`«${u.title}» حذف شد.`, `"${u.title}" was removed.`))))
      await reload();
  }

  return (
    <div className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-border p-4">
      <h4 className="text-sm font-bold">
        {tr("سرفصل‌های", "Units of")} «{course.title}»
      </h4>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={units} empty={(d) => d.length === 0}>
        {(list) => (
          <ol className="flex flex-col gap-2" aria-label={tr("سرفصل‌ها به ترتیب تدریس", "Units in teaching order")}>
            {list.map((u, i) => (
              <li key={u.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2 text-sm">
                <span>
                  {toPersianDigits(u.position)}. {u.title}
                  {u.planned_sessions ? (
                    <span className="text-text-muted"> · {tr(`${toPersianDigits(u.planned_sessions)} جلسه`, `${u.planned_sessions} sessions`)}</span>
                  ) : null}
                </span>
                <span className="flex gap-2">
                  <Button variant="ghost" aria-expanded={prereqOf === u.id} onClick={() => setPrereqOf(prereqOf === u.id ? null : u.id)} aria-label={tr(`پیش‌نیازهای ${u.title}`, `Prerequisites of ${u.title}`)}>
                    {tr("پیش‌نیازها", "Prerequisites")}
                  </Button>
                </span>
                {canManage ? (
                  <span className="flex gap-2">
                    <Button variant="ghost" disabled={i === 0} busy={busy} onClick={() => void move(list, i, -1)} aria-label={tr(`بالا بردن ${u.title}`, `Move ${u.title} up`)}>
                      ↑
                    </Button>
                    <Button variant="ghost" disabled={i === list.length - 1} busy={busy} onClick={() => void move(list, i, 1)} aria-label={tr(`پایین بردن ${u.title}`, `Move ${u.title} down`)}>
                      ↓
                    </Button>
                    <Button variant="ghost" busy={busy} onClick={() => void remove(u)} aria-label={tr(`حذف ${u.title}`, `Remove ${u.title}`)}>
                      {tr("حذف", "Remove")}
                    </Button>
                  </span>
                ) : null}
                {prereqOf === u.id ? (
                  <div className="w-full">
                    <PrerequisitesEditor tenantId={tenantId} schoolId={schoolId} unit={u} units={list} canManage={canManage} />
                  </div>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </Loading>
      {canManage ? (
        <form onSubmit={add} noValidate aria-label={tr("افزودن سرفصل", "Add unit")} className="grid gap-4 sm:grid-cols-3">
          <Field id="unit-title" label={tr("عنوان سرفصل", "Unit title")} value={title} onChange={(e) => setTitle(e.target.value)} error={errors.title} />
          <Field id="unit-sessions" label={tr("تعداد جلسه (اختیاری)", "Sessions (optional)")} inputMode="numeric" dir="ltr" value={sessions} onChange={(e) => setSessions(e.target.value)} error={errors.sessions} />
          <div className="flex items-end">
            <Button type="submit" busy={busy}>
              {tr("افزودن سرفصل", "Add unit")}
            </Button>
          </div>
        </form>
      ) : null}
    </div>
  );
}

// --- The caller's own week ------------------------------------------------------------------

/** Teachers and students: their week from the active schedules, and their school's calendar. */
export function MyTimetableSection({ tenantId, schools }: { tenantId: string; schools: School[] }) {
  const [entries] = useLoad(useCallback(() => planning.myTimetable(tenantId), [tenantId]));
  const schoolIds = entries.kind === "ok" ? [...new Set(entries.data.map((e) => e.school_id))] : [];
  const calendarSchool = schools.find((s) => schoolIds.includes(s.id)) ?? schools[0];
  return (
    <Card title={tr("برنامه هفتگی من", "My weekly timetable")}>
      <div className="flex flex-col gap-6">
        <Loading state={entries as Load<ScheduleEntry[]>}>
          {(list) =>
            list.length === 0 ? (
              <p className="text-sm text-text-muted">{tr("هنوز برنامه فعالی برای شما ثبت نشده است.", "No active timetable for you yet.")}</p>
            ) : (
              <WeekView label={tr("برنامه هفتگی من", "My weekly timetable")} entries={list} headingLevel={3} />
            )
          }
        </Loading>
        {calendarSchool ? <SchoolCalendar tenantId={tenantId} schoolId={calendarSchool.id} heading={tr("روزهای تعطیل و درسی", "School days and holidays")} /> : null}
      </div>
    </Card>
  );
}

