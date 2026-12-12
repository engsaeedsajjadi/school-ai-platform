"use client";

import { useCallback, useMemo, useState, type FormEvent } from "react";

import { academics, planning, type Child, type MyClass, type School } from "@/lib/api";
import { formatJalaliDate, toPersianDigits } from "@/lib/date";
import { activeLocale, tr } from "@/lib/i18n";
import {
  learning,
  percent,
  RATINGS,
  type ChildLearning,
  type ClassInsight,
  type ClassStudent,
  type Learning,
  type Quality,
  type Rating,
  type Recommendation,
  type Review,
  type UnitState,
} from "@/lib/learning";
import {
  childSuggestionLabels,
  classSuggestionLabels,
  difficultyWordLabels,
  levelLabels,
  levelReasonLabels,
  ratingLabels,
  recKindLabels,
  recReasonLabels,
  recStatusLabels,
  trendLabels,
  unitStatusLabels,
} from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { useSubmit } from "./AcademicsSection";
import { errorText, Loading, Table, td, useLoad, type Load, type Notice } from "./shared";

const num = (n: number | string) => (activeLocale() === "fa" ? toPersianDigits(n) : String(n));
const pctText = (v: number | null | undefined) => {
  const p = percent(v);
  return p === null ? "—" : activeLocale() === "fa" ? `${toPersianDigits(p)}٪` : `${p}%`;
};
const area = "min-h-20 w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 py-2 text-base text-text";

// --- Shared pieces ---------------------------------------------------------------------------

/** A unit's mastery as a bar; with too little evidence it says so instead of guessing. */
function MasteryBar({ u }: { u: UnitState }) {
  const p = percent(u.mastery);
  const tone = u.status === "mastered" ? "bg-success" : u.status === "learning" ? "bg-danger" : "bg-primary";
  return (
    <div className="flex min-w-40 flex-col gap-1">
      <div className="flex items-center justify-between gap-2 text-xs">
        <span>{unitStatusLabels[u.status] ?? u.status}</span>
        <span className="text-text-muted">{p === null ? "" : pctText(u.mastery)}</span>
      </div>
      {p === null ? (
        // Not enough evidence: the status above says so, and there is no number to meter.
        <div className="h-2 w-full rounded-full bg-surface-muted" aria-hidden="true" />
      ) : (
        <div
          className="h-2 w-full overflow-hidden rounded-full bg-surface-muted"
          role="meter"
          aria-label={tr(`تسلط ${u.title}`, `Mastery of ${u.title}`)}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={p}
          aria-valuetext={activeLocale() === "fa" ? `${toPersianDigits(p)}٪` : `${p}%`}
        >
          <div className={`h-full ${tone} transition-[width] duration-[var(--motion-fast)]`} style={{ width: `${p}%` }} />
        </div>
      )}
    </div>
  );
}

function RecLine({ r, actions }: { r: Recommendation; actions?: React.ReactNode }) {
  return (
    <li className="flex flex-col gap-1 rounded-[var(--radius-md)] border border-border bg-surface p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-bold">
          {recKindLabels[r.kind] ?? r.kind}: {r.unit_title}
        </span>
        <span className="flex flex-wrap gap-1">
          {r.difficulty ? <Badge>{difficultyWordLabels[r.difficulty]}</Badge> : null}
          {r.status !== "open" ? <Badge>{recStatusLabels[r.status] ?? r.status}</Badge> : null}
        </span>
      </div>
      <p className="text-text-muted">
        {r.kind === "prerequisite" && r.prerequisite_unit_title
          ? tr(`پیش از «${r.prerequisite_unit_title}» این سرفصل را محکم کنید.`, `Settle this before "${r.prerequisite_unit_title}".`)
          : (recReasonLabels[r.reason_code] ?? "")}
      </p>
      {r.note ? <p>{tr("یادداشت معلم: ", "Teacher's note: ") + r.note}</p> : null}
      {r.contents.length > 0 ? (
        <ul className="flex flex-wrap gap-2" aria-label={tr("محتوای پیشنهادی", "Suggested content")}>
          {r.contents.map((c) => (
            <li key={c.id}>
              <Badge tone={c.completed ? "success" : "neutral"}>
                {c.title}
                {c.completed ? tr(" (دیده شد)", " (done)") : ""}
              </Badge>
            </li>
          ))}
        </ul>
      ) : null}
      {actions}
    </li>
  );
}

