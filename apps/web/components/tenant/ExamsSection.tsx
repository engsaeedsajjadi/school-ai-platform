"use client";

import { useCallback, useState, type FormEvent } from "react";

import { JalaliDateTimeField } from "@/components/JalaliDate";
import { useAuth } from "@/components/AuthProvider";
import {
  academics,
  exams,
  type Bank,
  type Exam,
  type ExamInput,
  type Question,
  type QuestionFilters,
  type ResultsPolicy,
  type School,
  type TeacherAssignment,
} from "@/lib/api";
import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { difficultyLabels, examStatusLabels, questionKindLabels, resultsPolicyLabels } from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { Section, useSubmit } from "./AcademicsSection";
import { num } from "./AssignmentsSection";
import { ExamDetail } from "./ExamDetail";
import { excerpt, intIn, Pager, QuestionFiltersBar } from "./examShared";
import { QuestionEditor } from "./QuestionEditor";
import { Loading, Table, td, useLoad, type Load } from "./shared";

/** Question banks and exams of one school (staff; teachers for their own classes). */
export function ExamsSection({ tenantId, schools, canManage }: { tenantId: string; schools: School[]; canManage: boolean }) {
  const [schoolId, setSchoolId] = useState("");
  const selected = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card title={tr("بانک سؤال و آزمون", "Question bank and exams")}>
      {schools.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("هنوز مدرسه‌ای در دسترس شما نیست.", "No school is available to you yet.")}</p>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="max-w-sm">
            <Select id="ex-school" label={tr("مدرسه", "School")} value={selected?.id ?? ""} onChange={(e) => setSchoolId(e.target.value)}>
              {schools.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </div>
          {selected ? <SchoolExams key={selected.id} tenantId={tenantId} schoolId={selected.id} canManage={canManage} /> : null}
        </div>
      )}
    </Card>
  );
}

function SchoolExams({ tenantId, schoolId, canManage }: { tenantId: string; schoolId: string; canManage: boolean }) {
  const { user } = useAuth();
  const [banks, reloadBanks] = useLoad<Bank[]>(useCallback(() => exams.listBanks(tenantId, schoolId), [tenantId, schoolId]));
  const [list, reload] = useLoad<Exam[]>(useCallback(() => exams.list(tenantId, schoolId), [tenantId, schoolId]));
  const [teaching] = useLoad<TeacherAssignment[]>(useCallback(() => academics.listAssignments(tenantId, schoolId), [tenantId, schoolId]));
  const [openId, setOpenId] = useState<string | null>(null);
  const mine = (teaching.kind === "ok" ? teaching.data : []).filter((t) => canManage || t.teacher_user_id === user?.id);
  const open = (list.kind === "ok" ? list.data : []).find((x) => x.id === openId) ?? null;
  const bankList = banks.kind === "ok" ? banks.data.filter((b) => !b.archived) : [];
  return (
    <>
      <BanksPanel tenantId={tenantId} schoolId={schoolId} banks={banks} reload={reloadBanks} />
      <ExamForm
        tenantId={tenantId}
        schoolId={schoolId}
        teaching={mine}
        onCreated={(x) => {
          void reload();
          setOpenId(x.id);
        }}
      />
      <ExamList exams={list} onOpen={setOpenId} />
      {open ? (
        <ExamDetail
          key={open.id}
          tenantId={tenantId}
          schoolId={schoolId}
          exam={open}
          banks={bankList}
          reload={reload}
          onClose={() => setOpenId(null)}
        />
      ) : null}
    </>
  );
}

// --- Banks ----------------------------------------------------------------------------------

