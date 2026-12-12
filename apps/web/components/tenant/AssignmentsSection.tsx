"use client";

import { useCallback, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import {
  academics,
  assessment,
  type Assignment,
  type AssignmentAudience,
  type AssignmentKind,
  type AssignmentReportRow,
  type Enrollment,
  type GradeEvent,
  type Rubric,
  type School,
  type StoredFile,
  type Submission,
  type TeacherAssignment,
  type WorkRow,
} from "@/lib/api";
import { formatJalaliDateTime, toLatinDigits, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { assignmentStatusLabels, workStatusLabels } from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { Section, useSubmit } from "./AcademicsSection";
import { UnitSelect, useUnitOptions } from "./LearningSection";
import { errorText, Loading, Table, td, useLoad, type Load } from "./shared";

export const ASSIGNMENT_ACCEPT = "application/pdf,.docx,.pptx,image/png,image/jpeg,image/webp";

/** A number for display, with Persian digits in the Persian interface. */
export function num(v: string | number): string {
  return tr(toPersianDigits(v), String(v));
}

function isoOrNull(local: string): string | null {
  return local ? new Date(local).toISOString() : null;
}

function parseScore(text: string): number | null {
  const v = toLatinDigits(text.trim()).replace("/", ".");
  if (!v) return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : NaN;
}

/** Open a stored file through a short-lived link (the link is checked and logged by the API). */
export function FileButton({ tenantId, file, kind }: { tenantId: string; file: StoredFile; kind: "attachment" | "submission" }) {
  const [error, setError] = useState<string | null>(null);
  return (
    <span className="inline-flex flex-col">
      <button
        type="button"
        className="text-accent underline"
        onClick={() => {
          setError(null);
          assessment.fileLink(tenantId, file.id, kind).then(
            (link) => window.open(link.url, "_blank", "noopener"),
            (err: unknown) => setError(errorText(err)),
          );
        }}
      >
        {tr(`باز کردن ${file.file_name}`, `Open ${file.file_name}`)}
      </button>
      {error ? <span className="text-xs text-danger">{error}</span> : null}
    </span>
  );
}

/** Assignments, rubrics and grading of one school (staff; teachers for their own classes). */
export function AssignmentsSection({ tenantId, schools, canManage }: { tenantId: string; schools: School[]; canManage: boolean }) {
  const [schoolId, setSchoolId] = useState("");
  const selected = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card title={tr("تکالیف و نمره‌ها", "Assignments and grades")}>
      {schools.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("هنوز مدرسه‌ای در دسترس شما نیست.", "No school is available to you yet.")}</p>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="max-w-sm">
            <Select id="hw-school" label={tr("مدرسه", "School")} value={selected?.id ?? ""} onChange={(e) => setSchoolId(e.target.value)}>
              {schools.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </div>
          {selected ? <SchoolAssignments key={selected.id} tenantId={tenantId} schoolId={selected.id} canManage={canManage} /> : null}
        </div>
      )}
    </Card>
  );
}

function SchoolAssignments({ tenantId, schoolId, canManage }: { tenantId: string; schoolId: string; canManage: boolean }) {
  const { user } = useAuth();
  const [assignments, reload] = useLoad<Assignment[]>(useCallback(() => assessment.list(tenantId, schoolId), [tenantId, schoolId]));
  const [teaching] = useLoad<TeacherAssignment[]>(useCallback(() => academics.listAssignments(tenantId, schoolId), [tenantId, schoolId]));
  const [rubrics, reloadRubrics] = useLoad<Rubric[]>(useCallback(() => assessment.listRubrics(tenantId, schoolId), [tenantId, schoolId]));
  const [openId, setOpenId] = useState<string | null>(null);
  const mine = (teaching.kind === "ok" ? teaching.data : []).filter((t) => canManage || t.teacher_user_id === user?.id);
  const list = assignments.kind === "ok" ? assignments.data : [];
  const open = list.find((a) => a.id === openId) ?? null;
  const usable = (rubrics.kind === "ok" ? rubrics.data : []).filter((r) => !r.archived);
  return (
    <>
      <AssignmentForm
        tenantId={tenantId}
        schoolId={schoolId}
        teaching={mine}
        rubrics={usable}
        onCreated={(a) => {
          void reload();
          setOpenId(a.id);
        }}
      />
      <AssignmentList assignments={assignments} onOpen={setOpenId} />
      {open ? (
        <AssignmentDetail
          key={open.id}
          tenantId={tenantId}
          schoolId={schoolId}
          assignment={open}
          rubric={(rubrics.kind === "ok" ? rubrics.data : []).find((r) => r.id === open.rubric_id) ?? null}
          reload={reload}
          onClose={() => setOpenId(null)}
        />
      ) : null}
      <RubricsPanel tenantId={tenantId} schoolId={schoolId} rubrics={rubrics} reload={reloadRubrics} myId={user?.id ?? ""} canManage={canManage} />
      <ReportPanel tenantId={tenantId} schoolId={schoolId} version={list.length} />
    </>
  );
}