function CourseTable({ courses, caption }: { courses: Learning["courses"]; caption: string }) {
  if (courses.length === 0) return <p className="text-sm text-text-muted">{tr("هنوز سرفصلی برای درس‌ها ثبت نشده است.", "No course units yet.")}</p>;
  return (
    <div className="flex flex-col gap-4">
      {courses.map((c) => (
        <Table key={c.course_id} caption={`${caption}: ${c.title}`} head={[tr("سرفصل", "Unit"), tr("وضعیت و تسلط", "Status and mastery"), tr("شواهد", "Evidence"), tr("مرور بعدی", "Next review")]}>
          {c.units.map((u) => (
            <tr key={u.unit_id}>
              <td className={td}>
                {num(u.position)}. {u.title}
              </td>
              <td className={td}>
                <MasteryBar u={u} />
              </td>
              <td className={td}>{num(u.evidence_count)}</td>
              <td className={td}>{u.review_due_at ? formatJalaliDate(u.review_due_at) : "—"}</td>
            </tr>
          ))}
        </Table>
      ))}
    </div>
  );
}

// --- The learner -----------------------------------------------------------------------------

/** A learner's own path: what to do next, what to review today, and where each unit stands.
 * It shows no label about the learner (D-77). */
export function MyLearningSection({ tenantId }: { tenantId: string }) {
  const [state, reload] = useLoad<Learning[]>(useCallback(() => learning.mine(tenantId), [tenantId]));
  return (
    <Card id="my-learning" title={tr("مسیر یادگیری من", "My learning path")}>
      <Loading state={state} empty={(d) => d.length === 0}>
        {(list) => (
          <div className="flex flex-col gap-6">
            {list.map((l) => (
              <MyLearning key={l.school_id} tenantId={tenantId} data={l} onChanged={reload} />
            ))}
          </div>
        )}
      </Loading>
    </Card>
  );
}

function MyLearning({ tenantId, data, onChanged }: { tenantId: string; data: Learning; onChanged: () => Promise<void> }) {
  const p = data.profile;
  return (
    <div className="flex flex-col gap-5">
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label={tr("سرفصل‌های تازه مسلط (۳۰ روز)", "Units mastered, 30 days")} value={num(p.units_mastered_30d)} />
        <Stat label={tr("مرورهای امروز", "Reviews today")} value={num(data.reviews_due.length)} />
        <Stat label={tr("یادآوری درست در مرورها", "Recall in reviews")} value={pctText(p.review_retention)} />
        <Stat label={tr("محتوای دیده‌شده", "Content completed")} value={num(p.contents_completed)} />
      </dl>
      <section aria-labelledby="ml-next" className="flex flex-col gap-2">
        <h3 id="ml-next" className="text-sm font-bold">
          {tr("پیشنهادهای بعدی", "What to do next")}
        </h3>
        {data.recommendations.length === 0 ? (
          <p className="text-sm text-text-muted">{tr("فعلاً پیشنهاد تازه‌ای نیست.", "Nothing new to suggest right now.")}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {data.recommendations.map((r) => (
              <RecLine key={r.id} r={r} />
            ))}
          </ul>
        )}
      </section>
      <Reviews tenantId={tenantId} due={data.reviews_due} upcoming={data.reviews_upcoming} onChanged={onChanged} />
      <CourseTable courses={data.courses} caption={tr("تسلط من", "My mastery")} />
      <p className="text-xs text-text-muted">
        {tr(
          "تسلط از نمره تکالیف و آزمون‌هایی حساب می‌شود که نتیجه‌شان را دیده‌اید؛ تا شواهد کافی نباشد عددی نشان داده نمی‌شود.",
          "Mastery comes from graded work and exam results you can see; no number is shown until there is enough evidence.",
        )}
      </p>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[var(--radius-md)] bg-surface-muted px-3 py-2">
      <dt className="text-xs text-text-muted">{label}</dt>
      <dd className="text-lg font-bold">{value}</dd>
    </div>
  );
}

