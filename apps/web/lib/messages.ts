/** Persian user-facing messages, keyed by the API error code. */
const byCode: Record<string, string> = {
  unauthorized: "ایمیل یا رمز عبور درست نیست.",
  too_many_attempts: "تلاش‌های ناموفق زیاد بود. چند دقیقه بعد دوباره امتحان کنید.",
  service_unavailable: "سرویس موقتاً در دسترس نیست. کمی بعد دوباره امتحان کنید.",
  forbidden: "اجازه انجام این کار را ندارید.",
  not_found: "مورد درخواستی پیدا نشد.",
  conflict: "این شناسه قبلاً ثبت شده است.",
  validation_error: "اطلاعات واردشده معتبر نیست.",
  csrf_check_failed: "درخواست نامعتبر بود. صفحه را دوباره بارگذاری کنید.",
  invalid_code: "کد تأیید درست نیست یا قبلاً استفاده شده است.",
  invalid_password_or_code: "رمز عبور یا کد تأیید درست نیست، یا این کد قبلاً استفاده شده است.",
  mfa_required: "این کار به ورود دومرحله‌ای نیاز دارد. ابتدا تأیید دومرحله‌ای را فعال کنید و دوباره وارد شوید.",
  not_configured: "این قابلیت روی سرور پیکربندی نشده است. با مدیر سامانه تماس بگیرید.",
  invalid_password: "رمز عبور فعلی درست نیست.",
  password_unchanged: "رمز جدید باید با رمز فعلی فرق داشته باشد.",
  password_change_required: "ابتدا رمز موقت خود را عوض کنید.",
  file_too_large: "حجم فایل بیشتر از ۲ مگابایت است.",
  not_xlsx: "فقط فایل اکسل با پسوند ‎.xlsx‎ پذیرفته می‌شود.",
  credentials_gone: "رمزهای موقت قبلاً دریافت شده یا مهلت ۲۴ ساعته آن گذشته است.",
  policy_outdated: "متن رضایت‌نامه به‌روز شده است. صفحه را دوباره بارگذاری کنید و متن جدید را بخوانید.",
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
  academic_deputy: "معاون آموزشی",
  regional_admin: "مدیر منطقه",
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
  "regional_admin",
  "school_admin",
  "principal",
  "academic_deputy",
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
  "academic_deputy",
  "teacher",
  "student",
  "counselor",
]);

/** Roles that belong to one region (and every school below it). */
export const regionScopedRoles = new Set<string>(["regional_admin"]);

export const regionKindLabels: Record<string, string> = {
  province: "استان",
  region: "منطقه",
  district: "ناحیه",
};

/** The kind a region's parent must be (mirrors the API rule). */
export const regionParentKind: Record<string, string | null> = {
  province: null,
  region: "province",
  district: "region",
};

export const yearStatusLabels: Record<string, string> = {
  planned: "برنامه‌ریزی‌شده",
  active: "فعال",
  archived: "بایگانی",
};

export const enrollmentStatusLabels: Record<string, string> = {
  active: "حاضر در کلاس",
  transferred: "منتقل‌شده",
  withdrawn: "خارج‌شده",
};

export const relationshipLabels: Record<string, string> = {
  mother: "مادر",
  father: "پدر",
  legal_guardian: "سرپرست قانونی",
  other: "سایر",
};

export const relationStatusLabels: Record<string, string> = {
  pending: "در انتظار تأیید",
  active: "تأییدشده",
  revoked: "لغوشده",
};

export const verificationMethodLabels: Record<string, string> = {
  in_person_documents: "بررسی حضوری مدارک",
  school_records: "سوابق پرونده مدرسه",
  official_letter: "نامه رسمی",
};

/** What each consent covers, shown to the guardian before deciding (policy 2026-12-1). */
export const consentTexts: Record<string, { title: string; body: string }> = {
  data_processing: {
    title: "پردازش اطلاعات آموزشی",
    body: "ثبت و نگهداری اطلاعات آموزشی فرزند (کلاس، حضور، نمره و تکالیف) در سامانه مدرسه، فقط برای ارائه خدمات آموزشی.",
  },
  class_recording: {
    title: "ضبط کلاس آنلاین",
    body: "ضبط صدا و تصویر کلاس‌های آنلاینی که فرزند در آن حضور دارد، برای بازبینی دانش‌آموزان همان کلاس. ضبط بدون این رضایت برای فرزند شما انجام نمی‌شود.",
  },
  ai_tutoring: {
    title: "دستیار آموزشی هوش مصنوعی",
    body: "استفاده فرزند از دستیار آموزشی هوش مصنوعی. اطلاعات شناسایی فرزند به ارائه‌دهنده خارجی ارسال نمی‌شود.",
  },
  media_publication: {
    title: "انتشار تصویر در فضای مدرسه",
    body: "انتشار عکس یا ویدئوی فعالیت‌های مدرسه که فرزند در آن دیده می‌شود، فقط در فضای داخلی مدرسه.",
  },
};

export const consentStateLabels: Record<string, string> = {
  granted: "رضایت داده شده",
  withdrawn: "رضایت داده نشده",
  none: "هنوز تصمیمی ثبت نشده",
};

export const importStatusLabels: Record<string, string> = {
  validating: "در حال بررسی",
  validated: "آماده ثبت",
  invalid: "نامعتبر",
  committing: "در حال ثبت",
  committed: "ثبت شد",
  failed: "خطا در پردازش",
};

export const importKindLabels: Record<string, string> = {
  students: "دانش‌آموزان",
  teachers: "معلمان",
};

export const importRowStatusLabels: Record<string, string> = {
  valid: "معتبر",
  invalid: "نامعتبر",
  skipped: "نادیده (عضو است)",
  created: "حساب جدید",
  linked: "وصل به حساب موجود",
};

/** Row issues and whole-file errors reported by the import validation. */
export const importIssueLabels: Record<string, string> = {
  name_required: "نام خالی است",
  name_too_long: "نام بیش از ۲۰۰ نویسه است",
  email_required: "ایمیل خالی است",
  email_invalid: "ایمیل معتبر نیست",
  email_duplicate_in_file: "این ایمیل در فایل تکراری است",
  phone_invalid: "شماره موبایل معتبر نیست",
  phone_duplicate_in_file: "این شماره در فایل تکراری است",
  phone_taken: "این شماره برای حساب دیگری ثبت شده است",
  account_disabled: "حساب این ایمیل غیرفعال است",
  already_member: "قبلاً با همین نقش عضو است",
  existing_account: "حساب موجود است؛ فقط نقش اضافه می‌شود",
  not_xlsx: "فایل اکسل (‎.xlsx‎) معتبر نیست",
  file_too_large: "فایل بیش از حد بزرگ است",
  missing_columns: "ستون‌های «نام و نام خانوادگی» و «ایمیل» پیدا نشد",
  empty_file: "فایل هیچ ردیفی ندارد",
  too_many_rows: "بیش از ۲٬۰۰۰ ردیف؛ فایل را تقسیم کنید",
  no_valid_rows: "هیچ ردیف معتبری ندارد",
  processing_failed: "پردازش با خطا متوقف شد؛ دوباره بارگذاری کنید",
};
