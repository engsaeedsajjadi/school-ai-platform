/**
 * The single place where instants become text for the UI: always the Jalali (Solar Hijri)
 * calendar, the school calendar, with Persian digits in the Persian interface and Latin digits
 * in the English one (D-111, replaces the Gregorian English display of D-13). Typed dates are
 * Jalali too (components/JalaliDate.tsx). The backend stores and returns UTC ISO-8601; nothing else formats dates.
 */
import { activeLocale } from "./i18n";

export const DEFAULT_TIME_ZONE = "Asia/Tehran";

/** Persian: "۱۹ آذر ۱۴۰۵". English: the same Jalali date as "19 Azar 1405 AP". */
function displayLocale(): string {
  return activeLocale() === "en" ? "en-GB-u-ca-persian-nu-latn" : "fa-IR-u-ca-persian-nu-arabext";
}

function toDate(value: string | Date): Date {
  const d = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(d.getTime())) throw new RangeError(`Invalid date: ${String(value)}`);
  return d;
}

/** e.g. "۱۹ آذر ۱۴۰۵" */
export function formatJalaliDate(value: string | Date, timeZone = DEFAULT_TIME_ZONE): string {
  return new Intl.DateTimeFormat(displayLocale(), {
    timeZone,
    year: "numeric",
    month: "long",
    day: "numeric",
  }).format(toDate(value));
}

/** e.g. "۱۹ آذر ۱۴۰۵، ۲۱:۲۱" in the given zone (24-hour clock). */
export function formatJalaliDateTime(value: string | Date, timeZone = DEFAULT_TIME_ZONE): string {
  return new Intl.DateTimeFormat(displayLocale(), {
    timeZone,
    year: "numeric",
    month: "long",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(toDate(value));
}

/** Numeric Jalali parts, useful for tests and for date pickers. */
export function jalaliParts(
  value: string | Date,
  timeZone = DEFAULT_TIME_ZONE,
): { year: number; month: number; day: number } {
  const parts = new Intl.DateTimeFormat("en-US-u-ca-persian-nu-latn", {
    timeZone,
    year: "numeric",
    month: "numeric",
    day: "numeric",
  }).formatToParts(toDate(value));
  const get = (type: string) => Number(parts.find((p) => p.type === type)?.value);
  return { year: get("year"), month: get("month"), day: get("day") };
}

/** Digits for display: Persian digits in the Persian interface, unchanged in English. */
export function toPersianDigits(value: number | string): string {
  if (activeLocale() === "en") return String(value);
  return String(value).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d);
}

/** Accept Persian/Arabic-Indic digits wherever the user can type numbers. */
export function toLatinDigits(value: string): string {
  return value
    .replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660));
}

const DAY_MS = 86_400_000;

/**
 * Jalali calendar date -> ISO "YYYY-MM-DD" (Gregorian), or null if no such Jalali date exists
 * (e.g. 30 Esfand in a common year). Uses the browser's own Persian calendar as the source of
 * truth: estimate, then search a few days around it.
 */
export function jalaliToIsoDate(year: number, month: number, day: number): string | null {
  if (![year, month, day].every(Number.isInteger) || month < 1 || month > 12 || day < 1 || day > 31) return null;
  const dayOfYear = month <= 6 ? (month - 1) * 31 + day : 186 + (month - 7) * 30 + day;
  const estimate = Date.UTC(year + 621, 2, 20) + (dayOfYear - 1) * DAY_MS;
  for (const offset of [0, 1, -1, 2, -2]) {
    const candidate = new Date(estimate + offset * DAY_MS);
    const p = jalaliParts(candidate, "UTC");
    if (p.year === year && p.month === month && p.day === day) return candidate.toISOString().slice(0, 10);
  }
  return null;
}

/** "1405/07/01" or "۱۴۰۵-۷-۱" -> "2026-09-23"; null if malformed or not a real date. */
export function parseJalaliDate(text: string): string | null {
  const m = /^(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})$/.exec(toLatinDigits(text.trim()));
  if (!m) return null;
  return jalaliToIsoDate(Number(m[1]), Number(m[2]), Number(m[3]));
}

/** A calendar date from the API ("YYYY-MM-DD", no time zone) as Jalali text. */
export function formatJalaliDay(isoDate: string): string {
  return formatJalaliDate(new Date(`${isoDate}T00:00:00Z`), "UTC");
}

