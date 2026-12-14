"use client";

import { WandSparkles } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { ai, DRAFT_KINDS, EXAM_KINDS, type AIStatus, type Draft, type DraftKind, type DraftQuestionKind, type KnowledgeRow } from "@/lib/ai";
import { exams, lms, type Bank, type Content, type Exam, type School } from "@/lib/api";
import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { contentKindLabels, messageFor, questionKindLabels } from "@/lib/messages";

import { EmptyState } from "../ds/feedback";
import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { AIServiceStatus } from "./AIServiceStatus";
import { Section, useSubmit } from "./AcademicsSection";
import { num } from "./AssignmentsSection";
import { reasonText } from "./AITutorSection";
import { Loading, Table, td, useLoad } from "./shared";

const area = "min-h-24 w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 py-2 text-base text-text";
const QUESTION_KINDS: DraftQuestionKind[] = ["single_choice", "multi_choice", "true_false", "short_answer", "essay"];

export function draftKindLabel(k: string): string {
  switch (k) {
    case "lesson_plan":
      return tr("طرح درس", "Lesson plan");
    case "activities":
      return tr("فعالیت‌های کلاسی", "Class activities");
    case "questions":
      return tr("سؤال برای بانک", "Questions for a bank");
    case "exam_outline":
      return tr("طرح آزمون", "Exam outline");
    case "summary":
      return tr("خلاصه درس", "Summary");
    case "flashcards":
      return tr("فلش‌کارت", "Flashcards");
    case "key_points":
      return tr("نکات مهم", "Key points");
    case "classify":
      return tr("دسته‌بندی محتوا", "Classify material");
    case "remedial_plan":
      return tr("برنامه جبرانی از نتایج آزمون", "Remedial plan from exam results");
    case "class_report":
      return tr("گزارش کلاس از نتایج آزمون", "Class report from exam results");
    case "essay_feedback":
      return tr("پیشنهاد تصحیح تشریحی", "Essay feedback");
    default:
      return k;
  }
}

function draftStatusBadge(d: Draft) {
  switch (d.status) {
    case "pending":
      return <Badge>{tr("در حال آماده‌سازی", "Being written")}</Badge>;
    case "ready":
      return <Badge tone="success">{tr("آماده", "Ready")}</Badge>;
    case "failed":
      return <Badge tone="danger">{tr("ناموفق", "Failed")}</Badge>;
    case "accepted":
      return <Badge tone="success">{tr("به بانک اضافه شد", "Added to a bank")}</Badge>;
    case "discarded":
      return <Badge>{tr("کنار گذاشته شد", "Discarded")}</Badge>;
  }
}

/**
 * The teacher's AI assistant: drafts of lesson plans, questions, summaries and reports that
 * stay drafts until a teacher uses them, plus the state of the school's knowledge index.
 * Needs assessment.author or assessment.manage; the API checks each school.
 */
export function AIAssistantSection({ tenantId, schools, canManageContent }: { tenantId: string; schools: School[]; canManageContent: boolean }) {
  const [status] = useLoad<AIStatus>(useCallback(() => ai.status(tenantId), [tenantId]));
  const [schoolId, setSchoolId] = useState("");
  const selected = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card id="ai-assistant" title={tr("دستیار هوشمند معلم", "Teacher's AI assistant")} icon={<WandSparkles />}>
      <Loading state={status}>
        {(s) =>
          !s.assistant_available ? (
            <div className="flex flex-col gap-4">
              <AIServiceStatus status={s} available={false} />
              <EmptyState
                icon={<WandSparkles />}
                title={tr("دستیار هوشمند فعلاً بسته است", "The AI assistant is closed for now")}
                description={
                  s.reason === "disabled" || s.reason === "not_configured" ? reasonText(s.reason) : tr("دستیار هوشمند در دسترس نیست.", "The AI assistant isn't available.")
                }
              />
            </div>
          ) : schools.length === 0 ? (
            <p className="text-sm text-text-muted">{tr("هنوز مدرسه‌ای در دسترس شما نیست.", "No school is available to you yet.")}</p>
          ) : (
            <div className="flex flex-col gap-6">
              <AIServiceStatus status={s} available showProviders />
              <p className="text-xs text-text-muted">
                {tr(
                  "هر چه دستیار می‌نویسد پیش‌نویس است و تا شما آن را بررسی و تأیید نکنید به دانش‌آموزان نمی‌رسد. نام و شناسه دانش‌آموزان برای مدل فرستاده نمی‌شود.",
                  "Everything the assistant writes is a draft and reaches no student until you review and use it. Student names and ids are never sent to the model.",
                )}
              </p>
              <div className="max-w-sm">
                <Select id="ai-school" label={tr("مدرسه", "School")} value={selected?.id ?? ""} onChange={(e) => setSchoolId(e.target.value)}>
                  {schools.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name}
                    </option>
                  ))}
                </Select>
              </div>
              {selected ? <SchoolAssistant key={selected.id} tenantId={tenantId} schoolId={selected.id} canManageContent={canManageContent} /> : null}
            </div>
          )
        }
      </Loading>
    </Card>
  );
}

