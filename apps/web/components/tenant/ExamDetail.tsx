"use client";

import { useCallback, useState, type FormEvent } from "react";

import { JalaliDateTimeField } from "@/components/JalaliDate";
import {
  exams,
  type AnswerReview,
  type AttemptDetail,
  type AttemptRow,
  type Bank,
  type Difficulty,
  type Exam,
  type ExamAnalytics,
  type ExamQuestion,
  type QuestionFilters,
  type QuestionKind,
  type ScoreEvent,
} from "@/lib/api";
import { ai, type DraftOutput } from "@/lib/ai";
import { formatJalaliDateTime, toLatinDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { attemptStatusLabels, difficultyLabels, examStatusLabels, messageFor, questionKindLabels, resultsPolicyLabels } from "@/lib/messages";

import { Alert, Badge, Button, Field, Select } from "../ui";
import { Section, useSubmit } from "./AcademicsSection";
import { num } from "./AssignmentsSection";
import { describeKey, describeResponse } from "./examText";
import { excerpt, intIn, Pager, QuestionFiltersBar } from "./examShared";
import { DIFFICULTIES, QUESTION_KINDS } from "./QuestionEditor";
import { errorText, Loading, Table, td, useLoad, type Load } from "./shared";

/** A datetime-local value (the device's own time zone) for an ISO time. */
function localInput(iso: string): string {
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

function parsePoints(text: string): number | null {
  const v = toLatinDigits(text.trim()).replace("/", ".");
  if (!v) return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : NaN;
}

export function ExamDetail({
  tenantId,
  schoolId,
  exam,
  banks,
  reload,
  onClose,
}: {
  tenantId: string;
  schoolId: string;
  exam: Exam;
  banks: Bank[];
  reload: () => Promise<void>;
  onClose: () => void;
}) {
  const { busy, notice, run } = useSubmit();
  const [questions, reloadQuestions] = useLoad<ExamQuestion[]>(useCallback(() => exams.examQuestions(tenantId, schoolId, exam.id), [tenantId, schoolId, exam.id]));
  const refresh = () => {
    void reloadQuestions();
    void reload();
  };
  const isDraft = exam.status === "draft";

  return (
    <Section title={tr(`آزمون: ${exam.title}`, `Exam: ${exam.title}`)}>
      <div className="flex flex-col gap-2 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={exam.status === "published" ? "success" : "neutral"}>{examStatusLabels[exam.status]}</Badge>
          <span>{`${exam.classroom_name} — ${exam.subject_name} · ${exam.teacher_name}`}</span>
          {exam.high_stakes ? <Badge tone="danger">{tr("آزمون مهم", "Important exam")}</Badge> : null}
        </div>
        <p>
          {tr(
            `از ${formatJalaliDateTime(exam.opens_at)} تا ${formatJalaliDateTime(exam.closes_at)}، ${num(exam.duration_minutes)} دقیقه، ${num(exam.max_attempts)} بار، ${num(exam.question_count)} سؤال از ${num(exam.max_score)} نمره.`,
            `From ${formatJalaliDateTime(exam.opens_at)} to ${formatJalaliDateTime(exam.closes_at)}, ${exam.duration_minutes} minutes, ${exam.max_attempts} attempt(s), ${exam.question_count} questions worth ${exam.max_score}.`,
          )}
        </p>
        <p className="text-text-muted">
          {tr("نمایش نتیجه: ", "Results: ")}
          {resultsPolicyLabels[exam.results_policy]}
          {exam.results_released ? tr(" (اعلام شد)", " (released)") : ""}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        {isDraft ? (
          <Button
            type="button"
            busy={busy}
            onClick={() => void run(async () => {
              await exams.publish(tenantId, schoolId, exam.id);
              await reload();
              return tr("آزمون منتشر شد و دانش‌آموزان کلاس آن را می‌بینند.", "Exam published; the class can now see it.");
            })}
          >
            {tr("انتشار", "Publish")}
          </Button>
        ) : null}
        {exam.status === "published" ? (
          <Button
            type="button"
            variant="ghost"
            busy={busy}
            onClick={() => void run(async () => {
              await exams.close(tenantId, schoolId, exam.id);
              await reload();
              return tr("آزمون بسته شد و پاسخ‌های باز ثبت نهایی شدند.", "Exam closed; open attempts were finished.");
            })}
          >
            {tr("بستن آزمون", "Close exam")}
          </Button>
        ) : null}
        {!isDraft && !exam.results_released ? (
          <Button
            type="button"
            variant="ghost"
            busy={busy}
            onClick={() => void run(async () => {
              await exams.update(tenantId, schoolId, exam.id, { results_released: true, row_version: exam.row_version });
              await reload();
              return tr("نتیجه‌های تصحیح‌شده برای دانش‌آموزان اعلام شد.", "Graded results were released to students.");
            })}
          >
            {tr("اعلام نتیجه‌ها", "Release results")}
          </Button>
        ) : null}
        <Button
          type="button"
          variant="ghost"
          busy={busy}
          onClick={() => void run(async () => {
            await exams.remove(tenantId, schoolId, exam.id);
            onClose();
            await reload();
            return tr("آزمون حذف شد.", "Exam deleted.");
          })}
        >
          {tr("حذف آزمون", "Delete exam")}
        </Button>
        <Button type="button" variant="ghost" onClick={onClose}>
          {tr("بستن جزئیات", "Close details")}
        </Button>
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}

      {exam.status === "closed" ? null : <ExamSettings tenantId={tenantId} schoolId={schoolId} exam={exam} reload={reload} />}
      <ExamQuestions tenantId={tenantId} schoolId={schoolId} exam={exam} questions={questions} refresh={refresh} />
      {isDraft ? <AddFromBank tenantId={tenantId} schoolId={schoolId} exam={exam} banks={banks} refresh={refresh} /> : null}
      {isDraft ? null : <Results tenantId={tenantId} schoolId={schoolId} exam={exam} reloadExam={reload} />}
      {isDraft ? null : <Analytics tenantId={tenantId} schoolId={schoolId} exam={exam} />}
    </Section>
  );
}

// --- Settings -------------------------------------------------------------------------------

function ExamSettings({ tenantId, schoolId, exam, reload }: { tenantId: string; schoolId: string; exam: Exam; reload: () => Promise<void> }) {
  const isDraft = exam.status === "draft";
  const [title, setTitle] = useState(exam.title);
  const [opens, setOpens] = useState(localInput(exam.opens_at));
  const [closes, setCloses] = useState(localInput(exam.closes_at));
  const [duration, setDuration] = useState(String(exam.duration_minutes));
  const [attempts, setAttempts] = useState(String(exam.max_attempts));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { busy, notice, run } = useSubmit();

  async function save(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!title.trim()) errs.title = tr("عنوان را وارد کنید.", "Enter a title.");
    if (!closes || (isDraft && closes <= opens)) errs.closes = tr("پایان باید بعد از شروع باشد.", "The exam must close after it opens.");
    if (!isDraft && closes && new Date(closes) < new Date(exam.closes_at)) errs.closes = tr("پایان آزمون منتشرشده فقط دیرتر می‌شود.", "A published exam can only close later.");
    const d = intIn(duration, 1, 600);
    const a = intIn(attempts, 1, 10);
    if (isDraft && d === null) errs.duration = tr("مدت را بین ۱ تا ۶۰۰ دقیقه وارد کنید.", "Enter 1 to 600 minutes.");
    if (isDraft && a === null) errs.attempts = tr("دفعات مجاز بین ۱ تا ۱۰ است.", "Allowed attempts are 1 to 10.");
    setErrors(errs);
    if (Object.keys(errs).length) return;
    await run(async () => {
      await exams.update(tenantId, schoolId, exam.id, {
        title: title.trim(),
        closes_at: new Date(closes).toISOString(),
        ...(isDraft ? { opens_at: new Date(opens).toISOString(), duration_minutes: d ?? undefined, max_attempts: a ?? undefined } : {}),
        row_version: exam.row_version,
      });
      await reload();
      return tr("تنظیمات آزمون ذخیره شد.", "Exam settings saved.");
    });
  }

  return (
    <form onSubmit={save} noValidate className="grid gap-3 sm:grid-cols-3" aria-label={tr("تنظیمات آزمون", "Exam settings")}>
      <Field id="exs-title" label={tr("عنوان", "Title")} value={title} error={errors.title} onChange={(e) => setTitle(e.target.value)} />
      {isDraft ? <JalaliDateTimeField id="exs-opens" label={tr("شروع", "Opens")} value={opens} onChange={(v) => setOpens(v)} /> : null}
      <JalaliDateTimeField id="exs-closes" label={tr("پایان", "Closes")} value={closes} error={errors.closes} onChange={(v) => setCloses(v)} />
      {isDraft ? (
        <>
          <Field id="exs-duration" inputMode="numeric" label={tr("مدت (دقیقه)", "Minutes")} value={duration} error={errors.duration} onChange={(e) => setDuration(e.target.value)} />
          <Field id="exs-attempts" inputMode="numeric" label={tr("دفعات مجاز", "Attempts")} value={attempts} error={errors.attempts} onChange={(e) => setAttempts(e.target.value)} />
        </>
      ) : null}
      <div className="flex items-end">
        <Button type="submit" variant="ghost" busy={busy}>
          {tr("ذخیره تنظیمات", "Save settings")}
        </Button>
      </div>
      {notice ? (
        <div className="sm:col-span-3">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
    </form>
  );
}

// --- Questions of the exam ------------------------------------------------------------------

function ExamQuestions({
  tenantId,
  schoolId,
  exam,
  questions,
  refresh,
}: {
  tenantId: string;
  schoolId: string;
  exam: Exam;
  questions: Load<ExamQuestion[]>;
  refresh: () => void;
}) {
  const { notice, run } = useSubmit();
  const isDraft = exam.status === "draft";
  return (
    <div className="flex flex-col gap-2">
      <h4 className="text-sm font-bold">{tr("سؤال‌های آزمون", "Exam questions")}</h4>
      <Loading state={questions} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("سؤال‌های آزمون", "Exam questions")} head={[tr("ردیف", "No."), tr("سؤال", "Question"), tr("نوع", "Kind"), tr("بارم", "Points"), ...(isDraft ? [tr("کارها", "Actions")] : [])]}>
            {list.map((x, i) => (
              <tr key={x.id}>
                <td className={td}>{num(x.position)}</td>
                <td className={td}>{excerpt(x.prompt)}</td>
                <td className={td}>{questionKindLabels[x.kind]}</td>
                <td className={td}>
                  {isDraft ? (
                    <PointsInput
                      label={tr(`بارم سؤال ${x.position}`, `Points for question ${x.position}`)}
                      value={x.points}
                      onCommit={(p) => void run(async () => {
                        await exams.updateExamQuestion(tenantId, schoolId, exam.id, x.id, { points: p });
                        refresh();
                        return tr("بارم ذخیره شد.", "Points saved.");
                      })}
                    />
                  ) : (
                    num(x.points)
                  )}
                </td>
                {isDraft ? (
                  <td className={td}>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        className="text-accent underline disabled:no-underline disabled:opacity-50"
                        disabled={i === 0}
                        aria-label={tr(`بالا بردن سؤال ${x.position}`, `Move question ${x.position} up`)}
                        onClick={() => void run(async () => {
                          await exams.updateExamQuestion(tenantId, schoolId, exam.id, x.id, { position: x.position - 1 });
                          refresh();
                          return tr("ترتیب تغییر کرد.", "Order changed.");
                        })}
                      >
                        ↑
                      </button>
                      <button
                        type="button"
                        className="text-accent underline disabled:no-underline disabled:opacity-50"
                        disabled={i === list.length - 1}
                        aria-label={tr(`پایین بردن سؤال ${x.position}`, `Move question ${x.position} down`)}
                        onClick={() => void run(async () => {
                          await exams.updateExamQuestion(tenantId, schoolId, exam.id, x.id, { position: x.position + 1 });
                          refresh();
                          return tr("ترتیب تغییر کرد.", "Order changed.");
                        })}
                      >
                        ↓
                      </button>
                      <button
                        type="button"
                        className="text-danger underline"
                        onClick={() => void run(async () => {
                          await exams.removeExamQuestion(tenantId, schoolId, exam.id, x.id);
                          refresh();
                          return tr("سؤال از آزمون برداشته شد.", "Question removed from the exam.");
                        })}
                      >
                        {tr("برداشتن", "Remove")}
                      </button>
                    </div>
                  </td>
                ) : null}
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </div>
  );
}

function PointsInput({ label, value, onCommit }: { label: string; value: string; onCommit: (p: number) => void }) {
  const [text, setText] = useState(num(value));
  const [bad, setBad] = useState(false);
  return (
    <input
      aria-label={label}
      aria-invalid={bad ? true : undefined}
      inputMode="decimal"
      className="min-h-11 w-24 rounded-[var(--radius-md)] border border-border bg-surface px-2 text-base aria-[invalid=true]:border-danger"
      value={text}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => {
        const p = parsePoints(text);
        if (p === null || Number.isNaN(p) || p <= 0 || p > 1000) {
          setBad(true);
          return;
        }
        setBad(false);
        if (p !== Number(value)) onCommit(p);
      }}
    />
  );
}

function AddFromBank({ tenantId, schoolId, exam, banks, refresh }: { tenantId: string; schoolId: string; exam: Exam; banks: Bank[]; refresh: () => void }) {
  const [bankId, setBankId] = useState("");
  const bank = banks.find((b) => b.id === bankId) ?? banks[0] ?? null;
  if (!bank) {
    return <p className="text-sm text-text-muted">{tr("برای افزودن سؤال ابتدا یک بانک سؤال بسازید.", "Create a question bank first to add questions.")}</p>;
  }
  return (
    <div className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-border p-4">
      <h4 className="text-sm font-bold">{tr("افزودن سؤال از بانک", "Add questions from a bank")}</h4>
      <div className="max-w-sm">
        <Select id="exq-bank" label={tr("بانک", "Bank")} value={bank.id} onChange={(e) => setBankId(e.target.value)}>
          {banks.map((b) => (
            <option key={b.id} value={b.id}>
              {`${b.title} (${num(b.question_count)})`}
            </option>
          ))}
        </Select>
      </div>
      <RandomPick key={`r-${bank.id}`} tenantId={tenantId} schoolId={schoolId} exam={exam} bank={bank} refresh={refresh} />
      <HandPick key={`h-${bank.id}`} tenantId={tenantId} schoolId={schoolId} exam={exam} bank={bank} refresh={refresh} />
    </div>
  );
}

function RandomPick({ tenantId, schoolId, exam, bank, refresh }: { tenantId: string; schoolId: string; exam: Exam; bank: Bank; refresh: () => void }) {
  const [count, setCount] = useState("5");
  const [difficulty, setDifficulty] = useState("");
  const [kind, setKind] = useState("");
  const [category, setCategory] = useState("");
  const [error, setError] = useState<string | undefined>();
  const { busy, notice, run } = useSubmit();
  return (
    <form
      noValidate
      aria-label={tr("انتخاب تصادفی", "Random selection")}
      className="grid gap-3 sm:grid-cols-5"
      onSubmit={(e) => {
        e.preventDefault();
        const n = intIn(count, 1, 100);
        if (n === null) {
          setError(tr("تعداد بین ۱ تا ۱۰۰ است.", "Choose 1 to 100."));
          return;
        }
        setError(undefined);
        void run(async () => {
          const added = await exams.addRandom(tenantId, schoolId, exam.id, {
            bank_id: bank.id,
            count: n,
            difficulty: (difficulty || undefined) as Difficulty | undefined,
            kind: (kind || undefined) as QuestionKind | undefined,
            category_id: category || undefined,
          });
          refresh();
          return tr(`${num(added.length)} سؤال تصادفی اضافه شد.`, `${added.length} random questions added.`);
        });
      }}
    >
      <Field id="rnd-count" inputMode="numeric" label={tr("تعداد تصادفی", "How many at random")} value={count} error={error} onChange={(e) => setCount(e.target.value)} />
      <Select id="rnd-diff" label={tr("سختی", "Difficulty")} value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
        <option value="">{tr("همه", "All")}</option>
        {DIFFICULTIES.map((k) => (
          <option key={k} value={k}>
            {difficultyLabels[k]}
          </option>
        ))}
      </Select>
      <Select id="rnd-kind" label={tr("نوع", "Kind")} value={kind} onChange={(e) => setKind(e.target.value)}>
        <option value="">{tr("همه", "All")}</option>
        {QUESTION_KINDS.map((k) => (
          <option key={k} value={k}>
            {questionKindLabels[k]}
          </option>
        ))}
      </Select>
      <Select id="rnd-cat" label={tr("دسته", "Category")} value={category} onChange={(e) => setCategory(e.target.value)}>
        <option value="">{tr("همه", "All")}</option>
        {bank.categories.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </Select>
      <div className="flex items-end">
        <Button type="submit" variant="ghost" busy={busy}>
          {tr("افزودن تصادفی", "Add at random")}
        </Button>
      </div>
      {notice ? (
        <div className="sm:col-span-5">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
    </form>
  );
}

function HandPick({ tenantId, schoolId, exam, bank, refresh }: { tenantId: string; schoolId: string; exam: Exam; bank: Bank; refresh: () => void }) {
  const [filters, setFilters] = useState<QuestionFilters>({});
  const [offset, setOffset] = useState(0);
  const [chosen, setChosen] = useState<string[]>([]);
  const { busy, notice, run } = useSubmit();
  const [page] = useLoad(useCallback(() => exams.questions(tenantId, schoolId, bank.id, filters, offset), [tenantId, schoolId, bank.id, filters, offset]));
  return (
    <div className="flex flex-col gap-3">
      <QuestionFiltersBar
        bank={bank}
        filters={filters}
        idPrefix="exq"
        setFilter={(f) => {
          setOffset(0);
          setFilters((x) => ({ ...x, ...f }));
        }}
      />
      <Loading state={page} empty={(d) => d.items.length === 0}>
        {(p) => (
          <>
            <Table caption={tr("سؤال‌های بانک برای انتخاب", "Bank questions to choose")} head={[tr("انتخاب", "Choose"), tr("سؤال", "Question"), tr("نوع", "Kind"), tr("سختی", "Difficulty"), tr("بارم", "Points")]}>
              {p.items
                .filter((q) => !q.archived)
                .map((q) => (
                  <tr key={q.id}>
                    <td className={td}>
                      <input
                        type="checkbox"
                        aria-label={tr(`انتخاب: ${excerpt(q.prompt, 40)}`, `Choose: ${excerpt(q.prompt, 40)}`)}
                        checked={chosen.includes(q.id)}
                        onChange={(e) => setChosen((c) => (e.target.checked ? [...c, q.id] : c.filter((x) => x !== q.id)))}
                      />
                    </td>
                    <td className={td}>{excerpt(q.prompt)}</td>
                    <td className={td}>{questionKindLabels[q.kind]}</td>
                    <td className={td}>{difficultyLabels[q.difficulty]}</td>
                    <td className={td}>{num(q.points)}</td>
                  </tr>
                ))}
            </Table>
            <Pager total={p.total} limit={p.limit} offset={p.offset} setOffset={setOffset} />
          </>
        )}
      </Loading>
      <div>
        <Button
          type="button"
          busy={busy}
          disabled={chosen.length === 0}
          onClick={() => void run(async () => {
            await exams.addQuestions(tenantId, schoolId, exam.id, chosen);
            setChosen([]);
            refresh();
            return tr("سؤال‌های انتخابی به آزمون اضافه شدند.", "The chosen questions were added.");
          })}
        >
          {tr(`افزودن ${num(chosen.length)} سؤال انتخابی`, `Add ${chosen.length} chosen`)}
        </Button>
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </div>
  );
}

// --- Results and grading --------------------------------------------------------------------

function Results({ tenantId, schoolId, exam, reloadExam }: { tenantId: string; schoolId: string; exam: Exam; reloadExam: () => Promise<void> }) {
  const [rows, reload] = useLoad<AttemptRow[]>(useCallback(() => exams.results(tenantId, schoolId, exam.id), [tenantId, schoolId, exam.id]));
  const [openId, setOpenId] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-3">
      <h4 className="text-sm font-bold">{tr("پاسخ‌نامه‌ها و تصحیح", "Attempts and grading")}</h4>
      <Loading state={rows} empty={(d) => d.length === 0}>
        {(list) => (
          <Table
            caption={tr("پاسخ‌نامه‌ها", "Attempts")}
            head={[tr("دانش‌آموز", "Student"), tr("بار", "Attempt"), tr("وضعیت", "Status"), tr("پایان", "Finished"), tr("نمره", "Score"), tr("منتظر تصحیح", "To grade")]}
          >
            {list.map((r) => (
              <tr key={r.id}>
                <td className={td}>
                  <button type="button" className="text-accent underline" onClick={() => setOpenId(r.id)}>
                    {r.student_name}
                  </button>
                </td>
                <td className={td}>{num(r.number)}</td>
                <td className={td}>
                  <Badge tone={r.status === "graded" ? "success" : "neutral"}>{attemptStatusLabels[r.status]}</Badge>
                  {r.auto_submitted ? <span className="ms-2 text-xs text-text-muted">{tr("پایان زمان", "time ran out")}</span> : null}
                </td>
                <td className={td}>{r.submitted_at ? formatJalaliDateTime(r.submitted_at) : "—"}</td>
                <td className={td}>{r.score === null ? "—" : `${num(r.score)} / ${num(r.max_score)}`}</td>
                <td className={td}>{r.pending_review ? num(r.pending_review) : "—"}</td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {openId ? (
        <AttemptGrader
          key={openId}
          tenantId={tenantId}
          schoolId={schoolId}
          exam={exam}
          attemptId={openId}
          onSaved={() => {
            void reload();
            void reloadExam();
          }}
          onClose={() => setOpenId(null)}
        />
      ) : null}
    </div>
  );
}

function AttemptGrader({
  tenantId,
  schoolId,
  exam,
  attemptId,
  onSaved,
  onClose,
}: {
  tenantId: string;
  schoolId: string;
  exam: Exam;
  attemptId: string;
  onSaved: () => void;
  onClose: () => void;
}) {
  const [detail, reload] = useLoad<AttemptDetail>(useCallback(() => exams.attempt(tenantId, schoolId, exam.id, attemptId), [tenantId, schoolId, exam.id, attemptId]));
  return (
    <Loading state={detail}>
      {(a) => (
        <GradeForm
          key={`${a.id}-${a.score ?? ""}-${a.status}`}
          tenantId={tenantId}
          schoolId={schoolId}
          exam={exam}
          attempt={a}
          onSaved={() => {
            void reload();
            onSaved();
          }}
          onClose={onClose}
        />
      )}
    </Loading>
  );
}

function GradeForm({
  tenantId,
  schoolId,
  exam,
  attempt,
  onSaved,
  onClose,
}: {
  tenantId: string;
  schoolId: string;
  exam: Exam;
  attempt: AttemptDetail;
  onSaved: () => void;
  onClose: () => void;
}) {
  const [points, setPoints] = useState<Record<string, string>>(() =>
    Object.fromEntries(attempt.answers.map((x) => [x.exam_question_id, x.final_points === null ? "" : num(x.final_points)])),
  );
  const [feedback, setFeedback] = useState<Record<string, string>>(() => Object.fromEntries(attempt.answers.map((x) => [x.exam_question_id, x.feedback ?? ""])));
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [history, setHistory] = useState<ScoreEvent[] | null>(null);
  const { busy, notice, run } = useSubmit();
  const inProgress = attempt.status === "in_progress";
  const [assistant] = useLoad<boolean>(useCallback(() => ai.status(tenantId).then((s) => s.assistant_available, () => false), [tenantId]));
  const canSuggest = assistant.kind === "ok" && assistant.data;

  async function save(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    const changes: { exam_question_id: string; points: number; feedback: string | null }[] = [];
    let changesScore = false;
    for (const x of attempt.answers) {
      const text = points[x.exam_question_id] ?? "";
      const p = parsePoints(text);
      const fb = (feedback[x.exam_question_id] ?? "").trim();
      if (p === null) {
        if (x.final_points === null) continue;
        errs[x.exam_question_id] = tr("نمره را وارد کنید.", "Enter a score.");
        continue;
      }
      if (Number.isNaN(p) || p < 0 || p > Number(x.points)) {
        errs[x.exam_question_id] = tr(`نمره بین ۰ و ${num(x.points)} است.`, `A score is 0 to ${x.points}.`);
        continue;
      }
      const same = x.final_points !== null && Number(x.final_points) === p;
      if (same && x.manual_points !== null && fb === (x.feedback ?? "")) continue;
      if (x.final_points !== null && !same) changesScore = true;
      changes.push({ exam_question_id: x.exam_question_id, points: p, feedback: fb || null });
    }
    if (changesScore && !reason.trim()) errs.reason = tr("دلیل تغییر نمره را بنویسید؛ در تاریخچه می‌ماند.", "Say why a score changes; it stays in the history.");
    setErrors(errs);
    if (Object.keys(errs).length) return;
    const ok = await run(async () => {
      await exams.grade(tenantId, schoolId, exam.id, attempt.id, { answers: changes, reason: reason.trim() || null });
      return tr("تصحیح ذخیره شد.", "Grading saved.");
    });
    if (ok) onSaved();
  }

  return (
    <form onSubmit={save} noValidate className="flex flex-col gap-4 rounded-[var(--radius-md)] border border-border p-4" aria-label={tr(`تصحیح ${attempt.student_name}`, `Grade ${attempt.student_name}`)}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-bold">{attempt.student_name}</span>
        <span>{tr(`بار ${num(attempt.number)}`, `attempt ${attempt.number}`)}</span>
        <Badge tone={attempt.status === "graded" ? "success" : "neutral"}>{attemptStatusLabels[attempt.status]}</Badge>
        <span>{attempt.score === null ? "" : `${num(attempt.score)} / ${num(attempt.max_score)}`}</span>
      </div>
      {inProgress ? <p className="text-sm text-text-muted">{tr("دانش‌آموز هنوز در حال پاسخ دادن است؛ پس از پایان تصحیح کنید.", "The student is still answering; grade after the attempt ends.")}</p> : null}
      <ol className="flex flex-col gap-4">
        {attempt.answers.map((x) => (
          <li key={x.exam_question_id} className="flex flex-col gap-2 border-t border-border pt-3 text-sm">
            <p className="font-medium">
              {`${num(x.position)}. `}
              <span className="whitespace-pre-wrap">{x.prompt}</span>
              <span className="ms-2 text-xs text-text-muted">{`(${questionKindLabels[x.kind]}، ${num(x.points)} ${tr("نمره", "pts")})`}</span>
            </p>
            <p>
              <span className="text-text-muted">{tr("پاسخ: ", "Answer: ")}</span>
              <span className="whitespace-pre-wrap">{describeResponse(x.kind, x.data, x.response)}</span>
            </p>
            {x.kind === "essay" ? null : (
              <p>
                <span className="text-text-muted">{tr("کلید: ", "Key: ")}</span>
                {describeKey(x.kind, x.data, x.key)}
                <span className="ms-2 text-xs text-text-muted">{x.auto_points === null ? "" : tr(`(نمره خودکار ${num(x.auto_points)})`, `(automatic ${x.auto_points})`)}</span>
              </p>
            )}
            {inProgress ? null : (
              <div className="grid gap-2 sm:grid-cols-[8rem_1fr]">
                <Field
                  id={`g-${x.exam_question_id}`}
                  inputMode="decimal"
                  label={tr("نمره", "Score")}
                  value={points[x.exam_question_id] ?? ""}
                  error={errors[x.exam_question_id]}
                  onChange={(e) => setPoints((p) => ({ ...p, [x.exam_question_id]: e.target.value }))}
                />
                <Field
                  id={`gf-${x.exam_question_id}`}
                  label={tr("بازخورد (اختیاری)", "Feedback (optional)")}
                  value={feedback[x.exam_question_id] ?? ""}
                  onChange={(e) => setFeedback((f) => ({ ...f, [x.exam_question_id]: e.target.value }))}
                />
              </div>
            )}
            {!inProgress && canSuggest && x.kind === "essay" && x.response ? (
              <EssaySuggestion
                tenantId={tenantId}
                schoolId={schoolId}
                examId={exam.id}
                attemptId={attempt.id}
                answer={x}
                onUse={(pts, text) => {
                  setPoints((p) => ({ ...p, [x.exam_question_id]: num(pts) }));
                  setFeedback((f) => ({ ...f, [x.exam_question_id]: text }));
                }}
              />
            ) : null}
          </li>
        ))}
      </ol>
      {inProgress ? null : (
        <>
          <Field
            id="g-reason"
            label={tr("دلیل تغییر نمره (برای تغییر نمره‌ای که ثبت شده لازم است)", "Reason for a change (needed to change a recorded score)")}
            value={reason}
            error={errors.reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" busy={busy}>
              {exam.high_stakes && attempt.status === "submitted" ? tr("تأیید و ثبت نمره", "Confirm and record") : tr("ذخیره تصحیح", "Save grading")}
            </Button>
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                exams.scoreHistory(tenantId, schoolId, exam.id, attempt.id).then(setHistory, () => setHistory([]));
              }}
            >
              {tr("تاریخچه تغییر نمره", "Score history")}
            </Button>
            <Button type="button" variant="ghost" onClick={onClose}>
              {tr("بستن", "Close")}
            </Button>
          </div>
        </>
      )}
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {history ? (
        history.length === 0 ? (
          <p className="text-sm text-text-muted">{tr("تغییری ثبت نشده است.", "No changes recorded.")}</p>
        ) : (
          <Table caption={tr("تاریخچه تغییر نمره", "Score history")} head={[tr("زمان", "When"), tr("سؤال", "Question"), tr("از", "From"), tr("به", "To"), tr("دلیل", "Reason")]}>
            {history.map((h) => (
              <tr key={h.id}>
                <td className={td}>{formatJalaliDateTime(h.created_at)}</td>
                <td className={td}>{num(attempt.answers.find((x) => x.exam_question_id === h.exam_question_id)?.position ?? "—")}</td>
                <td className={td}>{h.old_points === null ? "—" : num(h.old_points)}</td>
                <td className={td}>{num(h.new_points)}</td>
                <td className={td}>{h.reason ?? "—"}</td>
              </tr>
            ))}
          </Table>
        )
      ) : null}
    </form>
  );
}

/**
 * An AI suggestion for one essay answer: a score and feedback the teacher may copy into the
 * form. Nothing is saved until the teacher saves the grading; the student's name is not sent.
 */
function EssaySuggestion({
  tenantId,
  schoolId,
  examId,
  attemptId,
  answer,
  onUse,
}: {
  tenantId: string;
  schoolId: string;
  examId: string;
  attemptId: string;
  answer: AnswerReview;
  onUse: (points: number, feedback: string) => void;
}) {
  const [rubric, setRubric] = useState("");
  const [result, setResult] = useState<DraftOutput | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function ask() {
    setBusy(true);
    setError(null);
    try {
      const d = await ai.essayFeedback(tenantId, schoolId, examId, { attempt_id: attemptId, exam_question_id: answer.exam_question_id, rubric: rubric.trim() || null });
      if (d.status === "ready" && d.output) setResult(d.output);
      else setError(messageFor(d.error_code ?? "ai_unavailable"));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="rounded-[var(--radius-md)] border border-border p-3">
      <summary className="cursor-pointer text-sm font-medium">{tr("پیشنهاد دستیار هوشمند", "AI assistant's suggestion")}</summary>
      <div className="mt-3 flex flex-col gap-3">
        <Field
          id={`rub-${answer.exam_question_id}`}
          label={tr("معیار تصحیح (اختیاری)", "Rubric (optional)")}
          value={rubric}
          maxLength={4000}
          onChange={(e) => setRubric(e.target.value)}
        />
        <div>
          <Button type="button" variant="ghost" busy={busy} onClick={() => void ask()}>
            {tr("پیشنهاد بده", "Suggest")}
          </Button>
        </div>
        {error ? <Alert>{error}</Alert> : null}
        {result ? (
          <div className="flex flex-col gap-2 text-sm">
            <p>
              <span className="text-text-muted">{tr("نمره پیشنهادی: ", "Suggested score: ")}</span>
              <span className="font-bold">{`${num(result.suggested_points ?? 0)} / ${num(answer.points)}`}</span>
            </p>
            {result.strengths?.length ? (
              <div>
                <p className="text-text-muted">{tr("نقاط قوت", "Strengths")}</p>
                <ul className="ms-4 list-disc">
                  {result.strengths.map((t, i) => (
                    <li key={i}>{t}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            {result.improvements?.length ? (
              <div>
                <p className="text-text-muted">{tr("جای بهتر شدن", "To improve")}</p>
                <ul className="ms-4 list-disc">
                  {result.improvements.map((t, i) => (
                    <li key={i}>{t}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            {result.feedback_for_student ? <p className="whitespace-pre-wrap">{result.feedback_for_student}</p> : null}
            <p className="text-xs text-text-muted">{tr("این فقط پیشنهاد است؛ نمره را خودتان تعیین و ذخیره می‌کنید.", "This is only a suggestion; you decide and save the score.")}</p>
            <div>
              <Button type="button" variant="ghost" onClick={() => onUse(result.suggested_points ?? 0, result.feedback_for_student ?? "")}>
                {tr("استفاده در فرم تصحیح", "Use in the grading form")}
              </Button>
            </div>
          </div>
        ) : null}
      </div>
    </details>
  );
}

// --- Analytics ------------------------------------------------------------------------------

function Analytics({ tenantId, schoolId, exam }: { tenantId: string; schoolId: string; exam: Exam }) {
  const [stats] = useLoad<ExamAnalytics>(useCallback(() => exams.analytics(tenantId, schoolId, exam.id), [tenantId, schoolId, exam.id]));
  return (
    <div className="flex flex-col gap-3">
      <h4 className="text-sm font-bold">{tr("تحلیل نتایج", "Results analysis")}</h4>
      <Loading state={stats}>
        {(s) => {
          const peak = Math.max(1, ...s.distribution.map((b) => b.count));
          const show = (v: string | null) => (v === null ? "—" : num(v));
          return (
            <>
              <p className="text-sm">
                {tr(
                  `${num(s.finished)} از ${num(s.students)} دانش‌آموز نمره دارند (${exam.attempt_policy === "best" ? "بهترین" : "آخرین"} بار). میانگین ${show(s.average)}، میانه ${show(s.median)}، کمترین ${show(s.lowest)}، بیشترین ${show(s.highest)} از ${num(s.max_score)}.`,
                  `${s.finished} of ${s.students} students have a score (${exam.attempt_policy} attempt). Average ${s.average ?? "—"}, median ${s.median ?? "—"}, lowest ${s.lowest ?? "—"}, highest ${s.highest ?? "—"} of ${s.max_score}.`,
                )}
                {s.pending_review ? tr(` ${num(s.pending_review)} پاسخ‌نامه منتظر تصحیح است.`, ` ${s.pending_review} attempts await grading.`) : ""}
              </p>
              {s.finished ? (
                <ul aria-label={tr("توزیع نمره‌ها", "Score distribution")} className="flex flex-col gap-1 text-sm">
                  {s.distribution.map((b) => (
                    <li key={b.low} className="flex items-center gap-2">
                      <span className="w-28 shrink-0">{`${num(b.low)}–${num(b.high)}`}</span>
                      <span aria-hidden="true" className="h-3 rounded bg-primary" style={{ width: `${(b.count / peak) * 60}%`, minWidth: b.count ? "0.5rem" : 0 }} />
                      <span>{tr(`${num(b.count)} نفر`, `${b.count}`)}</span>
                    </li>
                  ))}
                </ul>
              ) : null}
              <Table
                caption={tr("تحلیل سؤال‌ها", "Question analysis")}
                head={[tr("ردیف", "No."), tr("سؤال", "Question"), tr("پاسخ داده", "Answered"), tr("میانگین نمره", "Average"), tr("درصد درست", "Correct"), tr("گزینه‌ها", "Options")]}
              >
                {s.questions.map((x) => (
                  <tr key={x.exam_question_id}>
                    <td className={td}>{num(x.position)}</td>
                    <td className={td}>{excerpt(x.prompt, 60)}</td>
                    <td className={td}>{num(x.answered)}</td>
                    <td className={td}>{x.average_points === null ? "—" : `${num(x.average_points)} / ${num(x.points)}`}</td>
                    <td className={td}>{x.correct_rate === null ? "—" : `${num(Math.round(x.correct_rate * 100))}٪`}</td>
                    <td className={td}>
                      {x.options
                        ? x.options.map((o) => (
                            <span key={o.id} className={`me-3 inline-block ${o.correct ? "font-bold text-success" : ""}`}>
                              {`${excerpt(o.text, 20)}: ${num(o.count)}`}
                            </span>
                          ))
                        : "—"}
                    </td>
                  </tr>
                ))}
              </Table>
            </>
          );
        }}
      </Loading>
    </div>
  );
}
