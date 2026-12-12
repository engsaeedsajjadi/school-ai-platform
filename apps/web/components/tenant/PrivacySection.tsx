"use client";

import { useCallback, useState, type FormEvent } from "react";

import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { roleLabels, tenantRoles } from "@/lib/messages";
import { changedRows, privacy, type Erasure, type ErasureStatus, type PrivacyPolicy } from "@/lib/privacy";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { PersonPicker } from "./PersonPicker";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

export function erasureStatusLabel(s: ErasureStatus): string {
  switch (s) {
    case "scheduled":
      return tr("در انتظار اجرا", "Waiting to run");
    case "completed":
      return tr("انجام شد", "Done");
    case "cancelled":
      return tr("لغو شد", "Cancelled");
    case "failed":
      return tr("ناموفق", "Failed");
  }
}

const DATA_LABELS: Record<string, [string, string]> = {
  ai_conversations: ["گفتگوهای معلم هوشمند", "AI tutor conversations"],
  notifications: ["اعلان‌ها", "Notifications"],
  ended_sessions: ["نشست‌های بسته‌شده ورود", "Ended sign-in sessions"],
  password_reset_links: ["پیوندهای بازیابی رمز", "Password reset links"],
  grades: ["نمره‌ها", "Grades"],
  submissions: ["تکالیف تحویل‌شده", "Submissions"],
  attendance: ["حضور و غیاب", "Attendance"],
  exam_attempts: ["آزمون‌های داده‌شده", "Exam attempts"],
  enrollments: ["ثبت‌نام در کلاس‌ها", "Class enrolments"],
  consent_records: ["رضایت‌های ثبت‌شده", "Consent records"],
  safeguarding_records: ["سوابق حمایتی و مشاوره", "Safeguarding and counselling records"],
  audit_events: ["گزارش ممیزی", "Audit log"],
};
const dataLabel = (k: string) => (DATA_LABELS[k] ? tr(DATA_LABELS[k][0], DATA_LABELS[k][1]) : k);
// The owner is not in this list: the API refuses to erase an active owner.
const ROLES = tenantRoles;

/**
 * For organization owners and admins: what the server deletes on its own, and erasing one
 * member's personal data on request, after a grace period in which it can be cancelled.
 */
export function PrivacySection({ tenantId, onErased }: { tenantId: string; onErased?: () => void }) {
  const [policy] = useLoad<PrivacyPolicy>(useCallback(() => privacy.policy(tenantId), [tenantId]));
  const [list, reload] = useLoad<Erasure[]>(useCallback(() => privacy.list(tenantId), [tenantId]));
  return (
    <Card id="privacy" title={tr("پاک‌سازی اطلاعات فردی", "Personal data erasure")}>
      <div className="flex flex-col gap-6">
        <Loading state={policy}>{(p) => <Policy policy={p} />}</Loading>
        <EraseForm
          tenantId={tenantId}
          graceDays={policy.kind === "ok" ? policy.data.erasure_grace_days : null}
          done={() => {
            void reload();
            onErased?.();
          }}
        />
        <Loading state={list} empty={(rows) => rows.length === 0}>
          {(rows) => <Requests tenantId={tenantId} rows={rows} changed={() => void reload()} />}
        </Loading>
      </div>
    </Card>
  );
}

function Policy({ policy }: { policy: PrivacyPolicy }) {
  return (
    <section aria-label={tr("سیاست نگهداری", "Retention policy")} className="flex flex-col gap-2 text-sm">
      <p className="text-text-muted">
        {tr("سرور این داده‌ها را پس از زمان گفته‌شده خودکار پاک می‌کند:", "The server deletes these by itself after the time shown:")}
      </p>
      <ul className="list-disc ps-5">
        {policy.retention.map((r) => (
          <li key={r.data}>
            {dataLabel(r.data)}:{" "}
            {r.days > 0 ? tr(`${toPersianDigits(r.days)} روز`, `${r.days} days`) : tr("تا درخواست پاک‌سازی نگه داشته می‌شود", "kept until an erasure")}
          </li>
        ))}
      </ul>
      <p className="text-text-muted">
        {tr(
          "با پاک‌سازی یک شخص، داده‌های فردی او در این سازمان پاک و نقش‌هایش معلق می‌شود. سوابق آموزشی مدرسه بدون نام او می‌ماند: ",
          "Erasing a person removes their personal data in this organization and suspends their roles. The school's records stay, without their name: ",
        )}
        {policy.kept.map(dataLabel).join(tr("، ", ", "))}.
      </p>
    </section>
  );
}