function SchoolAssistant({ tenantId, schoolId, canManageContent }: { tenantId: string; schoolId: string; canManageContent: boolean }) {
  const [drafts, reload] = useLoad<Draft[]>(useCallback(() => ai.drafts(tenantId, schoolId), [tenantId, schoolId]));
  const [examList] = useLoad<Exam[]>(useCallback(() => exams.list(tenantId, schoolId), [tenantId, schoolId]));
  const [contents] = useLoad<Content[]>(useCallback(() => lms.listContents(tenantId, schoolId, { status: "published" }), [tenantId, schoolId]));
  const [open, setOpen] = useState<string | null>(null);
  const pending = drafts.kind === "ok" && drafts.data.some((d) => d.status === "pending");

  // A draft is written by a background job; look again every few seconds until it is done.
  useEffect(() => {
    if (!pending) return;
    const t = window.setInterval(() => void reload(), 3000);
    return () => window.clearInterval(t);
  }, [pending, reload]);

  return (
    <>
      <NewDraft
        tenantId={tenantId}
        schoolId={schoolId}
        examList={examList.kind === "ok" ? examList.data : []}
        contents={contents.kind === "ok" ? contents.data : []}
        onCreated={(d) => {
          setOpen(d.id);
          void reload();
        }}
      />
      <Section title={tr("پیش‌نویس‌ها", "Drafts")}>
        <Loading state={drafts} empty={(d) => d.length === 0}>
          {(rows) => (
            <ul className="flex flex-col gap-2">
              {rows.map((d) => (
                <li key={d.id} className="rounded-[var(--radius-md)] border border-border p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="font-bold">{d.title}</span>
                      <span className="text-text-muted">{draftKindLabel(d.kind)}</span>
                      {draftStatusBadge(d)}
                      <span className="text-xs text-text-muted">{formatJalaliDateTime(d.created_at)}</span>
                    </span>
                    <Button variant="ghost" aria-expanded={open === d.id} onClick={() => setOpen(open === d.id ? null : d.id)}>
                      {open === d.id ? tr("بستن", "Close") : tr("مشاهده", "View")}
                    </Button>
                  </div>
                  {open === d.id ? <DraftView tenantId={tenantId} schoolId={schoolId} draft={d} onChanged={() => void reload()} /> : null}
                </li>
              ))}
            </ul>
          )}
        </Loading>
      </Section>
      {canManageContent ? <Knowledge tenantId={tenantId} schoolId={schoolId} /> : null}
    </>
  );
}