function Reviews({ tenantId, due, upcoming, onChanged }: { tenantId: string; due: Review[]; upcoming: Review[]; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  async function rate(r: Review, rating: Rating) {
    setBusy(r.id);
    setNotice(null);
    try {
      const next = await learning.review(tenantId, r.id, rating);
      setNotice({
        tone: "success",
        text: tr(`مرور بعدی «${r.unit_title}»: ${formatJalaliDate(next.due_at)}`, `Next review of "${r.unit_title}": ${formatJalaliDate(next.due_at)}`),
      });
      await onChanged();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(null);
    }
  }
  return (
    <section aria-labelledby="ml-reviews" className="flex flex-col gap-2">
      <h3 id="ml-reviews" className="text-sm font-bold">
        {tr("مرور فاصله‌دار", "Spaced review")}
      </h3>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {due.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("امروز مروری لازم نیست.", "No reviews due today.")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {due.map((r) => (
            <li key={r.id} className="flex flex-col gap-2 rounded-[var(--radius-md)] border border-border p-3 text-sm">
              <span className="font-bold">
                {r.unit_title} <span className="font-normal text-text-muted">· {r.course_title}</span>
              </span>
              <span className="text-text-muted">{tr("پس از مرور، بگویید چقدر یادتان بود:", "After reviewing, how well did you remember?")}</span>
              <div className="flex flex-wrap gap-2" role="group" aria-label={tr(`نتیجه مرور ${r.unit_title}`, `Review result for ${r.unit_title}`)}>
                {RATINGS.map((x) => (
                  <Button key={x} variant={x === "good" ? "primary" : "ghost"} busy={busy === r.id} onClick={() => void rate(r, x)}>
                    {ratingLabels[x]}
                  </Button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
      {upcoming.length > 0 ? (
        <p className="text-sm text-text-muted">
          {tr("مرورهای بعدی: ", "Coming up: ") +
            upcoming
              .slice(0, 5)
              .map((r) => `${r.unit_title} (${formatJalaliDate(r.due_at)})`)
              .join(tr("، ", ", "))}
        </p>
      ) : null}
    </section>
  );
}

// --- Staff: a class and one learner ----------------------------------------------------------

type ClassPick = { school_id: string; classroom_id: string; classroom_name: string; subject_id: string; subject_name: string };

/** Teachers see their own classes and subjects; people who read the whole school's
 * insights pick any class and subject that has a teacher. */
export function LearningInsightsSection({ tenantId, schools, wholeSchool }: { tenantId: string; schools: School[]; wholeSchool: boolean }) {
  const [schoolId, setSchoolId] = useState(schools[0]?.id ?? "");
  const fetchPicks = useCallback(async (): Promise<ClassPick[]> => {
    if (wholeSchool && schoolId) {
      const rows = await academics.listAssignments(tenantId, schoolId);
      const seen = new Map<string, ClassPick>();
      for (const a of rows) seen.set(`${a.classroom_id}:${a.subject_id}`, { school_id: schoolId, ...a });
      return [...seen.values()];
    }
    const mine = await academics.myClasses(tenantId);
    return mine
      .filter((c): c is MyClass & { subject_id: string; subject_name: string } => c.role === "teacher" && Boolean(c.subject_id))
      .map((c) => ({ school_id: c.school_id, classroom_id: c.classroom_id, classroom_name: c.classroom_name, subject_id: c.subject_id, subject_name: c.subject_name }));
  }, [tenantId, schoolId, wholeSchool]);
  const [picks] = useLoad<ClassPick[]>(fetchPicks);
  const [key, setKey] = useState("");
  const list = picks.kind === "ok" ? picks.data : [];
  const current = list.find((p) => `${p.classroom_id}:${p.subject_id}` === key) ?? list[0];

  return (
    <Card id="learning" title={tr("یادگیری تطبیقی کلاس‌ها", "Adaptive learning by class")}>
      <div className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          {wholeSchool && schools.length > 1 ? (
            <Select id="learning-school" label={tr("مدرسه", "School")} value={schoolId} onChange={(e) => setSchoolId(e.target.value)}>
              {schools.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          ) : null}
          {list.length > 0 ? (
            <Select id="learning-class" label={tr("کلاس و درس", "Class and subject")} value={current ? `${current.classroom_id}:${current.subject_id}` : ""} onChange={(e) => setKey(e.target.value)}>
              {list.map((p) => (
                <option key={`${p.classroom_id}:${p.subject_id}`} value={`${p.classroom_id}:${p.subject_id}`}>
                  {p.classroom_name} · {p.subject_name}
                </option>
              ))}
            </Select>
          ) : null}
        </div>
        <Loading state={picks} empty={(d) => d.length === 0}>
          {() => (current ? <ClassView key={`${current.classroom_id}:${current.subject_id}`} tenantId={tenantId} pick={current} /> : null)}
        </Loading>
        {wholeSchool && schoolId ? <QualityReport tenantId={tenantId} schoolId={schoolId} /> : null}
      </div>
    </Card>
  );
}

function ClassView({ tenantId, pick }: { tenantId: string; pick: ClassPick }) {
  const [state, reload] = useLoad<ClassInsight>(
    useCallback(() => learning.classInsight(tenantId, pick.school_id, pick.classroom_id, pick.subject_id), [tenantId, pick]),
  );
  const [open, setOpen] = useState<string | null>(null);
  const { busy, notice, run } = useSubmit();
  async function recompute() {
    await run(async () => {
      const r = await learning.recompute(tenantId, pick.school_id, pick.classroom_id);
      return tr(`محاسبه دوباره برای ${num(r.students)} دانش‌آموز در صف قرار گرفت.`, `Recompute queued for ${r.students} learners.`);
    });
  }
  return (
    <div className="flex flex-col gap-4">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={state}>
        {(c) => (
          <>
            {c.course_id === null ? (
              <Alert>{tr("برای این پایه و درس هنوز سرفصلی ثبت نشده است؛ از «برنامه‌ریزی» درس و سرفصل بسازید.", "This grade and subject has no course units yet; add them under Planning.")}</Alert>
            ) : null}
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span className="text-text-muted">
                {c.computed_at ? tr("آخرین محاسبه: ", "Last computed: ") + formatJalaliDate(c.computed_at) : tr("هنوز محاسبه نشده", "Not computed yet")}
              </span>
              <Button variant="ghost" busy={busy} onClick={() => void recompute()}>
                {tr("محاسبه دوباره", "Recompute")}
              </Button>
            </div>
            {c.suggestions.length > 0 ? (
              <section aria-labelledby="li-sugg" className="flex flex-col gap-2">
                <h3 id="li-sugg" className="text-sm font-bold">
                  {tr("پیشنهاد برای کلاس", "Suggestions for the class")}
                </h3>
                <ul className="flex flex-col gap-2">
                  {c.suggestions.map((s) => (
                    <li key={`${s.kind}-${s.unit_id}`} className="rounded-[var(--radius-md)] border border-border p-3 text-sm">
                      <span className="font-bold">
                        {classSuggestionLabels[s.kind]}: {s.unit_title}
                      </span>
                      <span className="text-text-muted">
                        {" "}
                        · {tr(`${num(s.student_user_ids.length)} دانش‌آموز`, `${s.student_user_ids.length} learners`)}
                        {s.contents.length > 0 ? ` · ${s.contents.map((x) => x.title).join(tr("، ", ", "))}` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
            {c.hard_units.length > 0 ? (
              <Table caption={tr("سرفصل‌های دشوار", "Hard units")} head={[tr("سرفصل", "Unit"), tr("دارای شواهد", "With evidence"), tr("هنوز در یادگیری", "Still learning"), tr("میانگین تسلط", "Mean mastery")]}>
                {c.hard_units.map((h) => (
                  <tr key={h.unit_id}>
                    <td className={td}>{h.title}</td>
                    <td className={td}>{num(h.learners_with_evidence)}</td>
                    <td className={td}>{num(h.learning)}</td>
                    <td className={td}>{pctText(h.mean_mastery)}</td>
                  </tr>
                ))}
              </Table>
            ) : null}
            <Table caption={tr("دانش‌آموزان", "Learners")} head={[tr("نام", "Name"), tr("نیاز", "Need"), tr("پیشنهاد باز", "Open suggestions"), tr("عمل", "Action")]}>
              {c.students.map((s) => (
                <tr key={s.student_user_id}>
                  <td className={td}>
                    {s.name}
                    {s.declining ? <span className="text-danger"> · {tr("افت", "declining")}</span> : null}
                  </td>
                  <td className={td}>
                    <LevelBadge s={s} />
                  </td>
                  <td className={td}>{num(s.open_recommendations)}</td>
                  <td className={td}>
                    <Button variant="ghost" aria-expanded={open === s.student_user_id} onClick={() => setOpen(open === s.student_user_id ? null : s.student_user_id)}>
                      {tr("جزئیات", "Details")}
                    </Button>
                  </td>
                </tr>
              ))}
            </Table>
            {open ? <LearnerPanel key={open} tenantId={tenantId} schoolId={pick.school_id} student={open} units={c.units} onChanged={reload} /> : null}
          </>
        )}
      </Loading>
    </div>
  );
}

function LevelBadge({ s }: { s: Pick<ClassStudent, "intervention" | "override"> }) {
  const tone = s.intervention === "support" ? "danger" : s.intervention === "none" ? "success" : "neutral";
  return (
    <span className="flex flex-wrap items-center gap-1">
      <Badge tone={tone}>{levelLabels[s.intervention] ?? s.intervention}</Badge>
      {s.override ? <Badge>{tr("نظر معلم", "Teacher's call")}</Badge> : null}
    </span>
  );
}

function reasonText(r: { code: string } & Record<string, unknown>): string {
  const label = levelReasonLabels[r.code] ?? r.code;
  if (r.code === "low_mastery_units" && typeof r.count === "number") return `${label}: ${num(r.count)}`;
  if (r.code === "low_attendance" && typeof r.rate === "number") return `${label}: ${pctText(r.rate)}`;
  if (r.code === "declining" && typeof r.recent === "number" && typeof r.previous === "number")
    return `${label}: ${pctText(r.previous)} → ${pctText(r.recent)}`;
  return label;
}

/** One learner for a teacher: units, the engine's suggestions with the teacher's choices, and
 * the teacher's own judgement of need, which always outranks the engine's. */
function LearnerPanel({
  tenantId,
  schoolId,
  student,
  units,
  onChanged,
}: {
  tenantId: string;
  schoolId: string;
  student: string;
  units: UnitState[];
  onChanged: () => Promise<void>;
}) {
  const [state, reload] = useLoad<Learning>(useCallback(() => learning.learner(tenantId, schoolId, student), [tenantId, schoolId, student]));
  const { busy, notice, run } = useSubmit();
  const [level, setLevel] = useState<"" | "none" | "watch" | "support">("");
  const [levelNote, setLevelNote] = useState("");
  const [unitId, setUnitId] = useState(units[0]?.unit_id ?? "");
  const [note, setNote] = useState("");
  const [replacing, setReplacing] = useState<Recommendation | null>(null);

  const refresh = async () => {
    await reload();
    await onChanged();
  };

  async function dismiss(r: Recommendation) {
    if (await run(async () => (await learning.dismiss(tenantId, schoolId, r.id, null), tr("پیشنهاد کنار گذاشته شد و تا ۳۰ روز تکرار نمی‌شود.", "Set aside; it will not come back for 30 days."))))
      await refresh();
  }
  async function suggest(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!unitId || !note.trim()) return;
    const ok = await run(async () => {
      if (replacing) await learning.override(tenantId, schoolId, replacing.id, { unit_id: unitId, note: note.trim() });
      else await learning.suggest(tenantId, schoolId, student, { unit_id: unitId, note: note.trim() });
      return tr("پیشنهاد شما ثبت شد.", "Your suggestion was saved.");
    });
    if (ok) {
      setNote("");
      setReplacing(null);
      await refresh();
    }
  }
  async function saveLevel(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const ok = await run(async () => {
      await learning.setSupport(tenantId, schoolId, student, { level: level || null, note: levelNote.trim() || null });
      return level ? tr("نظر شما درباره نیاز ثبت شد.", "Your judgement was saved.") : tr("نظر قبلی برداشته شد؛ ارزیابی سامانه نمایش داده می‌شود.", "Removed; the engine's view applies again.");
    });
    if (ok) await refresh();
  }

  return (
    <section aria-label={tr("جزئیات دانش‌آموز", "Learner details")} className="flex flex-col gap-4 rounded-[var(--radius-md)] border border-border p-4">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={state}>
        {(l) => (
          <>
            <h3 className="text-base font-bold">{l.student_name}</h3>
            <div className="flex flex-col gap-1 text-sm">
              <span>
                {tr("نیاز: ", "Need: ")}
                <strong>{levelLabels[l.profile.intervention ?? "insufficient_data"]}</strong>
                {l.profile.override ? (
                  <span className="text-text-muted">
                    {" "}
                    · {tr(`نظر ${l.profile.override.by_name}`, `set by ${l.profile.override.by_name}`)}
                    {l.profile.engine_intervention ? tr(`؛ ارزیابی سامانه: ${levelLabels[l.profile.engine_intervention]}`, `; engine: ${levelLabels[l.profile.engine_intervention]}`) : ""}
                  </span>
                ) : null}
              </span>
              {l.profile.reasons && l.profile.reasons.length > 0 ? (
                <ul className="list-inside list-disc text-text-muted" aria-label={tr("دلیل‌ها", "Reasons")}>
                  {l.profile.reasons.map((r, i) => (
                    <li key={i}>{reasonText(r)}</li>
                  ))}
                </ul>
              ) : null}
              {l.profile.override?.note ? <span>{tr("یادداشت: ", "Note: ") + l.profile.override.note}</span> : null}
              {l.profile.recurring_mistakes.length > 0 ? (
                <span className="text-text-muted">
                  {tr("خطاهای تکراری: ", "Recurring mistakes: ") +
                    l.profile.recurring_mistakes.map((m) => `${String(m.tag ?? m.kind)} (${num(m.count)})`).join(tr("، ", ", "))}
                </span>
              ) : null}
            </div>
            <form onSubmit={saveLevel} noValidate aria-label={tr("نظر معلم درباره نیاز", "Teacher's judgement of need")} className="grid gap-3 sm:grid-cols-3">
              <Select id={`lvl-${student}`} label={tr("نظر شما", "Your judgement")} value={level} onChange={(e) => setLevel(e.target.value as typeof level)}>
                <option value="">{tr("بدون نظر (ارزیابی سامانه)", "None (use the engine's)")}</option>
                <option value="none">{levelLabels.none}</option>
                <option value="watch">{levelLabels.watch}</option>
                <option value="support">{levelLabels.support}</option>
              </Select>
              <Field id={`lvl-note-${student}`} label={tr("دلیل (برای ثبت نظر لازم است)", "Reason (needed to set one)")} value={levelNote} onChange={(e) => setLevelNote(e.target.value)} />
              <div className="flex items-end">
                <Button type="submit" busy={busy}>
                  {tr("ثبت نظر", "Save")}
                </Button>
              </div>
            </form>
            <section aria-labelledby={`lp-recs-${student}`} className="flex flex-col gap-2">
              <h4 id={`lp-recs-${student}`} className="text-sm font-bold">
                {tr("پیشنهادها", "Suggestions")}
              </h4>
              {l.recommendations.length === 0 ? (
                <p className="text-sm text-text-muted">{tr("پیشنهاد بازی نیست.", "No open suggestions.")}</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {l.recommendations.map((r) => (
                    <RecLine
                      key={r.id}
                      r={r}
                      actions={
                        r.status === "open" && !r.by_teacher ? (
                          <span className="flex flex-wrap gap-2">
                            <Button variant="ghost" busy={busy} onClick={() => void dismiss(r)}>
                              {tr("کنار گذاشتن", "Set aside")}
                            </Button>
                            <Button variant="ghost" busy={busy} onClick={() => (setReplacing(r), setUnitId(r.unit_id))}>
                              {tr("جایگزینی", "Replace")}
                            </Button>
                          </span>
                        ) : null
                      }
                    />
                  ))}
                </ul>
              )}
            </section>
            <form onSubmit={suggest} noValidate aria-label={replacing ? tr("جایگزینی پیشنهاد", "Replace suggestion") : tr("پیشنهاد معلم", "Teacher's suggestion")} className="flex flex-col gap-3">
              {replacing ? (
                <p className="text-sm">
                  {tr(`جایگزین «${recKindLabels[replacing.kind]}: ${replacing.unit_title}»`, `Replacing "${recKindLabels[replacing.kind]}: ${replacing.unit_title}"`)}{" "}
                  <button type="button" className="underline" onClick={() => setReplacing(null)}>
                    {tr("انصراف", "Cancel")}
                  </button>
                </p>
              ) : null}
              <div className="grid gap-3 sm:grid-cols-2">
                <Select id={`sg-unit-${student}`} label={tr("سرفصل", "Unit")} value={unitId} onChange={(e) => setUnitId(e.target.value)}>
                  {units.map((u) => (
                    <option key={u.unit_id} value={u.unit_id}>
                      {u.title}
                    </option>
                  ))}
                </Select>
                <div className="flex flex-col gap-1.5">
                  <label htmlFor={`sg-note-${student}`} className="text-sm font-medium">
                    {tr("یادداشت برای دانش‌آموز", "Note for the learner")}
                  </label>
                  <textarea id={`sg-note-${student}`} className={area} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
                </div>
              </div>
              <div>
                <Button type="submit" busy={busy} disabled={!unitId || !note.trim()}>
                  {replacing ? tr("ثبت جایگزین", "Save replacement") : tr("افزودن پیشنهاد", "Add suggestion")}
                </Button>
              </div>
            </form>
            <CourseTable courses={l.courses} caption={tr("تسلط", "Mastery")} />
          </>
        )}
      </Loading>
    </section>
  );
}

// --- Quality -----------------------------------------------------------------------------------

function QualityReport({ tenantId, schoolId }: { tenantId: string; schoolId: string }) {
  const [shown, setShown] = useState(false);
  return (
    <section aria-labelledby="lq-title" className="flex flex-col gap-3 border-t border-border pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="lq-title" className="text-sm font-bold">
          {tr("کیفیت پیشنهادها", "Suggestion quality")}
        </h3>
        <Button variant="ghost" aria-expanded={shown} onClick={() => setShown((v) => !v)}>
          {shown ? tr("بستن", "Hide") : tr("نمایش گزارش", "Show report")}
        </Button>
      </div>
      {shown ? <QualityBody tenantId={tenantId} schoolId={schoolId} /> : null}
    </section>
  );
}

function QualityBody({ tenantId, schoolId }: { tenantId: string; schoolId: string }) {
  const [state] = useLoad<Quality>(useCallback(() => learning.quality(tenantId, schoolId), [tenantId, schoolId]));
  return (
    <Loading state={state}>
      {(q) => (
        <div className="flex flex-col gap-3">
          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Stat label={tr("دانش‌آموزان دارای پروفایل", "Learners with a profile")} value={num(q.learners)} />
            <Stat label={tr("پذیرش پیشنهادها", "Suggestions acted on")} value={pctText(q.acceptance_rate)} />
            <Stat label={tr("دقت هشدارها به نظر معلمان", "Flag precision (teachers)")} value={pctText(q.flag_precision)} />
            <Stat label={tr("بدون داده کافی", "Not enough evidence")} value={pctText(q.insufficient_data_share)} />
          </dl>
          <Table caption={tr("نتیجه پیشنهادها", "Suggestion outcomes")} head={[tr("نوع", "Kind"), tr("کل", "Total"), tr("انجام", "Done"), tr("کنار گذاشته", "Set aside"), tr("جایگزین", "Replaced"), tr("تغییر تسلط پس از انجام", "Mastery change when done")]}>
            {q.outcomes.map((o) => (
              <tr key={o.kind}>
                <td className={td}>{recKindLabels[o.kind] ?? o.kind}</td>
                <td className={td}>{num(o.total)}</td>
                <td className={td}>{num(o.done)}</td>
                <td className={td}>{num(o.dismissed)}</td>
                <td className={td}>{num(o.overridden)}</td>
                <td className={td}>{o.mastery_change_done === null ? "—" : pctText(o.mastery_change_done)}</td>
              </tr>
            ))}
          </Table>
          <p className="text-sm">
            {tr(
              `معلمان ${num(q.teacher_overrides)} بار نظر خود را ثبت کرده‌اند (${num(q.overrides_lowering)} کاهش، ${num(q.overrides_raising)} افزایش نیاز).`,
              `Teachers set their own judgement ${q.teacher_overrides} times (${q.overrides_lowering} lower, ${q.overrides_raising} higher).`,
            )}
          </p>
          <Table caption={tr("نرخ هشدار در کلاس‌ها", "Flag rate by class")} head={[tr("کلاس", "Class"), tr("دانش‌آموز", "Learners"), tr("نرخ هشدار", "Flag rate")]}>
            {q.by_classroom.map((g) => (
              <tr key={g.group}>
                <td className={td}>{g.group}</td>
                <td className={td}>{num(g.learners)}</td>
                <td className={td}>{g.rate === null ? tr("گروه کوچک، گزارش نمی‌شود", "Group too small to report") : pctText(g.rate)}</td>
              </tr>
            ))}
          </Table>
          {q.max_rate_ratio !== null && q.max_rate_ratio > 2 ? (
            <Alert>{tr("نرخ هشدار بین کلاس‌ها بیش از دو برابر فرق دارد؛ پیش از اقدام، داده‌ها را بازبینی کنید.", "Flag rates differ more than twofold across classes; review the data before acting.")}</Alert>
          ) : null}
        </div>
      )}
    </Loading>
  );
}

// --- Guardians -------------------------------------------------------------------------------

/** What a guardian reads about learning: plain words, no scores and no machine label. */
export function ChildLearningPanel({ tenantId, child }: { tenantId: string; child: Child["student_user_id"] }) {
  const [state] = useLoad<ChildLearning[]>(useCallback(() => learning.child(tenantId, child), [tenantId, child]));
  return (
    <Loading state={state} empty={(d) => d.length === 0}>
      {(list) => (
        <div className="flex flex-col gap-4">
          {list.map((c, i) => (
            <div key={i} className="flex flex-col gap-2 text-sm">
              <p>
                {tr("روند اخیر: ", "Lately: ")}
                <strong>{trendLabels[c.trend]}</strong>
              </p>
              {c.strengths.length > 0 ? <p>{tr("نقاط قوت: ", "Going well: ") + c.strengths.join(tr("، ", ", "))}</p> : null}
              {c.focus.length > 0 ? <p>{tr("نیازمند تمرین: ", "Needs practice: ") + c.focus.join(tr("، ", ", "))}</p> : null}
              {c.suggestions.length > 0 ? (
                <ul className="list-inside list-disc" aria-label={tr("پیشنهاد برای حمایت در خانه", "Ways to help at home")}>
                  {c.suggestions.map((s) => (
                    <li key={s}>{childSuggestionLabels[s] ?? s}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-text-muted">{tr("فعلاً پیشنهاد خاصی نیست.", "Nothing in particular to suggest right now.")}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </Loading>
  );
}

// --- Units on questions and work, and prerequisites -------------------------------------------

export type UnitOption = { id: string; title: string; course_title: string };

/** The curriculum units of a school, of one subject (null: every subject; "": none yet), for
 * a "unit" picker. */
export function useUnitOptions(tenantId: string, schoolId: string, subjectId: string | null): Load<UnitOption[]> {
  const fetcher = useCallback(async () => {
    if (subjectId === "") return []; // no class chosen yet
    const courses = (await planning.listCourses(tenantId, schoolId)).filter((c) => subjectId === null || c.subject_id === subjectId);
    const lists = await Promise.all(courses.map(async (c) => (await planning.listUnits(tenantId, schoolId, c.id)).map((u) => ({ id: u.id, title: u.title, course_title: c.title }))));
    return lists.flat();
  }, [tenantId, schoolId, subjectId]);
  const [state] = useLoad<UnitOption[]>(fetcher);
  return state;
}

export function UnitSelect({ id, options, value, onChange }: { id: string; options: Load<UnitOption[]>; value: string; onChange: (v: string) => void }) {
  const list = options.kind === "ok" ? options.data : [];
  return (
    <Select id={id} label={tr("سرفصل (برای یادگیری تطبیقی)", "Unit (for adaptive learning)")} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{tr("بدون سرفصل", "No unit")}</option>
      {list.map((u) => (
        <option key={u.id} value={u.id}>
          {u.course_title} · {u.title}
        </option>
      ))}
    </Select>
  );
}

/** Which units of the same course must come before this one. The API refuses a cycle. */
export function PrerequisitesEditor({
  tenantId,
  schoolId,
  unit,
  units,
  canManage,
}: {
  tenantId: string;
  schoolId: string;
  unit: { id: string; title: string };
  units: { id: string; title: string }[];
  canManage: boolean;
}) {
  const [state] = useLoad(useCallback(() => learning.prerequisites(tenantId, schoolId, unit.id), [tenantId, schoolId, unit.id]));
  // null until the teacher ticks something: until then the saved list is what shows.
  const [edited, setEdited] = useState<string[] | null>(null);
  const { busy, notice, run } = useSubmit();
  const chosen = edited ?? (state.kind === "ok" ? state.data.prerequisite_unit_ids : null);
  const others = useMemo(() => units.filter((u) => u.id !== unit.id), [units, unit.id]);
  async function save() {
    if (chosen === null) return;
    await run(async () => (await learning.setPrerequisites(tenantId, schoolId, unit.id, chosen), tr("پیش‌نیازها ذخیره شد.", "Prerequisites saved.")));
  }
  return (
    <fieldset className="flex flex-col gap-2 rounded-[var(--radius-md)] bg-surface-muted p-3 text-sm">
      <legend className="font-bold">{tr(`پیش‌نیازهای «${unit.title}»`, `Prerequisites of "${unit.title}"`)}</legend>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={state}>
        {() =>
          others.length === 0 ? (
            <p className="text-text-muted">{tr("سرفصل دیگری در این درس نیست.", "No other units in this course.")}</p>
          ) : (
            <>
              {others.map((u) => (
                <label key={u.id} className="flex min-h-11 items-center gap-2">
                  <input
                    type="checkbox"
                    className="size-5"
                    disabled={!canManage}
                    checked={chosen?.includes(u.id) ?? false}
                    onChange={(e) => setEdited(e.target.checked ? [...(chosen ?? []), u.id] : (chosen ?? []).filter((x) => x !== u.id))}
                  />
                  {u.title}
                </label>
              ))}
              {canManage ? (
                <div>
                  <Button variant="ghost" busy={busy} onClick={() => void save()}>
                    {tr("ذخیره پیش‌نیازها", "Save prerequisites")}
                  </Button>
                </div>
              ) : null}
            </>
          )
        }
      </Loading>
    </fieldset>
  );
}
