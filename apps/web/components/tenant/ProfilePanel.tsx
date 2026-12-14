"use client";

import { useCallback, useState, type FormEvent } from "react";

import { JalaliDateField } from "@/components/JalaliDate";
import { api, type PersonProfile } from "@/lib/api";
import { formatJalaliDay, jalaliInputValue, parseJalaliDate } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { roleLabels } from "@/lib/messages";

import { Alert, Button, Field } from "../ui";
import { errorText, Loading, useLoad, type Notice } from "./shared";

/** A person's school profile: read for staff in scope, editable by those who manage members. */
export function ProfilePanel({ tenantId, userId, onClose }: { tenantId: string; userId: string; onClose: () => void }) {
  const fetchProfile = useCallback(() => api.personProfile(tenantId, userId), [tenantId, userId]);
  const [state, reload] = useLoad<PersonProfile>(fetchProfile);
  return (
    <section aria-label={tr("پروفایل عضو", "Member profile")} className="mt-4 rounded-[var(--radius-md)] border border-border p-4">
      <Loading state={state}>
        {(p) => (
          <div className="flex flex-col gap-4 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-bold">{p.display_name}</h3>
              <Button variant="ghost" onClick={onClose}>
                {tr("بستن", "Close")}
              </Button>
            </div>
            <dl className="grid gap-2 sm:grid-cols-[8rem_1fr]">
              <dt className="text-text-muted">{tr("ایمیل", "Email")}</dt>
              <dd dir="ltr" className="text-start">{p.email}</dd>
              <dt className="text-text-muted">{tr("موبایل", "Mobile")}</dt>
              <dd dir="ltr" className="text-start">{p.phone ?? "—"}</dd>
              <dt className="text-text-muted">{tr("نقش‌ها", "Roles")}</dt>
              <dd>{p.roles.map((r) => roleLabels[r] ?? r).join(tr("، ", ", "))}</dd>
            </dl>
            {p.student ? <StudentForm tenantId={tenantId} profile={p} onSaved={reload} /> : null}
            {p.teacher ? <TeacherForm tenantId={tenantId} profile={p} onSaved={reload} /> : null}
          </div>
        )}
      </Loading>
    </section>
  );
}

function StudentForm({ tenantId, profile, onSaved }: { tenantId: string; profile: PersonProfile; onSaved: () => Promise<void> }) {
  const s = profile.student!;
  const [number, setNumber] = useState(s.student_number ?? "");
  const [birth, setBirth] = useState(s.birth_date ? jalaliInputValue(s.birth_date) : "");
  const [birthError, setBirthError] = useState<string | undefined>();
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  if (!profile.can_edit) {
    return (
      <p>
        {tr("شماره دانش‌آموزی:", "Student number:")} {s.student_number ?? "—"} · {tr("تاریخ تولد:", "Birth date:")}{" "}
        {s.birth_date ? formatJalaliDay(s.birth_date) : "—"}
      </p>
    );
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const iso = birth.trim() ? parseJalaliDate(birth) : null;
    if (birth.trim() && !iso) {
      setBirthError(tr("تاریخ را به شکل ۱۳۹۳/۰۱/۰۱ وارد کنید.", "Enter the date as 1393/01/01 (Jalali)."));
      return;
    }
    setBirthError(undefined);
    setBusy(true);
    setNotice(null);
    try {
      await api.saveStudentProfile(tenantId, profile.user_id, { student_number: number.trim() || null, birth_date: iso });
      setNotice({ tone: "success", text: tr("پروفایل دانش‌آموز ذخیره شد.", "Student profile saved.") });
      await onSaved();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label={tr("پروفایل دانش‌آموز", "Student profile")} className="grid gap-3 sm:grid-cols-2">
      {notice ? (
        <div className="sm:col-span-2">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
      <Field id="sp-number" label={tr("شماره دانش‌آموزی", "Student number")} value={number} onChange={(e) => setNumber(e.target.value)} />
      <JalaliDateField
        id="sp-birth"
        label={tr("تاریخ تولد (شمسی)", "Birth date (Jalali)")}
        placeholder={tr("۱۳۹۳/۰۱/۰۱", "1393/01/01")}
        value={birth}
        onChange={(v) => setBirth(v)}
        error={birthError}
      />
      <div className="sm:col-span-2">
        <Button type="submit" busy={busy}>
          {tr("ذخیره پروفایل دانش‌آموز", "Save student profile")}
        </Button>
      </div>
    </form>
  );
}

function TeacherForm({ tenantId, profile, onSaved }: { tenantId: string; profile: PersonProfile; onSaved: () => Promise<void> }) {
  const t = profile.teacher!;
  const [form, setForm] = useState({
    employee_number: t.employee_number ?? "",
    specialty: t.specialty ?? "",
    qualification: t.qualification ?? "",
  });
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  if (!profile.can_edit) {
    return (
      <p>
        {tr("کد پرسنلی:", "Employee number:")} {t.employee_number ?? "—"} · {tr("تخصص:", "Specialty:")} {t.specialty ?? "—"} ·{" "}
        {tr("مدرک:", "Qualification:")} {t.qualification ?? "—"}
      </p>
    );
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      await api.saveTeacherProfile(tenantId, profile.user_id, {
        employee_number: form.employee_number.trim() || null,
        specialty: form.specialty.trim() || null,
        qualification: form.qualification.trim() || null,
      });
      setNotice({ tone: "success", text: tr("پروفایل معلم ذخیره شد.", "Teacher profile saved.") });
      await onSaved();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label={tr("پروفایل معلم", "Teacher profile")} className="grid gap-3 sm:grid-cols-3">
      {notice ? (
        <div className="sm:col-span-3">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
      <Field id="tp-number" label={tr("کد پرسنلی", "Employee number")} value={form.employee_number} onChange={(e) => setForm({ ...form, employee_number: e.target.value })} />
      <Field id="tp-specialty" label={tr("تخصص", "Specialty")} value={form.specialty} onChange={(e) => setForm({ ...form, specialty: e.target.value })} />
      <Field id="tp-qualification" label={tr("مدرک تحصیلی", "Qualification")} value={form.qualification} onChange={(e) => setForm({ ...form, qualification: e.target.value })} />
      <div className="sm:col-span-3">
        <Button type="submit" busy={busy}>
          {tr("ذخیره پروفایل معلم", "Save teacher profile")}
        </Button>
      </div>
    </form>
  );
}