function NewDraft({
  tenantId,
  schoolId,
  examList,
  contents,
  onCreated,
}: {
  tenantId: string;
  schoolId: string;
  examList: Exam[];
  contents: Content[];
  onCreated: (d: Draft) => void;
}) {
  const [kind, setKind] = useState<DraftKind>("lesson_plan");
  const [topic, setTopic] = useState("");
  const [material, setMaterial] = useState("");
  const [contentId, setContentId] = useState("");
  const [count, setCount] = useState("5");
  const [qkind, setQkind] = useState<"" | DraftQuestionKind>("");
  const [examId, setExamId] = useState("");
  const [notes, setNotes] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { busy, notice, run } = useSubmit();
  const needsExam = EXAM_KINDS.includes(kind);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!topic.trim()) errs.topic = tr("موضوع را بنویسید.", "Write a topic.");
    const n = Number(count);
    if (kind === "questions" && (!Number.isInteger(n) || n < 1 || n > 20)) errs.count = tr("تعداد بین ۱ و ۲۰ است.", "Between 1 and 20.");
    if (needsExam && !examId) errs.exam = tr("آزمونی را انتخاب کنید.", "Choose an exam.");
    setErrors(errs);
    if (Object.keys(errs).length) return;
    let created: Draft | null = null;
    const ok = await run(async () => {
      created = await ai.createDraft(tenantId, schoolId, {
        kind,
        topic: topic.trim(),
        material: needsExam ? null : material.trim() || null,
        content_id: needsExam ? null : contentId || null,
        count: kind === "questions" ? n : undefined,
        question_kind: kind === "questions" && qkind ? qkind : null,
        exam_id: needsExam ? examId : null,
        notes: notes.trim() || null,
      });
      return tr("درخواست ثبت شد؛ پیش‌نویس چند لحظه دیگر آماده می‌شود.", "Requested; the draft will be ready in a moment.");
    });
    if (ok && created) {
      setTopic("");
      setMaterial("");
      setNotes("");
      onCreated(created);
    }
  }

  return (
    <Section title={tr("درخواست پیش‌نویس تازه", "Request a new draft")}>
      <form onSubmit={submit} noValidate className="flex flex-col gap-3" aria-label={tr("درخواست پیش‌نویس", "Request a draft")}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Select id="dr-kind" label={tr("نوع", "Kind")} value={kind} onChange={(e) => setKind(e.target.value as DraftKind)}>
            {DRAFT_KINDS.map((k) => (
              <option key={k} value={k}>
                {draftKindLabel(k)}
              </option>
            ))}
          </Select>
          <Field id="dr-topic" label={tr("موضوع", "Topic")} value={topic} maxLength={300} error={errors.topic} onChange={(e) => setTopic(e.target.value)} />
        </div>
        {kind === "questions" ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id="dr-count" inputMode="numeric" label={tr("تعداد سؤال", "Number of questions")} value={count} error={errors.count} onChange={(e) => setCount(e.target.value)} />
            <Select id="dr-qkind" label={tr("نوع سؤال", "Question kind")} value={qkind} onChange={(e) => setQkind(e.target.value as "" | DraftQuestionKind)}>
              <option value="">{tr("ترکیبی", "Mixed")}</option>
              {QUESTION_KINDS.map((k) => (
                <option key={k} value={k}>
                  {questionKindLabels[k]}
                </option>
              ))}
            </Select>
          </div>
        ) : null}
        {needsExam ? (
          <Select id="dr-exam" label={tr("آزمون", "Exam")} value={examId} error={errors.exam} onChange={(e) => setExamId(e.target.value)}>
            <option value="">{tr("انتخاب کنید", "Choose")}</option>
            {examList.map((x) => (
              <option key={x.id} value={x.id}>
                {x.title}
              </option>
            ))}
          </Select>
        ) : (
          <>
            <Select id="dr-content" label={tr("محتوای درس (اختیاری)", "Lesson material (optional)")} value={contentId} onChange={(e) => setContentId(e.target.value)}>
              <option value="">{tr("بدون محتوای درس", "No lesson material")}</option>
              {contents.map((c) => (
                <option key={c.id} value={c.id}>
                  {`${c.title} (${contentKindLabels[c.kind] ?? c.kind})`}
                </option>
              ))}
            </Select>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="dr-material" className="text-sm font-medium">
                {tr("متن مرجع (اختیاری)", "Source text (optional)")}
              </label>
              <textarea id="dr-material" className={area} value={material} maxLength={20000} onChange={(e) => setMaterial(e.target.value)} />
            </div>
          </>
        )}
        <Field id="dr-notes" label={tr("توضیح برای دستیار (اختیاری)", "Notes for the assistant (optional)")} value={notes} maxLength={1000} onChange={(e) => setNotes(e.target.value)} />
        <div>
          <Button type="submit" busy={busy}>
            {tr("بنویس", "Write it")}
          </Button>
        </div>
        {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      </form>
    </Section>
  );
}

