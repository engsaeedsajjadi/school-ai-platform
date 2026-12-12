"use client";

import { useCallback, useState, type FormEvent } from "react";

import { academics, type Classroom, type School } from "@/lib/api";
import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { transfers, type Transfer, type TransferStatus } from "@/lib/transfers";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { PersonPicker } from "./PersonPicker";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

export function statusLabel(s: TransferStatus): string {
  switch (s) {
    case "requested":
      return tr("در انتظار پاسخ", "Waiting");
    case "accepted":
      return tr("انجام شد", "Done");
    case "rejected":
      return tr("نپذیرفته", "Rejected");
    case "cancelled":
      return tr("پس گرفته شد", "Withdrawn");
  }
}

/**
 * Moving a student to another school of the organization, in two steps: the student's school
 * asks, the receiving school accepts or rejects. Shown to holders of students.transfer
 * (organization admins, school admins and principals, regional admins); the API checks each side.
 */
export function TransfersSection({
  tenantId,
  schools,
  mySchools,
  onMoved,
}: {
  tenantId: string;
  /** Every school of the organization: any of them may receive a student. */
  schools: School[];
  /** The schools where the caller may ask for a transfer. */
  mySchools: School[];
  /** Called after an accepted move, which changes the student's roles. */
  onMoved?: () => void;
}) {
  const fetchList = useCallback(() => transfers.list(tenantId), [tenantId]);
  const [list, reload] = useLoad(fetchList);
  return (
    <Card id="transfers" title={tr("جابه‌جایی‌های تحصیلی", "School transfers")}>
      <div className="flex flex-col gap-6">
        {mySchools.length > 0 && schools.length > 1 ? (
          <RequestForm tenantId={tenantId} schools={schools} mySchools={mySchools} done={() => void reload()} />
        ) : null}
        <Loading state={list}>
          {(rows) =>
            rows.length === 0 ? (
              <p className="text-sm text-text-muted">{tr("درخواستی ثبت نشده است.", "No transfers yet.")}</p>
            ) : (
              <Table
                caption={tr("درخواست‌های جابه‌جایی", "Transfer requests")}
                head={[tr("دانش‌آموز", "Student"), tr("از", "From"), tr("به", "To"), tr("وضعیت", "Status"), tr("کار", "Action")]}
              >
                {rows.map((t) => (
                  <TransferRow
                    key={t.id}
                    t={t}
                    tenantId={tenantId}
                    done={(moved) => {
                      void reload();
                      if (moved) onMoved?.();
                    }}
                  />
                ))}
              </Table>
            )
          }
        </Loading>
      </div>
    </Card>
  );
}

