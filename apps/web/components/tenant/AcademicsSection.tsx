"use client";

import { useCallback, useState, type FormEvent } from "react";

import {
  academics,
  type AcademicYear,
  type GradeLevel,
  type School,
  type StudyField,
  type Subject,
  type Term,
} from "@/lib/api";
import { formatJalaliDay, toPersianDigits } from "@/lib/date";
import { yearStatusLabels } from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { ClassesPanel } from "./ClassesPanel";
import { CODE_RE, parseWholeNumber, validateDated, type DatedForm, type Errors } from "./forms";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

export type AcademicPermissions = {
  manage: boolean;
  enroll: boolean;
  assign: boolean;
};

/** Academic structure of one school at a time: years, terms, grades, fields, subjects, classes. */
export function AcademicsSection({
  tenantId,
  schools,
  perms,
  membersVersion = 0,
}: {
  tenantId: string;
  schools: School[];
  perms: AcademicPermissions;
  membersVersion?: number;
}) {
  const [schoolId, setSchoolId] = useState<string>("");
  const selected = schools.find((s) => s.id === schoolId) ?? schools[0];

  return (
    <Card title="ساختار آموزشی">
      {schools.length === 0 ? (
        <p className="text-sm text-text-muted">هنوز مدرسه‌ای در دسترس شما نیست.</p>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="max-w-sm">
            <Select
              id="academics-school"
              label="مدرسه"
              value={selected?.id ?? ""}
              onChange={(e) => setSchoolId(e.target.value)}
            >
              {schools.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </div>
          {selected ? <SchoolAcademics key={selected.id} tenantId={tenantId} school={selected} perms={perms} membersVersion={membersVersion} /> : null}
        </div>
      )}
    </Card>
  );
}

function SchoolAcademics({
  tenantId,
  school,
  perms,
  membersVersion,
}: {
  tenantId: string;
  school: School;
  perms: AcademicPermissions;
  membersVersion: number;
}) {
  const sid = school.id;
  const [years, reloadYears] = useLoad<AcademicYear[]>(
    useCallback(() => academics.listYears(tenantId, sid), [tenantId, sid]),
  );
  const [grades, reloadGrades] = useLoad<GradeLevel[]>(
    useCallback(() => academics.listGradeLevels(tenantId, sid), [tenantId, sid]),
  );
  const [fields, reloadFields] = useLoad<StudyField[]>(
    useCallback(() => academics.listFields(tenantId, sid), [tenantId, sid]),
  );
  const [subjects, reloadSubjects] = useLoad<Subject[]>(
    useCallback(() => academics.listSubjects(tenantId, sid), [tenantId, sid]),
  );
  const ok = <T,>(l: { kind: string; data?: T }) => (l.kind === "ok" ? (l.data as T) : undefined);

  return (
    <>
      <YearsPanel tenantId={tenantId} schoolId={sid} years={years} reload={reloadYears} canManage={perms.manage} />
      <div className="grid gap-6 lg:grid-cols-3">
        <GradesPanel tenantId={tenantId} schoolId={sid} grades={grades} reload={reloadGrades} canManage={perms.manage} />
        <FieldsPanel tenantId={tenantId} schoolId={sid} fields={fields} reload={reloadFields} canManage={perms.manage} />
        <SubjectsPanel
          tenantId={tenantId}
          schoolId={sid}
          subjects={subjects}
          grades={ok<GradeLevel[]>(grades) ?? []}
          reload={reloadSubjects}
          canManage={perms.manage}
        />
      </div>
      <ClassesPanel
        tenantId={tenantId}
        schoolId={sid}
        years={ok<AcademicYear[]>(years) ?? []}
        grades={ok<GradeLevel[]>(grades) ?? []}
        fields={ok<StudyField[]>(fields) ?? []}
        subjects={ok<Subject[]>(subjects) ?? []}
        perms={perms}
        membersVersion={membersVersion}
      />
    </>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-3">
      <h3 className="text-base font-bold">{title}</h3>
      {children}
    </section>
  );
}

/** Shared submit handling: busy flag, notice, and reload after success. */
function useSubmit() {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  async function run(action: () => Promise<string>) {
    setBusy(true);
    setNotice(null);
    try {
      setNotice({ tone: "success", text: await action() });
      return true;
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { busy, notice, run };
}

// --- Years and terms ------------------------------------------------------------------------

const emptyDated: DatedForm = { name: "", starts_on: "", ends_on: "" };

function DatedFields({
  prefix,
  form,
  setForm,
  errors,
  nameLabel,
}: {
  prefix: string;
  form: DatedForm;
  setForm: (f: DatedForm) => void;
  errors: Errors<DatedForm>;
  nameLabel: string;
}) {
  return (
    <>
      <Field id={`${prefix}-name`} label={nameLabel} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} error={errors.name} />
      <Field
        id={`${prefix}-start`}
        label="تاریخ شروع (شمسی)"
        placeholder="۱۴۰۵/۰۷/۰۱"
        dir="ltr"
        inputMode="numeric"
        value={form.starts_on}
        onChange={(e) => setForm({ ...form, starts_on: e.target.value })}
        error={errors.starts_on}
      />
      <Field
        id={`${prefix}-end`}
        label="تاریخ پایان (شمسی)"
        placeholder="۱۴۰۶/۰۳/۳۱"
        dir="ltr"
        inputMode="numeric"
        value={form.ends_on}
        onChange={(e) => setForm({ ...form, ends_on: e.target.value })}
        error={errors.ends_on}
      />
    </>
  );
}

function YearsPanel({
  tenantId,
  schoolId,
  years,
  reload,
  canManage,
}: {
  tenantId: string;
  schoolId: string;
  years: ReturnType<typeof useLoad<AcademicYear[]>>[0];
  reload: () => Promise<void>;
  canManage: boolean;
}) {
  const [form, setForm] = useState<DatedForm>(emptyDated);
  const [errors, setErrors] = useState<Errors<DatedForm>>({});
  const [openYear, setOpenYear] = useState<string | null>(null);
  const { busy, notice, run } = useSubmit();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const { errors: v, value } = validateDated(form);
    setErrors(v);
    if (!value) return;
    const done = await run(async () => {
      const y = await academics.createYear(tenantId, schoolId, value);
      return `سال تحصیلی «${y.name}» ساخته شد.`;
    });
    if (done) {
      setForm(emptyDated);
      await reload();
    }
  }

  async function activate(y: AcademicYear) {
    if (await run(async () => (await academics.activateYear(tenantId, schoolId, y.id), `«${y.name}» سال فعال شد.`)))
      await reload();
  }

  return (
    <Section title="سال‌های تحصیلی">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={years} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption="سال‌های تحصیلی" head={["نام", "شروع", "پایان", "وضعیت", "اقدام"]}>
            {list.map((y) => (
              <tr key={y.id}>
                <td className={td}>{y.name}</td>
                <td className={td}>{formatJalaliDay(y.starts_on)}</td>
                <td className={td}>{formatJalaliDay(y.ends_on)}</td>
                <td className={td}>
                  <Badge tone={y.status === "active" ? "success" : "neutral"}>{yearStatusLabels[y.status]}</Badge>
                </td>
                <td className={`${td} flex gap-2`}>
                  <Button variant="ghost" onClick={() => setOpenYear(openYear === y.id ? null : y.id)} aria-expanded={openYear === y.id}>
                    نیمسال‌ها
                  </Button>
                  {canManage && y.status === "planned" ? (
                    <Button variant="ghost" busy={busy} onClick={() => void activate(y)} aria-label={`فعال‌سازی ${y.name}`}>
                      فعال‌سازی
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {openYear ? <TermsPanel key={openYear} tenantId={tenantId} schoolId={schoolId} yearId={openYear} canManage={canManage} /> : null}
      {canManage ? (
        <form onSubmit={submit} noValidate aria-label="افزودن سال تحصیلی" className="grid gap-4 sm:grid-cols-3">
          <DatedFields prefix="year" form={form} setForm={setForm} errors={errors} nameLabel="نام سال تحصیلی" />
          <div className="sm:col-span-3">
            <Button type="submit" busy={busy}>
              افزودن سال تحصیلی
            </Button>
          </div>
        </form>
      ) : null}
      {canManage ? (
        <p className="text-xs text-text-muted">
          با فعال‌کردن یک سال، سال فعال قبلی بایگانی می‌شود. هر مدرسه فقط یک سال فعال دارد.
        </p>
      ) : null}
    </Section>
  );
}

function TermsPanel({ tenantId, schoolId, yearId, canManage }: { tenantId: string; schoolId: string; yearId: string; canManage: boolean }) {
  const [terms, reload] = useLoad<Term[]>(
    useCallback(() => academics.listTerms(tenantId, schoolId, yearId), [tenantId, schoolId, yearId]),
  );
  const [form, setForm] = useState<DatedForm>(emptyDated);
  const [errors, setErrors] = useState<Errors<DatedForm>>({});
  const { busy, notice, run } = useSubmit();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const { errors: v, value } = validateDated(form);
    setErrors(v);
    if (!value) return;
    if (await run(async () => `نیمسال «${(await academics.createTerm(tenantId, schoolId, yearId, value)).name}» ثبت شد.`)) {
      setForm(emptyDated);
      await reload();
    }
  }

  return (
    <div className="rounded-[var(--radius-md)] border border-border p-3">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={terms} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption="نیمسال‌ها" head={["نیمسال", "شروع", "پایان"]}>
            {list.map((t) => (
              <tr key={t.id}>
                <td className={td}>{t.name}</td>
                <td className={td}>{formatJalaliDay(t.starts_on)}</td>
                <td className={td}>{formatJalaliDay(t.ends_on)}</td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {canManage ? (
        <form onSubmit={submit} noValidate aria-label="افزودن نیمسال" className="mt-3 grid gap-4 sm:grid-cols-3">
          <DatedFields prefix="term" form={form} setForm={setForm} errors={errors} nameLabel="نام نیمسال" />
          <div className="sm:col-span-3">
            <Button type="submit" busy={busy}>
              افزودن نیمسال
            </Button>
          </div>
        </form>
      ) : null}
    </div>
  );
}

// --- Grades, fields, subjects ---------------------------------------------------------------

function GradesPanel({
  tenantId,
  schoolId,
  grades,
  reload,
  canManage,
}: {
  tenantId: string;
  schoolId: string;
  grades: ReturnType<typeof useLoad<GradeLevel[]>>[0];
  reload: () => Promise<void>;
  canManage: boolean;
}) {
  const [name, setName] = useState("");
  const [level, setLevel] = useState("");
  const [errors, setErrors] = useState<{ name?: string; level?: string }>({});
  const { busy, notice, run } = useSubmit();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const n = parseWholeNumber(level);
    const v: typeof errors = {};
    if (!name.trim()) v.name = "نام پایه را وارد کنید.";
    if (n === null || n < 1 || n > 12) v.level = "عدد پایه بین ۱ تا ۱۲ باشد.";
    setErrors(v);
    if (Object.keys(v).length || n === null) return;
    if (await run(async () => `پایه «${(await academics.createGradeLevel(tenantId, schoolId, { name: name.trim(), level: n })).name}» ثبت شد.`)) {
      setName("");
      setLevel("");
      await reload();
    }
  }

  return (
    <Section title="پایه‌ها">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={grades} empty={(d) => d.length === 0}>
        {(list) => (
          <ul className="flex flex-wrap gap-2 text-sm">
            {list.map((g) => (
              <li key={g.id}>
                <Badge>
                  {g.name} ({toPersianDigits(g.level)})
                </Badge>
              </li>
            ))}
          </ul>
        )}
      </Loading>
      {canManage ? (
        <form onSubmit={submit} noValidate aria-label="افزودن پایه" className="grid gap-3">
          <Field id="grade-name" label="نام پایه" value={name} onChange={(e) => setName(e.target.value)} error={errors.name} />
          <Field id="grade-level" label="عدد پایه (۱ تا ۱۲)" inputMode="numeric" dir="ltr" value={level} onChange={(e) => setLevel(e.target.value)} error={errors.level} />
          <Button type="submit" busy={busy}>
            افزودن پایه
          </Button>
        </form>
      ) : null}
    </Section>
  );
}

function FieldsPanel({
  tenantId,
  schoolId,
  fields,
  reload,
  canManage,
}: {
  tenantId: string;
  schoolId: string;
  fields: ReturnType<typeof useLoad<StudyField[]>>[0];
  reload: () => Promise<void>;
  canManage: boolean;
}) {
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [errors, setErrors] = useState<{ name?: string; code?: string }>({});
  const { busy, notice, run } = useSubmit();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v: typeof errors = {};
    if (!name.trim()) v.name = "نام رشته را وارد کنید.";
    if (!CODE_RE.test(code)) v.code = "فقط حروف کوچک لاتین، عدد و خط تیره.";
    setErrors(v);
    if (Object.keys(v).length) return;
    if (await run(async () => `رشته «${(await academics.createField(tenantId, schoolId, { name: name.trim(), code })).name}» ثبت شد.`)) {
      setName("");
      setCode("");
      await reload();
    }
  }

  return (
    <Section title="رشته‌ها">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={fields} empty={(d) => d.length === 0}>
        {(list) => (
          <ul className="flex flex-wrap gap-2 text-sm">
            {list.map((f) => (
              <li key={f.id}>
                <Badge>{f.name}</Badge>
              </li>
            ))}
          </ul>
        )}
      </Loading>
      {canManage ? (
        <form onSubmit={submit} noValidate aria-label="افزودن رشته" className="grid gap-3">
          <Field id="field-name" label="نام رشته" value={name} onChange={(e) => setName(e.target.value)} error={errors.name} />
          <Field id="field-code" label="شناسه رشته (لاتین)" dir="ltr" value={code} onChange={(e) => setCode(e.target.value)} error={errors.code} />
          <Button type="submit" busy={busy}>
            افزودن رشته
          </Button>
        </form>
      ) : null}
    </Section>
  );
}

function SubjectsPanel({
  tenantId,
  schoolId,
  subjects,
  grades,
  reload,
  canManage,
}: {
  tenantId: string;
  schoolId: string;
  subjects: ReturnType<typeof useLoad<Subject[]>>[0];
  grades: GradeLevel[];
  reload: () => Promise<void>;
  canManage: boolean;
}) {
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [gradeId, setGradeId] = useState("");
  const [errors, setErrors] = useState<{ name?: string; code?: string }>({});
  const { busy, notice, run } = useSubmit();
  const gradeName = (id: string | null) => grades.find((g) => g.id === id)?.name;

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v: typeof errors = {};
    if (!name.trim()) v.name = "نام درس را وارد کنید.";
    if (!CODE_RE.test(code)) v.code = "فقط حروف کوچک لاتین، عدد و خط تیره.";
    setErrors(v);
    if (Object.keys(v).length) return;
    const input = { name: name.trim(), code, grade_level_id: gradeId || null };
    if (await run(async () => `درس «${(await academics.createSubject(tenantId, schoolId, input)).name}» ثبت شد.`)) {
      setName("");
      setCode("");
      await reload();
    }
  }

  return (
    <Section title="دروس">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={subjects} empty={(d) => d.length === 0}>
        {(list) => (
          <ul className="flex flex-wrap gap-2 text-sm">
            {list.map((s) => (
              <li key={s.id}>
                <Badge>
                  {s.name}
                  {gradeName(s.grade_level_id) ? ` · ${gradeName(s.grade_level_id)}` : ""}
                </Badge>
              </li>
            ))}
          </ul>
        )}
      </Loading>
      {canManage ? (
        <form onSubmit={submit} noValidate aria-label="افزودن درس" className="grid gap-3">
          <Field id="subject-name" label="نام درس" value={name} onChange={(e) => setName(e.target.value)} error={errors.name} />
          <Field id="subject-code" label="شناسه درس (لاتین)" dir="ltr" value={code} onChange={(e) => setCode(e.target.value)} error={errors.code} />
          <Select id="subject-grade" label="پایه (اختیاری)" value={gradeId} onChange={(e) => setGradeId(e.target.value)}>
            <option value="">همه پایه‌ها</option>
            {grades.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </Select>
          <Button type="submit" busy={busy}>
            افزودن درس
          </Button>
        </form>
      ) : null}
    </Section>
  );
}

export { Section, useSubmit };
