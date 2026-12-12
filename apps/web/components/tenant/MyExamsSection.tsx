"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, exams, type MyExam, type MyExamRow, type Paper, type PaperQuestion } from "@/lib/api";
import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { attemptStatusLabels, examStateLabels } from "@/lib/messages";

import { Alert, Badge, Button, Card } from "../ui";
import { Section, useSubmit } from "./AcademicsSection";
import { num } from "./AssignmentsSection";
import { describeKey, describeResponse, type Option, type Resp } from "./examText";
import { errorText, Loading, Table, td, useLoad } from "./shared";

const AUTOSAVE_MS = 1500;
const input = "min-h-11 w-full min-w-0 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-base";

/** The learner's exams: what is open, taking an attempt, and the results once released. */
export function MyExamsSection({ tenantId }: { tenantId: string }) {
  const [rows, reload] = useLoad<MyExamRow[]>(useCallback(() => exams.mine(tenantId), [tenantId]));
  const [openId, setOpenId] = useState<string | null>(null);
  return (
    <Card title={tr("آزمون‌های من", "My exams")}>
      <div className="flex flex-col gap-5">
        <Loading state={rows} empty={(d) => d.length === 0}>
          {(list) => (
            <Table
              caption={tr("آزمون‌های من", "My exams")}
              head={[tr("عنوان", "Title"), tr("درس", "Subject"), tr("زمان", "When"), tr("وضعیت", "Status"), tr("دفعات", "Attempts"), tr("نمره", "Score")]}
            >
              {list.map((r) => (
                <tr key={r.id}>
                  <td className={td}>
                    <button type="button" className="text-accent underline" onClick={() => setOpenId(r.id)}>
                      {r.title}
                    </button>
                  </td>
                  <td className={td}>{`${r.subject_name} · ${r.teacher_name}`}</td>
                  <td className={td}>
                    {formatJalaliDateTime(r.opens_at)}
                    <br />
                    <span className="text-xs text-text-muted">{tr(`تا ${formatJalaliDateTime(r.closes_at)}، ${num(r.duration_minutes)} دقیقه`, `until ${formatJalaliDateTime(r.closes_at)}, ${r.duration_minutes} min`)}</span>
                  </td>
                  <td className={td}>
                    <Badge tone={r.open_attempt_id ? "danger" : r.state === "open" ? "success" : "neutral"}>
                      {r.open_attempt_id ? tr("در حال پاسخ", "In progress") : examStateLabels[r.state]}
                    </Badge>
                  </td>
                  <td className={td}>{`${num(r.attempts_used)} / ${num(r.max_attempts)}`}</td>
                  <td className={td}>{r.results_visible && r.score !== null ? `${num(r.score)} / ${num(r.max_score)}` : "—"}</td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
        {openId ? <MyExamDetail key={openId} tenantId={tenantId} examId={openId} onChanged={() => void reload()} onClose={() => setOpenId(null)} /> : null}
      </div>
    </Card>
  );
}

function MyExamDetail({ tenantId, examId, onChanged, onClose }: { tenantId: string; examId: string; onChanged: () => void; onClose: () => void }) {
  const [exam, reload] = useLoad<MyExam>(useCallback(() => exams.myOne(tenantId, examId), [tenantId, examId]));
  const [attemptId, setAttemptId] = useState<string | null>(null);
  const { busy, notice, run } = useSubmit();
  const changed = () => {
    void reload();
    onChanged();
  };
  return (
    <Loading state={exam}>
      {(x) => (
        <Section title={x.title}>
          <div className="flex flex-col gap-1 text-sm">
            <p>{`${x.subject_name} · ${x.teacher_name} · ${x.classroom_name}`}</p>
            <p>
              {tr(
                `از ${formatJalaliDateTime(x.opens_at)} تا ${formatJalaliDateTime(x.closes_at)}؛ ${num(x.question_count)} سؤال، ${num(x.duration_minutes)} دقیقه پس از شروع، ${num(x.max_attempts)} بار.`,
                `From ${formatJalaliDateTime(x.opens_at)} to ${formatJalaliDateTime(x.closes_at)}; ${x.question_count} questions, ${x.duration_minutes} minutes once started, ${x.max_attempts} attempt(s).`,
              )}
            </p>
            {x.instructions ? <p className="whitespace-pre-wrap">{x.instructions}</p> : null}
            {x.high_stakes ? <p className="text-text-muted">{tr("نمره این آزمون پس از بررسی معلم نهایی می‌شود.", "This exam's score is final only after the teacher reviews it.")}</p> : null}
            {x.results_visible && x.score !== null ? <p className="font-bold">{tr(`نمره شما: ${num(x.score)} از ${num(x.max_score)}`, `Your score: ${x.score} of ${x.max_score}`)}</p> : null}
          </div>
          {x.attempts.length ? (
            <Table caption={tr("دفعات شرکت", "Attempts")} head={[tr("بار", "Attempt"), tr("شروع", "Started"), tr("وضعیت", "Status"), tr("نمره", "Score"), tr("پاسخ‌نامه", "Paper")]}>
              {x.attempts.map((a) => (
                <tr key={a.id}>
                  <td className={td}>{num(a.number)}</td>
                  <td className={td}>{formatJalaliDateTime(a.started_at)}</td>
                  <td className={td}>{attemptStatusLabels[a.status]}</td>
                  <td className={td}>{a.score === null ? "—" : `${num(a.score)} / ${num(x.max_score)}`}</td>
                  <td className={td}>
                    <button type="button" className="text-accent underline" onClick={() => setAttemptId(a.id)}>
                      {a.status === "in_progress" ? tr("ادامه پاسخ", "Continue") : tr("مشاهده", "View")}
                    </button>
                  </td>
                </tr>
              ))}
            </Table>
          ) : null}
          <div className="flex flex-wrap gap-2">
            {x.can_start ? (
              <Button
                type="button"
                busy={busy}
                onClick={() => void run(async () => {
                  const p = await exams.start(tenantId, x.id);
                  setAttemptId(p.id);
                  changed();
                  return tr("آزمون شروع شد. پاسخ‌ها خودکار ذخیره می‌شوند.", "The exam has started. Answers save automatically.");
                })}
              >
                {x.open_attempt_id ? tr("ادامه آزمون", "Continue the exam") : tr("شروع آزمون", "Start the exam")}
              </Button>
            ) : null}
            <Button type="button" variant="ghost" onClick={onClose}>
              {tr("بستن", "Close")}
            </Button>
          </div>
          {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
          {attemptId ? <AttemptView key={attemptId} tenantId={tenantId} examId={x.id} attemptId={attemptId} onFinished={changed} /> : null}
        </Section>
      )}
    </Loading>
  );
}

type Loaded = { paper: Paper; skew: number };

function AttemptView({ tenantId, examId, attemptId, onFinished }: { tenantId: string; examId: string; attemptId: string; onFinished: () => void }) {
  const [state, reload] = useLoad<Loaded>(
    useCallback(
      () => exams.paper(tenantId, examId, attemptId).then((paper) => ({ paper, skew: Date.parse(paper.server_time) - Date.now() })),
      [tenantId, examId, attemptId],
    ),
  );
  return (
    <Loading state={state}>
      {({ paper, skew }) =>
        paper.status === "in_progress" ? (
          <ExamPaper
            key={paper.id}
            tenantId={tenantId}
            paper={paper}
            skew={skew}
            onDone={() => {
              void reload();
              onFinished();
            }}
          />
        ) : (
          <FinishedPaper tenantId={tenantId} paper={paper} />
        )
      }
    </Loading>
  );
}

function remainingText(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(total / 60);
  const s = total % 60;
  const text = `${m}:${String(s).padStart(2, "0")}`;
  return tr(toPersianDigits(text), text);
}

type SaveState = "idle" | "saving" | "saved" | "error";

/** Answering: autosave with a revision per question (an older save never wins), a timer by
 * the server's clock, and a finish that saves what is left first. */
function ExamPaper({ tenantId, paper, skew, onDone }: { tenantId: string; paper: Paper; skew: number; onDone: () => void }) {
  const [answers, setAnswers] = useState<Record<string, { response: Resp | null; revision: number }>>(() =>
    Object.fromEntries(paper.questions.map((q) => [q.exam_question_id, { response: q.response, revision: q.revision }])),
  );
  const [dirty, setDirty] = useState<Record<string, number>>({});
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [left, setLeft] = useState<number | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [finishing, setFinishing] = useState(false);
  const deadline = Date.parse(paper.deadline_at);
  const ended = useRef(false);

  const flush = useCallback(
    async (current: typeof answers, pending: Record<string, number>): Promise<boolean> => {
      const ids = Object.keys(pending);
      if (ids.length === 0) return true;
      const sent = ids.map((id) => ({ exam_question_id: id, response: current[id]!.response, revision: current[id]!.revision }));
      setSaveState("saving");
      try {
        await exams.save(tenantId, paper.exam_id, paper.id, sent);
        setDirty((d) => {
          const next = { ...d };
          for (const s of sent) if ((next[s.exam_question_id] ?? 0) <= s.revision) delete next[s.exam_question_id];
          return next;
        });
        setSaveState("saved");
        return true;
      } catch (err) {
        setSaveState("error");
        if (err instanceof ApiError && err.code === "attempt_closed") {
          ended.current = true;
          onDone();
        } else setError(errorText(err));
        return false;
      }
    },
    [tenantId, paper.exam_id, paper.id, onDone],
  );

  const finish = useCallback(async () => {
    setFinishing(true);
    setError(null);
    await flush(answers, dirty);
    try {
      await exams.finish(tenantId, paper.exam_id, paper.id);
      ended.current = true;
      onDone();
    } catch (err) {
      setError(errorText(err));
      setFinishing(false);
    }
  }, [answers, dirty, flush, tenantId, paper.exam_id, paper.id, onDone]);

  // Autosave shortly after the last change.
  useEffect(() => {
    if (Object.keys(dirty).length === 0) return;
    const h = window.setTimeout(() => void flush(answers, dirty), AUTOSAVE_MS);
    return () => window.clearTimeout(h);
  }, [answers, dirty, flush]);

  // The timer follows the server's clock; at zero the attempt is handed in.
  const finishRef = useRef(finish);
  useEffect(() => {
    finishRef.current = finish;
  }, [finish]);
  useEffect(() => {
    const tick = () => {
      const ms = deadline - (Date.now() + skew);
      setLeft(ms);
      if (ms <= 0 && !ended.current) {
        ended.current = true;
        void finishRef.current();
      }
    };
    const first = window.setTimeout(tick, 0);
    const h = window.setInterval(tick, 1000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(h);
    };
  }, [deadline, skew]);

  const change = (id: string, response: Resp | null) => {
    const revision = (answers[id]?.revision ?? 0) + 1;
    setAnswers((a) => ({ ...a, [id]: { response, revision } }));
    setDirty((d) => ({ ...d, [id]: revision }));
  };
  const unsaved = Object.keys(dirty).length;
  const answered = Object.values(answers).filter((a) => a.response !== null).length;

  return (
    <div className="flex flex-col gap-4" aria-label={tr("برگه آزمون", "Exam paper")} role="region">
      <div className="sticky top-0 z-10 flex flex-wrap items-center gap-3 rounded-[var(--radius-md)] border border-border bg-surface p-3 text-sm">
        <span role="timer" aria-live="off" aria-label={tr("زمان باقی‌مانده", "Time left")} className={`font-bold ${left !== null && left < 60_000 ? "text-danger" : ""}`}>
          {left === null ? "…" : remainingText(left)}
        </span>
        <span>{tr(`${num(answered)} از ${num(paper.questions.length)} پاسخ داده شده`, `${answered} of ${paper.questions.length} answered`)}</span>
        <span aria-live="polite" className="text-text-muted">
          {saveState === "saving"
            ? tr("در حال ذخیره…", "Saving…")
            : saveState === "error"
              ? tr("ذخیره نشد؛ دوباره تلاش می‌شود.", "Not saved; will retry.")
              : unsaved
                ? tr("تغییرات ذخیره‌نشده", "Unsaved changes")
                : saveState === "saved"
                  ? tr("همه پاسخ‌ها ذخیره شد", "All answers saved")
                  : ""}
        </span>
      </div>
      <ol className="flex flex-col gap-5">
        {paper.questions.map((q) => (
          <li key={q.exam_question_id} className="flex flex-col gap-2 border-t border-border pt-3">
            <QuestionHead tenantId={tenantId} q={q} />
            <AnswerInput q={q} value={answers[q.exam_question_id]?.response ?? null} onChange={(r) => change(q.exam_question_id, r)} />
          </li>
        ))}
      </ol>
      {error ? <Alert>{error}</Alert> : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="ghost" disabled={unsaved === 0} onClick={() => void flush(answers, dirty)}>
          {tr("ذخیره پاسخ‌ها", "Save answers")}
        </Button>
        {confirming ? (
          <>
            <span className="text-sm">{tr("پس از پایان، پاسخ‌ها دیگر تغییر نمی‌کنند. مطمئنید؟", "Answers cannot change after you finish. Are you sure?")}</span>
            <Button type="button" busy={finishing} onClick={() => void finish()}>
              {tr("بله، پایان آزمون", "Yes, finish")}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setConfirming(false)}>
              {tr("ادامه پاسخ", "Keep answering")}
            </Button>
          </>
        ) : (
          <Button type="button" onClick={() => setConfirming(true)}>
            {tr("پایان آزمون", "Finish the exam")}
          </Button>
        )}
      </div>
    </div>
  );
}

function QuestionHead({ tenantId, q }: { tenantId: string; q: PaperQuestion }) {
  return (
    <>
      <p className="text-sm font-medium">
        {`${num(q.number)}. `}
        <span className="whitespace-pre-wrap">{q.prompt}</span>
        <span className="ms-2 text-xs text-text-muted">{tr(`(${num(q.points)} نمره)`, `(${q.points} pts)`)}</span>
      </p>
      {q.image ? <QuestionImage key={q.image.id} tenantId={tenantId} imageId={q.image.id} number={q.number} /> : null}
    </>
  );
}

function QuestionImage({ tenantId, imageId, number }: { tenantId: string; imageId: string; number: number }) {
  const [link] = useLoad(useCallback(() => exams.imageLink(tenantId, imageId), [tenantId, imageId]));
  if (link.kind === "error") return <Alert>{link.msg}</Alert>;
  if (link.kind === "loading") return <p className="text-xs text-text-muted">{tr("در حال بارگذاری تصویر…", "Loading image…")}</p>;
  return (
    // A short-lived, signed link from the API; not a static asset for next/image.
    // eslint-disable-next-line @next/next/no-img-element
    <img src={link.data.url} alt={tr(`تصویر سؤال ${num(number)}`, `Image for question ${number}`)} className="max-h-80 max-w-full rounded-[var(--radius-md)] border border-border object-contain" />
  );
}

function AnswerInput({ q, value, onChange, disabled = false }: { q: PaperQuestion; value: Resp | null; onChange: (r: Resp | null) => void; disabled?: boolean }) {
  const id = `ans-${q.exam_question_id}`;
  const label = tr(`پاسخ سؤال ${num(q.number)}`, `Answer to question ${q.number}`);
  const opts = Array.isArray(q.data.options) ? (q.data.options as Option[]) : [];
  switch (q.kind) {
    case "single_choice":
    case "image":
      return (
        <fieldset className="flex flex-col gap-2 text-sm" disabled={disabled}>
          <legend className="sr-only">{label}</legend>
          {opts.map((o) => (
            <label key={o.id} className="flex min-h-11 items-center gap-2">
              <input type="radio" name={id} checked={value?.choice === o.id} onChange={() => onChange({ choice: o.id })} />
              {o.text}
            </label>
          ))}
        </fieldset>
      );
    case "multi_choice": {
      const chosen = Array.isArray(value?.choices) ? (value.choices as string[]) : [];
      return (
        <fieldset className="flex flex-col gap-2 text-sm" disabled={disabled}>
          <legend className="text-xs text-text-muted">{tr("همه گزینه‌های درست را انتخاب کنید.", "Choose every correct option.")}</legend>
          {opts.map((o) => (
            <label key={o.id} className="flex min-h-11 items-center gap-2">
              <input
                type="checkbox"
                checked={chosen.includes(o.id)}
                onChange={(e) => {
                  const next = e.target.checked ? [...chosen, o.id] : chosen.filter((c) => c !== o.id);
                  onChange(next.length ? { choices: next } : null);
                }}
              />
              {o.text}
            </label>
          ))}
        </fieldset>
      );
    }
    case "true_false":
      return (
        <fieldset className="flex gap-4 text-sm" disabled={disabled}>
          <legend className="sr-only">{label}</legend>
          <label className="flex min-h-11 items-center gap-2">
            <input type="radio" name={id} checked={value?.value === true} onChange={() => onChange({ value: true })} />
            {tr("درست", "True")}
          </label>
          <label className="flex min-h-11 items-center gap-2">
            <input type="radio" name={id} checked={value?.value === false} onChange={() => onChange({ value: false })} />
            {tr("نادرست", "False")}
          </label>
        </fieldset>
      );
    case "fill_blank": {
      const n = typeof q.data.blanks === "number" ? q.data.blanks : 0;
      const blanks = Array.isArray(value?.blanks) ? (value.blanks as string[]) : Array.from({ length: n }, () => "");
      return (
        <div className="grid gap-2 sm:grid-cols-2">
          {Array.from({ length: n }, (_, i) => (
            <input
              key={i}
              aria-label={tr(`جای خالی ${num(i + 1)} سؤال ${num(q.number)}`, `Blank ${i + 1} of question ${q.number}`)}
              className={input}
              disabled={disabled}
              value={blanks[i] ?? ""}
              onChange={(e) => {
                const next = Array.from({ length: n }, (_, k) => blanks[k] ?? "");
                next[i] = e.target.value;
                onChange(next.some((b) => b.trim()) ? { blanks: next } : null);
              }}
            />
          ))}
        </div>
      );
    }
    case "matching": {
      const left = Array.isArray(q.data.left) ? (q.data.left as Option[]) : [];
      const right = Array.isArray(q.data.right) ? (q.data.right as Option[]) : [];
      const matches = (value?.matches ?? {}) as Record<string, string>;
      return (
        <div className="flex flex-col gap-2 text-sm">
          {left.map((l) => (
            <div key={l.id} className="grid items-center gap-2 sm:grid-cols-2">
              <label htmlFor={`${id}-${l.id}`}>{l.text}</label>
              <select
                id={`${id}-${l.id}`}
                className={input}
                disabled={disabled}
                value={matches[l.id] ?? ""}
                onChange={(e) => {
                  const next = { ...matches };
                  if (e.target.value) next[l.id] = e.target.value;
                  else delete next[l.id];
                  onChange(Object.keys(next).length ? { matches: next } : null);
                }}
              >
                <option value="">{tr("انتخاب کنید", "Choose")}</option>
                {right.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.text}
                  </option>
                ))}
              </select>
            </div>
          ))}
        </div>
      );
    }
    case "short_answer":
      return (
        <input
          id={id}
          aria-label={label}
          className={input}
          disabled={disabled}
          maxLength={500}
          value={typeof value?.text === "string" ? value.text : ""}
          onChange={(e) => onChange(e.target.value ? { text: e.target.value } : null)}
        />
      );
    case "essay": {
      const text = typeof value?.text === "string" ? value.text : "";
      const max = typeof q.data.max_words === "number" ? q.data.max_words : null;
      const words = text.trim() ? text.trim().split(/\s+/).length : 0;
      return (
        <div className="flex flex-col gap-1">
          <textarea
            id={id}
            aria-label={label}
            rows={6}
            disabled={disabled}
            maxLength={20000}
            value={text}
            onChange={(e) => onChange(e.target.value ? { text: e.target.value } : null)}
            className="w-full rounded-[var(--radius-md)] border border-border bg-surface p-3 text-base"
          />
          <span className={`text-xs ${max !== null && words > max ? "text-danger" : "text-text-muted"}`}>
            {max === null ? tr(`${num(words)} کلمه`, `${words} words`) : tr(`${num(words)} از ${num(max)} کلمه`, `${words} of ${max} words`)}
          </span>
        </div>
      );
    }
  }
}

/** A finished attempt: the answers as sent, then marks, feedback and the key once allowed. */
function FinishedPaper({ tenantId, paper }: { tenantId: string; paper: Paper }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="text-sm">
        <p>
          {tr(`بار ${num(paper.number)}، پایان: ${paper.submitted_at ? formatJalaliDateTime(paper.submitted_at) : "—"}`, `Attempt ${paper.number}, finished ${paper.submitted_at ? formatJalaliDateTime(paper.submitted_at) : "—"}`)}
        </p>
        {paper.results_visible && paper.score !== null ? (
          <p className="font-bold">{tr(`نمره: ${num(paper.score)} از ${num(paper.max_score)}`, `Score: ${paper.score} of ${paper.max_score}`)}</p>
        ) : (
          <p className="text-text-muted">
            {paper.status === "graded"
              ? tr("نتیجه طبق تنظیم معلم بعداً اعلام می‌شود.", "Results will be shown when the teacher's setting allows.")
              : tr("پاسخ‌های شما ثبت شد و منتظر تصحیح است.", "Your answers were recorded and await grading.")}
          </p>
        )}
      </div>
      <ol className="flex flex-col gap-4">
        {paper.questions.map((q) => (
          <li key={q.exam_question_id} className="flex flex-col gap-1 border-t border-border pt-3 text-sm">
            <QuestionHead tenantId={tenantId} q={q} />
            <p>
              <span className="text-text-muted">{tr("پاسخ شما: ", "Your answer: ")}</span>
              <span className="whitespace-pre-wrap">{describeResponse(q.kind, q.data, q.response)}</span>
            </p>
            {q.awarded !== null ? <p>{tr(`نمره: ${num(q.awarded)} از ${num(q.points)}`, `Score: ${q.awarded} of ${q.points}`)}</p> : null}
            {q.key && q.kind !== "essay" ? (
              <p>
                <span className="text-text-muted">{tr("پاسخ درست: ", "Correct answer: ")}</span>
                {describeKey(q.kind, q.data, q.key)}
              </p>
            ) : null}
            {q.feedback ? <p>{tr(`بازخورد معلم: ${q.feedback}`, `Teacher's feedback: ${q.feedback}`)}</p> : null}
            {q.explanation ? <p className="text-text-muted">{tr(`توضیح: ${q.explanation}`, `Explanation: ${q.explanation}`)}</p> : null}
          </li>
        ))}
      </ol>
    </div>
  );
}
