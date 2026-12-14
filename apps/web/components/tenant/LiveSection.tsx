"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { JalaliDateTimeField } from "@/components/JalaliDate";
import { useAuth } from "@/components/AuthProvider";
import { academics, type Enrollment, type School, type TeacherAssignment } from "@/lib/api";
import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";
import {
  live,
  type Attendance,
  type LiveParticipant,
  type LiveSession,
  type Recording,
  type RecordingReadiness,
} from "@/lib/live";
import {
  attendanceStatusLabels,
  liveQualityLabels,
  liveRoleLabels,
  liveStatusLabels,
  recordingReasonLabels,
  recordingStatusLabels,
} from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { Section, useSubmit } from "./AcademicsSection";
import { num } from "./AssignmentsSection";
import { Loading, Table, td, useLoad } from "./shared";

/**
 * Address of a live class room. Link to it with a plain <a>, never next/link: the room's
 * camera and microphone policy (Permissions-Policy) is set on the document, so only a
 * full page load of the room picks it up. This is where a participant opens the class itself.
 */
export function liveRoomHref(tenantId: string, sessionId: string): string {
  return `/t/${encodeURIComponent(tenantId)}/live/${encodeURIComponent(sessionId)}`;
}

export function duration(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const h = Math.floor(m / 60);
  return h > 0 ? tr(`${num(h)} ساعت و ${num(m % 60)} دقیقه`, `${h} h ${m % 60} min`) : tr(`${num(m)} دقیقه`, `${m} min`);
}

const statusTone = (s: LiveSession["status"]) => (s === "live" ? "success" : s === "cancelled" ? "danger" : "neutral");

/** Live classes of one school: schedule, run and review them (teachers and academic admins). */
export function LiveSection({ tenantId, schools, canManage }: { tenantId: string; schools: School[]; canManage: boolean }) {
  const [schoolId, setSchoolId] = useState("");
  const selected = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card title={tr("کلاس‌های زنده", "Live classes")}>
      {schools.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("هنوز مدرسه‌ای در دسترس شما نیست.", "No school is available to you yet.")}</p>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="max-w-sm">
            <Select id="lv-school" label={tr("مدرسه", "School")} value={selected?.id ?? ""} onChange={(e) => setSchoolId(e.target.value)}>
              {schools.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </div>
          {selected ? <SchoolLive key={selected.id} tenantId={tenantId} schoolId={selected.id} canManage={canManage} /> : null}
        </div>
      )}
    </Card>
  );
}

