/** Persian user-facing messages, keyed by the API error code. */
const byCode: Record<string, string> = {
  unauthorized: "ایمیل یا رمز عبور درست نیست.",
  too_many_attempts:
    "تلاش‌های ناموفق زیاد بود. چند دقیقه بعد دوباره امتحان کنید.",
  service_unavailable:
    "سرویس موقتاً در دسترس نیست. کمی بعد دوباره امتحان کنید.",
  forbidden: "اجازه انجام این کار را ندارید.",
  not_found: "مورد درخواستی پیدا نشد.",
  conflict: "این شناسه قبلاً ثبت شده است.",
  validation_error: "اطلاعات واردشده معتبر نیست.",
  csrf_check_failed: "درخواست نامعتبر بود. صفحه را دوباره بارگذاری کنید.",
  invalid_code: "کد تأیید درست نیست یا قبلاً استفاده شده است.",
  invalid_password_or_code:
    "رمز عبور یا کد تأیید درست نیست، یا این کد قبلاً استفاده شده است.",
  mfa_required:
    "این کار به ورود دومرحله‌ای نیاز دارد. ابتدا تأیید دومرحله‌ای را فعال کنید و دوباره وارد شوید.",
  not_configured:
    "این قابلیت روی سرور پیکربندی نشده است. با مدیر سامانه تماس بگیرید.",
  network_error: "ارتباط با سرور برقرار نشد. اتصال اینترنت را بررسی کنید.",
  internal_error: "خطای غیرمنتظره‌ای رخ داد. کد پیگیری را به پشتیبانی بدهید.",
};

export function messageFor(code: string): string {
  return byCode[code] ?? byCode.internal_error!;
}

export const roleLabels: Record<string, string> = {
  platform_super_admin: "مدیر ارشد پلتفرم",
  organization_owner: "مالک سازمان",
  organization_admin: "مدیر سازمان",
  school_admin: "مدیر مدرسه",
  principal: "مدیر آموزشگاه",
  vice_principal: "معاون",
  teacher: "معلم",
  student: "دانش‌آموز",
  parent_guardian: "ولی / سرپرست",
  counselor: "مشاور",
  content_manager: "مدیر محتوا",
  auditor: "حسابرس",
  support_agent: "کارشناس پشتیبانی",
};

/** Roles a tenant admin can assign, in the order shown in forms. */
export const tenantRoles = [
  "organization_admin",
  "school_admin",
  "principal",
  "vice_principal",
  "teacher",
  "counselor",
  "student",
  "parent_guardian",
  "content_manager",
  "auditor",
] as const;

/** Roles that belong to one school; the API rejects them without a school. */
export const schoolScopedRoles = new Set<string>([
  "school_admin",
  "principal",
  "vice_principal",
  "teacher",
  "student",
  "counselor",
]);

export const relationshipLabels: Record<string, string> = {
  mother: "مادر",
  father: "پدر",
  legal_guardian: "سرپرست قانونی",
  other: "سایر",
};
