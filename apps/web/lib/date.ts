/**
 * The single place where instants become Persian (Jalali) text for the UI.
 * The backend stores and returns UTC ISO-8601; nothing else in the UI formats dates.
 */
export const DEFAULT_TIME_ZONE = "Asia/Tehran";

function toDate(value: string | Date): Date {
  const d = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(d.getTime()))
    throw new RangeError(`Invalid date: ${String(value)}`);
  return d;
}

/** e.g. "۱۹ آذر ۱۴۰۵" */
export function formatJalaliDate(
  value: string | Date,
  timeZone = DEFAULT_TIME_ZONE,
): string {
  return new Intl.DateTimeFormat("fa-IR-u-ca-persian-nu-arabext", {
    timeZone,
    year: "numeric",
    month: "long",
    day: "numeric",
  }).format(toDate(value));
}

/** e.g. "۱۹ آذر ۱۴۰۵، ۲۱:۲۱" in the given zone (24-hour clock). */
export function formatJalaliDateTime(
  value: string | Date,
  timeZone = DEFAULT_TIME_ZONE,
): string {
  return new Intl.DateTimeFormat("fa-IR-u-ca-persian-nu-arabext", {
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
  const get = (type: string) =>
    Number(parts.find((p) => p.type === type)?.value);
  return { year: get("year"), month: get("month"), day: get("day") };
}

export function toPersianDigits(value: number | string): string {
  return String(value).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d);
}
