/** Client-side checks that mirror the API's validation, so mistakes show next to the field. */
import type { MemberInput, RegionInput, School, SchoolInput, SupportGrantInput, TenantAccess } from "@/lib/api";
import { parseJalaliDate, toLatinDigits, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { regionParentKind, regionScopedRoles, schoolScopedRoles } from "@/lib/messages";

export const SLUG_RE = /^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export type Errors<T> = Partial<Record<keyof T, string>>;

export function validateSchool(v: SchoolInput): Errors<SchoolInput> {
  const e: Errors<SchoolInput> = {};
  if (v.name.trim().length < 2) e.name = tr("نام مدرسه حداقل ۲ نویسه باشد.", "The school name needs at least 2 characters.");
  if (!SLUG_RE.test(v.code)) e.code = tr("فقط حروف کوچک لاتین، عدد و خط تیره؛ ۳ تا ۶۳ نویسه.", "Lowercase Latin letters, digits and hyphens only; 3 to 63 characters.");
  if (!v.timezone.trim()) e.timezone = tr("منطقه زمانی را وارد کنید.", "Enter the time zone.");
  return e;
}

export function validateMember(v: MemberInput): Errors<MemberInput> {
  const e: Errors<MemberInput> = {};
  if (!EMAIL_RE.test(v.email.trim())) e.email = tr("قالب ایمیل درست نیست.", "The email format is not valid.");
  if (v.display_name.trim().length < 2) e.display_name = tr("نام را وارد کنید.", "Enter the name.");
  if (!v.role) e.role = tr("نقش را انتخاب کنید.", "Choose a role.");
  if (schoolScopedRoles.has(v.role) && !v.school_id) e.school_id = tr("این نقش باید به یک مدرسه وصل باشد.", "This role must belong to a school.");
  if (regionScopedRoles.has(v.role)) {
    if (!v.region_id) e.region_id = tr("مدیر منطقه باید به یک منطقه وصل باشد.", "A regional admin must belong to a region.");
    if (v.school_id) e.school_id = tr("مدیر منطقه به مدارس منطقه دسترسی دارد؛ مدرسه انتخاب نکنید.", "A regional admin covers the region's schools; do not choose a school.");
  } else if (v.region_id) e.region_id = tr("فقط مدیر منطقه به منطقه وصل می‌شود.", "Only a regional admin belongs to a region.");
  if (v.role === "organization_admin" && v.school_id) e.school_id = tr("مدیر سازمان به همه مدارس دسترسی دارد؛ مدرسه انتخاب نکنید.", "An organization admin covers every school; do not choose a school.");
  if (v.initial_password && v.initial_password.length < 12) e.initial_password = tr("رمز اولیه حداقل ۱۲ نویسه باشد.", "The initial password needs at least 12 characters.");
  return e;
}

export function validateSupportGrant(v: SupportGrantInput, maxHours = 72): Errors<SupportGrantInput> {
  const e: Errors<SupportGrantInput> = {};
  if (!EMAIL_RE.test(v.support_user_email.trim())) e.support_user_email = tr("قالب ایمیل درست نیست.", "The email format is not valid.");
  if (v.reason.trim().length < 10) e.reason = tr("دلیل را دست‌کم در ۱۰ نویسه بنویسید.", "Write a reason of at least 10 characters.");
  if (!Number.isInteger(v.duration_hours) || v.duration_hours < 1 || v.duration_hours > maxHours)
    e.duration_hours = tr(`مدت باید بین ۱ تا ${toPersianDigits(maxHours)} ساعت باشد.`, `The duration must be between 1 and ${maxHours} hours.`);
  return e;
}

/** Academic code (subject or field): lowercase Latin, digits and dashes; 1 to 63 characters. */
export const CODE_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;

export function validateRegion(v: RegionInput): Errors<RegionInput> {
  const e: Errors<RegionInput> = {};
  if (v.name.trim().length < 2) e.name = tr("نام حداقل ۲ نویسه باشد.", "The name needs at least 2 characters.");
  if (!SLUG_RE.test(v.code)) e.code = tr("فقط حروف کوچک لاتین، عدد و خط تیره؛ ۳ تا ۶۳ نویسه.", "Lowercase Latin letters, digits and hyphens only; 3 to 63 characters.");
  const parentKind = regionParentKind[v.kind];
  if (parentKind && !v.parent_id) e.parent_id = tr("والد را انتخاب کنید.", "Choose the parent.");
  if (!parentKind && v.parent_id) e.parent_id = tr("استان والد ندارد.", "A province has no parent.");
  return e;
}

/** Name plus a Jalali date range typed by the user ("1405/07/01"). */
export type DatedForm = { name: string; starts_on: string; ends_on: string };

export function validateDated(v: DatedForm): {
  errors: Errors<DatedForm>;
  value: { name: string; starts_on: string; ends_on: string } | null;
} {
  const e: Errors<DatedForm> = {};
  if (!v.name.trim()) e.name = tr("نام را وارد کنید.", "Enter the name.");
  const start = parseJalaliDate(v.starts_on);
  const end = parseJalaliDate(v.ends_on);
  if (!start) e.starts_on = tr("تاریخ شمسی را به شکل ۱۴۰۵/۰۷/۰۱ وارد کنید.", "Enter a Jalali date such as 1405/07/01.");
  if (!end) e.ends_on = tr("تاریخ شمسی را به شکل ۱۴۰۵/۰۷/۰۱ وارد کنید.", "Enter a Jalali date such as 1405/07/01.");
  if (start && end && end <= start) e.ends_on = tr("تاریخ پایان باید بعد از تاریخ شروع باشد.", "The end date must be after the start date.");
  if (Object.keys(e).length || !start || !end) return { errors: e, value: null };
  return { errors: e, value: { name: v.name.trim(), starts_on: start, ends_on: end } };
}

/** Whole number typed with Latin or Persian digits; null if not one. */
export function parseWholeNumber(text: string): number | null {
  const t = toLatinDigits(text.trim());
  return /^\d+$/.test(t) ? Number(t) : null;
}

/** Schools the caller may add members to, from the API's effective scope (null = all). */
export function assignableSchools(access: Pick<TenantAccess, "member_school_ids">, schools: School[]): School[] {
  const scope = access.member_school_ids;
  return scope === null ? schools : schools.filter((s) => scope.includes(s.id));
}

/** "7:30", "07:30" or "۷:۳۰" -> "07:30"; null unless a real 24-hour time. "24:00" ends a day. */
export function parseClock(text: string): string | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(toLatinDigits(text.trim()));
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  if (min > 59 || h > 24 || (h === 24 && min !== 0)) return null;
  return `${String(h).padStart(2, "0")}:${m[2]}`;
}