function BanksPanel({ tenantId, schoolId, banks, reload }: { tenantId: string; schoolId: string; banks: Load<Bank[]>; reload: () => Promise<void> }) {
  const [bankId, setBankId] = useState("");
  const [title, setTitle] = useState("");
  const [titleError, setTitleError] = useState<string | undefined>();
  const [showArchived, setShowArchived] = useState(false);
  const { busy, notice, run } = useSubmit();
  const all = banks.kind === "ok" ? banks.data : [];
  const visible = all.filter((b) => showArchived || !b.archived);
  const bank = all.find((b) => b.id === bankId) ?? visible[0] ?? null;

  async function create(e: FormEvent) {
    e.preventDefault();
    if (!title.trim()) {
      setTitleError(tr("نام بانک را وارد کنید.", "Enter the bank's name."));
      return;
    }
    setTitleError(undefined);
    const ok = await run(async () => {
      const b = await exams.createBank(tenantId, schoolId, { title: title.trim() });
      await reload();
      setBankId(b.id);
      return tr("بانک سؤال ساخته شد.", "Question bank created.");
    });
    if (ok) setTitle("");
  }

  return (
    <Section title={tr("بانک‌های سؤال", "Question banks")}>
      <form onSubmit={create} noValidate className="flex flex-wrap items-end gap-3" aria-label={tr("بانک سؤال جدید", "New question bank")}>
        <div className="min-w-60 flex-1">
          <Field id="bank-title" label={tr("نام بانک جدید", "New bank name")} value={title} error={titleError} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <Button type="submit" busy={busy}>
          {tr("ساخت بانک", "Create bank")}
        </Button>
      </form>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={banks} empty={(d) => d.length === 0}>
        {() => (
          <div className="flex flex-col gap-4">
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-60">
                <Select id="bank-pick" label={tr("بانک", "Bank")} value={bank?.id ?? ""} onChange={(e) => setBankId(e.target.value)}>
                  {visible.map((b) => (
                    <option key={b.id} value={b.id}>
                      {`${b.title} (${num(b.question_count)})${b.archived ? ` — ${tr("بایگانی", "archived")}` : ""}`}
                    </option>
                  ))}
                </Select>
              </div>
              <label className="flex min-h-11 items-center gap-2 text-sm">
                <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
                {tr("نمایش بانک‌های بایگانی‌شده", "Show archived banks")}
              </label>
            </div>
            {bank ? <BankDetail key={bank.id} tenantId={tenantId} schoolId={schoolId} bank={bank} reload={reload} /> : null}
          </div>
        )}
      </Loading>
    </Section>
  );
}

