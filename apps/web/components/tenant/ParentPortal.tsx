"use client";

import { useCallback, useState, type FormEvent } from "react";

import { JalaliDateField } from "@/components/JalaliDate";
import type { Child, MyAssignmentRow, MyExamRow, MyTimetableEntry, School } from "@/lib/api";
import { formatClock, formatJalaliDateTime, parseJalaliDate, toPersianDigits } from "@/lib/date";
import { activeLocale, tr } from "@/lib/i18n";
import {
  examStateLabels,
  linkStatusLabels,
  liveStatusLabels,
  relationshipLabels,
  verificationMethodLabels,
  weekdayLabels,
  workStatusLabels,
} from "@/lib/messages";
import {
  portal,
  type AttendanceRecord,
  type ChildAlert,
  type ChildLive,
  type ChildOverview,
  type Conversation,
  type ConversationMessage,
  type GradeRow,
  type LinkRequest,
  type LinkReview,
  type Relationship,
  type ReportCard,
  type TeacherOption,
  type VerificationMethod,
  type WeekSummary,
} from "@/lib/notify";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { AttendanceRecords } from "./AttendanceSection";
import { ChildLearningPanel } from "./LearningSection";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

const num = (n: number | string) => (activeLocale() === "fa" ? toPersianDigits(n) : String(n));
const pct = (v: string | null) => (v === null ? "—" : `${num(Number(v).toFixed(1).replace(/\.0$/, ""))}٪`.replace("٪", activeLocale() === "fa" ? "٪" : "%"));
const area = "min-h-24 w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 py-2 text-base text-text";

type Tab = "summary" | "grades" | "work" | "learning" | "attendance" | "timetable" | "live" | "message";
const TABS: { id: Tab; fa: string; en: string }[] = [
  { id: "summary", fa: "خلاصه", en: "Summary" },
  { id: "grades", fa: "نمرات و کارنامه", en: "Grades and report" },
  { id: "work", fa: "تکالیف و آزمون‌ها", en: "Work and exams" },
  { id: "learning", fa: "روند یادگیری", en: "Learning" },
  { id: "attendance", fa: "حضور و غیاب", en: "Attendance" },
  { id: "timetable", fa: "برنامه هفتگی", en: "Weekly timetable" },
  { id: "live", fa: "کلاس‌های زنده", en: "Live classes" },
  { id: "message", fa: "پیام به مدرسه", en: "Message the school" },
];

/**
 * One child's school life for a verified guardian. Every list comes from the child-scoped
 * endpoints, which answer 404 for a child who is not linked and verified to this guardian.
 */
export function ChildPortal({ tenantId, child }: { tenantId: string; child: Child }) {
  const [tab, setTab] = useState<Tab>("summary");
  const id = child.student_user_id;
  return (
    <section aria-label={tr(`پرونده تحصیلی ${child.display_name}`, `School record of ${child.display_name}`)} className="mt-3 flex flex-col gap-3">
      <div role="tablist" aria-label={tr("بخش‌ها", "Sections")} className="flex flex-wrap gap-1">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`tab-${id}-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`panel-${id}`}
            onClick={() => setTab(t.id)}
            className={`min-h-11 rounded-[var(--radius-md)] border px-3 text-sm ${tab === t.id ? "border-primary bg-surface font-bold" : "border-border"}`}
          >
            {tr(t.fa, t.en)}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${id}`} aria-labelledby={`tab-${id}-${tab}`} className="rounded-[var(--radius-md)] border border-border bg-surface p-3">
        {tab === "summary" ? <Summary tenantId={tenantId} child={id} /> : null}
        {tab === "grades" ? <Grades tenantId={tenantId} child={id} /> : null}
        {tab === "work" ? <Work tenantId={tenantId} child={id} /> : null}
        {tab === "learning" ? <ChildLearningPanel tenantId={tenantId} child={id} /> : null}
        {tab === "attendance" ? <ChildAttendance tenantId={tenantId} child={id} /> : null}
        {tab === "timetable" ? <Timetable tenantId={tenantId} child={id} /> : null}
        {tab === "live" ? <Live tenantId={tenantId} child={id} /> : null}
        {tab === "message" ? <NewConversation tenantId={tenantId} child={id} /> : null}
      </div>
    </section>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "danger" | "success" }) {
  return (
    <div className="rounded-[var(--radius-md)] bg-surface-muted px-3 py-2">
      <dt className="text-xs text-text-muted">{label}</dt>
      <dd className={`text-lg font-bold ${tone === "danger" ? "text-danger" : tone === "success" ? "text-success" : ""}`}>{value}</dd>
    </div>
  );
}