export type EntryForm = { teacher_assignment_id: string; weekday: string; starts_at: string; ends_at: string; room: string };

export function validateEntry(v: EntryForm): {
  errors: Errors<EntryForm>;
  value: { teacher_assignment_id: string; weekday: number; starts_at: string; ends_at: string; room: string | null } | null;
} {
  const e: Errors<EntryForm> = {};
  if (!v.teacher_assignment_id) e.teacher_assignment_id = tr("کلاس و درس را انتخاب کنید.", "Choose the class and subject.");
  const weekday = Number(v.weekday);
  if (v.weekday === "" || !Number.isInteger(weekday) || weekday < 0 || weekday > 6)
    e.weekday = tr("روز هفته را انتخاب کنید.", "Choose the weekday.");
  const start = parseClock(v.starts_at);
  const end = parseClock(v.ends_at);
  const timeHint = tr("ساعت را به شکل ۰۷:۳۰ وارد کنید.", "Enter the time as 07:30.");
  if (!start) e.starts_at = timeHint;
  if (!end) e.ends_at = timeHint;
  if (start && end && end <= start) e.ends_at = tr("ساعت پایان باید بعد از ساعت شروع باشد.", "The end time must be after the start time.");
  const room = v.room.trim();
  if (room.length > 50) e.room = tr("نام مکان حداکثر ۵۰ نویسه است.", "The room name has at most 50 characters.");
  if (Object.keys(e).length || !start || !end) return { errors: e, value: null };
  return {
    errors: e,
    value: { teacher_assignment_id: v.teacher_assignment_id, weekday, starts_at: start, ends_at: end, room: room || null },
  };
}

/** A holiday may be a single day, so the end may equal the start. */
export function validateHoliday(v: DatedForm): {
  errors: Errors<DatedForm>;
  value: { name: string; starts_on: string; ends_on: string } | null;
} {
  const e: Errors<DatedForm> = {};
  if (!v.name.trim()) e.name = tr("نام را وارد کنید.", "Enter the name.");
  const start = parseJalaliDate(v.starts_on);
  const end = v.ends_on.trim() ? parseJalaliDate(v.ends_on) : start;
  const hint = tr("تاریخ شمسی را به شکل ۱۴۰۵/۰۷/۰۱ وارد کنید.", "Enter a Jalali date such as 1405/07/01.");
  if (!start) e.starts_on = hint;
  if (!end) e.ends_on = hint;
  if (start && end && end < start) e.ends_on = tr("تاریخ پایان نباید قبل از تاریخ شروع باشد.", "The end date cannot be before the start date.");
  if (Object.keys(e).length || !start || !end) return { errors: e, value: null };
  return { errors: e, value: { name: v.name.trim(), starts_on: start, ends_on: end } };
}
