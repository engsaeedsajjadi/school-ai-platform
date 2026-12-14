"use client";

import { useCallback, useState, type FormEvent } from "react";

import { JalaliDateField } from "@/components/JalaliDate";
import { academics, type Classroom, type Enrollment, type School } from "@/lib/api";
import { formatJalaliDate, formatJalaliDateTime, parseJalaliDate } from "@/lib/date";
import { tr } from "@/lib/i18n";
import {
  REPORT_CATEGORIES,
  REPORT_CONTEXTS,
  safeguarding,
  type CounselingNote,
  type MyReport,
  type Report,
  type ReportCategory,
  type ReportContext,
  type ReportStatus,
} from "@/lib/safeguarding";

import { Alert, Badge, Button, Card, Select } from "../ui";
import { errorText, Loading, useLoad, type Notice } from "./shared";

const area = "min-h-24 w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 py-2 text-base text-text";

const categoryLabel: Record<ReportCategory, () => string> = {
  bullying: () => tr("قلدری یا آزار هم‌کلاسی", "Bullying"),
  harassment: () => tr("مزاحمت یا رفتار توهین‌آمیز", "Harassment or abuse"),
  inappropriate_content: () => tr("محتوای نامناسب", "Inappropriate content"),
  unknown_contact: () => tr("تماس فرد ناشناس", "Contact from a stranger"),
  wellbeing_concern: () => tr("نگرانی درباره سلامت یا امنیت یک دانش‌آموز", "Concern for a student's wellbeing"),
  other: () => tr("موضوع دیگر", "Something else"),
};
const contextLabel: Record<ReportContext, () => string> = {
  live_class: () => tr("کلاس زنده", "Live class"),
  conversation: () => tr("پیام‌ها و گفتگوها", "Messages"),
  ai_tutor: () => tr("دستیار هوشمند", "AI tutor"),
  content: () => tr("محتوای آموزشی", "Learning content"),
  school: () => tr("در مدرسه", "At school"),
  other: () => tr("جای دیگر", "Elsewhere"),
};
const statusLabel: Record<ReportStatus, () => string> = {
  open: () => tr("ثبت شد، منتظر بررسی", "Filed, waiting for review"),
  in_review: () => tr("در حال بررسی", "Being looked at"),
  resolved: () => tr("رسیدگی شد", "Resolved"),
  dismissed: () => tr("بسته شد", "Closed"),
};
const statusTone = (s: ReportStatus) => (s === "resolved" ? "success" : s === "open" ? "danger" : "neutral");