function RequestForm({
  tenantId,
  schools,
  mySchools,
  done,
}: {
  tenantId: string;
  schools: School[];
  mySchools: School[];
  done: () => void;
}) {
  const [from, setFrom] = useState(mySchools[0]?.id ?? "");
  const [student, setStudent] = useState("");
  const [to, setTo] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const targets = schools.filter((s) => s.id !== from);
  const ready = from && student && to && reason.trim().length >= 3;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setNotice(null);
    try {
      await transfers.request(tenantId, from, { student_user_id: student, to_school_id: to, reason: reason.trim() });
      setNotice({ tone: "success", text: tr("درخواست جابه‌جایی فرستاده شد.", "Transfer request sent.") });
      setStudent("");
      setReason("");
      done();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label={tr("درخواست جابه‌جایی", "Request a transfer")} className="flex flex-col gap-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Select
          id="transfer-from"
          label={tr("واحد مبدأ", "From school")}
          value={from}
          onChange={(e) => {
            setFrom(e.target.value);
            setStudent("");
            setTo("");
          }}
        >
          {mySchools.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        <Select id="transfer-to" label={tr("واحد مقصد", "To school")} value={to} onChange={(e) => setTo(e.target.value)}>
          <option value="">{tr("انتخاب کنید", "Choose")}</option>
          {targets.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
      </div>
      {from ? (
        <PersonPicker
          id="transfer-student"
          label={tr("فرد منتقل‌شونده", "Student to move")}
          tenantId={tenantId}
          role="student"
          schoolId={from}
          value={student}
          onChange={setStudent}
        />
      ) : null}
      <Field
        id="transfer-reason"
        label={tr("علت انتقال", "Reason")}
        value={reason}
        maxLength={1000}
        onChange={(e) => setReason(e.target.value)}
        hint={tr("واحد مقصد این متن را می‌بیند.", "The receiving school sees this text.")}
      />
      <div>
        <Button type="submit" busy={busy} disabled={!ready}>
          {tr("فرستادن درخواست جابه‌جایی", "Send transfer request")}
        </Button>
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </form>
  );
}

function TransferRow({ t, tenantId, done }: { t: Transfer; tenantId: string; done: (moved: boolean) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <tr>
        <td className={td}>{t.student_name}</td>
        <td className={td}>{t.from_school_name}</td>
        <td className={td}>{t.to_school_name}</td>
        <td className={td}>
          <Badge tone={t.status === "accepted" ? "success" : t.status === "rejected" ? "danger" : "neutral"}>{statusLabel(t.status)}</Badge>
        </td>
        <td className={td}>
          {t.can_decide || t.can_cancel || t.status !== "requested" ? (
            <Button type="button" variant="ghost" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
              {open ? tr("بستن", "Close") : tr("جزئیات", "Details")}
            </Button>
          ) : null}
        </td>
      </tr>
      {open ? (
        <tr>
          <td className={td} colSpan={5}>
            <Details t={t} tenantId={tenantId} done={done} />
          </td>
        </tr>
      ) : null}
    </>
  );
}

function Details({ t, tenantId, done }: { t: Transfer; tenantId: string; done: (moved: boolean) => void }) {
  const [note, setNote] = useState("");
  const [classroom, setClassroom] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const fetchClasses = useCallback(
    () => (t.can_decide ? academics.listClassrooms(tenantId, t.to_school_id) : Promise.resolve([] as Classroom[])),
    [t.can_decide, tenantId, t.to_school_id],
  );
  const [classes] = useLoad(fetchClasses);

  async function run(work: () => Promise<Transfer>, ok: string) {
    setBusy(true);
    setNotice(null);
    try {
      const after = await work();
      setNotice({ tone: "success", text: ok });
      done(after.status === "accepted");
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <dl className="grid gap-1 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-text-muted">{tr("علت", "Reason")}</dt>
          <dd>{t.reason}</dd>
        </div>
        <div>
          <dt className="text-text-muted">{tr("درخواست‌دهنده", "Asked by")}</dt>
          <dd>
            {t.requested_by_name ?? "—"} · {formatJalaliDateTime(t.created_at)}
          </dd>
        </div>
        {t.decided_at ? (
          <div>
            <dt className="text-text-muted">{tr("پاسخ", "Answer")}</dt>
            <dd>
              {t.decided_by_name ?? "—"} · {formatJalaliDateTime(t.decided_at)}
              {t.decision_note ? ` · ${t.decision_note}` : ""}
            </dd>
          </div>
        ) : null}
        {t.status === "accepted" ? (
          <div>
            <dt className="text-text-muted">{tr("کلاس‌های پایان‌یافته در مبدأ", "Classes ended at the old school")}</dt>
            <dd>{t.ended_enrollments ?? 0}</dd>
          </div>
        ) : null}
      </dl>
      {t.can_decide ? (
        <div className="flex flex-col gap-3">
          <Select id={`transfer-class-${t.id}`} label={tr("گروه تحصیلی در مقصد", "Class at the new school")} value={classroom} onChange={(e) => setClassroom(e.target.value)}>
            <option value="">{tr("بعداً تعیین می‌شود", "Decide later")}</option>
            {classes.kind === "ok"
              ? classes.data
                  .filter((c) => c.status === "active")
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))
              : null}
          </Select>
          <Field id={`transfer-note-${t.id}`} label={tr("یادداشت تصمیم", "Decision note")} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} hint={tr("برای نپذیرفتن لازم است.", "Required to reject.")} />
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              busy={busy}
              onClick={() =>
                void run(
                  () => transfers.accept(tenantId, t.id, { classroom_id: classroom || null, note: note.trim() || null }),
                  tr("جابه‌جایی انجام شد.", "Transfer done."),
                )
              }
            >
              {tr("قبول جابه‌جایی", "Accept transfer")}
            </Button>
            <Button
              type="button"
              variant="ghost"
              busy={busy}
              disabled={!note.trim()}
              onClick={() => void run(() => transfers.reject(tenantId, t.id, note.trim()), tr("درخواست نپذیرفته شد.", "Transfer rejected."))}
            >
              {tr("نپذیرفتن جابه‌جایی", "Reject transfer")}
            </Button>
          </div>
        </div>
      ) : null}
      {t.can_cancel ? (
        <div>
          <Button type="button" variant="ghost" busy={busy} onClick={() => void run(() => transfers.cancel(tenantId, t.id), tr("درخواست پس گرفته شد.", "Request withdrawn."))}>
            {tr("انصراف از درخواست جابه‌جایی", "Withdraw transfer request")}
          </Button>
        </div>
      ) : null}
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </div>
  );
}