/** A calendar date from the API as "1405/07/01" (for prefilled inputs). */
export function jalaliInputValue(isoDate: string): string {
  const p = jalaliParts(new Date(`${isoDate}T00:00:00Z`), "UTC");
  return `${p.year}/${String(p.month).padStart(2, "0")}/${String(p.day).padStart(2, "0")}`;
}

/** The Jalali month that contains `value` (default: now, in the school's time zone). */
export function jalaliMonthOf(value: string | Date = new Date(), timeZone = DEFAULT_TIME_ZONE): { year: number; month: number } {
  const p = jalaliParts(value, timeZone);
  return { year: p.year, month: p.month };
}

/** One Jalali month step forward or back. */
export function shiftJalaliMonth(m: { year: number; month: number }, delta: number): { year: number; month: number } {
  const index = m.year * 12 + (m.month - 1) + delta;
  return { year: Math.floor(index / 12), month: (index % 12) + 1 };
}

/** First and last day of a Jalali month as API dates ("YYYY-MM-DD"). */
export function jalaliMonthRange(year: number, month: number): { from: string; to: string } {
  const from = jalaliToIsoDate(year, month, 1);
  const last = [31, 30, 29].map((d) => jalaliToIsoDate(year, month, d)).find((d) => d !== null);
  if (!from || !last) throw new RangeError(`Invalid Jalali month: ${year}/${month}`);
  return { from, to: last };
}

/** e.g. "آذر ۱۴۰۵" (in English "Azar 1405 AP"): the school calendar is Jalali in both. */
export function formatJalaliMonth(year: number, month: number): string {
  const locale = activeLocale() === "en" ? "en-u-ca-persian-nu-latn" : "fa-IR-u-ca-persian-nu-arabext";
  const { from } = jalaliMonthRange(year, month);
  return new Intl.DateTimeFormat(locale, { timeZone: "UTC", year: "numeric", month: "long" }).format(
    new Date(`${from}T00:00:00Z`),
  );
}

/** The Jalali day of the month of an API date, with display digits. */
export function jalaliDayOfMonth(isoDate: string): string {
  return toPersianDigits(jalaliParts(new Date(`${isoDate}T00:00:00Z`), "UTC").day);
}

/** "07:30" with display digits ("۰۷:۳۰" in Persian). */
export function formatClock(clock: string): string {
  return toPersianDigits(clock);
}

/** The calendar date ("YYYY-MM-DD", Gregorian) of an instant in the school's time zone. */
export function isoDateIn(value: string | Date = new Date(), timeZone = DEFAULT_TIME_ZONE): string {
  const parts = new Intl.DateTimeFormat("en-CA-u-ca-gregory-nu-latn", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(toDate(value));
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}`;
}

/** An ISO calendar date moved by whole days. */
export function addDays(isoDate: string, days: number): string {
  return new Date(Date.parse(`${isoDate}T00:00:00Z`) + days * DAY_MS).toISOString().slice(0, 10);
}

/**
 * A Gregorian accounting month ("2026-12", as platform billing keeps them) shown in the Jalali
 * calendar as the span it covers, e.g. "۱۰ آذر ۱۴۰۵ تا ۱۰ دی ۱۴۰۵".
 */
export function formatGregorianMonthSpan(yearMonth: string): string {
  const m = /^(\d{4})-(\d{2})/.exec(yearMonth);
  if (!m) return yearMonth;
  const first = `${m[1]}-${m[2]}-01`;
  const next = Number(m[2]) === 12 ? `${Number(m[1]) + 1}-01-01` : `${m[1]}-${String(Number(m[2]) + 1).padStart(2, "0")}-01`;
  const last = addDays(next, -1);
  return `${formatJalaliDay(first)} ${activeLocale() === "en" ? "to" : "تا"} ${formatJalaliDay(last)}`;
}

/** The last `count` Gregorian months ("YYYY-MM"), newest first, counted from `from`. */
export function recentGregorianMonths(count: number, from: Date = new Date()): string[] {
  const out: string[] = [];
  for (let i = 0; i < count; i++) {
    const d = new Date(Date.UTC(from.getUTCFullYear(), from.getUTCMonth() - i, 1));
    out.push(d.toISOString().slice(0, 7));
  }
  return out;
}