function SchoolSelect({ id, schools, value, onChange }: { id: string; schools: School[]; value: string; onChange: (v: string) => void }) {
  if (schools.length < 2) return null;
  return (
    <div className="max-w-xs">
      <Select id={id} label={tr("مدرسه", "School")} value={value} onChange={(e) => onChange(e.target.value)}>
        {schools.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </Select>
    </div>
  );
}

/** Any member: tell the school about something that is not right, and follow what happens. */
export function SafetyReportSection({ tenantId, schools }: { tenantId: string; schools: School[] }) {
  const [schoolId, setSchoolId] = useState(schools[0]?.id ?? "");
  const [category, setCategory] = useState<ReportCategory>("bullying");
  const [context, setContext] = useState<ReportContext>("school");
  const [description, setDescription] = useState("");
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);
  const [mine, reload] = useLoad<MyReport[]>(useCallback(() => safeguarding.mine(tenantId), [tenantId]));
  const school = schools.find((s) => s.id === schoolId) ?? schools[0];

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!school) return;
    if (description.trim().length < 10) {
      setNotice({ tone: "danger", text: tr("چه اتفاقی افتاده را دست‌کم در یک جمله بنویسید.", "Describe what happened in at least one sentence.") });
      return;
    }
    setBusy(true);
    setNotice(null);
    try {
      await safeguarding.file(tenantId, { school_id: school.id, category, context, description: description.trim() });
      setDescription("");
      setNotice({
        tone: "success",
        text: tr(
          "گزارش به مسئولان مدرسه رسید. فقط آن‌ها و شما آن را می‌بینید.",
          "The school's staff have your report. Only they and you can see it.",
        ),
      });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card id="safety-report" title={tr("گزارش رفتار یا محتوای نامناسب", "Report something that is not right")}>
      {!school ? (
        <p className="text-sm text-text-muted">{tr("هنوز عضو مدرسه‌ای نیستید.", "You are not a member of a school yet.")}</p>
      ) : (
        <div className="flex flex-col gap-4">
          <p className="text-sm text-text-muted">
            {tr(
              "اگر کسی شما یا دانش‌آموز دیگری را آزار می‌دهد، محتوای نامناسبی دیدید یا فرد ناشناسی با شما تماس گرفته، اینجا بنویسید. در خطر فوری، با اورژانس تماس بگیرید.",
              "If someone is hurting you or another student, you saw something inappropriate, or a stranger contacted you, tell the school here. In an emergency, call emergency services.",
            )}
          </p>
          <form className="flex flex-col gap-3" onSubmit={(e) => void submit(e)} noValidate>
            <SchoolSelect id="sr-school" schools={schools} value={school.id} onChange={setSchoolId} />
            <div className="grid gap-3 sm:grid-cols-2">
              <Select id="sr-category" label={tr("موضوع", "What it is about")} value={category} onChange={(e) => setCategory(e.target.value as ReportCategory)}>
                {REPORT_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {categoryLabel[c]()}
                  </option>
                ))}
              </Select>
              <Select id="sr-context" label={tr("کجا", "Where")} value={context} onChange={(e) => setContext(e.target.value as ReportContext)}>
                {REPORT_CONTEXTS.map((c) => (
                  <option key={c} value={c}>
                    {contextLabel[c]()}
                  </option>
                ))}
              </Select>
            </div>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="sr-description" className="text-sm font-medium">
                {tr("چه اتفاقی افتاد؟", "What happened?")}
              </label>
              <textarea id="sr-description" className={area} value={description} maxLength={4000} onChange={(e) => setDescription(e.target.value)} />
            </div>
            {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
            <div>
              <Button type="submit" busy={busy}>
                {tr("ارسال گزارش", "Send report")}
              </Button>
            </div>
          </form>
          <Loading state={mine} empty={(d) => d.length === 0}>
            {(rows) => (
              <ul className="flex flex-col gap-2" aria-label={tr("گزارش‌های من", "My reports")}>
                {rows.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-border p-3 text-sm">
                    <span>{`${categoryLabel[r.category]()} · ${formatJalaliDateTime(r.created_at)}`}</span>
                    <Badge tone={statusTone(r.status)}>{statusLabel[r.status]()}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </Loading>
        </div>
      )}
    </Card>
  );
}

/** Safeguarding staff: the school's reports, and what was done about each. */
export function SafeguardingQueueSection({ tenantId, schools }: { tenantId: string; schools: School[] }) {
  const [schoolId, setSchoolId] = useState(schools[0]?.id ?? "");
  const [status, setStatus] = useState<ReportStatus | "">("open");
  const school = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card id="safeguarding" title={tr("گزارش‌های حفاظت از دانش‌آموزان", "Safeguarding reports")}>
      {!school ? null : (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap gap-3">
            <SchoolSelect id="sg-school" schools={schools} value={school.id} onChange={setSchoolId} />
            <div className="max-w-xs">
              <Select id="sg-status" label={tr("وضعیت", "Status")} value={status} onChange={(e) => setStatus(e.target.value as ReportStatus | "")}>
                <option value="">{tr("همه", "All")}</option>
                {(["open", "in_review", "resolved", "dismissed"] as const).map((s) => (
                  <option key={s} value={s}>
                    {statusLabel[s]()}
                  </option>
                ))}
              </Select>
            </div>
          </div>
          <Queue key={`${school.id}-${status}`} tenantId={tenantId} schoolId={school.id} status={status || null} />
        </div>
      )}
    </Card>
  );
}

