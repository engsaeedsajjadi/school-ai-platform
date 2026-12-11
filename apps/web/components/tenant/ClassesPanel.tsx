"use client";

import { useCallback, useState, type FormEvent } from "react";

import {
  academics,
  type AcademicYear,
  type Classroom,
  type Enrollment,
  type GradeLevel,
  type StudyField,
  type Subject,
  type TeacherAssignment,
} from "@/lib/api";
import { formatJalaliDate, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { enrollmentStatusLabels } from "@/lib/messages";

import { Alert, Badge, Button, Field, Select } from "../ui";
import { Section, useSubmit, type AcademicPermissions } from "./AcademicsSection";
import { parseWholeNumber } from "./forms";
import { PersonPicker } from "./PersonPicker";
import { Loading, Table, td, useLoad, type Load } from "./shared";

export function ClassesPanel({
  tenantId,
  schoolId,
  years,
  grades,
  fields,
  subjects,
  perms,
  membersVersion,
}: {
  tenantId: string;
  schoolId: string;
  years: AcademicYear[];
  grades: GradeLevel[];
  fields: StudyField[];
  subjects: Subject[];
  perms: AcademicPermissions;
  membersVersion: number;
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
  const gradeName = (id: string) => grades.find((g) => g.id === id)?.name ?? "—";
  const fieldName = (id: string | null) => (id ? (fields.find((f) => f.id === id)?.name ?? "—") : "—");
  const classList = classes.kind === "ok" ? classes.data : [];

  return (
    <>
      <Section title={tr("کلاس‌ها", "Classes")}>
        {years.length === 0 ? (
          <p className="text-sm text-text-muted">{tr("ابتدا یک سال تحصیلی بسازید.", "Create an academic year first.")}</p>
        ) : (
          <>
            <div className="max-w-xs">
              <Select id="classes-year" label={tr("سال تحصیلی", "Academic year")} value={activeYear?.id ?? ""} onChange={(e) => setYearId(e.target.value)}>
                {years.map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.name}
                  </option>
                ))}
              </Select>
            </div>
            <Loading state={classes} empty={(d) => d.length === 0}>
              {(list) => (
                <Table caption={tr("کلاس‌ها", "Classes")} head={[tr("کلاس", "Class"), tr("پایه", "Grade"), tr("رشته", "Field"), tr("ظرفیت", "Capacity"), tr("اقدام", "Action")]}>
                  {list.map((c) => (
                    <tr key={c.id}>
                      <td className={td}>{c.name}</td>
                      <td className={td}>{gradeName(c.grade_level_id)}</td>
                      <td className={td}>{fieldName(c.field_id)}</td>
                      <td className={td}>
                        {tr(`${toPersianDigits(c.enrolled)} از ${toPersianDigits(c.capacity)}`, `${c.enrolled} of ${c.capacity}`)}
                      </td>
                      <td className={td}>
                        <Button
                          variant="ghost"
                          aria-expanded={openClass === c.id}
                          aria-label={tr(`فهرست دانش‌آموزان ${c.name}`, `Students of ${c.name}`)}
                          onClick={() => setOpenClass(openClass === c.id ? null : c.id)}
                        >
                          {tr("دانش‌آموزان", "Students")}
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
                membersVersion={membersVersion}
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
        membersVersion={membersVersion}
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
    if (!name.trim()) v.name = tr("نام کلاس را وارد کنید.", "Enter the class name.");
    if (!gradeId) v.grade = tr("پایه را انتخاب کنید.", "Choose a grade.");
    if (cap === null || cap < 1 || cap > 200) v.capacity = tr("ظرفیت بین ۱ تا ۲۰۰ باشد.", "Capacity must be between 1 and 200.");
    setErrors(v);
    if (Object.keys(v).length || cap === null) return;
    const input = { academic_year_id: year.id, grade_level_id: gradeId, field_id: fieldId || null, name: name.trim(), capacity: cap };
    if (await run(async () => (c => tr(`کلاس «${c}» ساخته شد.`, `Class "${c}" created.`))(
          (await academics.createClassroom(tenantId, schoolId, input)).name,
        ))) {
      setName("");
      await onCreated();
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label={tr("افزودن کلاس", "Add class")} className="grid gap-4 sm:grid-cols-4">
      {notice ? (
        <div className="sm:col-span-4">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
      <Field id="class-name" label={tr(`نام کلاس (سال ${year.name})`, `Class name (year ${year.name})`)} value={name} onChange={(e) => setName(e.target.value)} error={errors.name} />
      <Select id="class-grade" label={tr("پایه", "Grade")} value={gradeId} onChange={(e) => setGradeId(e.target.value)} error={errors.grade}>
        <option value="">{tr("انتخاب کنید", "Choose")}</option>
        {grades.map((g) => (
          <option key={g.id} value={g.id}>
            {g.name}
          </option>
        ))}
      </Select>
      <Select id="class-field" label={tr("رشته (اختیاری)", "Field (optional)")} value={fieldId} onChange={(e) => setFieldId(e.target.value)}>
        <option value="">{tr("بدون رشته", "No field")}</option>
        {fields.map((f) => (
          <option key={f.id} value={f.id}>
            {f.name}
          </option>
        ))}
      </Select>
      <Field id="class-capacity" label={tr("ظرفیت", "Capacity")} inputMode="numeric" dir="ltr" value={capacity} onChange={(e) => setCapacity(e.target.value)} error={errors.capacity} />
      <div className="sm:col-span-4">
        <Button type="submit" busy={busy}>
          {tr("افزودن کلاس", "Add class")}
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
  membersVersion,
  canEnroll,
  onChange,
}: {
  tenantId: string;
  schoolId: string;
  classroom: Classroom | undefined;
  classes: Classroom[];
  membersVersion: number;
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
    await after(await run(async () => (x => tr(`«${x}» ثبت‌نام شد.`, `"${x}" enrolled.`))(
          (await academics.enroll(tenantId, schoolId, cid, studentId)).student_name,
        )));
    setStudentId("");
  }

  return (
    <div className="rounded-[var(--radius-md)] border border-border p-3" aria-label={tr(`دانش‌آموزان ${classroom.name}`, `Students of ${classroom.name}`)} role="region">
      <h4 className="mb-2 text-sm font-bold">{tr(`دانش‌آموزان کلاس ${classroom.name}`, `Students of class ${classroom.name}`)}</h4>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={roster} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr(`دانش‌آموزان ${classroom.name}`, `Students of ${classroom.name}`)} head={[tr("نام", "Name"), tr("وضعیت", "Status"), tr("تاریخ ثبت", "Enrolled on"), ...(canEnroll ? [tr("اقدام", "Action")] : [])]}>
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
                          aria-label={tr(`کلاس مقصد برای ${r.student_name}`, `Target class for ${r.student_name}`)}
                          className="min-h-11 max-w-full min-w-0 rounded-[var(--radius-md)] border border-border bg-surface px-2 text-sm"
                          value={targets[r.id] ?? ""}
                          onChange={(e) => setTargets({ ...targets, [r.id]: e.target.value })}
                        >
                          <option value="">{tr("کلاس مقصد", "Target class")}</option>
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
                          aria-label={tr(`انتقال ${r.student_name}`, `Transfer ${r.student_name}`)}
                          onClick={() =>
                            void run(async () => {
                              await academics.transfer(tenantId, schoolId, r.id, targets[r.id]!);
                              return tr(`«${r.student_name}» منتقل شد.`, `"${r.student_name}" transferred.`);
                            }).then(after)
                          }
                        >
                          {tr("انتقال", "Transfer")}
                        </Button>
                        <Button
                          variant="ghost"
                          busy={busy}
                          aria-label={tr(`خروج ${r.student_name} از کلاس`, `Withdraw ${r.student_name} from the class`)}
                          onClick={() =>
                            void run(async () => {
                              await academics.withdraw(tenantId, schoolId, r.id);
                              return tr(`«${r.student_name}» از کلاس خارج شد.`, `"${r.student_name}" withdrawn from the class.`);
                            }).then(after)
                          }
                        >
                          {tr("خروج از کلاس", "Withdraw from class")}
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
        <form onSubmit={enroll} noValidate aria-label={tr("ثبت‌نام دانش‌آموز", "Enroll student")} className="mt-3 flex flex-wrap items-end gap-3">
          <PersonPicker
            id="enroll-student"
            label={tr("دانش‌آموز", "Student")}
            tenantId={tenantId}
            role="student"
            schoolId={schoolId}
            value={studentId}
            onChange={setStudentId}
            version={membersVersion}
          />
          <Button type="submit" busy={busy} disabled={!studentId}>
            {tr("ثبت‌نام در کلاس", "Enroll in class")}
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
  membersVersion,
  canAssign,
}: {
  tenantId: string;
  schoolId: string;
  classes: Classroom[];
  subjects: Subject[];
  membersVersion: number;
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
      return tr(
        `${a.teacher_name} برای درس ${a.subject_name} در کلاس ${a.classroom_name} تعیین شد.`,
        `${a.teacher_name} now teaches ${a.subject_name} in ${a.classroom_name}.`,
      );
    });
    if (ok) await reload();
  }

  return (
    <Section title={tr("تخصیص معلم به کلاس و درس", "Assign teachers to classes and subjects")}>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <AssignmentTable
        state={list}
        canAssign={canAssign}
        busy={busy}
        onDelete={(a) =>
          void run(async () => {
            await academics.deleteAssignment(tenantId, schoolId, a.id);
            return tr(`تخصیص ${a.teacher_name} حذف شد.`, `Assignment of ${a.teacher_name} removed.`);
          }).then((ok) => (ok ? reload() : undefined))
        }
      />
      {canAssign ? (
        <form onSubmit={submit} noValidate aria-label={tr("تخصیص معلم", "Assign teacher")} className="grid gap-4 sm:grid-cols-4">
          <Select id="assign-class" label={tr("کلاس", "Class")} value={form.classroom_id} onChange={(e) => setForm({ ...form, classroom_id: e.target.value })}>
            <option value="">{tr("انتخاب کنید", "Choose")}</option>
            {classes.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
          <Select id="assign-subject" label={tr("درس", "Subject")} value={form.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value })}>
            <option value="">{tr("انتخاب کنید", "Choose")}</option>
            {subjects.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
          <PersonPicker
            id="assign-teacher"
            label={tr("معلم", "Teacher")}
            tenantId={tenantId}
            role="teacher"
            schoolId={schoolId}
            value={form.teacher_user_id}
            onChange={(teacher_user_id) => setForm({ ...form, teacher_user_id })}
            version={membersVersion}
          />
          <div className="flex items-end">
            <Button type="submit" busy={busy} disabled={!complete}>
              {tr("تخصیص", "Assign")}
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
        <Table caption={tr("تخصیص معلمان", "Teacher assignments")} head={[tr("کلاس", "Class"), tr("درس", "Subject"), tr("معلم", "Teacher"), ...(canAssign ? [tr("اقدام", "Action")] : [])]}>
          {rows.map((a) => (
            <tr key={a.id}>
              <td className={td}>{a.classroom_name}</td>
              <td className={td}>{a.subject_name}</td>
              <td className={td}>{a.teacher_name}</td>
              {canAssign ? (
                <td className={td}>
                  <Button variant="ghost" busy={busy} onClick={() => onDelete(a)} aria-label={tr(`حذف تخصیص ${a.teacher_name} از ${a.classroom_name}`, `Remove ${a.teacher_name} from ${a.classroom_name}`)}>
                    {tr("حذف", "Remove")}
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