function EraseForm({ tenantId, graceDays, done }: { tenantId: string; graceDays: number | null; done: () => void }) {
  const [role, setRole] = useState<string>("student");
  const [person, setPerson] = useState("");
  const [reason, setReason] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const [version, setVersion] = useState(0);
  const ready = person && reason.trim().length >= 3 && confirm.trim();

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setNotice(null);
    try {
      const r = await privacy.schedule(tenantId, { user_id: person, reason: reason.trim(), confirm_email: confirm.trim() });
      setNotice({
        tone: "success",
        text: tr(
          `پاک‌سازی ${r.display_name} برای ${formatJalaliDateTime(r.run_after)} زمان‌بندی شد و تا آن زمان قابل لغو است.`,
          `Erasure of ${r.display_name} is scheduled for ${formatJalaliDateTime(r.run_after)} and can be cancelled until then.`,
        ),
      });
      setPerson("");
      setReason("");
      setConfirm("");
      setVersion((v) => v + 1);
      done();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label={tr("درخواست پاک‌سازی", "Request an erasure")} className="flex flex-col gap-3">
      <div className="max-w-xs">
        <Select
          id="erase-role"
          label={tr("گروه کاربری", "Role")}
          value={role}
          onChange={(e) => {
            setRole(e.target.value);
            setPerson("");
          }}
        >
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {roleLabels[r]}
            </option>
          ))}
        </Select>
      </div>
      <PersonPicker id="erase-person" label={tr("شخص مورد نظر", "Person")} tenantId={tenantId} role={role} value={person} onChange={setPerson} version={version} />
      <Field id="erase-reason" label={tr("دلیل پاک‌سازی", "Reason")} value={reason} maxLength={1000} onChange={(e) => setReason(e.target.value)} hint={tr("در سابقه درخواست و گزارش ممیزی می‌ماند.", "Kept in the request history and the audit log.")} />
      <Field
        id="erase-confirm"
        label={tr("تأیید نشانی الکترونیکی", "Confirm the email address")}
        type="email"
        dir="ltr"
        autoComplete="off"
        value={confirm}
        onChange={(e) => setConfirm(e.target.value)}
        hint={tr("برای جلوگیری از اشتباه، نشانی ایمیل همین شخص را دوباره بنویسید.", "To avoid mistakes, type this person's email address again.")}
      />
      <p className="text-sm text-text-muted">
        {graceDays === null
          ? null
          : graceDays > 0
            ? tr(`اجرا ${toPersianDigits(graceDays)} روز بعد انجام می‌شود و تا آن زمان قابل لغو است. پس از اجرا برگشت‌پذیر نیست.`, `It runs ${graceDays} days later and can be cancelled until then. It cannot be undone once it has run.`)
            : tr("اجرا بی‌درنگ انجام می‌شود و برگشت‌پذیر نیست.", "It runs at once and cannot be undone.")}
      </p>
      <div>
        <Button type="submit" busy={busy} disabled={!ready}>
          {tr("زمان‌بندی پاک‌سازی", "Schedule the erasure")}
        </Button>
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </form>
  );
}

function Requests({ tenantId, rows, changed }: { tenantId: string; rows: Erasure[]; changed: () => void }) {
  const [notice, setNotice] = useState<Notice>(null);
  async function cancel(r: Erasure) {
    setNotice(null);
    try {
      await privacy.cancel(tenantId, r.id);
      changed();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    }
  }
  return (
    <div className="flex flex-col gap-2">
      <Table caption={tr("پاک‌سازی‌ها", "Erasures")} head={[tr("شخص", "Person"), tr("وضعیت", "Status"), tr("زمان اجرا", "Runs at"), tr("نتیجه", "Result"), tr("اقدام", "Action")]}>
        {rows.map((r) => (
          <tr key={r.id}>
            <td className={td}>{r.display_name}</td>
            <td className={td}>
              <Badge tone={r.status === "completed" ? "success" : r.status === "failed" ? "danger" : "neutral"}>{erasureStatusLabel(r.status)}</Badge>
            </td>
            <td className={td}>{formatJalaliDateTime(r.finished_at ?? r.run_after)}</td>
            <td className={td}>
              {r.status === "completed"
                ? tr(`${toPersianDigits(changedRows(r.report))} ردیف پاک یا بی‌نام شد`, `${changedRows(r.report)} rows removed or blanked`)
                : r.reason}
            </td>
            <td className={td}>
              {r.status === "scheduled" ? (
                <Button variant="ghost" onClick={() => void cancel(r)}>
                  {tr("انصراف از پاک‌سازی", "Cancel the erasure")}
                </Button>
              ) : null}
            </td>
          </tr>
        ))}
      </Table>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </div>
  );
}

