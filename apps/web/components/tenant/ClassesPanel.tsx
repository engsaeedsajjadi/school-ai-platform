"use client";

import { useCallback, useState, type FormEvent } from "react";

import {
  academics,
  type AcademicYear,
  type Classroom,
  type Enrollment,
  type GradeLevel,
  type Member,
  type StudyField,
  type Subject,
  type TeacherAssignment,
} from "@/lib/api";
import { formatJalaliDate, toPersianDigits } from "@/lib/date";
import { enrollmentStatusLabels } from "@/lib/messages";

import { Alert, Badge, Button, Field, Select } from "../ui";
import { Section, useSubmit, type AcademicPermissions } from "./AcademicsSection";
import { parseWholeNumber } from "./forms";
import { Loading, Table, td, useLoad, type Load } from "./shared";

type Person = { id: string; name: string };

/** Active members of one role in one school, for pickers. */
function peopleOf(members: Member[], schoolId: string, role: string): Person[] {
  return members
    .filter((m) => m.role === role && m.school_id === schoolId && m.status === "active")
    .map((m) => ({ id: m.user_id, name: m.display_name }));
}

export function ClassesPanel({
  tenantId,
  schoolId,
  years,
  grades,
  fields,
  subjects,
  perms,
  members,
}: {
  tenantId: string;
  schoolId: string;
  years: AcademicYear[];
  grades: GradeLevel[];
  fields: StudyField[];
  subjects: Subject[];
  perms: AcademicPermissions;
  members: Member[];
}) {
  const current = years.find((y) => y.status === "active") ?? years[0];
  const [yearId, setYearId] = useState<string>("");
  const activeYear = years.find((y) => y.id === yearId) ?? current;
  const [classes, reload] = useLoad<Classroom[]>(
    useCallback(
      () => (activeYear ? academics.listClassrooms(tenantId, schoolId, activeYear.id) : Promise.resolve([])),
      [tenantId, schoolId, activeYear],
    ),
  );
  const [openClass, setOpenClass] = useState<string | null>(null);
  const people = (role: string) => peopleOf(members, schoolId, role);
  const gradeName = (id: string) => grades.find((g) => g.id === id)?.name ?? "—";
  const fieldName = (id: string | null) => (id ? (fields.find((f) => f.id === id)?.name ?? "—") : "—");
  const classList = classes.kind === "ok" ? classes.data : [];

  return (
    <>
      <Section title="کلاس‌ها">
        {years.length === 0 ? (
          <p className="text-sm text-text-muted">ابتدا یک سال تحصیلی بسازید.</p>
        ) : (
          <>
            <div className="max-w-xs">
              <Select id="classes-year" label="سال تحصیلی" value={activeYear?.id ?? ""} onChange={(e) => setYearId(e.target.value)}>
                {years.map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.name}
                  </option>
                ))}
              </Select>
            </div>
            <Loading state={classes} empty={(d) => d.length === 0}>
              {(list) => (
                <Table caption="کلاس‌ها" head={["کلاس", "پایه", "رشته", "ظرفیت", "اقدام"]}>
                  {list.map((c) => (
                    <tr key={c.id}>
                      <td className={td}>{c.name}</td>
                      <td className={td}>{gradeName(c.grade_level_id)}</td>
                      <td className={td}>{fieldName(c.field_id)}</td>
                      <td className={td}>
                        {toPersianDigits(c.enrolled)} از {toPersianDigits(c.capacity)}
                      </td>
                      <td className={td}>
                        <Button
                          variant="ghost"
                          aria-expanded={openClass === c.id}
                          aria-label={`فهرست دانش‌آموزان ${c.name}`}
                          onClick={() => setOpenClass(openClass === c.id ? null : c.id)}
                        >
                          دانش‌آموزان
                        </Button>
                      </td>
                    </tr>
                  ))}
                </Table>
              )}
            </Loading>
            {openClass ? (
              <RosterPanel
                key={openClass}
                tenantId={tenantId}
                schoolId={schoolId}
                classroom={classList.find((c) => c.id === openClass)}
                classes={classList}
                students={people("student")}
                canEnroll={perms.enroll}
                onChange={reload}
              />
            ) : null}
            {perms.manage && activeYear ? (
              <NewClassForm tenantId={tenantId} schoolId={schoolId} year={activeYear} grades={grades} fields={fields} onCreated={reload} />
            ) : null}
          </>
        )}
      </Section>
      <AssignmentsPanel
        tenantId={tenantId}
        schoolId={schoolId}
        classes={classList}
        subjects={subjects}
        teachers={people("teacher")}
        canAssign={perms.assign}
      />
    </>
  );
}

