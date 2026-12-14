"use client";

import { useCallback, useState, type FormEvent } from "react";

import { JalaliDateField } from "@/components/JalaliDate";
import { useAuth } from "@/components/AuthProvider";
import { academics, type School, type TeacherAssignment } from "@/lib/api";
import { addDays, formatJalaliDay, isoDateIn, jalaliInputValue, parseJalaliDate, toPersianDigits } from "@/lib/date";
import { activeLocale, tr } from "@/lib/i18n";
import { markStatusLabels } from "@/lib/messages";
import { attendance, type AttendanceRecord, type MarkStatus, type Sheet, type SummaryRow } from "@/lib/notify";

import { Alert, Badge, Button, Card, Select } from "../ui";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

const STATUSES: MarkStatus[] = ["present", "absent", "late", "excused"];
const num = (n: number) => (activeLocale() === "fa" ? toPersianDigits(n) : String(n));
const tone = (s: MarkStatus) => (s === "present" ? "success" : s === "excused" ? "neutral" : "danger");

/** Teachers take attendance for their own classes; academic admins for the whole school. */
export function AttendanceSection({ tenantId, schools, canManage }: { tenantId: string; schools: School[]; canManage: boolean }) {
  const [schoolId, setSchoolId] = useState(schools[0]?.id ?? "");
  const school = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card id="attendance" title={tr("حضور و غیاب", "Attendance")}>
      {schools.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("هنوز مدرسه‌ای ثبت نشده است.", "No school yet.")}</p>
      ) : (
        <div className="flex flex-col gap-4">
          {schools.length > 1 ? (
            <div className="max-w-xs">
              <Select id="att-school" label={tr("مدرسه", "School")} value={school?.id} onChange={(e) => setSchoolId(e.target.value)}>
                {schools.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </Select>
            </div>
          ) : null}
          {school ? <SchoolAttendance key={school.id} tenantId={tenantId} school={school} canManage={canManage} /> : null}
        </div>
      )}
    </Card>
  );
}

function SchoolAttendance({ tenantId, school, canManage }: { tenantId: string; school: School; canManage: boolean }) {
  const { user } = useAuth();
  const [teaching] = useLoad<TeacherAssignment[]>(useCallback(() => academics.listAssignments(tenantId, school.id), [tenantId, school.id]));
  const mine = (teaching.kind === "ok" ? teaching.data : []).filter((t) => canManage || t.teacher_user_id === user?.id);
  const tz = school.timezone || undefined;
  return (
    <Loading state={teaching}>
      {() =>
        mine.length === 0 ? (
          <p className="text-sm text-text-muted">{tr("کلاسی برای ثبت حضور ندارید.", "You have no classes to take attendance for.")}</p>
        ) : (
          <>
            <SheetEditor tenantId={tenantId} schoolId={school.id} teaching={mine} timeZone={tz} />
            <SummaryView tenantId={tenantId} schoolId={school.id} teaching={mine} timeZone={tz} />
          </>
        )
      }
    </Loading>
  );
}

type Draft = Record<string, { status: MarkStatus | null; late: string; note: string }>;