function SchoolLive({ tenantId, schoolId, canManage }: { tenantId: string; schoolId: string; canManage: boolean }) {
  const { user } = useAuth();
  const [list, reload] = useLoad<LiveSession[]>(useCallback(() => live.list(tenantId, schoolId), [tenantId, schoolId]));
  const [teaching] = useLoad<TeacherAssignment[]>(useCallback(() => academics.listAssignments(tenantId, schoolId), [tenantId, schoolId]));
  const [openId, setOpenId] = useState<string | null>(null);
  const mine = (teaching.kind === "ok" ? teaching.data : []).filter((t) => canManage || t.teacher_user_id === user?.id);
  const open = (list.kind === "ok" ? list.data : []).find((x) => x.id === openId) ?? null;
  return (
    <>
      <CreateForm
        tenantId={tenantId}
        schoolId={schoolId}
        teaching={mine}
        onCreated={(x) => {
          void reload();
          setOpenId(x.id);
        }}
      />
      <Section title={tr("فهرست کلاس‌ها", "Classes")}>
        <Loading state={list} empty={(d) => d.length === 0}>
          {(rows) => (
            <Table
              caption={tr("کلاس‌های زنده", "Live classes")}
              head={[tr("عنوان", "Title"), tr("کلاس و درس", "Class and subject"), tr("زمان", "When"), tr("وضعیت", "Status"), tr("حاضران", "Connected")]}
            >
              {rows.map((x) => (
                <tr key={x.id}>
                  <td className={td}>
                    <button type="button" className="text-accent underline" onClick={() => setOpenId(x.id)}>
                      {x.title}
                    </button>
                  </td>
                  <td className={td}>{`${x.classroom_name} · ${x.subject_name}`}</td>
                  <td className={td}>{formatJalaliDateTime(x.scheduled_start_at)}</td>
                  <td className={td}>
                    <Badge tone={statusTone(x.status)}>{liveStatusLabels[x.status]}</Badge>
                  </td>
                  <td className={td}>{`${num(x.connected_count)} / ${num(x.participant_count)}`}</td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
      </Section>
      {open ? (
        <SessionDetail key={open.id} tenantId={tenantId} schoolId={schoolId} session={open} reload={reload} onClose={() => setOpenId(null)} />
      ) : null}
    </>
  );
}

// --- Create ---------------------------------------------------------------------------------

type Draft = {
  assignment: string;
  title: string;
  description: string;
  start: string;
  minutes: string;
  chat: boolean;
  unmute: boolean;
  video: boolean;
  recording: boolean;
};

const emptyDraft: Draft = { assignment: "", title: "", description: "", start: "", minutes: "45", chat: true, unmute: true, video: true, recording: false };

export function validateLiveDraft(d: Draft): { errors: Partial<Record<keyof Draft, string>>; ok: boolean } {
  const errors: Partial<Record<keyof Draft, string>> = {};
  if (!d.assignment) errors.assignment = tr("کلاس و درس را انتخاب کنید.", "Choose the class and subject.");
  if (!d.title.trim()) errors.title = tr("عنوان را وارد کنید.", "Enter a title.");
  if (!d.start || Number.isNaN(new Date(d.start).getTime())) errors.start = tr("زمان شروع را وارد کنید.", "Enter the start time.");
  const m = Number(d.minutes);
  if (!Number.isInteger(m) || m < 5 || m > 720) errors.minutes = tr("مدت باید بین ۵ تا ۷۲۰ دقیقه باشد.", "The length is 5 to 720 minutes.");
  return { errors, ok: Object.keys(errors).length === 0 };
}

function CreateForm({
  tenantId,
  schoolId,
  teaching,
  onCreated,
}: {
  tenantId: string;
  schoolId: string;
  teaching: TeacherAssignment[];
  onCreated: (s: LiveSession) => void;
}) {
  const [d, setD] = useState<Draft>(emptyDraft);
  const [errors, setErrors] = useState<Partial<Record<keyof Draft, string>>>({});
  const { busy, notice, run } = useSubmit();
  const set = (patch: Partial<Draft>) => setD((x) => ({ ...x, ...patch }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    const v = validateLiveDraft(d);
    setErrors(v.errors);
    if (!v.ok) return;
    const start = new Date(d.start);
    const end = new Date(start.getTime() + Number(d.minutes) * 60_000);
    let created: LiveSession | null = null;
    const ok = await run(async () => {
      created = await live.create(tenantId, schoolId, {
        teacher_assignment_id: d.assignment,
        title: d.title.trim(),
        description: d.description.trim() || null,
        scheduled_start_at: start.toISOString(),
        scheduled_end_at: end.toISOString(),
        chat_enabled: d.chat,
        students_can_unmute: d.unmute,
        students_can_video: d.video,
        recording_allowed: d.recording,
      });
      return tr(`کلاس «${created.title}» برنامه‌ریزی شد.`, `"${created.title}" is scheduled.`);
    });
    if (ok && created) {
      setD(emptyDraft);
      onCreated(created);
    }
  }

  const check = (key: "chat" | "unmute" | "video" | "recording", label: string) => (
    <label className="flex min-h-11 items-center gap-2 text-sm">
      <input type="checkbox" checked={d[key]} onChange={(e) => set({ [key]: e.target.checked })} />
      {label}
    </label>
  );

  return (
    <Section title={tr("برنامه‌ریزی کلاس زنده", "Schedule a live class")}>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {teaching.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("برای برنامه‌ریزی، باید معلم کلاسی در این مدرسه باشید.", "You need a class to teach in this school.")}</p>
      ) : (
        <form noValidate onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Select id="lv-assignment" label={tr("کلاس و درس", "Class and subject")} value={d.assignment} error={errors.assignment} onChange={(e) => set({ assignment: e.target.value })}>
            <option value="">{tr("انتخاب کنید", "Choose")}</option>
            {teaching.map((t) => (
              <option key={t.id} value={t.id}>{`${t.classroom_name} · ${t.subject_name} · ${t.teacher_name}`}</option>
            ))}
          </Select>
          <Field id="lv-title" label={tr("عنوان", "Title")} value={d.title} error={errors.title} maxLength={200} onChange={(e) => set({ title: e.target.value })} />
          <JalaliDateTimeField id="lv-start" label={tr("زمان شروع", "Starts")} value={d.start} error={errors.start} onChange={(v) => set({ start: v })} />
          <Field id="lv-minutes" inputMode="numeric" label={tr("مدت (دقیقه)", "Length (minutes)")} value={d.minutes} error={errors.minutes} onChange={(e) => set({ minutes: e.target.value })} />
          <Field id="lv-desc" label={tr("توضیح (اختیاری)", "Description (optional)")} value={d.description} maxLength={5000} onChange={(e) => set({ description: e.target.value })} />
          <fieldset className="flex flex-col gap-1 sm:col-span-2">
            <legend className="text-sm font-medium">{tr("تنظیمات", "Settings")}</legend>
            {check("chat", tr("گفتگو و پرسش باز باشد", "Chat and questions are open"))}
            {check("unmute", tr("دانش‌آموزان بتوانند میکروفون را روشن کنند", "Students may turn on their microphone"))}
            {check("video", tr("دانش‌آموزان بتوانند دوربین را روشن کنند", "Students may turn on their camera"))}
            {check("recording", tr("ضبط با رضایت شرکت‌کنندگان مجاز باشد", "Recording is allowed with participants' consent"))}
          </fieldset>
          <div className="sm:col-span-2">
            <Button type="submit" busy={busy}>
              {tr("برنامه‌ریزی", "Schedule")}
            </Button>
          </div>
        </form>
      )}
    </Section>
  );
}

// --- One session ----------------------------------------------------------------------------

function SessionDetail({
  tenantId,
  schoolId,
  session,
  reload,
  onClose,
}: {
  tenantId: string;
  schoolId: string;
  session: LiveSession;
  reload: () => Promise<void>;
  onClose: () => void;
}) {
  const { busy, notice, run } = useSubmit();
  const [reason, setReason] = useState("");
  const x = session;
  const act = (fn: () => Promise<LiveSession>, done: string) =>
    run(async () => {
      await fn();
      await reload();
      return done;
    });

  return (
    <Section title={tr(`کلاس «${x.title}»`, `Class "${x.title}"`)}>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-text-muted">{tr("کلاس و درس", "Class and subject")}</dt>
          <dd>{`${x.classroom_name} · ${x.subject_name} · ${x.teacher_name}`}</dd>
        </div>
        <div>
          <dt className="text-text-muted">{tr("زمان", "When")}</dt>
          <dd>{`${formatJalaliDateTime(x.scheduled_start_at)} – ${formatJalaliDateTime(x.scheduled_end_at)}`}</dd>
        </div>
        <div>
          <dt className="text-text-muted">{tr("وضعیت", "Status")}</dt>
          <dd>
            <Badge tone={statusTone(x.status)}>{liveStatusLabels[x.status]}</Badge>
            {x.cancel_reason ? <span className="ms-2 text-text-muted">{x.cancel_reason}</span> : null}
          </dd>
        </div>
        <div>
          <dt className="text-text-muted">{tr("شرکت‌کنندگان", "Participants")}</dt>
          <dd>{x.everyone_in_class ? tr("همه دانش‌آموزان کلاس", "Everyone in the class") : tr("دانش‌آموزان انتخاب‌شده", "Selected students")}</dd>
        </div>
      </dl>
      <div className="flex flex-wrap gap-2">
        {x.status === "scheduled" || x.status === "live" ? (
          <a
            href={liveRoomHref(tenantId, x.id)}
            className="inline-flex min-h-11 items-center rounded-[var(--radius-md)] bg-primary px-4 text-sm font-semibold text-on-primary hover:bg-primary-strong"
          >
            {x.status === "live" ? tr("ورود به کلاس", "Enter the class") : tr("شروع و ورود", "Start and enter")}
          </a>
        ) : null}
        {x.status === "scheduled" ? (
          <Button variant="ghost" busy={busy} onClick={() => void act(() => live.start(tenantId, schoolId, x.id), tr("کلاس شروع شد.", "The class has started."))}>
            {tr("فقط شروع", "Start only")}
          </Button>
        ) : null}
        {x.status === "live" ? (
          <Button variant="ghost" busy={busy} onClick={() => void act(() => live.end(tenantId, schoolId, x.id), tr("کلاس پایان یافت.", "The class has ended."))}>
            {tr("پایان کلاس", "End the class")}
          </Button>
        ) : null}
        <Button variant="ghost" onClick={onClose}>
          {tr("بستن", "Close")}
        </Button>
      </div>
      {x.status === "scheduled" ? (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void act(() => live.cancel(tenantId, schoolId, x.id, reason.trim() || null), tr("کلاس لغو شد.", "The class was cancelled."));
          }}
        >
          <div className="min-w-60 flex-1">
            <Field id="lv-cancel" label={tr("دلیل لغو (اختیاری)", "Reason to cancel (optional)")} value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
          </div>
          <Button type="submit" variant="ghost" busy={busy}>
            {tr("لغو کلاس", "Cancel the class")}
          </Button>
        </form>
      ) : null}
      <ParticipantsPanel tenantId={tenantId} schoolId={schoolId} session={x} />
      {x.status !== "scheduled" && x.status !== "cancelled" ? <AttendancePanel tenantId={tenantId} schoolId={schoolId} sessionId={x.id} /> : null}
      {x.recording_allowed ? <RecordingPanel tenantId={tenantId} schoolId={schoolId} session={x} /> : null}
    </Section>
  );
}

function ParticipantsPanel({ tenantId, schoolId, session }: { tenantId: string; schoolId: string; session: LiveSession }) {
  const [list, reload] = useLoad<LiveParticipant[]>(useCallback(() => live.participants(tenantId, schoolId, session.id), [tenantId, schoolId, session.id]));
  const [roster] = useLoad<Enrollment[]>(useCallback(() => academics.roster(tenantId, schoolId, session.classroom_id), [tenantId, schoolId, session.classroom_id]));
  const [pick, setPick] = useState<string[]>([]);
  const { busy, notice, run } = useSubmit();
  const closed = session.status === "ended" || session.status === "cancelled";
  const inList = new Set((list.kind === "ok" ? list.data : []).map((p) => p.user_id));
  const addable = (roster.kind === "ok" ? roster.data : []).filter((r) => r.status === "active" && !inList.has(r.student_user_id));

  const toggle = (p: LiveParticipant, key: "can_unmute" | "can_video" | "can_share_screen" | "can_draw") =>
    run(async () => {
      await live.updateParticipant(tenantId, schoolId, session.id, p.id, { [key]: !p[key] });
      await reload();
      return tr("مجوز به‌روز شد.", "Permission updated.");
    });

  return (
    <div className="flex flex-col gap-3">
      <h4 className="text-sm font-bold">{tr("شرکت‌کنندگان", "Participants")}</h4>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={list} empty={(d) => d.length === 0}>
        {(rows) => (
          <Table
            caption={tr("شرکت‌کنندگان", "Participants")}
            head={[tr("نام", "Name"), tr("نقش", "Role"), tr("اتصال", "Connection"), tr("مجوزها", "Permissions"), tr("اقدام", "Action")]}
          >
            {rows.map((p) => (
              <tr key={p.id}>
                <td className={td}>{p.display_name}</td>
                <td className={td}>{liveRoleLabels[p.role]}</td>
                <td className={td}>
                  {p.status === "removed" ? (
                    <Badge tone="danger">{tr("خارج‌شده", "Removed")}</Badge>
                  ) : p.connected ? (
                    <Badge tone="success">{`${tr("متصل", "Connected")}${p.last_quality ? ` · ${liveQualityLabels[p.last_quality]}` : ""}`}</Badge>
                  ) : (
                    <Badge>{tr("متصل نیست", "Not connected")}</Badge>
                  )}
                </td>
                <td className={td}>
                  {p.role === "student" ? (
                    <div className="flex flex-wrap gap-x-3">
                      {(
                        [
                          ["can_unmute", tr("میکروفون", "Mic")],
                          ["can_video", tr("دوربین", "Camera")],
                          ["can_share_screen", tr("اشتراک صفحه", "Screen")],
                          ["can_draw", tr("تخته", "Board")],
                        ] as const
                      ).map(([key, label]) => (
                        <label key={key} className="flex min-h-11 items-center gap-1">
                          <input type="checkbox" checked={p[key]} disabled={busy || closed} onChange={() => void toggle(p, key)} />
                          {label}
                        </label>
                      ))}
                    </div>
                  ) : (
                    "—"
                  )}
                </td>
                <td className={td}>
                  {p.role === "student" && !closed ? (
                    p.status === "removed" ? (
                      <Button variant="ghost" busy={busy} onClick={() => void run(async () => (await live.restore(tenantId, schoolId, session.id, p.id), await reload(), tr("دانش‌آموز بازگردانده شد.", "Student restored.")))}>
                        {tr("بازگرداندن", "Restore")}
                      </Button>
                    ) : (
                      <Button variant="ghost" busy={busy} onClick={() => void run(async () => (await live.remove(tenantId, schoolId, session.id, p.id), await reload(), tr(`${p.display_name} از کلاس خارج شد.`, `${p.display_name} was removed.`)))}>
                        {tr("خارج کردن", "Remove")}
                      </Button>
                    )
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {!closed && !session.everyone_in_class && addable.length > 0 ? (
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (pick.length === 0) return;
            void run(async () => {
              await live.addStudents(tenantId, schoolId, session.id, pick);
              setPick([]);
              await reload();
              return tr("دانش‌آموزان اضافه شدند.", "Students added.");
            });
          }}
        >
          <fieldset className="flex flex-wrap gap-x-4">
            <legend className="text-sm font-medium">{tr("افزودن دانش‌آموز", "Add students")}</legend>
            {addable.map((r) => (
              <label key={r.student_user_id} className="flex min-h-11 items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={pick.includes(r.student_user_id)}
                  onChange={(e) => setPick((x) => (e.target.checked ? [...x, r.student_user_id] : x.filter((y) => y !== r.student_user_id)))}
                />
                {r.student_name}
              </label>
            ))}
          </fieldset>
          <div>
            <Button type="submit" variant="ghost" busy={busy} disabled={pick.length === 0}>
              {tr("افزودن", "Add")}
            </Button>
          </div>
        </form>
      ) : null}
    </div>
  );
}

export function AttendancePanel({ tenantId, schoolId, sessionId }: { tenantId: string; schoolId: string; sessionId: string }) {
  const [data, reload] = useLoad<Attendance>(useCallback(() => live.attendance(tenantId, schoolId, sessionId), [tenantId, schoolId, sessionId]));
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-sm font-bold">{tr("گزارش حضور و غیاب", "Attendance report")}</h4>
        <Button variant="ghost" onClick={() => void reload()}>
          {tr("به‌روزرسانی", "Refresh")}
        </Button>
      </div>
      <Loading state={data}>
        {(a) => (
          <>
            <p className="text-sm text-text-muted">{tr(`مدت کلاس: ${duration(a.class_seconds)}`, `Class length: ${duration(a.class_seconds)}`)}</p>
            <Table
              caption={tr("گزارش حضور و غیاب", "Attendance report")}
              head={[tr("نام", "Name"), tr("وضعیت", "Status"), tr("مدت حضور", "Time present"), tr("درصد", "Share"), tr("ورود", "Joins"), tr("اولین ورود", "First joined")]}
            >
              {a.rows.map((r) => (
                <tr key={r.user_id}>
                  <td className={td}>{`${r.display_name} (${liveRoleLabels[r.role]})`}</td>
                  <td className={td}>
                    <Badge tone={r.status === "present" ? "success" : r.status === "removed" ? "danger" : "neutral"}>{attendanceStatusLabels[r.status]}</Badge>
                  </td>
                  <td className={td}>{duration(r.attended_seconds)}</td>
                  <td className={td}>{tr(`${num(r.attended_percent)}٪`, `${r.attended_percent}%`)}</td>
                  <td className={td}>{num(r.join_count)}</td>
                  <td className={td}>{r.first_joined_at ? formatJalaliDateTime(r.first_joined_at) : "—"}</td>
                </tr>
              ))}
            </Table>
          </>
        )}
      </Loading>
    </div>
  );
}

/** How often the page asks for a recording's status while it is starting, running or ending. */
const RECORDING_POLL_MS = 5000;

function RecordingPanel({ tenantId, schoolId, session }: { tenantId: string; schoolId: string; session: LiveSession }) {
  const [ready, reloadReady] = useLoad<RecordingReadiness>(useCallback(() => live.recordingReadiness(tenantId, schoolId, session.id), [tenantId, schoolId, session.id]));
  const [recs, reloadRecs] = useLoad<Recording[]>(useCallback(() => live.recordings(tenantId, schoolId, session.id), [tenantId, schoolId, session.id]));
  const { busy, notice, run } = useSubmit();
  const refresh = async () => {
    await Promise.all([reloadReady(), reloadRecs()]);
  };
  const rows = recs.kind === "ok" ? recs.data : [];
  const running = rows.find((r) => r.status === "starting" || r.status === "active");
  const ending = rows.some((r) => r.status === "ending");
  const open = Boolean(running) || ending;
  useEffect(() => {
    if (!open) return;
    const timer = window.setInterval(() => void reloadRecs(), RECORDING_POLL_MS);
    return () => window.clearInterval(timer);
  }, [open, reloadRecs]);

  return (
    <div className="flex flex-col gap-3">
      <h4 className="text-sm font-bold">{tr("ضبط کلاس", "Recording")}</h4>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={ready}>
        {(r) =>
          r.can_start ? (
            <p className="text-sm text-success">{tr("همه شرایط ضبط فراهم است.", "Everything needed to record is in place.")}</p>
          ) : (
            <ul className="list-inside list-disc text-sm text-text-muted">
              {r.reasons.map((reason) => (
                <li key={reason}>
                  {recordingReasonLabels[reason] ?? reason}
                  {reason === "student_consent" ? tr(` (${num(r.students_without_consent)} نفر)`, ` (${r.students_without_consent})`) : null}
                </li>
              ))}
            </ul>
          )
        }
      </Loading>
      <div className="flex flex-wrap gap-2">
        {running ? (
          <Button busy={busy} onClick={() => void run(async () => (await live.stopRecording(tenantId, schoolId, session.id, running.id), await refresh(), tr("ضبط در حال پایان است؛ فایل تا چند لحظه دیگر آماده می‌شود.", "The recording is ending; its file will be ready in a moment.")))}>
            {tr("توقف ضبط", "Stop recording")}
          </Button>
        ) : (
          <Button busy={busy} disabled={ending || !(ready.kind === "ok" && ready.data.can_start)} onClick={() => void run(async () => (await live.startRecording(tenantId, schoolId, session.id), await refresh(), tr("درخواست ضبط فرستاده شد؛ وقتی وضعیت «در حال ضبط» شود، ضبط شروع شده است.", "Recording was requested; it has begun once the status is \"Recording\".")))}>
            {tr("شروع ضبط", "Start recording")}
          </Button>
        )}
        <Button variant="ghost" onClick={() => void refresh()}>
          {tr("به‌روزرسانی", "Refresh")}
        </Button>
      </div>
      {rows.at(-1)?.status === "failed" ? (
        <Alert>{tr("آخرین ضبط ناموفق بود و فایلی ندارد. می‌توانید دوباره ضبط را شروع کنید.", "The last recording failed and has no file. You can start recording again.")}</Alert>
      ) : null}
      <Loading state={recs} empty={(d) => d.length === 0}>
        {(rows) => (
          <Table caption={tr("فایل‌های ضبط", "Recordings")} head={[tr("وضعیت", "Status"), tr("شروع", "Started"), tr("مدت", "Length"), tr("نگهداری تا", "Kept until"), tr("اقدام", "Action")]}>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className={td}>{recordingStatusLabels[r.status]}</td>
                <td className={td}>{r.started_at ? formatJalaliDateTime(r.started_at) : "—"}</td>
                <td className={td}>{r.duration_seconds !== null ? duration(r.duration_seconds) : "—"}</td>
                <td className={td}>{formatJalaliDateTime(r.retain_until)}</td>
                <td className={td}>
                  {r.status === "complete" ? (
                    <div className="flex flex-wrap gap-2">
                      <Button
                        variant="ghost"
                        busy={busy}
                        onClick={() =>
                          void run(async () => {
                            const link = await live.recordingLink(tenantId, schoolId, session.id, r.id);
                            window.open(link.url, "_blank", "noopener,noreferrer");
                            return tr("پیوند موقت باز شد.", "A temporary link was opened.");
                          })
                        }
                      >
                        {tr("مشاهده", "Watch")}
                      </Button>
                      <Button variant="ghost" busy={busy} onClick={() => void run(async () => (await live.deleteRecording(tenantId, schoolId, session.id, r.id), await refresh(), tr("فایل ضبط حذف شد.", "Recording deleted.")))}>
                        {tr("حذف", "Delete")}
                      </Button>
                    </div>
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </div>
  );
}