function DraftView({ tenantId, schoolId, draft, onChanged }: { tenantId: string; schoolId: string; draft: Draft; onChanged: () => void }) {
  const { busy, notice, run } = useSubmit();
  const o = draft.output;
  return (
    <div className="mt-3 flex flex-col gap-3 border-t border-border pt-3">
      {draft.status === "pending" ? <p className="text-text-muted">{tr("دستیار در حال نوشتن است…", "The assistant is writing…")}</p> : null}
      {draft.status === "failed" ? <Alert>{messageFor(draft.error_code ?? "ai_unavailable")}</Alert> : null}
      {o?.markdown ? <div className="whitespace-pre-wrap leading-7">{o.markdown}</div> : null}
      {o?.cards ? (
        <Table caption={tr("فلش‌کارت‌ها", "Flashcards")} head={[tr("رو", "Front"), tr("پشت", "Back")]}>
          {o.cards.map((c, i) => (
            <tr key={i}>
              <td className={td}>{c.front}</td>
              <td className={td}>{c.back}</td>
            </tr>
          ))}
        </Table>
      ) : null}
      {draft.kind === "classify" && o ? (
        <dl className="grid grid-cols-[8rem_1fr] gap-1">
          <dt className="text-text-muted">{tr("درس", "Subject")}</dt>
          <dd>{o.subject || "—"}</dd>
          <dt className="text-text-muted">{tr("پایه", "Grade band")}</dt>
          <dd>{o.grade_band || "—"}</dd>
          <dt className="text-text-muted">{tr("مباحث", "Topics")}</dt>
          <dd>{o.topics?.join("، ") || "—"}</dd>
          <dt className="text-text-muted">{tr("دشواری (۱ تا ۵)", "Difficulty (1–5)")}</dt>
          <dd>{o.difficulty ? num(o.difficulty) : "—"}</dd>
          <dt className="text-text-muted">{tr("پیش‌نیازها", "Prerequisites")}</dt>
          <dd>{o.prerequisites?.join("، ") || "—"}</dd>
        </dl>
      ) : null}
      {o?.questions ? <DraftQuestions tenantId={tenantId} schoolId={schoolId} draft={draft} onAccepted={onChanged} /> : null}
      <div className="flex flex-wrap gap-2">
        {draft.status === "failed" ? (
          <Button
            busy={busy}
            onClick={() =>
              void run(async () => {
                await ai.retryDraft(tenantId, schoolId, draft.id);
                onChanged();
                return tr("دوباره درخواست شد.", "Requested again.");
              })
            }
          >
            {tr("تلاش دوباره", "Try again")}
          </Button>
        ) : null}
        {draft.status === "ready" || draft.status === "failed" ? (
          <Button
            variant="ghost"
            busy={busy}
            onClick={() =>
              void run(async () => {
                await ai.discardDraft(tenantId, schoolId, draft.id);
                onChanged();
                return tr("پیش‌نویس کنار گذاشته شد.", "Draft discarded.");
              })
            }
          >
            {tr("کنار گذاشتن", "Discard")}
          </Button>
        ) : null}
        {o?.markdown ? (
          <Button variant="ghost" onClick={() => void navigator.clipboard?.writeText(o.markdown ?? "")}>
            {tr("رونوشت متن", "Copy text")}
          </Button>
        ) : null}
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </div>
  );
}

function optionsOf(q: { data: Record<string, unknown> }): { id: string; text: string }[] {
  const raw = q.data.options;
  return Array.isArray(raw) ? (raw.filter((x) => typeof x === "object" && x !== null) as { id: string; text: string }[]) : [];
}

function DraftQuestions({ tenantId, schoolId, draft, onAccepted }: { tenantId: string; schoolId: string; draft: Draft; onAccepted: () => void }) {
  const qs = draft.output?.questions ?? [];
  const [banks] = useLoad<Bank[]>(useCallback(() => exams.listBanks(tenantId, schoolId), [tenantId, schoolId]));
  const [picked, setPicked] = useState<Set<number>>(() => new Set(qs.map((_, i) => i)));
  const [bankId, setBankId] = useState("");
  const [points, setPoints] = useState("1");
  const [error, setError] = useState<string | undefined>();
  const { busy, notice, run } = useSubmit();
  const editable = banks.kind === "ok" ? banks.data.filter((b) => b.editable && !b.archived) : [];

  async function accept(e: FormEvent) {
    e.preventDefault();
    const p = Number(points);
    if (!bankId) return setError(tr("بانکی را انتخاب کنید.", "Choose a bank."));
    if (picked.size === 0) return setError(tr("دست‌کم یک سؤال را انتخاب کنید.", "Pick at least one question."));
    if (!(p > 0 && p <= 100)) return setError(tr("نمره هر سؤال بین ۰ و ۱۰۰ است.", "Points are above 0 and at most 100."));
    setError(undefined);
    const ok = await run(async () => {
      const r = await ai.acceptQuestions(tenantId, schoolId, draft.id, { bank_id: bankId, indexes: [...picked].sort((a, b) => a - b), points: p });
      return tr(`${num(r.question_ids.length)} سؤال به بانک اضافه شد.`, `${r.question_ids.length} questions added to the bank.`);
    });
    if (ok) onAccepted();
  }

  return (
    <div className="flex flex-col gap-3">
      {draft.output?.rejected ? (
        <p className="text-xs text-text-muted">
          {tr(`${num(draft.output.rejected)} سؤال ناقص بود و کنار گذاشته شد.`, `${draft.output.rejected} incomplete questions were left out.`)}
        </p>
      ) : null}
      <ol className="flex flex-col gap-3">
        {qs.map((q, i) => (
          <li key={i} className="flex gap-2">
            {draft.status === "ready" ? (
              <input
                type="checkbox"
                className="mt-1 size-4"
                aria-label={tr(`انتخاب سؤال ${num(i + 1)}`, `Pick question ${i + 1}`)}
                checked={picked.has(i)}
                onChange={(e) =>
                  setPicked((s) => {
                    const next = new Set(s);
                    if (e.target.checked) next.add(i);
                    else next.delete(i);
                    return next;
                  })
                }
              />
            ) : null}
            <div className="flex flex-col gap-1">
              <p>
                <span className="font-medium">{`${num(i + 1)}. `}</span>
                <span className="whitespace-pre-wrap">{q.prompt}</span>
                <span className="ms-2 text-xs text-text-muted">{questionKindLabels[q.kind] ?? q.kind}</span>
              </p>
              {optionsOf(q).length > 0 ? (
                <ul className="ms-4 list-disc text-text-muted">
                  {optionsOf(q).map((x) => (
                    <li key={x.id}>{x.text}</li>
                  ))}
                </ul>
              ) : null}
              {q.explanation ? <p className="text-xs text-text-muted">{q.explanation}</p> : null}
            </div>
          </li>
        ))}
      </ol>
      {draft.status === "ready" ? (
        <form onSubmit={accept} noValidate className="grid gap-3 sm:grid-cols-[1fr_8rem_auto] sm:items-end" aria-label={tr("افزودن به بانک سؤال", "Add to a question bank")}>
          <Select id={`acc-bank-${draft.id}`} label={tr("بانک سؤال", "Question bank")} value={bankId} error={error} onChange={(e) => setBankId(e.target.value)}>
            <option value="">{tr("انتخاب کنید", "Choose")}</option>
            {editable.map((b) => (
              <option key={b.id} value={b.id}>
                {b.title}
              </option>
            ))}
          </Select>
          <Field id={`acc-points-${draft.id}`} inputMode="decimal" label={tr("نمره هر سؤال", "Points each")} value={points} onChange={(e) => setPoints(e.target.value)} />
          <Button type="submit" busy={busy}>
            {tr("افزودن سؤال‌های انتخاب‌شده", "Add the picked questions")}
          </Button>
        </form>
      ) : null}
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </div>
  );
}