function SheetEditor({
  tenantId,
  schoolId,
  teaching,
  timeZone,
}: {
  tenantId: string;
  schoolId: string;
  teaching: TeacherAssignment[];
  timeZone?: string;
}) {
  const [assignmentId, setAssignmentId] = useState(teaching[0]!.id);
  const [day, setDay] = useState(() => jalaliInputValue(isoDateIn(new Date(), timeZone)));
  const [dayError, setDayError] = useState<string | undefined>();
  const [sheet, setSheet] = useState<Sheet | null>(null);
  const [draft, setDraft] = useState<Draft>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  function fill(s: Sheet) {
    setSheet(s);
    setDraft(
      Object.fromEntries(
        s.rows.map((r) => [r.student_user_id, { status: r.status, late: r.late_minutes ? String(r.late_minutes) : "", note: r.note ?? "" }]),
      ),
    );
  }

  async function open(e?: FormEvent) {
    e?.preventDefault();
    const iso = parseJalaliDate(day);
    if (!iso) {
      setDayError(tr("تاریخ را به شکل ۱۴۰۵/۰۹/۲۰ وارد کنید.", "Enter the date as 1405/09/20 (Jalali)."));
      return;
    }
    setDayError(undefined);
    setBusy(true);
    setNotice(null);
    try {
      fill(await attendance.sheet(tenantId, schoolId, assignmentId, iso));
    } catch (err) {
      setSheet(null);
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!sheet) return;
    const marks = sheet.rows.flatMap((r) => {
      const d = draft[r.student_user_id];
      if (!d?.status) return [];
      const late = d.status === "late" ? Number.parseInt(d.late, 10) : NaN;
      return [
        {
          student_user_id: r.student_user_id,
          status: d.status,
          late_minutes: Number.isFinite(late) ? late : null,
          note: d.note.trim() || null,
        },
      ];
    });
    if (marks.length === 0) {
      setNotice({ tone: "danger", text: tr("برای هیچ دانش‌آموزی وضعیتی انتخاب نشده است.", "No student has a mark yet.") });
      return;
    }
    setBusy(true);
    setNotice(null);
    try {
      fill(await attendance.save(tenantId, schoolId, { teacher_assignment_id: sheet.teacher_assignment_id, on_date: sheet.on_date, marks }));
      setNotice({
        tone: "success",
        text: tr(
          "حضور و غیاب ثبت شد. برای غیبت و تأخیر به دانش‌آموز و اولیا خبر داده می‌شود.",
          "Attendance saved. Students and guardians are told about absences and late arrivals.",
        ),
      });
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  const set = (id: string, patch: Partial<Draft[string]>) =>
    setDraft((d) => ({ ...d, [id]: { status: null, late: "", note: "", ...d[id], ...patch } }));

  return (
    <section aria-label={tr("ثبت حضور و غیاب", "Take attendance")} className="flex flex-col gap-3">
      <form onSubmit={(e) => void open(e)} className="grid gap-3 sm:grid-cols-[2fr_1fr_auto] sm:items-end" noValidate>
        <Select id="att-class" label={tr("کلاس و درس", "Class and subject")} value={assignmentId} onChange={(e) => setAssignmentId(e.target.value)}>
          {teaching.map((t) => (
            <option key={t.id} value={t.id}>
              {`${t.classroom_name} · ${t.subject_name}`}
            </option>
          ))}
        </Select>
        <JalaliDateField id="att-day" label={tr("تاریخ", "Date")} value={day} onChange={(v) => setDay(v)} error={dayError} />
        <Button type="submit" busy={busy}>
          {tr("نمایش فهرست", "Open the list")}
        </Button>
      </form>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {sheet ? (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium">{`${sheet.classroom_name} · ${sheet.subject_name} · ${formatJalaliDay(sheet.on_date)}`}</p>
            <Button
              variant="ghost"
              onClick={() => sheet.rows.forEach((r) => !draft[r.student_user_id]?.status && set(r.student_user_id, { status: "present" }))}
            >
              {tr("بقیه حاضر", "Mark the rest present")}
            </Button>
          </div>
          {sheet.rows.length === 0 ? (
            <p className="text-sm text-text-muted">{tr("این کلاس دانش‌آموزی ندارد.", "This class has no students.")}</p>
          ) : (
            <Table caption={tr("فهرست حضور و غیاب", "Attendance list")} head={[tr("دانش‌آموز", "Student"), tr("وضعیت", "Status"), tr("دقیقه تأخیر", "Minutes late"), tr("یادداشت", "Note")]}>
              {sheet.rows.map((r) => {
                const d = draft[r.student_user_id] ?? { status: null, late: "", note: "" };
                return (
                  <tr key={r.student_user_id}>
                    <th scope="row" className={`${td} text-start font-medium`}>
                      {r.display_name}
                    </th>
                    <td className={td}>
                      <fieldset className="flex flex-wrap gap-1">
                        <legend className="sr-only">{tr(`وضعیت ${r.display_name}`, `Status of ${r.display_name}`)}</legend>
                        {STATUSES.map((s) => (
                          <label
                            key={s}
                            className={`inline-flex min-h-11 cursor-pointer items-center gap-1 rounded-[var(--radius-md)] border px-2 text-xs ${d.status === s ? "border-primary bg-surface-muted font-bold" : "border-border"}`}
                          >
                            <input
                              type="radio"
                              name={`att-${r.student_user_id}`}
                              checked={d.status === s}
                              onChange={() => set(r.student_user_id, { status: s })}
                            />
                            {markStatusLabels[s]}
                          </label>
                        ))}
                      </fieldset>
                    </td>
                    <td className={td}>
                      {d.status === "late" ? (
                        <input
                          aria-label={tr(`دقیقه تأخیر ${r.display_name}`, `Minutes late for ${r.display_name}`)}
                          inputMode="numeric"
                          value={d.late}
                          onChange={(e) => set(r.student_user_id, { late: e.target.value.replace(/[^0-9۰-۹]/g, "").replace(/[۰-۹]/g, (c) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(c))) })}
                          className="min-h-11 w-20 rounded-[var(--radius-md)] border border-border bg-surface px-2"
                        />
                      ) : null}
                    </td>
                    <td className={td}>
                      <input
                        aria-label={tr(`یادداشت برای ${r.display_name}`, `Note for ${r.display_name}`)}
                        value={d.note}
                        maxLength={300}
                        onChange={(e) => set(r.student_user_id, { note: e.target.value })}
                        className="min-h-11 w-full min-w-32 rounded-[var(--radius-md)] border border-border bg-surface px-2"
                      />
                    </td>
                  </tr>
                );
              })}
            </Table>
          )}
          <p className="text-xs text-text-muted">
            {tr("یادداشت فقط برای کادر مدرسه است و به دانش‌آموز و اولیا نشان داده نمی‌شود.", "Notes are for staff only; students and guardians do not see them.")}
          </p>
          <div>
            <Button onClick={() => void save()} busy={busy} disabled={sheet.rows.length === 0}>
              {tr("ثبت حضور و غیاب", "Save attendance")}
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  );
}

function SummaryView({
  tenantId,
  schoolId,
  teaching,
  timeZone,
}: {
  tenantId: string;
  schoolId: string;
  teaching: TeacherAssignment[];
  timeZone?: string;
}) {
  const classes = [...new Map(teaching.map((t) => [t.classroom_id, t.classroom_name])).entries()];
  const [classroomId, setClassroomId] = useState(classes[0]![0]);
  const [rows, setRows] = useState<SummaryRow[] | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    const end = isoDateIn(new Date(), timeZone);
    setBusy(true);
    setNotice(null);
    try {
      setRows(await attendance.summary(tenantId, schoolId, classroomId, addDays(end, -29), end));
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label={tr("گزارش حضور ۳۰ روز اخیر", "Attendance, last 30 days")} className="flex flex-col gap-3 border-t border-border pt-4">
      <h3 className="text-sm font-bold">{tr("گزارش حضور ۳۰ روز اخیر", "Attendance, last 30 days")}</h3>
      <div className="grid gap-3 sm:grid-cols-[2fr_auto] sm:items-end">
        <Select id="att-sum-class" label={tr("کلاس", "Class")} value={classroomId} onChange={(e) => setClassroomId(e.target.value)}>
          {classes.map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </Select>
        <Button variant="ghost" onClick={() => void load()} busy={busy}>
          {tr("نمایش گزارش", "Show report")}
        </Button>
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {rows ? (
        rows.length === 0 ? (
          <p className="text-sm text-text-muted">{tr("موردی ثبت نشده است.", "Nothing recorded yet.")}</p>
        ) : (
          <Table
            caption={tr("گزارش حضور", "Attendance report")}
            head={[tr("دانش‌آموز", "Student"), ...STATUSES.map((s) => markStatusLabels[s] ?? s)]}
          >
            {rows.map((r) => (
              <tr key={r.student_user_id}>
                <th scope="row" className={`${td} text-start font-medium`}>
                  {r.display_name}
                </th>
                <td className={td}>{num(r.present)}</td>
                <td className={td}>{num(r.absent)}</td>
                <td className={td}>{num(r.late)}</td>
                <td className={td}>{num(r.excused)}</td>
              </tr>
            ))}
          </Table>
        )
      ) : null}
    </section>
  );
}

/** A list of absences and late arrivals (a learner's own or a child's); present days are not listed. */
export function AttendanceRecords({ records }: { records: AttendanceRecord[] }) {
  if (records.length === 0) {
    return <p className="text-sm text-text-muted">{tr("غیبت یا تأخیری ثبت نشده است.", "No absences or late arrivals.")}</p>;
  }
  return (
    <Table caption={tr("غیبت و تأخیر", "Absences and late arrivals")} head={[tr("تاریخ", "Date"), tr("درس", "Subject"), tr("وضعیت", "Status")]}>
      {records.map((r, i) => (
        <tr key={`${r.on_date}-${r.subject_name}-${i}`}>
          <td className={td}>{formatJalaliDay(r.on_date)}</td>
          <td className={td}>{r.subject_name}</td>
          <td className={td}>
            <Badge tone={tone(r.status)}>
              {markStatusLabels[r.status]}
              {r.status === "late" && r.late_minutes ? tr(` (${num(r.late_minutes)} دقیقه)`, ` (${r.late_minutes} min)`) : ""}
            </Badge>
          </td>
        </tr>
      ))}
    </Table>
  );
}

export function MyAttendanceSection({ tenantId }: { tenantId: string }) {
  const [rows] = useLoad<AttendanceRecord[]>(useCallback(() => attendance.mine(tenantId, 30), [tenantId]));
  return (
    <Card id="my-attendance" title={tr("حضور و غیاب من (۳۰ روز اخیر)", "My attendance (last 30 days)")}>
      <Loading state={rows}>{(list) => <AttendanceRecords records={list} />}</Loading>
    </Card>
  );
}
