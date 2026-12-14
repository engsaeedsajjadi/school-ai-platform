"use client";

import { useCallback, useState, type FormEvent } from "react";

import { JalaliDateTimeField } from "@/components/JalaliDate";
import { useAuth } from "@/components/AuthProvider";
import { academics, type Classroom, type GradeLevel, type School, type TeacherAssignment } from "@/lib/api";
import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { activeLocale, tr } from "@/lib/i18n";
import { audienceLabels, broadcastStatusLabels } from "@/lib/messages";
import { notify, type Audience, type Broadcast } from "@/lib/notify";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

const num = (n: number) => (activeLocale() === "fa" ? toPersianDigits(n) : String(n));
const area =
  "min-h-24 w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 py-2 text-base text-text aria-[invalid=true]:border-danger";

/**
 * Messages from the school or a teacher to a group: each recipient gets it in the inbox and on
 * the channels their settings allow. Teachers write to their own classes; academic admins to
 * a grade, a class or the whole school, and may include staff.
 */
export function BroadcastsSection({ tenantId, schools, canManage }: { tenantId: string; schools: School[]; canManage: boolean }) {
  const [schoolId, setSchoolId] = useState(schools[0]?.id ?? "");
  const school = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card id="broadcasts" title={tr("پیام به کلاس‌ها و مدرسه", "Messages to classes and the school")}>
      {!school ? (
        <p className="text-sm text-text-muted">{tr("هنوز مدرسه‌ای ثبت نشده است.", "No school yet.")}</p>
      ) : (
        <div className="flex flex-col gap-4">
          {schools.length > 1 ? (
            <div className="max-w-xs">
              <Select id="bc-school" label={tr("مدرسه", "School")} value={school.id} onChange={(e) => setSchoolId(e.target.value)}>
                {schools.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </Select>
            </div>
          ) : null}
          <SchoolBroadcasts key={school.id} tenantId={tenantId} schoolId={school.id} canManage={canManage} />
        </div>
      )}
    </Card>
  );
}

type Draft = {
  audience: Audience;
  target: string;
  title: string;
  body: string;
  students: boolean;
  guardians: boolean;
  teachers: boolean;
  urgent: boolean;
  later: string;
};

