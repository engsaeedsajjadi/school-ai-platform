/** Client-side checks that mirror the API's validation, so mistakes show next to the field. */
import type {
  MemberInput,
  School,
  SchoolInput,
  SupportGrantInput,
  TenantAccess,
} from "@/lib/api";
import { schoolScopedRoles } from "@/lib/messages";

export const SLUG_RE = /^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export type Errors<T> = Partial<Record<keyof T, string>>;

export function validateSchool(v: SchoolInput): Errors<SchoolInput> {
  const e: Errors<SchoolInput> = {};
  if (v.name.trim().length < 2) e.name = "نام مدرسه حداقل ۲ نویسه باشد.";
  if (!SLUG_RE.test(v.code))
    e.code = "فقط حروف کوچک لاتین، عدد و خط تیره؛ ۳ تا ۶۳ نویسه.";
  if (!v.timezone.trim()) e.timezone = "منطقه زمانی را وارد کنید.";
  return e;
}

export function validateMember(v: MemberInput): Errors<MemberInput> {
  const e: Errors<MemberInput> = {};
  if (!EMAIL_RE.test(v.email.trim())) e.email = "قالب ایمیل درست نیست.";
  if (v.display_name.trim().length < 2) e.display_name = "نام را وارد کنید.";
  if (!v.role) e.role = "نقش را انتخاب کنید.";
  if (schoolScopedRoles.has(v.role) && !v.school_id)
    e.school_id = "این نقش باید به یک مدرسه وصل باشد.";
  if (v.role === "organization_admin" && v.school_id)
    e.school_id = "مدیر سازمان به همه مدارس دسترسی دارد؛ مدرسه انتخاب نکنید.";
  if (v.initial_password && v.initial_password.length < 12)
    e.initial_password = "رمز اولیه حداقل ۱۲ نویسه باشد.";
  return e;
}

export function validateSupportGrant(
  v: SupportGrantInput,
  maxHours = 72,
): Errors<SupportGrantInput> {
  const e: Errors<SupportGrantInput> = {};
  if (!EMAIL_RE.test(v.support_user_email.trim()))
    e.support_user_email = "قالب ایمیل درست نیست.";
  if (v.reason.trim().length < 10)
    e.reason = "دلیل را دست‌کم در ۱۰ نویسه بنویسید.";
  if (
    !Number.isInteger(v.duration_hours) ||
    v.duration_hours < 1 ||
    v.duration_hours > maxHours
  )
    e.duration_hours = `مدت باید بین ۱ تا ${maxHours} ساعت باشد.`;
  return e;
}

/** Schools the caller may add members to, from the API's effective scope (null = all). */
export function assignableSchools(
  access: Pick<TenantAccess, "member_school_ids">,
  schools: School[],
): School[] {
  const scope = access.member_school_ids;
  return scope === null ? schools : schools.filter((s) => scope.includes(s.id));
}