function Queue({ tenantId, schoolId, status }: { tenantId: string; schoolId: string; status: ReportStatus | null }) {
  const [list, reload] = useLoad<Report[]>(useCallback(() => safeguarding.queue(tenantId, schoolId, status), [tenantId, schoolId, status]));
  const [resolution, setResolution] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function decide(r: Report, next: Exclude<ReportStatus, "open">) {
    const text = (resolution[r.id] ?? "").trim();
    if (next !== "in_review" && !text) {
      setNotice({ tone: "danger", text: tr("پیش از بستن، بنویسید چه کاری انجام شد.", "Say what was done before closing the report.") });
      return;
    }
    setBusy(r.id);
    setNotice(null);
    try {
      await safeguarding.decide(tenantId, schoolId, r.id, { status: next, resolution: text || null });
      setNotice({ tone: "success", text: tr("وضعیت گزارش ثبت شد.", "The report was updated.") });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={list} empty={(d) => d.length === 0}>
        {(rows) => (
          <ul className="flex flex-col gap-3">
            {rows.map((r) => {
              const closed = r.status === "resolved" || r.status === "dismissed";
              return (
                <li key={r.id} className="flex flex-col gap-2 rounded-[var(--radius-md)] border border-border p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold">{`${categoryLabel[r.category]()} · ${contextLabel[r.context]()}`}</span>
                    <Badge tone={statusTone(r.status)}>{statusLabel[r.status]()}</Badge>
                  </div>
                  <p className="whitespace-pre-wrap">{r.description}</p>
                  <p className="text-xs text-text-muted">
                    {tr("گزارش‌دهنده", "Reported by")}: {r.reporter_name} · {formatJalaliDateTime(r.created_at)}
                    {r.subject_name ? ` · ${tr("درباره", "About")}: ${r.subject_name}` : ""}
                  </p>
                  {r.resolution ? <p className="text-xs">{`${tr("اقدام", "Action")}: ${r.resolution}`}</p> : null}
                  {closed ? null : (
                    <>
                      <label htmlFor={`sg-res-${r.id}`} className="text-sm font-medium">
                        {tr("چه کاری انجام شد", "What was done")}
                      </label>
                      <textarea
                        id={`sg-res-${r.id}`}
                        className={area}
                        maxLength={1000}
                        value={resolution[r.id] ?? ""}
                        onChange={(e) => setResolution((m) => ({ ...m, [r.id]: e.target.value }))}
                      />
                      <div className="flex flex-wrap gap-2">
                        {r.status === "open" ? (
                          <Button type="button" variant="ghost" busy={busy === r.id} onClick={() => void decide(r, "in_review")}>
                            {tr("در حال بررسی", "Mark as being looked at")}
                          </Button>
                        ) : null}
                        <Button type="button" busy={busy === r.id} onClick={() => void decide(r, "resolved")}>
                          {tr("رسیدگی شد", "Resolved")}
                        </Button>
                        <Button type="button" variant="ghost" busy={busy === r.id} onClick={() => void decide(r, "dismissed")}>
                          {tr("بستن بدون اقدام", "Close without action")}
                        </Button>
                      </div>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Loading>
    </div>
  );
}

/** Counselors: private notes about the students of their school. */
export function CounselingSection({ tenantId, schools }: { tenantId: string; schools: School[] }) {
  const [schoolId, setSchoolId] = useState(schools[0]?.id ?? "");
  const school = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card id="counseling" title={tr("یادداشت‌های مشاوره", "Counseling notes")}>
      {!school ? null : (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-text-muted">
            {tr(
              "این یادداشت‌ها رمزگذاری می‌شوند و فقط مشاوران همین مدرسه آن‌ها را می‌بینند؛ هر بار مشاهده ثبت می‌شود.",
              "These notes are encrypted and only this school's counselors can read them; every view is logged.",
            )}
          </p>
          <SchoolSelect id="cn-school" schools={schools} value={school.id} onChange={setSchoolId} />
          <StudentPicker key={school.id} tenantId={tenantId} schoolId={school.id} />
        </div>
      )}
    </Card>
  );
}

function StudentPicker({ tenantId, schoolId }: { tenantId: string; schoolId: string }) {
  const [classrooms] = useLoad<Classroom[]>(useCallback(() => academics.listClassrooms(tenantId, schoolId), [tenantId, schoolId]));
  const [classroomId, setClassroomId] = useState("");
  const [studentId, setStudentId] = useState("");
  return (
    <Loading state={classrooms} empty={(d) => d.length === 0}>
      {(rows) => (
        <div className="flex flex-col gap-3">
          <div className="max-w-xs">
            <Select
              id="cn-class"
              label={tr("کلاس", "Class")}
              value={classroomId}
              onChange={(e) => {
                setClassroomId(e.target.value);
                setStudentId("");
              }}
            >
              <option value="">{tr("انتخاب کلاس", "Choose a class")}</option>
              {rows.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </div>
          {classroomId ? <Roster key={classroomId} tenantId={tenantId} schoolId={schoolId} classroomId={classroomId} value={studentId} onChange={setStudentId} /> : null}
          {studentId ? <Notes key={studentId} tenantId={tenantId} schoolId={schoolId} studentId={studentId} /> : null}
        </div>
      )}
    </Loading>
  );
}

function Roster({
  tenantId,
  schoolId,
  classroomId,
  value,
  onChange,
}: {
  tenantId: string;
  schoolId: string;
  classroomId: string;
  value: string;
  onChange: (v: string) => void;
}) {
  const [roster] = useLoad<Enrollment[]>(useCallback(() => academics.roster(tenantId, schoolId, classroomId), [tenantId, schoolId, classroomId]));
  return (
    <Loading state={roster} empty={(d) => d.length === 0}>
      {(rows) => (
        <div className="max-w-xs">
          <Select id="cn-student" label={tr("دانش‌آموز", "Student")} value={value} onChange={(e) => onChange(e.target.value)}>
            <option value="">{tr("انتخاب دانش‌آموز", "Choose a student")}</option>
            {rows
              .filter((r) => r.status === "active")
              .map((r) => (
                <option key={r.student_user_id} value={r.student_user_id}>
                  {r.student_name}
                </option>
              ))}
          </Select>
        </div>
      )}
    </Loading>
  );
}

function Notes({ tenantId, schoolId, studentId }: { tenantId: string; schoolId: string; studentId: string }) {
  const [notes, reload] = useLoad<CounselingNote[]>(useCallback(() => safeguarding.notes(tenantId, schoolId, studentId), [tenantId, schoolId, studentId]));
  const [body, setBody] = useState("");
  const [followUp, setFollowUp] = useState("");
  const [followUpError, setFollowUpError] = useState<string | undefined>();
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const iso = followUp.trim() ? parseJalaliDate(followUp) : null;
    if (followUp.trim() && !iso) {
      setFollowUpError(tr("تاریخ را به شکل ۱۴۰۵/۱۰/۰۱ بنویسید.", "Write the date as 1405/10/01."));
      return;
    }
    setFollowUpError(undefined);
    if (!body.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      await safeguarding.addNote(tenantId, schoolId, studentId, { body: body.trim(), follow_up_on: iso });
      setBody("");
      setFollowUp("");
      setNotice({ tone: "success", text: tr("یادداشت ثبت شد.", "Note saved.") });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <form className="flex flex-col gap-3" onSubmit={(e) => void submit(e)} noValidate>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="cn-body" className="text-sm font-medium">
            {tr("یادداشت تازه", "New note")}
          </label>
          <textarea id="cn-body" className={area} value={body} maxLength={8000} onChange={(e) => setBody(e.target.value)} />
        </div>
        <div className="max-w-xs">
          <JalaliDateField
            id="cn-follow-up"
            label={tr("پیگیری در تاریخ (اختیاری)", "Follow up on (optional)")}
            placeholder="۱۴۰۵/۱۰/۰۱"
            value={followUp}
            error={followUpError}
            onChange={(v) => setFollowUp(v)}
          />
        </div>
        {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
        <div>
          <Button type="submit" busy={busy} disabled={!body.trim()}>
            {tr("ثبت یادداشت", "Save note")}
          </Button>
        </div>
      </form>
      <Loading state={notes} empty={(d) => d.length === 0}>
        {(rows) => (
          <ul className="flex flex-col gap-2">
            {rows.map((n) => (
              <li key={n.id} className="flex flex-col gap-1 rounded-[var(--radius-md)] border border-border p-3 text-sm">
                <p className="whitespace-pre-wrap">{n.body}</p>
                <p className="text-xs text-text-muted">
                  {`${n.author_name} · ${formatJalaliDateTime(n.created_at)}`}
                  {n.follow_up_on ? ` · ${tr("پیگیری", "Follow up")}: ${formatJalaliDate(n.follow_up_on)}` : ""}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Loading>
    </div>
  );
}
