"use client";

import { useCallback, useState, type FormEvent } from "react";

import { api, type PersonProfile } from "@/lib/api";
import { formatJalaliDay, jalaliInputValue, parseJalaliDate } from "@/lib/date";
import { roleLabels } from "@/lib/messages";

import { Alert, Button, Field } from "../ui";
import { errorText, Loading, useLoad, type Notice } from "./shared";

/** A person's school profile: read for staff in scope, editable by those who manage members. */
export function ProfilePanel({ tenantId, userId, onClose }: { tenantId: string; userId: string; onClose: () => void }) {
  const fetchProfile = useCallback(() => api.personProfile(tenantId, userId), [tenantId, userId]);
  const [state, reload] = useLoad<PersonProfile>(fetchProfile);
  return (
    <section aria-label="پروفایل عضو" className="mt-4 rounded-[var(--radius-md)] border border-border p-4">
      <Loading state={state}>
        {(p) => (
          <div className="flex flex-col gap-4 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-bold">{p.display_name}</h3>
              <Button variant="ghost" onClick={onClose}>
                بستن
              </Button>
            </div>
            <dl className="grid gap-2 sm:grid-cols-[8rem_1fr]">
              <dt className="text-text-muted">ایمیل</dt>
              <dd dir="ltr" className="text-start">{p.email}</dd>
              <dt className="text-text-muted">موبایل</dt>
              <dd dir="ltr" className="text-start">{p.phone ?? "—"}</dd>
              <dt className="text-text-muted">نقش‌ها</dt>
              <dd>{p.roles.map((r) => roleLabels[r] ?? r).join("، ")}</dd>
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
        شماره دانش‌آموزی: {s.student_number ?? "—"} · تاریخ تولد: {s.birth_date ? formatJalaliDay(s.birth_date) : "—"}
      </p>
    );
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const iso = birth.trim() ? parseJalaliDate(birth) : null;
    if (birth.trim() && !iso) {
      setBirthError("تاریخ را به شکل ۱۳۹۳/۰۱/۰۱ وارد کنید.");
      return;
    }
    setBirthError(undefined);
    setBusy(true);
    setNotice(null);
    try {
      await api.saveStudentProfile(tenantId, profile.user_id, { student_number: number.trim() || null, birth_date: iso });
      setNotice({ tone: "success", text: "پروفایل دانش‌آموز ذخیره شد." });
      await onSaved();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label="پروفایل دانش‌آموز" className="grid gap-3 sm:grid-cols-2">
      {notice ? (
        <div className="sm:col-span-2">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
      <Field id="sp-number" label="شماره دانش‌آموزی" value={number} onChange={(e) => setNumber(e.target.value)} />
      <Field
        id="sp-birth"
        label="تاریخ تولد (شمسی)"
        placeholder="۱۳۹۳/۰۱/۰۱"
        value={birth}
        onChange={(e) => setBirth(e.target.value)}
        error={birthError}
      />
      <div className="sm:col-span-2">
        <Button type="submit" busy={busy}>
          ذخیره پروفایل دانش‌آموز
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
        کد پرسنلی: {t.employee_number ?? "—"} · تخصص: {t.specialty ?? "—"} · مدرک: {t.qualification ?? "—"}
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
      setNotice({ tone: "success", text: "پروفایل معلم ذخیره شد." });
      await onSaved();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label="پروفایل معلم" className="grid gap-3 sm:grid-cols-3">
      {notice ? (
        <div className="sm:col-span-3">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
      <Field id="tp-number" label="کد پرسنلی" value={form.employee_number} onChange={(e) => setForm({ ...form, employee_number: e.target.value })} />
      <Field id="tp-specialty" label="تخصص" value={form.specialty} onChange={(e) => setForm({ ...form, specialty: e.target.value })} />
      <Field id="tp-qualification" label="مدرک تحصیلی" value={form.qualification} onChange={(e) => setForm({ ...form, qualification: e.target.value })} />
      <div className="sm:col-span-3">
        <Button type="submit" busy={busy}>
          ذخیره پروفایل معلم
        </Button>
      </div>
    </form>
  );
}