function BankDetail({ tenantId, schoolId, bank, reload }: { tenantId: string; schoolId: string; bank: Bank; reload: () => Promise<void> }) {
  const [filters, setFilters] = useState<QuestionFilters>({});
  const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState<Question | null>(null);
  const [category, setCategory] = useState("");
  const { busy, notice, run } = useSubmit();
  const [page, reloadPage] = useLoad(
    useCallback(() => exams.questions(tenantId, schoolId, bank.id, filters, offset), [tenantId, schoolId, bank.id, filters, offset]),
  );
  const setFilter = (patch: QuestionFilters) => {
    setOffset(0);
    setFilters((f) => ({ ...f, ...patch }));
  };
  const refresh = () => {
    void reloadPage();
    void reload();
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium">{tr("دسته‌ها:", "Categories:")}</span>
        {bank.categories.length === 0 ? <span className="text-text-muted">{tr("هنوز دسته‌ای ندارد.", "None yet.")}</span> : null}
        {bank.categories.map((c) => (
          <span key={c.id} className="inline-flex items-center gap-1 rounded-full bg-surface-muted px-2 py-0.5">
            {`${c.name} (${num(c.question_count)})`}
            {bank.editable ? (
              <button
                type="button"
                className="text-danger"
                aria-label={tr(`حذف دسته ${c.name}`, `Delete category ${c.name}`)}
                onClick={() => void run(async () => {
                  await exams.deleteCategory(tenantId, schoolId, bank.id, c.id);
                  await reload();
                  return tr("دسته حذف شد؛ سؤال‌های آن بدون دسته ماندند.", "Category deleted; its questions now have none.");
                })}
              >
                ×
              </button>
            ) : null}
          </span>
        ))}
      </div>
      {bank.editable ? (
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-48">
            <Field id="cat-name" label={tr("دسته جدید", "New category")} value={category} onChange={(e) => setCategory(e.target.value)} />
          </div>
          <Button
            type="button"
            variant="ghost"
            busy={busy}
            disabled={!category.trim()}
            onClick={() => void run(async () => {
              await exams.addCategory(tenantId, schoolId, bank.id, category.trim());
              setCategory("");
              await reload();
              return tr("دسته اضافه شد.", "Category added.");
            })}
          >
            {tr("افزودن دسته", "Add category")}
          </Button>
          <Button
            type="button"
            variant="ghost"
            busy={busy}
            onClick={() => void run(async () => {
              await exams.updateBank(tenantId, schoolId, bank.id, { archived: !bank.archived });
              await reload();
              return bank.archived ? tr("بانک از بایگانی خارج شد.", "Bank restored.") : tr("بانک بایگانی شد.", "Bank archived.");
            })}
          >
            {bank.archived ? tr("خروج از بایگانی", "Restore bank") : tr("بایگانی بانک", "Archive bank")}
          </Button>
        </div>
      ) : null}
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}

      {bank.archived ? null : (
        <QuestionEditor
          key={editing?.id ?? "new"}
          tenantId={tenantId}
          schoolId={schoolId}
          bank={bank}
          editing={editing}
          onSaved={() => {
            setEditing(null);
            refresh();
          }}
          onCancel={() => setEditing(null)}
        />
      )}

      <QuestionFiltersBar bank={bank} filters={filters} setFilter={setFilter} idPrefix="qf" />
      <Loading state={page} empty={(d) => d.items.length === 0}>
        {(p) => (
          <>
            <Table
              caption={tr(`سؤال‌های ${bank.title}`, `Questions of ${bank.title}`)}
              head={[tr("سؤال", "Question"), tr("نوع", "Kind"), tr("سختی", "Difficulty"), tr("بارم", "Points"), tr("برچسب‌ها", "Tags"), tr("کارها", "Actions")]}
            >
              {p.items.map((q) => (
                <tr key={q.id}>
                  <td className={td}>
                    {excerpt(q.prompt)}
                    {q.archived ? <span className="ms-2 text-xs text-text-muted">{tr("(بایگانی)", "(archived)")}</span> : null}
                  </td>
                  <td className={td}>{questionKindLabels[q.kind]}</td>
                  <td className={td}>{difficultyLabels[q.difficulty]}</td>
                  <td className={td}>{num(q.points)}</td>
                  <td className={td}>{q.tags.join("، ") || "—"}</td>
                  <td className={td}>
                    {q.editable ? (
                      <div className="flex flex-wrap gap-2">
                        <button type="button" className="text-accent underline" onClick={() => setEditing(q)}>
                          {tr("ویرایش", "Edit")}
                        </button>
                        <button
                          type="button"
                          className="text-accent underline"
                          onClick={() => void run(async () => {
                            await exams.updateQuestion(tenantId, schoolId, bank.id, q.id, { archived: !q.archived, row_version: q.row_version });
                            refresh();
                            return q.archived ? tr("سؤال از بایگانی خارج شد.", "Question restored.") : tr("سؤال بایگانی شد.", "Question archived.");
                          })}
                        >
                          {q.archived ? tr("خروج از بایگانی", "Restore") : tr("بایگانی", "Archive")}
                        </button>
                        <button
                          type="button"
                          className="text-danger underline"
                          onClick={() => void run(async () => {
                            await exams.deleteQuestion(tenantId, schoolId, bank.id, q.id);
                            refresh();
                            return tr("سؤال حذف شد. نسخه‌ای که در آزمون‌ها کپی شده باقی می‌ماند.", "Question deleted. Copies already in exams stay.");
                          })}
                        >
                          {tr("حذف", "Delete")}
                        </button>
                      </div>
                    ) : (
                      <span className="text-xs text-text-muted">{tr("فقط خواندنی", "Read only")}</span>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
            <Pager total={p.total} limit={p.limit} offset={p.offset} setOffset={setOffset} />
          </>
        )}
      </Loading>
    </div>
  );
}

// --- New exam -------------------------------------------------------------------------------

type ExamDraft = {
  teacher_assignment_id: string;
  title: string;
  instructions: string;
  opens_at: string;
  closes_at: string;
  duration: string;
  max_attempts: string;
  attempt_policy: "best" | "last";
  shuffle_questions: boolean;
  shuffle_options: boolean;
  results_policy: ResultsPolicy;
  high_stakes: boolean;
};
const emptyExam: ExamDraft = {
  teacher_assignment_id: "",
  title: "",
  instructions: "",
  opens_at: "",
  closes_at: "",
  duration: "30",
  max_attempts: "1",
  attempt_policy: "best",
  shuffle_questions: true,
  shuffle_options: true,
  results_policy: "after_close",
  high_stakes: false,
};

function ExamForm({ tenantId, schoolId, teaching, onCreated }: { tenantId: string; schoolId: string; teaching: TeacherAssignment[]; onCreated: (x: Exam) => void }) {
  const [d, setD] = useState<ExamDraft>(emptyExam);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { busy, notice, run } = useSubmit();
  const set = (patch: Partial<ExamDraft>) => setD((x) => ({ ...x, ...patch }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!d.teacher_assignment_id) errs.ta = tr("کلاس و درس را انتخاب کنید.", "Choose a class and subject.");
    if (!d.title.trim()) errs.title = tr("عنوان را وارد کنید.", "Enter a title.");
    if (!d.opens_at) errs.opens_at = tr("زمان شروع را وارد کنید.", "Enter the opening time.");
    if (!d.closes_at) errs.closes_at = tr("زمان پایان را وارد کنید.", "Enter the closing time.");
    else if (d.opens_at && d.closes_at <= d.opens_at) errs.closes_at = tr("پایان باید بعد از شروع باشد.", "The exam must close after it opens.");
    const duration = intIn(d.duration, 1, 600);
    if (duration === null) errs.duration = tr("مدت را بین ۱ تا ۶۰۰ دقیقه وارد کنید.", "Enter 1 to 600 minutes.");
    const attempts = intIn(d.max_attempts, 1, 10);
    if (attempts === null) errs.max_attempts = tr("دفعات مجاز بین ۱ تا ۱۰ است.", "Allowed attempts are 1 to 10.");
    setErrors(errs);
    if (Object.keys(errs).length || duration === null || attempts === null) return;
    const body: ExamInput = {
      teacher_assignment_id: d.teacher_assignment_id,
      title: d.title.trim(),
      instructions: d.instructions.trim() || null,
      opens_at: new Date(d.opens_at).toISOString(),
      closes_at: new Date(d.closes_at).toISOString(),
      duration_minutes: duration,
      max_attempts: attempts,
      attempt_policy: d.attempt_policy,
      shuffle_questions: d.shuffle_questions,
      shuffle_options: d.shuffle_options,
      results_policy: d.results_policy,
      high_stakes: d.high_stakes,
    };
    const ok = await run(async () => {
      const x = await exams.create(tenantId, schoolId, body);
      onCreated(x);
      return tr("آزمون ساخته شد. سؤال‌ها را اضافه و سپس آن را منتشر کنید.", "Exam created. Add questions, then publish it.");
    });
    if (ok) setD(emptyExam);
  }

  if (teaching.length === 0) {
    return (
      <Section title={tr("آزمون جدید", "New exam")}>
        <p className="text-sm text-text-muted">{tr("برای ساخت آزمون باید درسی به شما تخصیص داده شده باشد.", "You need a teaching assignment to set an exam.")}</p>
      </Section>
    );
  }
  return (
    <Section title={tr("آزمون جدید", "New exam")}>
      <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-2" aria-label={tr("آزمون جدید", "New exam")}>
        <Select id="ex-ta" label={tr("کلاس و درس", "Class and subject")} value={d.teacher_assignment_id} error={errors.ta} onChange={(e) => set({ teacher_assignment_id: e.target.value })}>
          <option value="">{tr("انتخاب کنید", "Choose")}</option>
          {teaching.map((t) => (
            <option key={t.id} value={t.id}>
              {`${t.classroom_name} — ${t.subject_name}`}
            </option>
          ))}
        </Select>
        <Field id="ex-title" label={tr("عنوان آزمون", "Exam title")} value={d.title} error={errors.title} onChange={(e) => set({ title: e.target.value })} />
        <div className="flex flex-col gap-1.5 sm:col-span-2">
          <label htmlFor="ex-instructions" className="text-sm font-medium">
            {tr("توضیحات برای دانش‌آموز", "Instructions for students")}
          </label>
          <textarea id="ex-instructions" rows={2} value={d.instructions} onChange={(e) => set({ instructions: e.target.value })} className="w-full rounded-[var(--radius-md)] border border-border bg-surface p-3 text-base" />
        </div>
        <JalaliDateTimeField id="ex-opens" label={tr("شروع", "Opens")} value={d.opens_at} error={errors.opens_at} onChange={(v) => set({ opens_at: v })} />
        <JalaliDateTimeField id="ex-closes" label={tr("پایان", "Closes")} value={d.closes_at} error={errors.closes_at} onChange={(v) => set({ closes_at: v })} />
        <Field id="ex-duration" inputMode="numeric" label={tr("مدت پاسخ‌گویی (دقیقه)", "Time allowed (minutes)")} value={d.duration} error={errors.duration} onChange={(e) => set({ duration: e.target.value })} />
        <Field id="ex-attempts" inputMode="numeric" label={tr("دفعات مجاز شرکت", "Allowed attempts")} value={d.max_attempts} error={errors.max_attempts} onChange={(e) => set({ max_attempts: e.target.value })} />
        <Select id="ex-policy" label={tr("نمره حساب‌شده با چند بار شرکت", "Score counted with several attempts")} value={d.attempt_policy} onChange={(e) => set({ attempt_policy: e.target.value as "best" | "last" })}>
          <option value="best">{tr("بهترین نمره", "Best score")}</option>
          <option value="last">{tr("آخرین نمره", "Last score")}</option>
        </Select>
        <Select id="ex-results" label={tr("نمایش نتیجه به دانش‌آموز", "Show results to students")} value={d.results_policy} onChange={(e) => set({ results_policy: e.target.value as ResultsPolicy })}>
          {(["after_submit", "after_close", "manual"] as const).map((p) => (
            <option key={p} value={p}>
              {resultsPolicyLabels[p]}
            </option>
          ))}
        </Select>
        <div className="flex flex-col gap-2 text-sm sm:col-span-2">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={d.shuffle_questions} onChange={(e) => set({ shuffle_questions: e.target.checked })} />
            {tr("ترتیب سؤال‌ها برای هر دانش‌آموز به‌هم بخورد", "Shuffle the question order for each student")}
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={d.shuffle_options} onChange={(e) => set({ shuffle_options: e.target.checked })} />
            {tr("ترتیب گزینه‌ها به‌هم بخورد", "Shuffle the options")}
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={d.high_stakes} onChange={(e) => set({ high_stakes: e.target.checked })} />
            {tr("آزمون مهم: نمره پس از تأیید معلم نهایی می‌شود", "Important exam: scores are final only after the teacher confirms them")}
          </label>
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" busy={busy}>
            {tr("ساخت آزمون", "Create exam")}
          </Button>
        </div>
      </form>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </Section>
  );
}

function ExamList({ exams: state, onOpen }: { exams: Load<Exam[]>; onOpen: (id: string) => void }) {
  return (
    <Section title={tr("آزمون‌ها", "Exams")}>
      <Loading state={state} empty={(d) => d.length === 0}>
        {(list) => (
          <Table
            caption={tr("آزمون‌ها", "Exams")}
            head={[tr("عنوان", "Title"), tr("کلاس و درس", "Class and subject"), tr("زمان", "When"), tr("وضعیت", "Status"), tr("شرکت‌کرده", "Taken"), tr("منتظر تصحیح", "To grade")]}
          >
            {list.map((x) => (
              <tr key={x.id}>
                <td className={td}>
                  <button type="button" className="text-accent underline" onClick={() => onOpen(x.id)}>
                    {x.title}
                  </button>
                  {x.high_stakes ? <span className="ms-2 text-xs text-danger">{tr("مهم", "important")}</span> : null}
                </td>
                <td className={td}>{`${x.classroom_name} — ${x.subject_name}`}</td>
                <td className={td}>
                  {formatJalaliDateTime(x.opens_at)}
                  <br />
                  <span className="text-xs text-text-muted">{tr(`تا ${formatJalaliDateTime(x.closes_at)}`, `until ${formatJalaliDateTime(x.closes_at)}`)}</span>
                </td>
                <td className={td}>
                  <Badge tone={x.status === "published" ? "success" : "neutral"}>{examStatusLabels[x.status]}</Badge>
                </td>
                <td className={td}>{`${num(x.counts.submitted)} / ${num(x.counts.students)}`}</td>
                <td className={td}>{x.counts.pending_review ? num(x.counts.pending_review) : "—"}</td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </Section>
  );
}