function NewClassForm({
  tenantId,
  schoolId,
  year,
  grades,
  fields,
  onCreated,
}: {
  tenantId: string;
  schoolId: string;
  year: AcademicYear;
  grades: GradeLevel[];
  fields: StudyField[];
  onCreated: () => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [gradeId, setGradeId] = useState("");
  const [fieldId, setFieldId] = useState("");
  const [capacity, setCapacity] = useState("30");
  const [errors, setErrors] = useState<{ name?: string; grade?: string; capacity?: string }>({});
  const { busy, notice, run } = useSubmit();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const cap = parseWholeNumber(capacity);
    const v: typeof errors = {};
    if (!name.trim()) v.name = "نام کلاس را وارد کنید.";
    if (!gradeId) v.grade = "پایه را انتخاب کنید.";
    if (cap === null || cap < 1 || cap > 200) v.capacity = "ظرفیت بین ۱ تا ۲۰۰ باشد.";
    setErrors(v);
    if (Object.keys(v).length || cap === null) return;
    const input = { academic_year_id: year.id, grade_level_id: gradeId, field_id: fieldId || null, name: name.trim(), capacity: cap };
    if (await run(async () => `کلاس «${(await academics.createClassroom(tenantId, schoolId, input)).name}» ساخته شد.`)) {
      setName("");
      await onCreated();
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label="افزودن کلاس" className="grid gap-4 sm:grid-cols-4">
      {notice ? (
        <div className="sm:col-span-4">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
      <Field id="class-name" label={`نام کلاس (سال ${year.name})`} value={name} onChange={(e) => setName(e.target.value)} error={errors.name} />
      <Select id="class-grade" label="پایه" value={gradeId} onChange={(e) => setGradeId(e.target.value)} error={errors.grade}>
        <option value="">انتخاب کنید</option>
        {grades.map((g) => (
          <option key={g.id} value={g.id}>
            {g.name}
          </option>
        ))}
      </Select>
      <Select id="class-field" label="رشته (اختیاری)" value={fieldId} onChange={(e) => setFieldId(e.target.value)}>
        <option value="">بدون رشته</option>
        {fields.map((f) => (
          <option key={f.id} value={f.id}>
            {f.name}
          </option>
        ))}
      </Select>
      <Field id="class-capacity" label="ظرفیت" inputMode="numeric" dir="ltr" value={capacity} onChange={(e) => setCapacity(e.target.value)} error={errors.capacity} />
      <div className="sm:col-span-4">
        <Button type="submit" busy={busy}>
          افزودن کلاس
        </Button>
      </div>
    </form>
  );
}

function RosterPanel({
  tenantId,
  schoolId,
  classroom,
  classes,
  students,
  canEnroll,
  onChange,
}: {
  tenantId: string;
  schoolId: string;
  classroom: Classroom | undefined;
  classes: Classroom[];
  students: Person[];
  canEnroll: boolean;
  onChange: () => Promise<void>;
}) {
  const cid = classroom?.id ?? "";
  const [roster, reload] = useLoad<Enrollment[]>(
    useCallback(() => academics.roster(tenantId, schoolId, cid), [tenantId, schoolId, cid]),
  );
  const [studentId, setStudentId] = useState("");
  const [targets, setTargets] = useState<Record<string, string>>({});
  const { busy, notice, run } = useSubmit();
  const others = classes.filter((c) => c.id !== cid);
  if (!classroom) return null;

  async function after(ok: boolean) {
    if (ok) await Promise.all([reload(), onChange()]);
  }

  async function enroll(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!studentId) return;
    await after(await run(async () => `«${(await academics.enroll(tenantId, schoolId, cid, studentId)).student_name}» ثبت‌نام شد.`));
    setStudentId("");
  }

  return (
    <div className="rounded-[var(--radius-md)] border border-border p-3" aria-label={`دانش‌آموزان ${classroom.name}`} role="region">
      <h4 className="mb-2 text-sm font-bold">دانش‌آموزان کلاس {classroom.name}</h4>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={roster} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={`دانش‌آموزان ${classroom.name}`} head={["نام", "وضعیت", "تاریخ ثبت", ...(canEnroll ? ["اقدام"] : [])]}>
            {list.map((r) => (
              <tr key={r.id}>
                <td className={td}>{r.student_name}</td>
                <td className={td}>
                  <Badge tone={r.status === "active" ? "success" : "neutral"}>{enrollmentStatusLabels[r.status]}</Badge>
                </td>
                <td className={td}>{formatJalaliDate(r.created_at)}</td>
                {canEnroll ? (
                  <td className={td}>
                    {r.status === "active" ? (
                      <div className="flex flex-wrap items-end gap-2">
                        <select
                          aria-label={`کلاس مقصد برای ${r.student_name}`}
                          className="min-h-11 rounded-[var(--radius-md)] border border-border bg-surface px-2 text-sm"
                          value={targets[r.id] ?? ""}
                          onChange={(e) => setTargets({ ...targets, [r.id]: e.target.value })}
                        >
                          <option value="">کلاس مقصد</option>
                          {others.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name}
                            </option>
                          ))}
                        </select>
                        <Button
                          variant="ghost"
                          busy={busy}
                          disabled={!targets[r.id]}
                          aria-label={`انتقال ${r.student_name}`}
                          onClick={() =>
                            void run(async () => {
                              await academics.transfer(tenantId, schoolId, r.id, targets[r.id]!);
                              return `«${r.student_name}» منتقل شد.`;
                            }).then(after)
                          }
                        >
                          انتقال
                        </Button>
                        <Button
                          variant="ghost"
                          busy={busy}
                          aria-label={`خروج ${r.student_name} از کلاس`}
                          onClick={() =>
                            void run(async () => {
                              await academics.withdraw(tenantId, schoolId, r.id);
                              return `«${r.student_name}» از کلاس خارج شد.`;
                            }).then(after)
                          }
                        >
                          خروج از کلاس
                        </Button>
                      </div>
                    ) : null}
                  </td>
                ) : null}
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {canEnroll ? (
        <form onSubmit={enroll} noValidate aria-label="ثبت‌نام دانش‌آموز" className="mt-3 flex flex-wrap items-end gap-3">
          <Select id="enroll-student" label="دانش‌آموز" value={studentId} onChange={(e) => setStudentId(e.target.value)}>
            <option value="">انتخاب کنید</option>
            {students.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
          <Button type="submit" busy={busy} disabled={!studentId}>
            ثبت‌نام در کلاس
          </Button>
        </form>
      ) : null}
    </div>
  );
}

function AssignmentsPanel({
  tenantId,
  schoolId,
  classes,
  subjects,
  teachers,
  canAssign,
}: {
  tenantId: string;
  schoolId: string;
  classes: Classroom[];
  subjects: Subject[];
  teachers: Person[];
  canAssign: boolean;
}) {
  const [list, reload] = useLoad<TeacherAssignment[]>(
    useCallback(() => academics.listAssignments(tenantId, schoolId), [tenantId, schoolId]),
  );
  const [form, setForm] = useState({ classroom_id: "", subject_id: "", teacher_user_id: "" });
  const { busy, notice, run } = useSubmit();
  const complete = Boolean(form.classroom_id && form.subject_id && form.teacher_user_id);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!complete) return;
    const ok = await run(async () => {
      const a = await academics.createAssignment(tenantId, schoolId, form);
      return `${a.teacher_name} برای درس ${a.subject_name} در کلاس ${a.classroom_name} تعیین شد.`;
    });
    if (ok) await reload();
  }

  return (
    <Section title="تخصیص معلم به کلاس و درس">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <AssignmentTable
        state={list}
        canAssign={canAssign}
        busy={busy}
        onDelete={(a) =>
          void run(async () => {
            await academics.deleteAssignment(tenantId, schoolId, a.id);
            return `تخصیص ${a.teacher_name} حذف شد.`;
          }).then((ok) => (ok ? reload() : undefined))
        }
      />
      {canAssign ? (
        <form onSubmit={submit} noValidate aria-label="تخصیص معلم" className="grid gap-4 sm:grid-cols-4">
          <Select id="assign-class" label="کلاس" value={form.classroom_id} onChange={(e) => setForm({ ...form, classroom_id: e.target.value })}>
            <option value="">انتخاب کنید</option>
            {classes.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
          <Select id="assign-subject" label="درس" value={form.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value })}>
            <option value="">انتخاب کنید</option>
            {subjects.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
          <Select id="assign-teacher" label="معلم" value={form.teacher_user_id} onChange={(e) => setForm({ ...form, teacher_user_id: e.target.value })}>
            <option value="">انتخاب کنید</option>
            {teachers.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
          <div className="flex items-end">
            <Button type="submit" busy={busy} disabled={!complete}>
              تخصیص
            </Button>
          </div>
        </form>
      ) : null}
    </Section>
  );
}

function AssignmentTable({
  state,
  canAssign,
  busy,
  onDelete,
}: {
  state: Load<TeacherAssignment[]>;
  canAssign: boolean;
  busy: boolean;
  onDelete: (a: TeacherAssignment) => void;
}) {
  return (
    <Loading state={state} empty={(d) => d.length === 0}>
      {(rows) => (
        <Table caption="تخصیص معلمان" head={["کلاس", "درس", "معلم", ...(canAssign ? ["اقدام"] : [])]}>
          {rows.map((a) => (
            <tr key={a.id}>
              <td className={td}>{a.classroom_name}</td>
              <td className={td}>{a.subject_name}</td>
              <td className={td}>{a.teacher_name}</td>
              {canAssign ? (
                <td className={td}>
                  <Button variant="ghost" busy={busy} onClick={() => onDelete(a)} aria-label={`حذف تخصیص ${a.teacher_name} از ${a.classroom_name}`}>
                    حذف
                  </Button>
                </td>
              ) : null}
            </tr>
          ))}
        </Table>
      )}
    </Loading>
  );
}