// --- New assignment -------------------------------------------------------------------------

type Draft = {
  teacher_assignment_id: string;
  title: string;
  instructions: string;
  kind: AssignmentKind;
  audience: AssignmentAudience;
  due_at: string;
  accept_late: boolean;
  late_until: string;
  rubric_id: string;
  unit_id: string;
  max_score: string;
  chosen: Record<string, string>; // student id -> private note
  groups: { name: string; members: string[] }[];
};
const emptyDraft: Draft = {
  teacher_assignment_id: "",
  title: "",
  instructions: "",
  kind: "individual",
  audience: "class",
  due_at: "",
  accept_late: false,
  late_until: "",
  rubric_id: "",
  unit_id: "",
  max_score: "20",
  chosen: {},
  groups: [],
};

function AssignmentForm({
  tenantId,
  schoolId,
  teaching,
  rubrics,
  onCreated,
}: {
  tenantId: string;
  schoolId: string;
  teaching: TeacherAssignment[];
  rubrics: Rubric[];
  onCreated: (a: Assignment) => void;
}) {
  const [d, setD] = useState<Draft>(emptyDraft);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { busy, notice, run } = useSubmit();
  const ta = teaching.find((t) => t.id === d.teacher_assignment_id);
  const [roster] = useLoad<Enrollment[]>(
    useCallback(
      () => (ta ? academics.roster(tenantId, schoolId, ta.classroom_id) : Promise.resolve([])),
      [tenantId, schoolId, ta],
    ),
  );
  const students = (roster.kind === "ok" ? roster.data : []).filter((e) => e.status === "active");
  const set = (patch: Partial<Draft>) => setD((x) => ({ ...x, ...patch }));
  const units = useUnitOptions(tenantId, schoolId, ta?.subject_id ?? "");

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!d.teacher_assignment_id) errs.ta = tr("کلاس و درس را انتخاب کنید.", "Choose a class and subject.");
    if (!d.title.trim()) errs.title = tr("عنوان را وارد کنید.", "Enter a title.");
    if (!d.due_at) errs.due_at = tr("مهلت تحویل را وارد کنید.", "Enter the due time.");
    else if (new Date(d.due_at) <= new Date()) errs.due_at = tr("مهلت باید در آینده باشد.", "The due time must be in the future.");
    if (d.accept_late && d.late_until && d.late_until <= d.due_at)
      errs.late_until = tr("پایان پذیرش با تأخیر باید بعد از مهلت باشد.", "Late work must end after the due time.");
    const max = parseScore(d.max_score);
    if (!d.rubric_id && (max === null || Number.isNaN(max) || max <= 0))
      errs.max_score = tr("نمره کل را درست وارد کنید.", "Enter a valid maximum score.");
    if (d.audience === "selected" && Object.keys(d.chosen).length === 0)
      errs.students = tr("دست‌کم یک دانش‌آموز انتخاب کنید.", "Choose at least one student.");
    setErrors(errs);
    if (Object.keys(errs).length) return;
    const ok = await run(async () => {
      const a = await assessment.create(tenantId, schoolId, {
        teacher_assignment_id: d.teacher_assignment_id,
        title: d.title.trim(),
        instructions: d.instructions.trim() || null,
        kind: d.kind,
        audience: d.audience,
        due_at: new Date(d.due_at).toISOString(),
        accept_late: d.accept_late,
        late_until: d.accept_late ? isoOrNull(d.late_until) : null,
        max_score: d.rubric_id ? null : max,
        rubric_id: d.rubric_id || null,
        unit_id: d.unit_id || null,
        students: Object.entries(d.chosen).map(([id, note]) => ({ student_user_id: id, note: note.trim() || null })),
        groups: d.kind === "group" ? d.groups.filter((g) => g.name.trim() && g.members.length).map((g) => ({ name: g.name.trim(), student_user_ids: g.members })) : [],
      });
      onCreated(a);
      return tr("تکلیف ساخته شد. پیوست‌ها را اضافه و سپس آن را منتشر کنید.", "Assignment created. Add files, then publish it.");
    });
    if (ok) setD(emptyDraft);
  }

  if (teaching.length === 0) {
    return (
      <Section title={tr("تکلیف جدید", "New assignment")}>
        <p className="text-sm text-text-muted">{tr("برای ساخت تکلیف باید درسی به شما تخصیص داده شده باشد.", "You need a teaching assignment to set work.")}</p>
      </Section>
    );
  }
  return (
    <Section title={tr("تکلیف جدید", "New assignment")}>
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2" noValidate aria-label={tr("تکلیف جدید", "New assignment")}>
        <Select id="hw-ta" label={tr("کلاس و درس", "Class and subject")} value={d.teacher_assignment_id} error={errors.ta} onChange={(e) => set({ teacher_assignment_id: e.target.value, chosen: {}, groups: [], unit_id: "" })}>
          <option value="">{tr("انتخاب کنید", "Choose")}</option>
          {teaching.map((t) => (
            <option key={t.id} value={t.id}>
              {`${t.classroom_name} — ${t.subject_name}`}
            </option>
          ))}
        </Select>
        <Field id="hw-title" label={tr("عنوان تکلیف", "Title")} value={d.title} error={errors.title} onChange={(e) => set({ title: e.target.value })} />
        <div className="flex flex-col gap-1.5 sm:col-span-2">
          <label htmlFor="hw-instructions" className="text-sm font-medium">
            {tr("شرح تکلیف", "Instructions")}
          </label>
          <textarea id="hw-instructions" rows={4} value={d.instructions} onChange={(e) => set({ instructions: e.target.value })} className="w-full rounded-[var(--radius-md)] border border-border bg-surface p-3 text-base" />
        </div>
        <Select id="hw-kind" label={tr("نوع", "Kind")} value={d.kind} onChange={(e) => set({ kind: e.target.value as AssignmentKind, groups: [] })}>
          <option value="individual">{tr("فردی", "Individual")}</option>
          <option value="group">{tr("گروهی", "Group")}</option>
        </Select>
        <Select id="hw-audience" label={tr("برای", "For")} value={d.audience} onChange={(e) => set({ audience: e.target.value as AssignmentAudience })}>
          <option value="class">{tr("همه کلاس", "The whole class")}</option>
          <option value="selected">{tr("دانش‌آموزان انتخابی", "Chosen students")}</option>
        </Select>
        <Field id="hw-due" type="datetime-local" label={tr("مهلت تحویل", "Due")} value={d.due_at} error={errors.due_at} onChange={(e) => set({ due_at: e.target.value })} />
        <div className="flex flex-col gap-2">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={d.accept_late} onChange={(e) => set({ accept_late: e.target.checked, late_until: e.target.checked ? d.late_until : "" })} />
            {tr("ارسال با تأخیر پذیرفته شود", "Accept late work")}
          </label>
          {d.accept_late ? (
            <Field id="hw-late" type="datetime-local" label={tr("پذیرش با تأخیر تا (خالی: تا بسته شدن)", "Late work until (empty: until closed)")} value={d.late_until} error={errors.late_until} onChange={(e) => set({ late_until: e.target.value })} />
          ) : null}
        </div>
        <Select id="hw-rubric" label={tr("روبریک (اختیاری)", "Rubric (optional)")} value={d.rubric_id} onChange={(e) => set({ rubric_id: e.target.value })}>
          <option value="">{tr("بدون روبریک", "No rubric")}</option>
          {rubrics.map((r) => (
            <option key={r.id} value={r.id}>
              {`${r.title} (${num(r.max_points)})`}
            </option>
          ))}
        </Select>
        {d.rubric_id ? null : (
          <Field id="hw-max" inputMode="decimal" label={tr("نمره کل", "Maximum score")} value={d.max_score} error={errors.max_score} onChange={(e) => set({ max_score: e.target.value })} />
        )}
        {ta ? <UnitSelect id="hw-unit" options={units} value={d.unit_id} onChange={(v) => set({ unit_id: v })} /> : null}
        {ta ? (
          <StudentChoice d={d} set={set} students={students} error={errors.students} />
        ) : null}
        {ta && d.kind === "group" ? <GroupEditor d={d} set={set} students={students} /> : null}
        <div className="sm:col-span-2">
          <Button type="submit" busy={busy}>
            {tr("ساخت تکلیف", "Create assignment")}
          </Button>
        </div>
      </form>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </Section>
  );
}

