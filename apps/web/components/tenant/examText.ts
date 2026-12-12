import type { QuestionData, QuestionKind } from "@/lib/api";
import { tr } from "@/lib/i18n";

/** Shapes of stored question data and answers; see the API's exams.questions module. */
export type Option = { id: string; text: string };
export type Pair = { id: string; left: string; right: string };
export type Resp = Record<string, unknown>;

export const BLANK = "___";

export function options(data: QuestionData): Option[] {
  return Array.isArray(data.options) ? (data.options as Option[]) : [];
}

export function pairs(data: QuestionData): Pair[] {
  return Array.isArray(data.pairs) ? (data.pairs as Pair[]) : [];
}

function strings(v: unknown): string[] {
  return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
}

function yesNo(v: unknown): string {
  return v === true ? tr("درست", "True") : v === false ? tr("نادرست", "False") : "—";
}

/**
 * An answer in words, for a person reading it. `data` is the full question data (staff) or
 * what the learner saw (options, and matching right-hand items by this attempt's tokens).
 */
export function describeResponse(kind: QuestionKind, data: QuestionData, response: Resp | null | undefined): string {
  if (!response) return tr("بدون پاسخ", "No answer");
  const byId = new Map(options(data).map((o) => [o.id, o.text]));
  switch (kind) {
    case "single_choice":
    case "image":
      return byId.get(String(response.choice)) ?? "—";
    case "multi_choice": {
      const picked = strings(response.choices).map((c) => byId.get(c) ?? c);
      return picked.length ? picked.join("، ") : tr("بدون پاسخ", "No answer");
    }
    case "true_false":
      return yesNo(response.value);
    case "fill_blank":
      return strings(response.blanks)
        .map((b, i) => `${i + 1}) ${b || "—"}`)
        .join("  ");
    case "matching":
      return describeMatches(data, (response.matches ?? {}) as Record<string, string>);
    case "short_answer":
    case "essay":
      return typeof response.text === "string" && response.text.trim() ? response.text : tr("بدون پاسخ", "No answer");
  }
}

function describeMatches(data: QuestionData, matches: Record<string, string>): string {
  const ps = pairs(data);
  if (ps.length) {
    const right = new Map(ps.map((p) => [p.id, p.right]));
    return ps.map((p) => `${p.left} ← ${right.get(matches[p.id] ?? "") ?? "—"}`).join("؛ ");
  }
  // The learner's view: left items, and right-hand items by token.
  const left = Array.isArray(data.left) ? (data.left as Option[]) : [];
  const right = new Map((Array.isArray(data.right) ? (data.right as Option[]) : []).map((o) => [o.id, o.text]));
  return left.map((l) => `${l.text} ← ${right.get(matches[l.id] ?? "") ?? "—"}`).join("؛ ");
}

/** The answer key in words. */
export function describeKey(kind: QuestionKind, data: QuestionData, key: Resp | null | undefined): string {
  if (!key) return "—";
  const byId = new Map(options(data).map((o) => [o.id, o.text]));
  switch (kind) {
    case "single_choice":
    case "image":
      return byId.get(String(key.correct)) ?? "—";
    case "multi_choice":
      return strings(key.correct)
        .map((c) => byId.get(c) ?? c)
        .join("، ");
    case "true_false":
      return yesNo(key.correct);
    case "fill_blank":
      return (Array.isArray(key.blanks) ? (key.blanks as unknown[]) : []).map((b, i) => `${i + 1}) ${strings(b).join(" / ")}`).join("  ");
    case "matching":
      return describeMatches(data, (key.matches ?? {}) as Record<string, string>);
    case "short_answer":
      return strings(key.accepted).join(" / ");
    case "essay":
      return tr("تصحیح با معلم", "Graded by the teacher");
  }
}
