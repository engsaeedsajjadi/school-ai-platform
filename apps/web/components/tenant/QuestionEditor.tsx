"use client";

import { useState, type FormEvent } from "react";

import { exams, type Bank, type Difficulty, type Question, type QuestionData, type QuestionKind, type StoredFile } from "@/lib/api";
import { toLatinDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { difficultyLabels, questionKindLabels } from "@/lib/messages";

import { Alert, Button, Field, Select } from "../ui";
import { useSubmit } from "./AcademicsSection";
import { UnitSelect, useUnitOptions } from "./LearningSection";
import { BLANK, options as optionsOf, pairs as pairsOf, type Option, type Pair } from "./examText";
import { errorText } from "./shared";

export const QUESTION_KINDS: QuestionKind[] = [
  "single_choice",
  "multi_choice",
  "true_false",
  "short_answer",
  "fill_blank",
  "matching",
  "essay",
  "image",
];
export const DIFFICULTIES: Difficulty[] = ["easy", "medium", "hard"];
const IMAGE_ACCEPT = "image/png,image/jpeg,image/webp";
const area = "w-full rounded-[var(--radius-md)] border border-border bg-surface p-3 text-base";
const input = "min-h-11 w-full min-w-0 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-base";

type Draft = {
  kind: QuestionKind;
  prompt: string;
  points: string;
  difficulty: Difficulty;
  category_id: string;
  unit_id: string;
  tags: string;
  explanation: string;
  options: Option[];
  correct: string;
  correctMany: string[];
  partial: boolean;
  truth: "" | "true" | "false";
  blanks: string[];
  pairs: Pair[];
  accepted: string;
  max_words: string;
  image: StoredFile | null;
};

const twoOptions = (): Option[] => [
  { id: "o1", text: "" },
  { id: "o2", text: "" },
  { id: "o3", text: "" },
  { id: "o4", text: "" },
];

function emptyDraft(): Draft {
  return {
    kind: "single_choice",
    prompt: "",
    points: "1",
    difficulty: "medium",
    category_id: "",
    unit_id: "",
    tags: "",
    explanation: "",
    options: twoOptions(),
    correct: "",
    correctMany: [],
    partial: false,
    truth: "",
    blanks: [],
    pairs: [
      { id: "p1", left: "", right: "" },
      { id: "p2", left: "", right: "" },
    ],
    accepted: "",
    max_words: "",
    image: null,
  };
}

function splitList(text: string): string[] {
  return text
    .split(/[,،\n]/)
    .map((x) => x.trim())
    .filter(Boolean);
}

function fromQuestion(q: Question): Draft {
  const d = emptyDraft();
  const data = q.data;
  const opts = optionsOf(data);
  return {
    ...d,
    kind: q.kind,
    prompt: q.prompt,
    points: q.points,
    difficulty: q.difficulty,
    category_id: q.category_id ?? "",
    unit_id: q.unit_id ?? "",
    tags: q.tags.join("، "),
    explanation: q.explanation ?? "",
    options: opts.length ? opts : d.options,
    correct: typeof data.correct === "string" ? data.correct : "",
    correctMany: Array.isArray(data.correct) ? (data.correct as string[]) : [],
    partial: data.partial === true,
    truth: data.correct === true ? "true" : data.correct === false ? "false" : "",
    blanks: Array.isArray(data.blanks) ? (data.blanks as { accepted: string[] }[]).map((b) => b.accepted.join("، ")) : [],
    pairs: pairsOf(data).length ? pairsOf(data) : d.pairs,
    accepted: Array.isArray(data.accepted) ? (data.accepted as string[]).join("، ") : "",
    max_words: typeof data.max_words === "number" ? String(data.max_words) : "",
    image: q.image,
  };
}

function nextId(prefix: string, items: { id: string }[]): string {
  const used = items.map((i) => Number(i.id.replace(prefix, ""))).filter(Number.isFinite);
  return `${prefix}${(used.length ? Math.max(...used) : 0) + 1}`;
}

export function blankCount(prompt: string): number {
  return prompt.split(BLANK).length - 1;
}

/** The stored data for the draft's kind (the API checks it again). */
function toData(d: Draft): QuestionData {
  const opts = d.options.map((o) => ({ id: o.id, text: o.text.trim() })).filter((o) => o.text);
  switch (d.kind) {
    case "single_choice":
    case "image":
      return { options: opts, correct: d.correct };
    case "multi_choice":
      return { options: opts, correct: d.correctMany.filter((c) => opts.some((o) => o.id === c)), partial: d.partial };
    case "true_false":
      return { correct: d.truth === "true" };
    case "fill_blank":
      return { blanks: Array.from({ length: blankCount(d.prompt) }, (_, i) => ({ accepted: splitList(d.blanks[i] ?? "") })) };
    case "matching":
      return { pairs: d.pairs.map((p) => ({ id: p.id, left: p.left.trim(), right: p.right.trim() })).filter((p) => p.left || p.right) };
    case "short_answer":
      return { accepted: splitList(d.accepted) };
    case "essay":
      return { max_words: d.max_words.trim() ? Number(toLatinDigits(d.max_words.trim())) : null };
  }
}

function check(d: Draft): Record<string, string> {
  const errs: Record<string, string> = {};
  if (!d.prompt.trim()) errs.prompt = tr("متن سؤال را بنویسید.", "Write the question.");
  const points = Number(toLatinDigits(d.points.trim()).replace("/", "."));
  if (!Number.isFinite(points) || points <= 0 || points > 1000) errs.points = tr("بارم را عددی بین ۰ و ۱۰۰۰ وارد کنید.", "Enter points between 0 and 1000.");
  const data = toData(d);
  if (d.kind === "single_choice" || d.kind === "image" || d.kind === "multi_choice") {
    const opts = data.options as Option[];
    if (opts.length < 2) errs.options = tr("دست‌کم دو گزینه بنویسید.", "Write at least two options.");
    else if (new Set(opts.map((o) => o.text)).size !== opts.length) errs.options = tr("دو گزینه یکسان‌اند.", "Two options are the same.");
    else if (d.kind === "multi_choice" ? (data.correct as string[]).length === 0 : !opts.some((o) => o.id === d.correct))
      errs.options = tr("گزینه درست را مشخص کنید.", "Mark the correct option.");
  }
  if (d.kind === "image" && !d.image) errs.image = tr("تصویر سؤال را بارگذاری کنید.", "Upload the question's image.");
  if (d.kind === "true_false" && !d.truth) errs.truth = tr("مشخص کنید جمله درست است یا نادرست.", "Say whether the statement is true.");
  if (d.kind === "fill_blank") {
    const blanks = data.blanks as { accepted: string[] }[];
    if (blanks.length === 0) errs.prompt = tr(`هر جای خالی را در متن با ${BLANK} مشخص کنید.`, `Mark each blank in the text with ${BLANK}.`);
    else if (blanks.length > 10) errs.prompt = tr("حداکثر ۱۰ جای خالی.", "At most 10 blanks.");
    else if (blanks.some((b) => b.accepted.length === 0)) errs.blanks = tr("برای هر جای خالی دست‌کم یک پاسخ پذیرفتنی بنویسید.", "Give at least one accepted answer for each blank.");
  }
  if (d.kind === "matching") {
    const ps = data.pairs as Pair[];
    if (ps.length < 2 || ps.some((p) => !p.left || !p.right)) errs.pairs = tr("دست‌کم دو جفت کامل بنویسید.", "Write at least two complete pairs.");
    else if (new Set(ps.map((p) => p.right)).size !== ps.length) errs.pairs = tr("دو مورد سمت چپ یکسان‌اند.", "Two right-hand items are the same.");
  }
  if (d.kind === "short_answer" && (data.accepted as string[]).length === 0) errs.accepted = tr("دست‌کم یک پاسخ پذیرفتنی بنویسید.", "Give at least one accepted answer.");
  if (d.kind === "essay" && data.max_words !== null) {
    const mw = data.max_words as number;
    if (!Number.isInteger(mw) || mw < 1 || mw > 5000) errs.max_words = tr("سقف کلمات عددی بین ۱ و ۵۰۰۰ است.", "The word limit is 1 to 5000.");
  }
  return errs;
}

/** Write or change one question of a bank, for any of the eight kinds. */
export function QuestionEditor({
  tenantId,
  schoolId,
  bank,
  editing,
  onSaved,
  onCancel,
}: {
  tenantId: string;
  schoolId: string;
  bank: Bank;
  editing: Question | null;
  onSaved: (q: Question) => void;
  onCancel: () => void;
}) {
  const [d, setD] = useState<Draft>(() => (editing ? fromQuestion(editing) : emptyDraft()));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const { busy, notice, run } = useSubmit();
  const units = useUnitOptions(tenantId, schoolId, bank.subject_id);
  const set = (patch: Partial<Draft>) => setD((x) => ({ ...x, ...patch }));
  const title = editing ? tr("ویرایش سؤال", "Edit question") : tr("سؤال جدید", "New question");
  const isChoice = d.kind === "single_choice" || d.kind === "image" || d.kind === "multi_choice";
  const blanks = blankCount(d.prompt);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errs = check(d);
    setErrors(errs);
    if (Object.keys(errs).length) return;
    const body = {
      kind: d.kind,
      prompt: d.prompt.trim(),
      data: toData(d),
      points: Number(toLatinDigits(d.points.trim()).replace("/", ".")),
      difficulty: d.difficulty,
      tags: splitList(d.tags),
      category_id: d.category_id || null,
      unit_id: d.unit_id || null,
      explanation: d.explanation.trim() || null,
      image_id: d.kind === "image" ? (d.image?.id ?? null) : null,
    };
    const ok = await run(async () => {
      const q = editing
        ? await exams.updateQuestion(tenantId, schoolId, bank.id, editing.id, { ...body, row_version: editing.row_version })
        : await exams.createQuestion(tenantId, schoolId, bank.id, body);
      onSaved(q);
      return editing ? tr("سؤال به‌روز شد.", "Question updated.") : tr("سؤال به بانک اضافه شد.", "Question added to the bank.");
    });
    if (ok && !editing) setD((x) => ({ ...emptyDraft(), kind: x.kind, difficulty: x.difficulty, category_id: x.category_id, unit_id: x.unit_id, tags: x.tags, points: x.points }));
  }

  function upload(file: File | undefined) {
    if (!file) return;
    setUploading(true);
    setUploadError(null);
    exams.uploadImage(tenantId, schoolId, bank.id, file).then(
      (img) => {
        set({ image: img });
        setUploading(false);
      },
      (err: unknown) => {
        setUploadError(errorText(err));
        setUploading(false);
      },
    );
  }

  return (
    <form onSubmit={submit} noValidate aria-label={title} className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-border p-4">
      <h4 className="text-sm font-bold">{title}</h4>
      <div className="grid gap-3 sm:grid-cols-3">
        <Select id="q-kind" label={tr("نوع سؤال", "Question kind")} value={d.kind} disabled={Boolean(editing)} onChange={(e) => set({ kind: e.target.value as QuestionKind })}>
          {QUESTION_KINDS.map((k) => (
            <option key={k} value={k}>
              {questionKindLabels[k]}
            </option>
          ))}
        </Select>
        <Field id="q-points" inputMode="decimal" label={tr("بارم", "Points")} value={d.points} error={errors.points} onChange={(e) => set({ points: e.target.value })} />
        <Select id="q-difficulty" label={tr("سختی", "Difficulty")} value={d.difficulty} onChange={(e) => set({ difficulty: e.target.value as Difficulty })}>
          {DIFFICULTIES.map((k) => (
            <option key={k} value={k}>
              {difficultyLabels[k]}
            </option>
          ))}
        </Select>
      </div>
      <div className="flex flex-col gap-1.5">
        <label htmlFor="q-prompt" className="text-sm font-medium">
          {tr("متن سؤال", "Question text")}
        </label>
        <textarea
          id="q-prompt"
          rows={3}
          value={d.prompt}
          aria-invalid={errors.prompt ? true : undefined}
          aria-describedby={errors.prompt ? "q-prompt-error" : d.kind === "fill_blank" ? "q-prompt-hint" : undefined}
          onChange={(e) => set({ prompt: e.target.value })}
          className={area}
        />
        {d.kind === "fill_blank" && !errors.prompt ? (
          <p id="q-prompt-hint" className="text-xs text-text-muted">
            {tr(`هر جای خالی را با ${BLANK} (سه خط زیر) مشخص کنید.`, `Mark each blank with ${BLANK} (three underscores).`)}
          </p>
        ) : null}
        {errors.prompt ? (
          <p id="q-prompt-error" className="text-xs text-danger">
            {errors.prompt}
          </p>
        ) : null}
      </div>

      {d.kind === "image" ? (
        <div className="flex flex-col gap-1.5">
          <label htmlFor="q-image" className="text-sm font-medium">
            {tr("تصویر سؤال (PNG، JPEG یا WebP)", "Question image (PNG, JPEG or WebP)")}
          </label>
          <input id="q-image" type="file" accept={IMAGE_ACCEPT} disabled={uploading} onChange={(e) => upload(e.target.files?.[0])} className="text-sm" />
          {d.image ? <p className="text-xs text-text-muted">{tr(`بارگذاری شد: ${d.image.file_name}`, `Uploaded: ${d.image.file_name}`)}</p> : null}
          {uploadError ? <p className="text-xs text-danger">{uploadError}</p> : null}
          {errors.image ? <p className="text-xs text-danger">{errors.image}</p> : null}
        </div>
      ) : null}

      {isChoice ? (
        <fieldset className="flex flex-col gap-2" aria-describedby={errors.options ? "q-options-error" : undefined}>
          <legend className="text-sm font-medium">
            {d.kind === "multi_choice"
              ? tr("گزینه‌ها (همه گزینه‌های درست را علامت بزنید)", "Options (tick every correct option)")
              : tr("گزینه‌ها (گزینه درست را انتخاب کنید)", "Options (choose the correct one)")}
          </legend>
          {d.options.map((o, i) => (
            <div key={o.id} className="flex items-center gap-2">
              {d.kind === "multi_choice" ? (
                <input
                  type="checkbox"
                  aria-label={tr(`گزینه ${i + 1} درست است`, `Option ${i + 1} is correct`)}
                  checked={d.correctMany.includes(o.id)}
                  onChange={(e) => set({ correctMany: e.target.checked ? [...d.correctMany, o.id] : d.correctMany.filter((c) => c !== o.id) })}
                />
              ) : (
                <input type="radio" name="q-correct" aria-label={tr(`گزینه ${i + 1} درست است`, `Option ${i + 1} is correct`)} checked={d.correct === o.id} onChange={() => set({ correct: o.id })} />
              )}
              <input
                aria-label={tr(`متن گزینه ${i + 1}`, `Option ${i + 1} text`)}
                className={input}
                value={o.text}
                onChange={(e) => set({ options: d.options.map((x) => (x.id === o.id ? { ...x, text: e.target.value } : x)) })}
              />
              {d.options.length > 2 ? (
                <Button type="button" variant="ghost" onClick={() => set({ options: d.options.filter((x) => x.id !== o.id), correctMany: d.correctMany.filter((c) => c !== o.id), correct: d.correct === o.id ? "" : d.correct })}>
                  {tr("حذف", "Remove")}
                </Button>
              ) : null}
            </div>
          ))}
          {d.options.length < 8 ? (
            <div>
              <Button type="button" variant="ghost" onClick={() => set({ options: [...d.options, { id: nextId("o", d.options), text: "" }] })}>
                {tr("افزودن گزینه", "Add option")}
              </Button>
            </div>
          ) : null}
          {d.kind === "multi_choice" ? (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={d.partial} onChange={(e) => set({ partial: e.target.checked })} />
              {tr("نمره جزئی (هر گزینه درست سهمی دارد و هر انتخاب نادرست سهمی کم می‌کند)", "Partial credit (each correct choice earns a share; each wrong choice takes one away)")}
            </label>
          ) : null}
          {errors.options ? (
            <p id="q-options-error" className="text-xs text-danger">
              {errors.options}
            </p>
          ) : null}
        </fieldset>
      ) : null}

      {d.kind === "true_false" ? (
        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-medium">{tr("پاسخ درست", "Correct answer")}</legend>
          <div className="flex gap-4 text-sm">
            <label className="flex items-center gap-2">
              <input type="radio" name="q-truth" checked={d.truth === "true"} onChange={() => set({ truth: "true" })} />
              {tr("درست", "True")}
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" name="q-truth" checked={d.truth === "false"} onChange={() => set({ truth: "false" })} />
              {tr("نادرست", "False")}
            </label>
          </div>
          {errors.truth ? <p className="text-xs text-danger">{errors.truth}</p> : null}
        </fieldset>
      ) : null}

      {d.kind === "fill_blank" && blanks > 0 ? (
        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-medium">{tr("پاسخ‌های پذیرفتنی هر جای خالی (با ویرگول جدا کنید)", "Accepted answers for each blank (separate with commas)")}</legend>
          {Array.from({ length: Math.min(blanks, 10) }, (_, i) => (
            <input
              key={i}
              aria-label={tr(`پاسخ‌های جای خالی ${i + 1}`, `Answers for blank ${i + 1}`)}
              className={input}
              value={d.blanks[i] ?? ""}
              onChange={(e) => {
                const next = [...d.blanks];
                next[i] = e.target.value;
                set({ blanks: next });
              }}
            />
          ))}
          {errors.blanks ? <p className="text-xs text-danger">{errors.blanks}</p> : null}
        </fieldset>
      ) : null}

      {d.kind === "matching" ? (
        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-medium">{tr("جفت‌ها (دانش‌آموز ستون دوم را به‌هم‌ریخته می‌بیند)", "Pairs (students see the second column shuffled)")}</legend>
          {d.pairs.map((p, i) => (
            <div key={p.id} className="flex flex-wrap items-center gap-2">
              <input aria-label={tr(`مورد ${i + 1}`, `Item ${i + 1}`)} className={`${input} flex-1`} value={p.left} onChange={(e) => set({ pairs: d.pairs.map((x) => (x.id === p.id ? { ...x, left: e.target.value } : x)) })} />
              <span aria-hidden="true">↔</span>
              <input aria-label={tr(`جفت مورد ${i + 1}`, `Match for item ${i + 1}`)} className={`${input} flex-1`} value={p.right} onChange={(e) => set({ pairs: d.pairs.map((x) => (x.id === p.id ? { ...x, right: e.target.value } : x)) })} />
              {d.pairs.length > 2 ? (
                <Button type="button" variant="ghost" onClick={() => set({ pairs: d.pairs.filter((x) => x.id !== p.id) })}>
                  {tr("حذف", "Remove")}
                </Button>
              ) : null}
            </div>
          ))}
          {d.pairs.length < 10 ? (
            <div>
              <Button type="button" variant="ghost" onClick={() => set({ pairs: [...d.pairs, { id: nextId("p", d.pairs), left: "", right: "" }] })}>
                {tr("افزودن جفت", "Add pair")}
              </Button>
            </div>
          ) : null}
          {errors.pairs ? <p className="text-xs text-danger">{errors.pairs}</p> : null}
        </fieldset>
      ) : null}

      {d.kind === "short_answer" ? (
        <Field
          id="q-accepted"
          label={tr("پاسخ‌های پذیرفتنی (با ویرگول جدا کنید)", "Accepted answers (separate with commas)")}
          hint={tr("مقایسه بدون توجه به ی/ي، ک/ك، ارقام فارسی و فاصله‌های اضافه انجام می‌شود.", "Matching ignores Persian/Arabic letter forms, digit scripts and extra spaces.")}
          value={d.accepted}
          error={errors.accepted}
          onChange={(e) => set({ accepted: e.target.value })}
        />
      ) : null}
      {d.kind === "essay" ? (
        <Field id="q-maxwords" inputMode="numeric" label={tr("سقف کلمات (اختیاری)", "Word limit (optional)")} value={d.max_words} error={errors.max_words} onChange={(e) => set({ max_words: e.target.value })} />
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2">
        <Select id="q-category" label={tr("دسته", "Category")} value={d.category_id} onChange={(e) => set({ category_id: e.target.value })}>
          <option value="">{tr("بدون دسته", "No category")}</option>
          {bank.categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </Select>
        <Field id="q-tags" label={tr("برچسب‌های موضوعی (با ویرگول جدا کنید)", "Topic tags (separate with commas)")} value={d.tags} onChange={(e) => set({ tags: e.target.value })} />
        <UnitSelect id="q-unit" options={units} value={d.unit_id} onChange={(v) => set({ unit_id: v })} />
      </div>
      <div className="flex flex-col gap-1.5">
        <label htmlFor="q-explanation" className="text-sm font-medium">
          {tr("توضیح پاسخ (پس از پایان آزمون به دانش‌آموز نشان داده می‌شود)", "Explanation (shown to students after the exam is over)")}
        </label>
        <textarea id="q-explanation" rows={2} value={d.explanation} onChange={(e) => set({ explanation: e.target.value })} className={area} />
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy}>
          {editing ? tr("ذخیره تغییرات", "Save changes") : tr("افزودن سؤال", "Add question")}
        </Button>
        {editing ? (
          <Button type="button" variant="ghost" onClick={onCancel}>
            {tr("انصراف", "Cancel")}
          </Button>
        ) : null}
      </div>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </form>
  );
}