function StudentChoice({ d, set, students, error }: { d: Draft; set: (p: Partial<Draft>) => void; students: Enrollment[]; error?: string }) {
  return (
    <fieldset className="flex flex-col gap-2 sm:col-span-2" aria-describedby={error ? "hw-students-error" : undefined}>
      <legend className="text-sm font-medium">
        {d.audience === "selected"
          ? tr("دانش‌آموزانی که این تکلیف را می‌گیرند (و توضیح ویژه هر کدام)", "Students who get this work (and a note for each)")
          : tr("توضیح ویژه برای دانش‌آموز (اختیاری)", "A note for a particular student (optional)")}
      </legend>
      {students.length === 0 ? <span className="text-sm text-text-muted">{tr("دانش‌آموزی در این کلاس نیست.", "No students in this class.")}</span> : null}
      {students.map((st) => {
        const on = st.student_user_id in d.chosen;
        return (
          <div key={st.student_user_id} className="flex flex-wrap items-center gap-3 text-sm">
            <label className="flex min-w-40 items-center gap-2">
              <input
                type="checkbox"
                checked={on}
                onChange={(e) => {
                  const next = { ...d.chosen };
                  if (e.target.checked) next[st.student_user_id] = "";
                  else delete next[st.student_user_id];
                  set({ chosen: next });
                }}
              />
              {st.student_name}
            </label>
            {on ? (
              <input
                aria-label={tr(`توضیح ویژه برای ${st.student_name}`, `Note for ${st.student_name}`)}
                className="min-h-11 flex-1 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-base"
                value={d.chosen[st.student_user_id]}
                onChange={(e) => set({ chosen: { ...d.chosen, [st.student_user_id]: e.target.value } })}
              />
            ) : null}
          </div>
        );
      })}
      {error ? (
        <p id="hw-students-error" className="text-xs text-danger">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

function GroupEditor({ d, set, students }: { d: Draft; set: (p: Partial<Draft>) => void; students: Enrollment[] }) {
  const [name, setName] = useState("");
  const taken = new Set(d.groups.flatMap((g) => g.members));
  const [picked, setPicked] = useState<string[]>([]);
  return (
    <fieldset className="flex flex-col gap-2 sm:col-span-2">
      <legend className="text-sm font-medium">{tr("گروه‌ها", "Groups")}</legend>
      {d.groups.map((g, i) => (
        <div key={g.name} className="flex flex-wrap items-center gap-2 text-sm">
          <Badge>{g.name}</Badge>
          <span>{g.members.map((m) => students.find((s) => s.student_user_id === m)?.student_name ?? "").join(tr("، ", ", "))}</span>
          <button type="button" className="text-xs text-danger underline" onClick={() => set({ groups: d.groups.filter((_, j) => j !== i) })}>
            {tr(`حذف ${g.name}`, `Remove ${g.name}`)}
          </button>
        </div>
      ))}
      <div className="flex flex-wrap items-end gap-3">
        <div className="max-w-xs">
          <Field id="hw-group-name" label={tr("نام گروه", "Group name")} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="flex flex-wrap gap-3 text-sm">
          {students
            .filter((s) => !taken.has(s.student_user_id))
            .map((s) => (
              <label key={s.student_user_id} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  aria-label={tr(`عضو گروه: ${s.student_name}`, `Group member: ${s.student_name}`)}
                  checked={picked.includes(s.student_user_id)}
                  onChange={(e) => setPicked(e.target.checked ? [...picked, s.student_user_id] : picked.filter((p) => p !== s.student_user_id))}
                />
                {s.student_name}
              </label>
            ))}
        </div>
        <Button
          type="button"
          variant="ghost"
          disabled={!name.trim() || picked.length === 0 || d.groups.some((g) => g.name === name.trim())}
          onClick={() => {
            set({ groups: [...d.groups, { name: name.trim(), members: picked }] });
            setName("");
            setPicked([]);
          }}
        >
          {tr("افزودن گروه", "Add group")}
        </Button>
      </div>
    </fieldset>
  );
}

// --- List and detail ------------------------------------------------------------------------

function AssignmentList({ assignments, onOpen }: { assignments: Load<Assignment[]>; onOpen: (id: string) => void }) {
  return (
    <Section title={tr("فهرست تکالیف", "Assignments")}>
      <Loading state={assignments} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("فهرست تکالیف", "Assignments")} head={[tr("عنوان", "Title"), tr("کلاس و درس", "Class and subject"), tr("مهلت", "Due"), tr("وضعیت", "Status"), tr("ارسال / نمره", "Sent / graded")]}>
            {list.map((a) => (
              <tr key={a.id}>
                <td className={td}>
                  <button type="button" className="text-accent underline" onClick={() => onOpen(a.id)}>
                    {a.title}
                  </button>
                </td>
                <td className={td}>{`${a.classroom_name} — ${a.subject_name}`}</td>
                <td className={td}>{formatJalaliDateTime(a.due_at)}</td>
                <td className={td}>
                  <Badge tone={a.status === "published" ? "success" : "neutral"}>{assignmentStatusLabels[a.status]}</Badge>
                </td>
                <td className={td}>{`${num(a.counts.submitted)} / ${num(a.counts.recipients)} — ${num(a.counts.graded)}`}</td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </Section>
  );
}

function AssignmentDetail({
  tenantId,
  schoolId,
  assignment: a,
  rubric,
  reload,
  onClose,
}: {
  tenantId: string;
  schoolId: string;
  assignment: Assignment;
  rubric: Rubric | null;
  reload: () => Promise<void>;
  onClose: () => void;
}) {
  const { busy, notice, run } = useSubmit();
  const [file, setFile] = useState<File | null>(null);
  const [work, reloadWork] = useLoad<WorkRow[]>(useCallback(() => assessment.work(tenantId, schoolId, a.id), [tenantId, schoolId, a.id]));
  const [subId, setSubId] = useState<string | null>(null);
  const title = tr(`جزئیات «${a.title}»`, `Details of “${a.title}”`);
  const act = (fn: () => Promise<unknown>, done: string) =>
    run(async () => {
      await fn();
      await reload();
      return done;
    });
  return (
    <section aria-label={title} className="flex flex-col gap-4 rounded-[var(--radius-md)] border border-border p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-bold">{title}</h3>
        <Button variant="ghost" onClick={onClose}>
          {tr("بستن", "Close")}
        </Button>
      </header>
      <p className="text-sm">
        {`${a.classroom_name} — ${a.subject_name} · `}
        {tr("مهلت:", "Due:")} {formatJalaliDateTime(a.due_at)}
        {a.accept_late ? ` · ${tr("با تأخیر تا", "late until")} ${a.late_until ? formatJalaliDateTime(a.late_until) : tr("بسته شدن", "closing")}` : ""}
        {` · ${tr("نمره کل", "out of")} ${num(a.max_score)}`}
      </p>
      {a.instructions ? <p className="text-sm whitespace-pre-wrap">{a.instructions}</p> : null}
      {a.groups.length ? (
        <p className="text-sm">
          {tr("گروه‌ها:", "Groups:")} {a.groups.map((g) => `${g.name} (${g.members.map((m) => m.display_name).join(tr("، ", ", "))})`).join(" · ")}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {a.status === "draft" ? (
          <Button busy={busy} onClick={() => void act(() => assessment.publish(tenantId, schoolId, a.id), tr("تکلیف منتشر شد.", "Published."))}>
            {tr("انتشار", "Publish")}
          </Button>
        ) : null}
        {a.status === "published" ? (
          <Button variant="ghost" busy={busy} onClick={() => void act(() => assessment.close(tenantId, schoolId, a.id), tr("تکلیف بسته شد.", "Closed."))}>
            {tr("بستن تکلیف", "Close the assignment")}
          </Button>
        ) : null}
        <Button
          variant="ghost"
          busy={busy}
          onClick={() =>
            void run(async () => {
              await assessment.remove(tenantId, schoolId, a.id);
              onClose();
              await reload();
              return tr("حذف شد.", "Deleted.");
            })
          }
        >
          {tr("حذف", "Delete")}
        </Button>
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}

      <Section title={tr("پیوست‌ها", "Attachments")}>
        <ul className="flex flex-col gap-1 text-sm">
          {a.attachments.map((f) => (
            <li key={f.id} className="flex flex-wrap items-center gap-3">
              <FileButton tenantId={tenantId} file={f} kind="attachment" />
              {a.status !== "closed" ? (
                <button type="button" className="text-xs text-danger underline" onClick={() => void act(() => assessment.removeAttachment(tenantId, schoolId, a.id, f.id), tr("پیوست حذف شد.", "Removed."))}>
                  {tr(`حذف ${f.file_name}`, `Remove ${f.file_name}`)}
                </button>
              ) : null}
            </li>
          ))}
        </ul>
        {a.status !== "closed" ? (
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="hw-attach" className="text-sm font-medium">
                {tr("فایل پیوست", "Attachment")}
              </label>
              <input id="hw-attach" type="file" accept={ASSIGNMENT_ACCEPT} onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-sm" />
            </div>
            <Button
              variant="ghost"
              busy={busy}
              disabled={!file}
              onClick={() => file && void act(() => assessment.addAttachment(tenantId, schoolId, a.id, file), tr("پیوست اضافه شد.", "File added."))}
            >
              {tr("افزودن پیوست", "Add file")}
            </Button>
          </div>
        ) : null}
      </Section>

      <Section title={tr("وضعیت ارسال‌ها", "Work sent")}>
        <Loading state={work} empty={(d) => d.length === 0}>
          {(rows) => (
            <Table caption={tr("وضعیت ارسال‌ها", "Work sent")} head={[tr("دانش‌آموز / گروه", "Student / group"), tr("وضعیت", "Status"), tr("نسخه‌ها", "Versions"), tr("آخرین ارسال", "Last sent"), tr("نمره", "Score")]}>
              {rows.map((r) => (
                <tr key={r.submission_id ?? r.student_user_id ?? r.group_id ?? r.name}>
                  <td className={td}>
                    {r.submission_id ? (
                      <button type="button" className="text-accent underline" onClick={() => setSubId(r.submission_id)}>
                        {r.name}
                      </button>
                    ) : (
                      r.name
                    )}
                  </td>
                  <td className={td}>
                    <Badge tone={r.status === "graded" ? "success" : r.status === "not_submitted" ? "danger" : "neutral"}>{workStatusLabels[r.status]}</Badge>
                    {r.late ? <Badge tone="danger">{tr("با تأخیر", "Late")}</Badge> : null}
                  </td>
                  <td className={td}>{num(r.versions)}</td>
                  <td className={td}>{r.last_submitted_at ? formatJalaliDateTime(r.last_submitted_at) : "—"}</td>
                  <td className={td}>{r.score ? num(r.score) : "—"}</td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </Section>
      {subId ? (
        <SubmissionPanel
          key={subId}
          tenantId={tenantId}
          schoolId={schoolId}
          assignment={a}
          rubric={rubric}
          submissionId={subId}
          onChanged={() => {
            void reloadWork();
            void reload();
          }}
        />
      ) : null}
    </section>
  );
}

// --- One piece of work: versions, grading, return -------------------------------------------

function SubmissionPanel({
  tenantId,
  schoolId,
  assignment: a,
  rubric,
  submissionId,
  onChanged,
}: {
  tenantId: string;
  schoolId: string;
  assignment: Assignment;
  rubric: Rubric | null;
  submissionId: string;
  onChanged: () => void;
}) {
  const [sub, reload] = useLoad<Submission>(useCallback(() => assessment.submission(tenantId, schoolId, a.id, submissionId), [tenantId, schoolId, a.id, submissionId]));
  const [history, reloadHistory] = useLoad<GradeEvent[]>(useCallback(() => assessment.gradeHistory(tenantId, schoolId, a.id, submissionId), [tenantId, schoolId, a.id, submissionId]));
  return (
    <Loading state={sub}>
      {(s) => (
        <section aria-label={tr(`کار ${s.name}`, `Work of ${s.name}`)} className="flex flex-col gap-4 rounded-[var(--radius-md)] bg-surface-muted p-4">
          <h4 className="font-bold">{tr(`کار ${s.name}`, `Work of ${s.name}`)}</h4>
          {s.members.length > 1 ? <p className="text-sm">{s.members.map((m) => m.display_name).join(tr("، ", ", "))}</p> : null}
          <ol className="flex flex-col gap-3">
            {s.versions.map((v) => (
              <li key={v.id} className="rounded-[var(--radius-md)] border border-border bg-surface p-3 text-sm">
                <p className="font-semibold">
                  {tr(`نسخه ${toPersianDigits(v.version)}`, `Version ${v.version}`)} · {v.submitted_by_name} · {formatJalaliDateTime(v.created_at)}
                  {v.late ? ` · ${tr("با تأخیر", "late")}` : ""}
                </p>
                {v.body ? <p className="mt-2 whitespace-pre-wrap">{v.body}</p> : null}
                <div className="mt-2 flex flex-wrap gap-3">
                  {v.files.map((f) => (
                    <FileButton key={f.id} tenantId={tenantId} file={f} kind="submission" />
                  ))}
                </div>
              </li>
            ))}
          </ol>
          {s.returned_note ? (
            <p className="text-sm">
              {tr("یادداشت برگشت:", "Returned with:")} {s.returned_note}
            </p>
          ) : null}
          <GradeForm
            tenantId={tenantId}
            schoolId={schoolId}
            assignment={a}
            rubric={rubric}
            submission={s}
            onDone={() => {
              void reload();
              void reloadHistory();
              onChanged();
            }}
          />
          {s.status !== "returned" && a.status !== "closed" ? (
            <ReturnForm
              tenantId={tenantId}
              schoolId={schoolId}
              assignmentId={a.id}
              submissionId={s.id}
              onDone={() => {
                void reload();
                onChanged();
              }}
            />
          ) : null}
          <Section title={tr("تاریخچه نمره", "Grade history")}>
            <Loading state={history} empty={(d) => d.length === 0}>
              {(events) => (
                <ul className="flex flex-col gap-1 text-sm">
                  {events.map((e) => (
                    <li key={e.id}>
                      {formatJalaliDateTime(e.created_at)}: {e.old_score === null ? "—" : num(e.old_score)} ← {num(e.new_score)}
                      {e.reason ? ` (${e.reason})` : ""}
                    </li>
                  ))}
                </ul>
              )}
            </Loading>
          </Section>
        </section>
      )}
    </Loading>
  );
}

function GradeForm({
  tenantId,
  schoolId,
  assignment: a,
  rubric,
  submission: s,
  onDone,
}: {
  tenantId: string;
  schoolId: string;
  assignment: Assignment;
  rubric: Rubric | null;
  submission: Submission;
  onDone: () => void;
}) {
  const current = s.grades[0] ?? null;
  const [score, setScore] = useState(current ? current.score : "");
  const [points, setPoints] = useState<Record<string, { points: string; comment: string }>>(() =>
    Object.fromEntries(
      (rubric?.criteria ?? []).map((c) => {
        const given = current?.criteria.find((x) => x.criterion_id === c.id);
        return [c.id, { points: given ? given.points : "", comment: given?.comment ?? "" }];
      }),
    ),
  );
  const [feedback, setFeedback] = useState(current?.feedback ?? "");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const { busy, notice, run } = useSubmit();

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    let input;
    if (rubric) {
      const criteria = rubric.criteria.map((c) => ({ criterion_id: c.id, points: parseScore(points[c.id]?.points ?? ""), comment: points[c.id]?.comment.trim() || null }));
      const bad = criteria.find((c, i) => c.points === null || Number.isNaN(c.points) || c.points < 0 || c.points > Number(rubric.criteria[i]!.max_points));
      if (bad) {
        setError(tr("امتیاز هر معیار را در بازه مجاز وارد کنید.", "Enter each criterion's points within its range."));
        return;
      }
      input = { criteria: criteria.map((c) => ({ ...c, points: c.points as number })) };
    } else {
      const n = parseScore(score);
      if (n === null || Number.isNaN(n) || n < 0 || n > Number(a.max_score)) {
        setError(tr(`نمره باید بین ۰ و ${toPersianDigits(a.max_score)} باشد.`, `The score must be between 0 and ${a.max_score}.`));
        return;
      }
      input = { score: n };
    }
    if (current && !reason.trim()) {
      setError(tr("دلیل تغییر نمره را بنویسید؛ در تاریخچه می‌ماند.", "Say why the grade changes; it stays in the history."));
      return;
    }
    const ok = await run(async () => {
      await assessment.grade(tenantId, schoolId, a.id, s.id, { ...input, feedback: feedback.trim() || null, reason: current ? reason.trim() : null });
      onDone();
      return tr("نمره ثبت شد.", "Grade saved.");
    });
    if (ok) setReason("");
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3" aria-label={tr("نمره‌دهی", "Grading")} noValidate>
      <h5 className="text-sm font-bold">{current ? tr("تغییر نمره", "Change the grade") : tr("نمره‌دهی", "Grading")}</h5>
      {rubric ? (
        <div className="grid gap-2 sm:grid-cols-2">
          {rubric.criteria.map((c) => (
            <div key={c.id} className="flex flex-col gap-1">
              <Field
                id={`grade-c-${c.id}`}
                inputMode="decimal"
                label={tr(`${c.title} (از ${toPersianDigits(c.max_points)})`, `${c.title} (of ${c.max_points})`)}
                value={points[c.id]?.points ?? ""}
                onChange={(e) => setPoints({ ...points, [c.id]: { points: e.target.value, comment: points[c.id]?.comment ?? "" } })}
              />
              <input
                aria-label={tr(`توضیح ${c.title}`, `Comment on ${c.title}`)}
                className="min-h-11 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-sm"
                value={points[c.id]?.comment ?? ""}
                onChange={(e) => setPoints({ ...points, [c.id]: { points: points[c.id]?.points ?? "", comment: e.target.value } })}
              />
            </div>
          ))}
        </div>
      ) : (
        <div className="max-w-xs">
          <Field id="grade-score" inputMode="decimal" label={tr(`نمره (از ${toPersianDigits(a.max_score)})`, `Score (of ${a.max_score})`)} value={score} onChange={(e) => setScore(e.target.value)} />
        </div>
      )}
      <div className="flex flex-col gap-1.5">
        <label htmlFor="grade-feedback" className="text-sm font-medium">
          {tr("بازخورد برای دانش‌آموز", "Feedback for the student")}
        </label>
        <textarea id="grade-feedback" rows={3} value={feedback} onChange={(e) => setFeedback(e.target.value)} className="w-full rounded-[var(--radius-md)] border border-border bg-surface p-3 text-base" />
      </div>
      {current ? <Field id="grade-reason" label={tr("دلیل تغییر نمره", "Reason for the change")} value={reason} onChange={(e) => setReason(e.target.value)} /> : null}
      {error ? <Alert>{error}</Alert> : null}
      <div>
        <Button type="submit" busy={busy}>
          {tr("ثبت نمره", "Save grade")}
        </Button>
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </form>
  );
}

function ReturnForm({ tenantId, schoolId, assignmentId, submissionId, onDone }: { tenantId: string; schoolId: string; assignmentId: string; submissionId: string; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [until, setUntil] = useState("");
  const { busy, notice, run } = useSubmit();
  return (
    <form
      className="flex flex-col gap-3"
      aria-label={tr("برگرداندن برای اصلاح", "Return for correction")}
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        if (!note.trim()) return;
        void run(async () => {
          await assessment.returnWork(tenantId, schoolId, assignmentId, submissionId, { note: note.trim(), resubmit_until: isoOrNull(until) });
          onDone();
          return tr("کار برای اصلاح برگردانده شد.", "Returned for correction.");
        });
      }}
    >
      <h5 className="text-sm font-bold">{tr("برگرداندن برای اصلاح", "Return for correction")}</h5>
      <Field id="return-note" label={tr("چه چیزی اصلاح شود", "What to correct")} value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="max-w-xs">
        <Field id="return-until" type="datetime-local" label={tr("مهلت ارسال دوباره (اختیاری)", "Resend by (optional)")} value={until} onChange={(e) => setUntil(e.target.value)} />
      </div>
      <div>
        <Button type="submit" variant="ghost" busy={busy} disabled={!note.trim()}>
          {tr("برگرداندن", "Return")}
        </Button>
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </form>
  );
}

// --- Rubrics and report ---------------------------------------------------------------------

function RubricsPanel({
  tenantId,
  schoolId,
  rubrics,
  reload,
  myId,
  canManage,
}: {
  tenantId: string;
  schoolId: string;
  rubrics: Load<Rubric[]>;
  reload: () => Promise<void>;
  myId: string;
  canManage: boolean;
}) {
  const [title, setTitle] = useState("");
  const [rows, setRows] = useState([{ title: "", max_points: "" }]);
  const [error, setError] = useState<string | null>(null);
  const { busy, notice, run } = useSubmit();

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const criteria = rows.filter((r) => r.title.trim()).map((r) => ({ title: r.title.trim(), max_points: parseScore(r.max_points) }));
    if (!title.trim() || criteria.length === 0 || criteria.some((c) => c.max_points === null || Number.isNaN(c.max_points) || (c.max_points ?? 0) <= 0)) {
      setError(tr("عنوان و دست‌کم یک معیار با امتیاز مثبت لازم است.", "A title and at least one criterion with positive points are needed."));
      return;
    }
    const ok = await run(async () => {
      await assessment.createRubric(tenantId, schoolId, { title: title.trim(), criteria: criteria.map((c) => ({ title: c.title, max_points: c.max_points as number })) });
      await reload();
      return tr("روبریک ساخته شد.", "Rubric created.");
    });
    if (ok) {
      setTitle("");
      setRows([{ title: "", max_points: "" }]);
    }
  }

  return (
    <Section title={tr("روبریک‌ها", "Rubrics")}>
      <Loading state={rubrics} empty={(d) => d.length === 0}>
        {(list) => (
          <ul className="flex flex-col gap-2 text-sm">
            {list.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-2">
                <span className="font-semibold">{r.title}</span>
                <span className="text-text-muted">
                  {r.criteria.map((c) => `${c.title} (${num(c.max_points)})`).join(tr("، ", ", "))} = {num(r.max_points)}
                </span>
                {r.archived ? <Badge>{tr("بایگانی", "Archived")}</Badge> : null}
                {(canManage || r.created_by_user_id === myId) && !r.archived ? (
                  <button
                    type="button"
                    className="text-xs text-accent underline"
                    onClick={() =>
                      void run(async () => {
                        if (r.in_use) await assessment.updateRubric(tenantId, schoolId, r.id, { archived: true });
                        else await assessment.deleteRubric(tenantId, schoolId, r.id);
                        await reload();
                        return r.in_use ? tr("روبریک بایگانی شد.", "Archived.") : tr("روبریک حذف شد.", "Deleted.");
                      })
                    }
                  >
                    {r.in_use ? tr(`بایگانی ${r.title}`, `Archive ${r.title}`) : tr(`حذف ${r.title}`, `Delete ${r.title}`)}
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Loading>
      <form onSubmit={submit} className="flex flex-col gap-3" aria-label={tr("روبریک جدید", "New rubric")} noValidate>
        <div className="max-w-sm">
          <Field id="rubric-title" label={tr("عنوان روبریک", "Rubric title")} value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        {rows.map((r, i) => (
          <div key={i} className="grid gap-2 sm:grid-cols-[1fr_10rem]">
            <Field id={`rubric-c-${i}`} label={tr(`معیار ${toPersianDigits(i + 1)}`, `Criterion ${i + 1}`)} value={r.title} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)))} />
            <Field id={`rubric-p-${i}`} inputMode="decimal" label={tr("امتیاز", "Points")} value={r.max_points} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, max_points: e.target.value } : x)))} />
          </div>
        ))}
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="ghost" onClick={() => setRows([...rows, { title: "", max_points: "" }])}>
            {tr("معیار دیگر", "Another criterion")}
          </Button>
          <Button type="submit" busy={busy}>
            {tr("ساخت روبریک", "Create rubric")}
          </Button>
        </div>
        {error ? <Alert>{error}</Alert> : null}
        {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      </form>
    </Section>
  );
}

function ReportPanel({ tenantId, schoolId, version }: { tenantId: string; schoolId: string; version: number }) {
  const [rows] = useLoad<AssignmentReportRow[]>(
    // version makes the report follow changes in the list above.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    useCallback(() => assessment.report(tenantId, schoolId), [tenantId, schoolId, version]),
  );
  return (
    <Section title={tr("گزارش تأخیر و ارسال", "Lateness and missing work")}>
      <Loading state={rows} empty={(d) => d.length === 0}>
        {(list) => (
          <Table
            caption={tr("گزارش تأخیر و ارسال", "Lateness and missing work")}
            head={[tr("تکلیف", "Assignment"), tr("کلاس و درس", "Class and subject"), tr("مهلت", "Due"), tr("ارسال", "Sent"), tr("با تأخیر", "Late"), tr("ارسال‌نشده پس از مهلت", "Missing after due"), tr("نمره‌داده", "Graded")]}
          >
            {list.map((r) => (
              <tr key={r.id}>
                <td className={td}>{r.title}</td>
                <td className={td}>{`${r.classroom_name} — ${r.subject_name}`}</td>
                <td className={td}>{formatJalaliDateTime(r.due_at)}</td>
                <td className={td}>{`${num(r.counts.submitted)} / ${num(r.counts.recipients)}`}</td>
                <td className={td}>{num(r.counts.late)}</td>
                <td className={td}>{num(r.counts.missing)}</td>
                <td className={td}>{num(r.counts.graded)}</td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </Section>
  );
}
