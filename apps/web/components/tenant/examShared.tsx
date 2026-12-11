"use client";

import { useState } from "react";

import type { Bank, Difficulty, QuestionFilters, QuestionKind } from "@/lib/api";
import { toLatinDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { difficultyLabels, questionKindLabels } from "@/lib/messages";

import { Button, Field, Select } from "../ui";
import { num } from "./AssignmentsSection";
import { DIFFICULTIES, QUESTION_KINDS } from "./QuestionEditor";

export function excerpt(text: string, n = 80): string {
  return text.length > n ? `${text.slice(0, n)}…` : text;
}

export function intIn(text: string, lo: number, hi: number): number | null {
  const n = Number(toLatinDigits(text.trim()));
  return Number.isInteger(n) && n >= lo && n <= hi ? n : null;
}

export function Pager({ total, limit, offset, setOffset }: { total: number; limit: number; offset: number; setOffset: (n: number) => void }) {
  if (total <= limit) return <p className="text-xs text-text-muted">{tr(`${num(total)} سؤال`, `${total} questions`)}</p>;
  return (
    <div className="flex items-center gap-3 text-sm">
      <Button type="button" variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>
        {tr("قبلی", "Previous")}
      </Button>
      <span>{tr(`${num(offset + 1)} تا ${num(Math.min(total, offset + limit))} از ${num(total)}`, `${offset + 1}–${Math.min(total, offset + limit)} of ${total}`)}</span>
      <Button type="button" variant="ghost" disabled={offset + limit >= total} onClick={() => setOffset(offset + limit)}>
        {tr("بعدی", "Next")}
      </Button>
    </div>
  );
}

export function QuestionFiltersBar({
  bank,
  filters,
  setFilter,
  idPrefix,
}: {
  bank: Bank;
  filters: QuestionFilters;
  setFilter: (f: QuestionFilters) => void;
  idPrefix: string;
}) {
  const [text, setText] = useState(filters.q ?? "");
  const [tag, setTag] = useState(filters.tag ?? "");
  return (
    <form
      className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6"
      aria-label={tr("جست‌وجوی سؤال", "Find questions")}
      onSubmit={(e) => {
        e.preventDefault();
        setFilter({ q: text.trim() || undefined, tag: tag.trim() || undefined });
      }}
    >
      <Select id={`${idPrefix}-kind`} label={tr("نوع", "Kind")} value={filters.kind ?? ""} onChange={(e) => setFilter({ kind: (e.target.value || undefined) as QuestionKind | undefined })}>
        <option value="">{tr("همه", "All")}</option>
        {QUESTION_KINDS.map((k) => (
          <option key={k} value={k}>
            {questionKindLabels[k]}
          </option>
        ))}
      </Select>
      <Select id={`${idPrefix}-diff`} label={tr("سختی", "Difficulty")} value={filters.difficulty ?? ""} onChange={(e) => setFilter({ difficulty: (e.target.value || undefined) as Difficulty | undefined })}>
        <option value="">{tr("همه", "All")}</option>
        {DIFFICULTIES.map((k) => (
          <option key={k} value={k}>
            {difficultyLabels[k]}
          </option>
        ))}
      </Select>
      <Select id={`${idPrefix}-cat`} label={tr("دسته", "Category")} value={filters.category_id ?? ""} onChange={(e) => setFilter({ category_id: e.target.value || undefined })}>
        <option value="">{tr("همه", "All")}</option>
        {bank.categories.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </Select>
      <Field id={`${idPrefix}-tag`} label={tr("برچسب", "Tag")} value={tag} onChange={(e) => setTag(e.target.value)} />
      <Field id={`${idPrefix}-q`} label={tr("متن", "Text")} value={text} onChange={(e) => setText(e.target.value)} />
      <div className="flex items-end">
        <Button type="submit" variant="ghost">
          {tr("جست‌وجو", "Search")}
        </Button>
      </div>
    </form>
  );
}