function knowledgeStatus(r: KnowledgeRow) {
  switch (r.status) {
    case "indexed":
      return <Badge tone="success">{tr("آماده", "Indexed")}</Badge>;
    case "pending":
      return <Badge>{tr("در صف", "Queued")}</Badge>;
    case "failed":
      return <Badge tone="danger">{tr("ناموفق", "Failed")}</Badge>;
    case "skipped":
      return <Badge>{tr("بدون متن", "No text")}</Badge>;
    default:
      return <Badge>{tr("ثبت نشده", "Not indexed")}</Badge>;
  }
}

/** Which published lessons the tutor can quote. Needs lms.content.manage; the API checks. */
function Knowledge({ tenantId, schoolId }: { tenantId: string; schoolId: string }) {
  const [rows, reload] = useLoad<KnowledgeRow[]>(useCallback(() => ai.knowledge(tenantId, schoolId), [tenantId, schoolId]));
  const { busy, notice, run } = useSubmit();
  return (
    <Section title={tr("منابع معلم هوشمند", "What the tutor can quote")}>
      <p className="text-xs text-text-muted">
        {tr(
          "محتوای منتشرشده هر کلاس فقط برای دانش‌آموزان همان کلاس جست‌وجو می‌شود. پس از ویرایش، نمایه خودکار به‌روز می‌شود.",
          "Each class's published material is searched only for that class's students. It is re-indexed after every edit.",
        )}
      </p>
      <Loading state={rows} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("نمایه محتوا", "Knowledge index")} head={[tr("محتوا", "Material"), tr("وضعیت", "Status"), tr("بخش‌ها", "Chunks"), tr("آخرین نمایه", "Indexed"), ""]}>
            {list.map((r) => (
              <tr key={r.content_id}>
                <td className={td}>{r.title}</td>
                <td className={td}>{knowledgeStatus(r)}</td>
                <td className={td}>{num(r.chunk_count)}</td>
                <td className={td}>{r.indexed_at ? formatJalaliDateTime(r.indexed_at) : "—"}</td>
                <td className={td}>
                  <Button
                    variant="ghost"
                    busy={busy}
                    onClick={() =>
                      void run(async () => {
                        await ai.reindex(tenantId, schoolId, r.content_id);
                        await reload();
                        return tr("نمایه‌سازی دوباره درخواست شد.", "Re-indexing requested.");
                      })
                    }
                  >
                    {tr("نمایه دوباره", "Re-index")}
                  </Button>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </Section>
  );
}