function Summary({ tenantId, child }: { tenantId: string; child: string }) {
  const [o] = useLoad<ChildOverview>(useCallback(() => portal.overview(tenantId, child), [tenantId, child]));
  const [w] = useLoad<WeekSummary>(useCallback(() => portal.week(tenantId, child), [tenantId, child]));
  const [alerts] = useLoad<ChildAlert[]>(useCallback(() => portal.alerts(tenantId, child), [tenantId, child]));
  return (
    <div className="flex flex-col gap-4">
      <Loading state={o}>
        {(x) => (
          <>
            {x.classroom_names.length > 0 ? <p className="text-sm">{tr("کلاس: ", "Class: ") + x.classroom_names.join(tr("، ", ", "))}</p> : null}
            <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Stat label={tr("میانگین نمرات", "Average grade")} value={pct(x.average_percent)} />
              <Stat label={tr("تکالیف باز", "Open assignments")} value={num(x.assignments_open)} />
              <Stat label={tr("تکالیف انجام‌نشده", "Missing work")} value={num(x.assignments_missing)} tone={x.assignments_missing > 0 ? "danger" : undefined} />
              <Stat label={tr("آزمون‌های پیش رو", "Upcoming exams")} value={num(x.exams_upcoming)} />
              <Stat label={tr("غیبت ۳۰ روز اخیر", "Absences, 30 days")} value={num(x.absences_30d)} tone={x.absences_30d > 0 ? "danger" : undefined} />
              <Stat label={tr("تأخیر ۳۰ روز اخیر", "Late, 30 days")} value={num(x.lates_30d)} />
              <Stat label={tr("کلاس زنده بعدی", "Next live class")} value={x.next_live_at ? formatJalaliDateTime(x.next_live_at) : "—"} />
              <Stat label={tr("هشدارها", "Alerts")} value={num(x.alerts)} tone={x.alerts > 0 ? "danger" : undefined} />
            </dl>
          </>
        )}
      </Loading>
      <section aria-label={tr("این هفته", "This week")}>
        <h3 className="mb-2 text-sm font-bold">{tr("این هفته", "This week")}</h3>
        <Loading state={w}>
          {(x) => (
            <p className="text-sm">
              {tr(
                `${num(x.due)} تکلیف با مهلت این هفته، ${num(x.exams)} آزمون، ${num(x.grades)} نمره تازه، ${num(x.absences)} غیبت و ${num(x.lates)} تأخیر.`,
                `${x.due} assignments due, ${x.exams} exams, ${x.grades} new grades, ${x.absences} absences and ${x.lates} late arrivals.`,
              )}
            </p>
          )}
        </Loading>
      </section>
      <section aria-label={tr("هشدارهای آموزشی", "Academic alerts")}>
        <h3 className="mb-2 text-sm font-bold">{tr("هشدارهای آموزشی", "Academic alerts")}</h3>
        <Loading state={alerts} empty={(d) => d.length === 0}>
          {(list) => (
            <ul className="flex flex-col gap-2 text-sm">
              {list.map((a) => (
                <li key={a.id} className="rounded-[var(--radius-md)] border border-border px-3 py-2">
                  <p className="font-bold">{a.title}</p>
                  <p className="whitespace-pre-line">{a.body}</p>
                  <p className="text-xs text-text-muted">{formatJalaliDateTime(a.created_at)}</p>
                </li>
              ))}
            </ul>
          )}
        </Loading>
      </section>
    </div>
  );
}