function SchoolBroadcasts({ tenantId, schoolId, canManage }: { tenantId: string; schoolId: string; canManage: boolean }) {
  const { user } = useAuth();
  const [list, reload] = useLoad<Broadcast[]>(useCallback(() => notify.broadcasts(tenantId, schoolId), [tenantId, schoolId]));
  const [teaching] = useLoad<TeacherAssignment[]>(useCallback(() => academics.listAssignments(tenantId, schoolId), [tenantId, schoolId]));
  const [grades] = useLoad<GradeLevel[]>(
    useCallback(() => (canManage ? academics.listGradeLevels(tenantId, schoolId) : Promise.resolve([])), [tenantId, schoolId, canManage]),
  );
  const [classes] = useLoad<Classroom[]>(
    useCallback(() => (canManage ? academics.listClassrooms(tenantId, schoolId) : Promise.resolve([])), [tenantId, schoolId, canManage]),
  );
  const mine = (teaching.kind === "ok" ? teaching.data : []).filter((t) => t.teacher_user_id === user?.id);
  const audiences: Audience[] = canManage ? ["school", "grade_level", "classroom", "teacher_assignment"] : ["teacher_assignment"];
  const empty: Draft = {
    audience: audiences[0]!,
    target: "",
    title: "",
    body: "",
    students: true,
    guardians: false,
    teachers: false,
    urgent: false,
    later: "",
  };
  const [d, setD] = useState<Draft>(empty);
  const [errors, setErrors] = useState<Partial<Record<keyof Draft, string>>>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<Draft>) => setD((x) => ({ ...x, ...patch }));
  const targets: { id: string; name: string }[] =
    d.audience === "grade_level"
      ? grades.kind === "ok"
        ? grades.data.map((g) => ({ id: g.id, name: g.name }))
        : []
      : d.audience === "classroom"
        ? classes.kind === "ok"
          ? classes.data.map((c) => ({ id: c.id, name: c.name }))
          : []
        : d.audience === "teacher_assignment"
          ? (canManage && teaching.kind === "ok" ? teaching.data : mine).map((t) => ({ id: t.id, name: `${t.classroom_name} · ${t.subject_name}` }))
          : [];
  const target = d.audience === "school" ? "" : d.target || targets[0]?.id || "";

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errs: typeof errors = {};
    if (!d.title.trim()) errs.title = tr("عنوان را بنویسید.", "Enter a title.");
    if (!d.body.trim()) errs.body = tr("متن پیام را بنویسید.", "Write the message.");
    if (d.audience !== "school" && !target) errs.target = tr("گیرنده را انتخاب کنید.", "Choose who gets it.");
    if (!d.students && !d.guardians && !d.teachers) errs.students = tr("دست‌کم یک گروه گیرنده را انتخاب کنید.", "Choose at least one group.");
    let scheduled: string | null = null;
    if (d.later) {
      const when = new Date(d.later);
      if (Number.isNaN(when.getTime()) || when.getTime() < Date.now()) errs.later = tr("زمانی در آینده انتخاب کنید.", "Choose a time in the future.");
      else scheduled = when.toISOString();
    }
    setErrors(errs);
    if (Object.keys(errs).length > 0) return;
    setBusy(true);
    setNotice(null);
    try {
      const b = await notify.createBroadcast(tenantId, schoolId, {
        audience: d.audience,
        target_id: d.audience === "school" ? null : target,
        title: d.title.trim(),
        body: d.body.trim(),
        to_students: d.students,
        to_guardians: d.guardians,
        to_teachers: d.teachers,
        urgent: d.urgent,
        scheduled_at: scheduled,
      });
      setNotice({
        tone: "success",
        text:
          b.status === "sent"
            ? tr(`پیام برای ${num(b.recipient_count)} نفر فرستاده شد.`, `Message sent to ${b.recipient_count} people.`)
            : tr(`پیام برای ${formatJalaliDateTime(b.scheduled_at)} زمان‌بندی شد.`, `Message scheduled for ${formatJalaliDateTime(b.scheduled_at)}.`),
      });
      setD({ ...empty, audience: d.audience, target: d.target });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function cancel(id: string) {
    setBusy(true);
    setNotice(null);
    try {
      await notify.cancelBroadcast(tenantId, schoolId, id);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  if (!canManage && teaching.kind === "ok" && mine.length === 0) {
    return <p className="text-sm text-text-muted">{tr("کلاسی ندارید که به آن پیام بدهید.", "You have no classes to write to.")}</p>;
  }

  return (
    <>
      <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-3" noValidate aria-label={tr("پیام تازه", "New message")}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Select id="bc-audience" label={tr("گیرندگان", "Audience")} value={d.audience} onChange={(e) => set({ audience: e.target.value as Audience, target: "" })}>
            {audiences.map((a) => (
              <option key={a} value={a}>
                {audienceLabels[a]}
              </option>
            ))}
          </Select>
          {d.audience !== "school" ? (
            <Select id="bc-target" label={tr("کدام", "Which")} value={target} error={errors.target} onChange={(e) => set({ target: e.target.value })}>
              {targets.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </Select>
          ) : null}
        </div>
        <fieldset className="flex flex-wrap gap-3 text-sm">
          <legend className="mb-1 text-sm font-medium">{tr("فرستادن به", "Send to")}</legend>
          <label className="flex min-h-11 items-center gap-2">
            <input type="checkbox" checked={d.students} onChange={(e) => set({ students: e.target.checked })} />
            {tr("دانش‌آموزان", "Students")}
          </label>
          <label className="flex min-h-11 items-center gap-2">
            <input type="checkbox" checked={d.guardians} onChange={(e) => set({ guardians: e.target.checked })} />
            {tr("اولیای تأییدشده", "Verified guardians")}
          </label>
          {canManage ? (
            <label className="flex min-h-11 items-center gap-2">
              <input type="checkbox" checked={d.teachers} onChange={(e) => set({ teachers: e.target.checked })} />
              {tr("معلمان", "Teachers")}
            </label>
          ) : null}
          {errors.students ? <p className="w-full text-xs text-danger">{errors.students}</p> : null}
        </fieldset>
        <Field id="bc-title" label={tr("عنوان", "Title")} value={d.title} maxLength={200} error={errors.title} onChange={(e) => set({ title: e.target.value })} />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="bc-body" className="text-sm font-medium">
            {tr("متن پیام", "Message")}
          </label>
          <textarea
            id="bc-body"
            className={area}
            value={d.body}
            maxLength={2000}
            aria-invalid={errors.body ? true : undefined}
            aria-describedby={errors.body ? "bc-body-error" : undefined}
            onChange={(e) => set({ body: e.target.value })}
          />
          {errors.body ? (
            <p id="bc-body-error" className="text-xs text-danger">
              {errors.body}
            </p>
          ) : null}
        </div>
        <div className="grid gap-3 sm:grid-cols-2 sm:items-end">
          <JalaliDateTimeField
            id="bc-later"
            
            label={tr("زمان ارسال (خالی: همین حالا)", "Send at (empty: now)")}
            value={d.later}
            error={errors.later}
            onChange={(v) => set({ later: v })} />
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" checked={d.urgent} onChange={(e) => set({ urgent: e.target.checked })} />
            {tr("فوری (در ساعات سکوت هم ارسال شود)", "Urgent (send even in quiet hours)")}
          </label>
        </div>
        {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
        <div>
          <Button type="submit" busy={busy}>
            {tr("ارسال پیام", "Send message")}
          </Button>
        </div>
      </form>
      <Loading state={list} empty={(x) => x.length === 0}>
        {(rows) => (
          <Table
            caption={tr("پیام‌های فرستاده‌شده", "Messages sent")}
            head={[tr("عنوان", "Title"), tr("گیرندگان", "Audience"), tr("زمان", "When"), tr("وضعیت", "Status"), tr("تعداد", "Recipients"), ""]}
          >
            {rows.map((b) => (
              <tr key={b.id}>
                <td className={td}>{b.title}</td>
                <td className={td}>{audienceLabels[b.audience]}</td>
                <td className={td}>{formatJalaliDateTime(b.sent_at ?? b.scheduled_at)}</td>
                <td className={td}>
                  <Badge tone={b.status === "sent" ? "success" : b.status === "cancelled" ? "danger" : "neutral"}>{broadcastStatusLabels[b.status]}</Badge>
                </td>
                <td className={td}>{b.status === "sent" ? num(b.recipient_count) : "—"}</td>
                <td className={td}>
                  {b.status === "scheduled" && (canManage || b.sender_user_id === user?.id) ? (
                    <Button variant="ghost" onClick={() => void cancel(b.id)} disabled={busy}>
                      {tr("لغو", "Cancel")}
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </>
  );
}