function Grades({ tenantId, child }: { tenantId: string; child: string }) {
  const [card] = useLoad<ReportCard>(useCallback(() => portal.reportCard(tenantId, child), [tenantId, child]));
  const [grades] = useLoad<GradeRow[]>(useCallback(() => portal.grades(tenantId, child), [tenantId, child]));
  return (
    <div className="flex flex-col gap-4">
      <section aria-label={tr("کارنامه", "Report card")} className="flex flex-col gap-2">
        <h3 className="text-sm font-bold">{tr("کارنامه", "Report card")}</h3>
        <Loading state={card}>
          {(c) => (
            <>
              <p className="text-xs text-text-muted">
                {tr(
                  "این کارنامه از نمره‌های ثبت‌شده در سامانه محاسبه شده و کارنامه رسمی مدرسه نیست.",
                  "Computed from the grades in this system; it is not the school's official report card.",
                )}
              </p>
              {c.rows.length === 0 ? (
                <p className="text-sm text-text-muted">{tr("هنوز نمره‌ای ثبت نشده است.", "No grades yet.")}</p>
              ) : (
                <Table caption={tr("کارنامه", "Report card")} head={[tr("درس", "Subject"), tr("میانگین", "Average"), tr("تعداد نمره", "Grades")]}>
                  {c.rows.map((r) => (
                    <tr key={r.subject_name}>
                      <td className={td}>{r.subject_name}</td>
                      <td className={td}>{pct(r.average_percent)}</td>
                      <td className={td}>{num(r.items)}</td>
                    </tr>
                  ))}
                  <tr>
                    <th scope="row" className={`${td} text-start`}>
                      {tr("میانگین کل", "Overall")}
                    </th>
                    <td className={`${td} font-bold`}>{pct(c.overall_percent)}</td>
                    <td className={td} />
                  </tr>
                </Table>
              )}
            </>
          )}
        </Loading>
      </section>
      <section aria-label={tr("نمره‌ها", "Grades")} className="flex flex-col gap-2">
        <h3 className="text-sm font-bold">{tr("نمره‌ها", "Grades")}</h3>
        <Loading state={grades} empty={(d) => d.length === 0}>
          {(rows) => (
            <Table caption={tr("نمره‌ها", "Grades")} head={[tr("درس", "Subject"), tr("عنوان", "Title"), tr("نمره", "Score"), tr("تاریخ", "Date")]}>
              {rows.map((g, i) => (
                <tr key={`${g.source}-${g.title}-${i}`}>
                  <td className={td}>{g.subject_name}</td>
                  <td className={td}>
                    {g.title} <Badge>{g.source === "exam" ? tr("آزمون", "Exam") : tr("تکلیف", "Assignment")}</Badge>
                  </td>
                  <td className={td}>{`${num(g.score)} / ${num(g.max_score)}`}</td>
                  <td className={td}>{formatJalaliDateTime(g.graded_at)}</td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </section>
    </div>
  );
}

function Work({ tenantId, child }: { tenantId: string; child: string }) {
  const [work] = useLoad<MyAssignmentRow[]>(useCallback(() => portal.assignments(tenantId, child), [tenantId, child]));
  const [exams] = useLoad<MyExamRow[]>(useCallback(() => portal.exams(tenantId, child), [tenantId, child]));
  return (
    <div className="flex flex-col gap-4">
      <section aria-label={tr("تکالیف", "Assignments")} className="flex flex-col gap-2">
        <h3 className="text-sm font-bold">{tr("تکالیف", "Assignments")}</h3>
        <Loading state={work} empty={(d) => d.length === 0}>
          {(rows) => (
            <Table caption={tr("تکالیف", "Assignments")} head={[tr("عنوان", "Title"), tr("درس", "Subject"), tr("مهلت", "Due"), tr("وضعیت", "Status"), tr("نمره", "Score")]}>
              {rows.map((a) => (
                <tr key={a.id}>
                  <td className={td}>{a.title}</td>
                  <td className={td}>{a.subject_name}</td>
                  <td className={td}>{formatJalaliDateTime(a.due_at)}</td>
                  <td className={td}>
                    <Badge tone={a.work_status === "graded" ? "success" : a.work_status === "not_submitted" && new Date(a.due_at) < new Date() ? "danger" : "neutral"}>
                      {workStatusLabels[a.work_status]}
                    </Badge>
                    {a.late ? <span className="ms-1 text-xs text-danger">{tr("با تأخیر", "late")}</span> : null}
                  </td>
                  <td className={td}>{a.score !== null ? `${num(a.score)} / ${num(a.max_score)}` : "—"}</td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </section>
      <section aria-label={tr("آزمون‌ها", "Exams")} className="flex flex-col gap-2">
        <h3 className="text-sm font-bold">{tr("آزمون‌ها", "Exams")}</h3>
        <Loading state={exams} empty={(d) => d.length === 0}>
          {(rows) => (
            <Table caption={tr("آزمون‌ها", "Exams")} head={[tr("عنوان", "Title"), tr("درس", "Subject"), tr("زمان", "When"), tr("وضعیت", "State"), tr("نمره", "Score")]}>
              {rows.map((x) => (
                <tr key={x.id}>
                  <td className={td}>{x.title}</td>
                  <td className={td}>{x.subject_name}</td>
                  <td className={td}>{formatJalaliDateTime(x.opens_at)}</td>
                  <td className={td}>
                    <Badge>{examStateLabels[x.state]}</Badge>
                  </td>
                  <td className={td}>{x.results_visible && x.score !== null ? `${num(x.score)} / ${num(x.max_score)}` : "—"}</td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </section>
    </div>
  );
}

function ChildAttendance({ tenantId, child }: { tenantId: string; child: string }) {
  const [rows] = useLoad<AttendanceRecord[]>(useCallback(() => portal.attendance(tenantId, child, 60), [tenantId, child]));
  return (
    <section aria-label={tr("غیبت و تأخیر (۶۰ روز اخیر)", "Absences and late arrivals (60 days)")} className="flex flex-col gap-2">
      <h3 className="text-sm font-bold">{tr("غیبت و تأخیر (۶۰ روز اخیر)", "Absences and late arrivals (60 days)")}</h3>
      <Loading state={rows}>{(list) => <AttendanceRecords records={list} />}</Loading>
    </section>
  );
}

function Timetable({ tenantId, child }: { tenantId: string; child: string }) {
  const [rows] = useLoad<MyTimetableEntry[]>(useCallback(() => portal.timetable(tenantId, child), [tenantId, child]));
  return (
    <Loading state={rows} empty={(d) => d.length === 0}>
      {(list) => (
        <Table caption={tr("برنامه هفتگی", "Weekly timetable")} head={[tr("روز", "Day"), tr("ساعت", "Time"), tr("درس", "Subject"), tr("معلم", "Teacher"), tr("مکان", "Room")]}>
          {[...list]
            .sort((a, b) => a.weekday - b.weekday || a.starts_at.localeCompare(b.starts_at))
            .map((e) => (
              <tr key={e.id}>
                <td className={td}>{weekdayLabels[String(e.weekday)]}</td>
                <td className={td}>{`${formatClock(e.starts_at)}–${formatClock(e.ends_at)}`}</td>
                <td className={td}>{e.subject_name}</td>
                <td className={td}>{e.teacher_name}</td>
                <td className={td}>{e.room ?? "—"}</td>
              </tr>
            ))}
        </Table>
      )}
    </Loading>
  );
}

function Live({ tenantId, child }: { tenantId: string; child: string }) {
  const [rows] = useLoad<ChildLive[]>(useCallback(() => portal.live(tenantId, child), [tenantId, child]));
  return (
    <Loading state={rows} empty={(d) => d.length === 0}>
      {(list) => (
        <Table caption={tr("کلاس‌های زنده", "Live classes")} head={[tr("عنوان", "Title"), tr("درس", "Subject"), tr("زمان", "When"), tr("وضعیت", "Status"), tr("حضور", "Attended")]}>
          {list.map((s) => (
            <tr key={s.id}>
              <td className={td}>{s.title}</td>
              <td className={td}>{s.subject_name}</td>
              <td className={td}>{formatJalaliDateTime(s.scheduled_start_at)}</td>
              <td className={td}>
                <Badge>{liveStatusLabels[s.status]}</Badge>
              </td>
              <td className={td}>{s.attended_seconds === null ? "—" : tr(`${num(Math.round(s.attended_seconds / 60))} دقیقه`, `${Math.round(s.attended_seconds / 60)} min`)}</td>
            </tr>
          ))}
        </Table>
      )}
    </Loading>
  );
}

function NewConversation({ tenantId, child }: { tenantId: string; child: string }) {
  const [teachers] = useLoad<TeacherOption[]>(useCallback(() => portal.teachers(tenantId, child), [tenantId, child]));
  const [to, setTo] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!subject.trim() || !body.trim()) {
      setNotice({ tone: "danger", text: tr("موضوع و متن پیام را بنویسید.", "Write a subject and a message.") });
      return;
    }
    setBusy(true);
    setNotice(null);
    try {
      await portal.startConversation(tenantId, child, { subject: subject.trim(), body: body.trim(), teacher_user_id: to || null });
      setSubject("");
      setBody("");
      setNotice({
        tone: "success",
        text: tr("پیام فرستاده شد. پاسخ را در بخش «گفتگو با مدرسه» می‌بینید.", "Message sent. Replies appear under “Conversations with the school”."),
      });
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-3" noValidate aria-label={tr("پیام تازه به مدرسه", "New message to the school")}>
      <Select id={`cv-to-${child}`} label={tr("گیرنده", "To")} value={to} onChange={(e) => setTo(e.target.value)}>
        <option value="">{tr("دفتر مدرسه (معاونت آموزشی)", "The school office (academic deputy)")}</option>
        {teachers.kind === "ok"
          ? teachers.data.map((t) => (
              <option key={`${t.teacher_user_id}-${t.subject_name}`} value={t.teacher_user_id}>
                {`${t.display_name} · ${t.subject_name}`}
              </option>
            ))
          : null}
      </Select>
      <Field id={`cv-subject-${child}`} label={tr("موضوع", "Subject")} value={subject} maxLength={200} onChange={(e) => setSubject(e.target.value)} />
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`cv-body-${child}`} className="text-sm font-medium">
          {tr("متن پیام", "Message")}
        </label>
        <textarea id={`cv-body-${child}`} className={area} value={body} maxLength={4000} onChange={(e) => setBody(e.target.value)} />
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <div>
        <Button type="submit" busy={busy}>
          {tr("ارسال پیام", "Send message")}
        </Button>
      </div>
    </form>
  );
}

// --- Conversations (both sides) -------------------------------------------------------------

export function ConversationsSection({ tenantId }: { tenantId: string }) {
  const [list, reload] = useLoad<Conversation[]>(useCallback(() => portal.conversations(tenantId), [tenantId]));
  const [openId, setOpenId] = useState<string | null>(null);
  const open = list.kind === "ok" ? (list.data.find((c) => c.id === openId) ?? null) : null;
  return (
    <Card
      id="conversations"
      title={tr("گفتگو با مدرسه و اولیا", "Conversations with the school and guardians")}
      actions={
        <Button variant="ghost" onClick={() => void reload()}>
          {tr("به‌روزرسانی", "Refresh")}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        <Loading state={list} empty={(d) => d.length === 0}>
          {(rows) => (
            <ul className="flex flex-col gap-2">
              {rows.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    aria-expanded={openId === c.id}
                    onClick={() => setOpenId(openId === c.id ? null : c.id)}
                    className={`flex min-h-11 w-full flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border px-3 py-2 text-start text-sm ${c.unread ? "border-primary bg-surface-muted" : "border-border"}`}
                  >
                    <span className="font-bold">
                      {c.unread ? <span className="sr-only">{tr("پیام تازه: ", "New: ")}</span> : null}
                      {c.subject}
                    </span>
                    <span className="text-text-muted">
                      {c.my_side === "guardian"
                        ? `${c.student_name} · ${c.teacher_name ?? tr("دفتر مدرسه", "School office")}`
                        : `${c.guardian_name} · ${tr("ولیِ", "guardian of")} ${c.student_name}`}
                    </span>
                    <span className="text-xs text-text-muted">{formatJalaliDateTime(c.last_message_at)}</span>
                    {c.status === "closed" ? <Badge>{tr("بسته", "Closed")}</Badge> : null}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Loading>
        {open ? <Thread key={open.id} tenantId={tenantId} conversation={open} onChanged={() => void reload()} /> : null}
      </div>
    </Card>
  );
}

function Thread({ tenantId, conversation, onChanged }: { tenantId: string; conversation: Conversation; onChanged: () => void }) {
  const [msgs, reload] = useLoad<ConversationMessage[]>(useCallback(() => portal.messages(tenantId, conversation.id), [tenantId, conversation.id]));
  const [body, setBody] = useState("");
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      await portal.reply(tenantId, conversation.id, body.trim());
      setBody("");
      await reload();
      onChanged();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function close() {
    setBusy(true);
    try {
      await portal.close(tenantId, conversation.id);
      onChanged();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label={tr(`گفتگو: ${conversation.subject}`, `Conversation: ${conversation.subject}`)} className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-border p-3">
      <Loading state={msgs}>
        {(list) => (
          <ol className="flex flex-col gap-2" aria-live="polite">
            {list.map((m) => (
              <li key={m.id} className={`max-w-[85%] rounded-[var(--radius-md)] px-3 py-2 text-sm ${m.mine ? "self-end bg-surface-muted" : "self-start border border-border"}`}>
                <p className="text-xs text-text-muted">{`${m.sender_name} · ${formatJalaliDateTime(m.created_at)}`}</p>
                <p className="whitespace-pre-line">{m.body}</p>
              </li>
            ))}
          </ol>
        )}
      </Loading>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {conversation.status === "open" ? (
        <form onSubmit={(e) => void send(e)} className="flex flex-col gap-2">
          <label htmlFor={`cv-reply-${conversation.id}`} className="text-sm font-medium">
            {tr("پاسخ", "Reply")}
          </label>
          <textarea id={`cv-reply-${conversation.id}`} className={area} value={body} maxLength={4000} onChange={(e) => setBody(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" busy={busy} disabled={!body.trim()}>
              {tr("ارسال پاسخ", "Send reply")}
            </Button>
            <Button type="button" variant="ghost" onClick={() => void close()} disabled={busy}>
              {tr("بستن گفتگو", "Close conversation")}
            </Button>
          </div>
        </form>
      ) : (
        <p className="text-sm text-text-muted">{tr("این گفتگو بسته شده است.", "This conversation is closed.")}</p>
      )}
    </section>
  );
}

// --- Link requests --------------------------------------------------------------------------

const RELATIONSHIPS: Relationship[] = ["mother", "father", "legal_guardian", "other"];

/** A guardian asks the school to link a child, giving the student number and date of birth. */
export function MyLinkRequestsSection({ tenantId, schools }: { tenantId: string; schools: School[] }) {
  const [list, reload] = useLoad<LinkRequest[]>(useCallback(() => portal.myLinkRequests(tenantId), [tenantId]));
  const [picked, setSchoolId] = useState("");
  // Schools load after this section mounts, so fall back to the first one once they arrive.
  const schoolId = schools.find((s) => s.id === picked)?.id ?? schools[0]?.id ?? "";
  const [number, setNumber] = useState("");
  const [birth, setBirth] = useState("");
  const [rel, setRel] = useState<Relationship>("mother");
  const [note, setNote] = useState("");
  const [errors, setErrors] = useState<{ number?: string; birth?: string }>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const iso = parseJalaliDate(birth);
    const errs: typeof errors = {};
    if (!number.trim()) errs.number = tr("شماره دانش‌آموزی را بنویسید.", "Enter the student number.");
    if (!iso) errs.birth = tr("تاریخ را به شکل ۱۳۹۳/۰۱/۰۱ وارد کنید.", "Enter the date as 1393/01/01 (Jalali).");
    setErrors(errs);
    if (Object.keys(errs).length > 0 || !iso) return;
    setBusy(true);
    setNotice(null);
    try {
      await portal.requestLink(tenantId, { school_id: schoolId, student_number: number.trim(), student_birth_date: iso, relationship: rel, note: note.trim() || null });
      setNumber("");
      setBirth("");
      setNote("");
      setNotice({
        tone: "success",
        text: tr("درخواست ثبت شد. پس از بررسی مدارک توسط مدرسه، فرزند به حساب شما اضافه می‌شود.", "Request sent. The school adds the child to your account after checking your documents."),
      });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function withdraw(id: string) {
    setBusy(true);
    try {
      await portal.withdrawLink(tenantId, id);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={tr("درخواست اتصال به فرزند", "Ask to link a child")}>
      <div className="flex flex-col gap-4">
        {schools.length === 0 ? null : (
          <form onSubmit={(e) => void submit(e)} className="grid gap-3 sm:grid-cols-2" noValidate>
            <Select id="lr-school" label={tr("مدرسه", "School")} value={schoolId} onChange={(e) => setSchoolId(e.target.value)}>
              {schools.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
            <Select id="lr-rel" label={tr("نسبت", "Relationship")} value={rel} onChange={(e) => setRel(e.target.value as Relationship)}>
              {RELATIONSHIPS.map((r) => (
                <option key={r} value={r}>
                  {relationshipLabels[r]}
                </option>
              ))}
            </Select>
            <Field id="lr-number" label={tr("شماره دانش‌آموزی", "Student number")} value={number} error={errors.number} onChange={(e) => setNumber(e.target.value)} />
            <JalaliDateField id="lr-birth" label={tr("تاریخ تولد فرزند", "Child's date of birth")} value={birth} error={errors.birth} onChange={(v) => setBirth(v)} />
            <div className="sm:col-span-2">
              <Field id="lr-note" label={tr("توضیح برای مدرسه (اختیاری)", "Note for the school (optional)")} value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
            </div>
            <div className="sm:col-span-2">
              <Button type="submit" busy={busy}>
                {tr("ثبت درخواست", "Send request")}
              </Button>
            </div>
          </form>
        )}
        {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
        <Loading state={list} empty={(d) => d.length === 0}>
          {(rows) => (
            <Table caption={tr("درخواست‌های من", "My requests")} head={[tr("مدرسه", "School"), tr("شماره دانش‌آموزی", "Student number"), tr("وضعیت", "Status"), ""]}>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className={td}>{r.school_name}</td>
                  <td className={td}>{r.student_number}</td>
                  <td className={td}>
                    <Badge tone={r.status === "approved" ? "success" : r.status === "rejected" ? "danger" : "neutral"}>{linkStatusLabels[r.status]}</Badge>
                    {r.decision_reason ? <p className="mt-1 text-xs text-text-muted">{r.decision_reason}</p> : null}
                  </td>
                  <td className={td}>
                    {r.status === "pending" ? (
                      <Button variant="ghost" onClick={() => void withdraw(r.id)} disabled={busy}>
                        {tr("پس گرفتن", "Withdraw")}
                      </Button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </div>
    </Card>
  );
}

const METHODS: VerificationMethod[] = ["in_person_documents", "school_records", "official_letter"];

/** The school checks a guardian's documents before linking; nothing links on the request alone. */
export function LinkReviewSection({ tenantId, schools }: { tenantId: string; schools: School[] }) {
  const [schoolId, setSchoolId] = useState(schools[0]?.id ?? "");
  const school = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card id="link-requests" title={tr("درخواست‌های اتصال اولیا", "Guardian link requests")}>
      {!school ? null : (
        <div className="flex flex-col gap-3">
          {schools.length > 1 ? (
            <div className="max-w-xs">
              <Select id="lq-school" label={tr("مدرسه", "School")} value={school.id} onChange={(e) => setSchoolId(e.target.value)}>
                {schools.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </Select>
            </div>
          ) : null}
          <ReviewQueue key={school.id} tenantId={tenantId} schoolId={school.id} />
        </div>
      )}
    </Card>
  );
}

function ReviewQueue({ tenantId, schoolId }: { tenantId: string; schoolId: string }) {
  const [list, reload] = useLoad<LinkReview[]>(useCallback(() => portal.linkQueue(tenantId, schoolId, "pending"), [tenantId, schoolId]));
  const [method, setMethod] = useState<Record<string, VerificationMethod>>({});
  const [reason, setReason] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function decide(r: LinkReview, approve: boolean) {
    if (!approve && !(reason[r.id] ?? "").trim()) {
      setNotice({ tone: "danger", text: tr("دلیل رد را بنویسید؛ برای ولی فرستاده می‌شود.", "Write the reason; the guardian is told.") });
      return;
    }
    setBusy(r.id);
    setNotice(null);
    try {
      if (approve) await portal.approveLink(tenantId, schoolId, r.id, { method: method[r.id] ?? "in_person_documents" });
      else await portal.rejectLink(tenantId, schoolId, r.id, (reason[r.id] ?? "").trim());
      setNotice({ tone: "success", text: approve ? tr("ولی به دانش‌آموز متصل شد.", "The guardian is now linked.") : tr("درخواست رد شد.", "Request rejected.") });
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
            {rows.map((r) => (
              <li key={r.id} className="flex flex-col gap-2 rounded-[var(--radius-md)] border border-border p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold">{`${r.guardian_name} (${r.guardian_email})`}</span>
                  <span className="text-text-muted">{relationshipLabels[r.relationship]}</span>
                </div>
                <p>
                  {tr("شماره دانش‌آموزی: ", "Student number: ")}
                  {r.student_number}
                  {" · "}
                  {r.matched_student_name ? (
                    <span className="text-success">{tr(`مطابق با ${r.matched_student_name}`, `matches ${r.matched_student_name}`)}</span>
                  ) : (
                    <span className="text-danger">{tr("با هیچ دانش‌آموزی مطابقت ندارد", "matches no student")}</span>
                  )}
                  {r.already_linked ? <span className="ms-1 text-text-muted">{tr("(از قبل متصل است)", "(already linked)")}</span> : null}
                </p>
                {r.note ? <p className="text-text-muted">{r.note}</p> : null}
                <div className="grid gap-2 sm:grid-cols-[1fr_auto] sm:items-end">
                  <Select
                    id={`lq-method-${r.id}`}
                    label={tr("روش احراز", "How it was verified")}
                    value={method[r.id] ?? "in_person_documents"}
                    onChange={(e) => setMethod((m) => ({ ...m, [r.id]: e.target.value as VerificationMethod }))}
                  >
                    {METHODS.map((m) => (
                      <option key={m} value={m}>
                        {verificationMethodLabels[m]}
                      </option>
                    ))}
                  </Select>
                  <Button onClick={() => void decide(r, true)} busy={busy === r.id} disabled={!r.matched_student_user_id || busy !== null}>
                    {tr("تأیید و اتصال", "Verify and link")}
                  </Button>
                  <Field
                    id={`lq-reason-${r.id}`}
                    label={tr("دلیل رد", "Reason to reject")}
                    value={reason[r.id] ?? ""}
                    maxLength={300}
                    onChange={(e) => setReason((x) => ({ ...x, [r.id]: e.target.value }))}
                  />
                  <Button variant="ghost" onClick={() => void decide(r, false)} disabled={busy !== null}>
                    {tr("رد درخواست", "Reject")}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Loading>
    </div>
  );
}
