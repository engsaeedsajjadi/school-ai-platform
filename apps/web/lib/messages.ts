import { localized } from "./i18n";

/** User-facing messages in both interface languages, keyed by the API error code. */
const byCode = localized({
  unauthorized: "ایمیل یا رمز عبور درست نیست.",
  too_many_attempts: "تلاش‌های ناموفق زیاد بود. چند دقیقه بعد دوباره امتحان کنید.",
  service_unavailable: "سرویس موقتاً در دسترس نیست. کمی بعد دوباره امتحان کنید.",
  forbidden: "اجازه انجام این کار را ندارید.",
  not_found: "مورد درخواستی پیدا نشد.",
  conflict: "این شناسه قبلاً ثبت شده است.",
  schedule_conflict: "این زنگ با زنگ دیگری از همین برنامه تداخل دارد.",
  content_in_use: "دانش‌آموزان روی این محتوا پیشرفت ثبت کرده‌اند؛ به‌جای حذف، آن را بایگانی کنید.",
  unsupported_file_type: "نوع این فایل برای این نوع محتوا پذیرفته نیست.",
  brand_color_low_contrast: "این رنگ خیلی روشن است و متن روی آن خوانا نمی‌ماند؛ رنگ تیره‌تری انتخاب کنید.",
  student_not_in_school: "این فرد دانش‌آموز فعال این مدرسه نیست.",
  transfer_pending: "برای این دانش‌آموز یک درخواست جابه‌جایی در انتظار پاسخ است.",
  transfer_decided: "به این درخواست قبلاً پاسخ داده شده است.",
  deadline_passed: "مهلت ارسال این تکلیف گذشته است.",
  already_graded: "این کار نمره گرفته است و دیگر تغییر نمی‌کند.",
  assignment_closed: "این تکلیف بسته شده است.",
  assignment_in_progress: "برای این تکلیف کار ارسال شده است؛ به‌جای حذف، آن را ببندید. گروه‌ها هم دیگر تغییر نمی‌کنند.",
  grades_exist: "این تکلیف نمره‌دهی شده است؛ نمره کل و روبریک آن دیگر تغییر نمی‌کند.",
  rubric_in_use: "کاری از این روبریک استفاده می‌کند؛ برای تغییر معیارها یک روبریک تازه بسازید.",
  not_in_group: "شما هنوز در گروهی برای این تکلیف نیستید. با معلم تماس بگیرید.",
  content_too_large: "حجم فایل از سقف مجاز بارگذاری بیشتر است.",
  storage_unavailable: "فضای ذخیره فایل در دسترس نیست. با مدیر سامانه تماس بگیرید.",
  download_not_allowed: "این محتوا برای استفاده آفلاین قابل ذخیره نیست.",
  download_failed: "دریافت فایل انجام نشد.",
  download_incomplete:
    "فایل کامل دریافت نشد و ذخیره نشد. اگر برنامه مدیریت دانلود (مثل IDM) دارید، آن را برای این سایت غیرفعال کنید و دوباره امتحان کنید.",
  bank_in_use: "این بانک سؤال دارد؛ به‌جای حذف، آن را بایگانی کنید.",
  exam_published: "این آزمون منتشر شده است؛ سؤال‌ها و زمان‌بندی آن دیگر تغییر نمی‌کند و پایان آن فقط دیرتر می‌شود.",
  exam_in_progress: "دانش‌آموزان این آزمون را شروع کرده‌اند؛ به‌جای حذف، آن را ببندید.",
  live_unavailable: "سرویس کلاس زنده روی سرور پیکربندی نشده یا در دسترس نیست.",
  live_removed: "معلم شما را از این کلاس خارج کرده است.",
  live_not_started: "کلاس هنوز شروع نشده است.",
  live_too_early: "هنوز زمان ورود به این کلاس نرسیده است.",
  live_session_closed: "این کلاس به پایان رسیده یا لغو شده است.",
  live_session_not_cancellable: "کلاسی که شروع شده یا پایان یافته لغو نمی‌شود.",
  live_chat_disabled: "گفتگوی این کلاس بسته است.",
  live_private_chat_disabled: "معلم پیام خصوصی را در این کلاس بسته است.",
  live_private_students: "دانش‌آموزان فقط به معلم و کادر کلاس پیام خصوصی می‌دهند.",
  live_files_disabled: "معلم هنوز اجازه اشتراک فایل به دانش‌آموزان نداده است.",
  live_guests_disabled: "ورود مهمان در این کلاس بسته است.",
  live_guest_not_admitted: "هنوز معلم ورود شما را تأیید نکرده است.",
  live_guest_closed: "این مهمان رد یا خارج شده است.",
  ai_media_unavailable: "این امکان (تصویر یا صدا) برای شما روی سرور فعال نیست.",
  ai_media_failed: "موتور تصویر یا صدا الان پاسخ نداد؛ دوباره تلاش کنید.",
  breakouts_open: "اتاق‌های گروهی هنوز باز هستند؛ ابتدا آن‌ها را ببندید.",
  poll_closed: "این نظرسنجی بسته شده است.",
  poll_not_draft: "این نظرسنجی قبلاً باز شده است.",
  recording_not_ready: "ضبط کلاس هنوز ممکن نیست؛ شرایط ضبط را بررسی کنید.",
  recording_running: "ضبط این کلاس در جریان است.",
  not_enough_questions: "سؤال کافی با این شرایط در بانک نیست.",
  attempt_limit: "به سقف دفعات مجاز این آزمون رسیده‌اید.",
  exam_not_open: "این آزمون اکنون باز نیست.",
  attempt_closed: "زمان این آزمون تمام شده است و پاسخ‌ها دیگر تغییر نمی‌کنند.",
  attempt_in_progress: "این آزمون هنوز در حال انجام است؛ پس از پایان آن تصحیح کنید.",
  validation_error: "اطلاعات واردشده معتبر نیست.",
  csrf_check_failed: "درخواست نامعتبر بود. صفحه را دوباره بارگذاری کنید.",
  invalid_code: "کد تأیید درست نیست یا قبلاً استفاده شده است.",
  invalid_password_or_code: "رمز عبور یا کد تأیید درست نیست، یا این کد قبلاً استفاده شده است.",
  mfa_required: "این کار به ورود دومرحله‌ای نیاز دارد. ابتدا تأیید دومرحله‌ای را فعال کنید و دوباره وارد شوید.",
  not_configured: "این قابلیت روی سرور پیکربندی نشده است. با مدیر سامانه تماس بگیرید.",
  invalid_password: "رمز عبور فعلی درست نیست.",
  password_unchanged: "رمز جدید باید با رمز فعلی فرق داشته باشد.",
  cannot_erase_self: "حساب خودتان را از اینجا نمی‌توانید پاک کنید.",
  cannot_erase_owner: "مالک سازمان را نمی‌توان پاک کرد؛ ابتدا مالکیت را واگذار کنید.",
  confirm_email_mismatch: "نشانی ایمیل نوشته‌شده با ایمیل این شخص یکی نیست.",
  erasure_pending: "برای این شخص یک پاک‌سازی در انتظار اجرا هست.",
  erasure_finished: "این پاک‌سازی پیش‌تر اجرا یا لغو شده است.",
  reset_link_invalid: "این پیوند دیگر معتبر نیست؛ ممکن است استفاده شده یا منقضی شده باشد. یک پیوند تازه بخواهید.",
  password_reset_unavailable: "بازیابی رمز با ایمیل روی این سرور راه‌اندازی نشده است؛ با مدیر مدرسه تماس بگیرید.",
  password_change_required: "ابتدا رمز موقت خود را عوض کنید.",
  file_too_large: "حجم فایل بیشتر از ۲ مگابایت است.",
  not_xlsx: "فقط فایل اکسل با پسوند ‎.xlsx‎ پذیرفته می‌شود.",
  credentials_gone: "رمزهای موقت قبلاً دریافت شده یا مهلت ۲۴ ساعته آن گذشته است.",
  policy_outdated: "متن رضایت‌نامه به‌روز شده است. صفحه را دوباره بارگذاری کنید و متن جدید را بخوانید.",
  network_error: "ارتباط با سرور برقرار نشد. اتصال اینترنت را بررسی کنید.",
  too_many_requests: "تعداد درخواست‌ها از سقف مجاز گذشته است. کمی بعد دوباره امتحان کنید.",
  too_many_open_reports: "گزارش‌های باز زیادی در این مدرسه دارید؛ مدرسه ابتدا به آن‌ها رسیدگی می‌کند.",
  report_closed: "این گزارش قبلاً بسته شده است.",
  no_match: "دانش‌آموزی با این شماره و تاریخ تولد در این مدرسه پیدا نشد.",
  invalid_token: "این پیوند معتبر نیست یا منقضی شده است.",
  ai_disabled: "دستیار هوشمند برای این سازمان خاموش است.",
  ai_unavailable: "دستیار هوشمند اکنون در دسترس نیست. کمی بعد دوباره امتحان کنید.",
  ai_provider_failed: "دستیار هوشمند پاسخ نداد. کمی بعد دوباره امتحان کنید.",
  ai_rate_limited: "پرسش‌ها پشت سر هم زیاد بود. یک دقیقه صبر کنید و دوباره بپرسید.",
  ai_daily_limit: "سهم امروز شما از دستیار هوشمند تمام شده است و فردا دوباره باز می‌شود.",
  review_not_due: "هنوز زمان مرور این سرفصل نرسیده است.",
  prerequisite_cycle: "با این پیش‌نیازها یک دور بسته ساخته می‌شود؛ یکی را بردارید.",
  ai_budget_exhausted: "بودجه ماهانه هوش مصنوعی سازمان تمام شده است. با مدیر مدرسه تماس بگیرید.",
  ai_tutor_disabled: "معلم هوشمند برای این سازمان خاموش است.",
  ai_tutor_not_for_role: "معلم هوشمند برای دانش‌آموزانِ ثبت‌نام‌شده در یک کلاس و معلمانی است که کلاسی دارند.",
  ai_consent_required: "برای استفاده از معلم هوشمند، رضایت ولی شما لازم است.",
  ai_exam_in_progress: "تا پایان آزمونی که شروع کرده‌اید، معلم هوشمند بسته است.",
  billing_off: "پرداخت و اشتراک روی این سامانه فعال نیست.",
  billing_unavailable: "درگاه پرداخت موقتاً در دسترس نیست. کمی بعد دوباره امتحان کنید.",
  plan_unavailable: "این پلن در دسترس نیست.",
  plan_limit_reached: "به سقف پلن فعلی رسیده‌اید. برای ادامه، پلن را ارتقا دهید.",
  plan_feature_unavailable: "این قابلیت در پلن فعلی سازمان نیست.",
  subscription_inactive: "اشتراک سازمان معلق است؛ تا پرداخت صورت‌حساب باز فقط امکان مشاهده دارید.",
  usage_exceeds_plan: "مصرف فعلی از سقف پلن انتخابی بیشتر است؛ ابتدا مصرف را کم کنید.",
  invoice_not_open: "این صورت‌حساب باز نیست.",
  refund_not_supported: "این درگاه بازپرداخت خودکار ندارد؛ بازپرداخت را دستی ثبت کنید.",
  provider_unavailable: "این روش پرداخت روی سرور پیکربندی نشده است.",
  payment_gateway_error: "درگاه پرداخت پاسخ معتبری نداد. کمی بعد دوباره امتحان کنید.",
  duplicate_payment: "پرداختی با این شماره پیگیری قبلاً ثبت شده است.",
  amount_mismatch: "مبلغ پرداخت با صورت‌حساب نمی‌خواند.",
  currency_mismatch: "واحد پول با صورت‌حساب یکی نیست.",
  manual_has_no_checkout: "پرداخت دستی از طریق کارت به کارت یا حواله ثبت می‌شود، نه درگاه.",
  internal_error: "خطای غیرمنتظره‌ای رخ داد. کد پیگیری را به پشتیبانی بدهید.",
}, {
  unauthorized: "The email or password is not correct.",
  too_many_attempts: "Too many failed attempts. Try again in a few minutes.",
  service_unavailable: "The service is temporarily unavailable. Try again shortly.",
  forbidden: "You are not allowed to do this.",
  not_found: "The requested item was not found.",
  conflict: "This identifier is already registered.",
  schedule_conflict: "This period overlaps another period of the same schedule.",
  content_in_use: "Learners have progress on this item; archive it instead of deleting it.",
  unsupported_file_type: "This file type is not accepted for this kind of content.",
  brand_color_low_contrast: "This color is too light for readable text on it; pick a darker one.",
  student_not_in_school: "This person is not an active student of this school.",
  transfer_pending: "This student already has a transfer waiting for an answer.",
  transfer_decided: "This request was already answered.",
  deadline_passed: "The time for sending this work has passed.",
  already_graded: "This work is graded and can no longer change.",
  assignment_closed: "This assignment is closed.",
  assignment_in_progress: "Work was already sent for this assignment; close it instead of deleting it. Groups can no longer change.",
  grades_exist: "This assignment is graded; its maximum score and rubric can no longer change.",
  rubric_in_use: "Work uses this rubric; make a new rubric to change its criteria.",
  not_in_group: "You are not in a group for this work yet. Contact your teacher.",
  content_too_large: "The file is larger than the upload limit.",
  storage_unavailable: "File storage is not available. Contact your system administrator.",
  download_not_allowed: "This item cannot be kept for offline use.",
  download_failed: "The file could not be downloaded.",
  download_incomplete:
    "The file did not arrive complete, so it was not kept. If you use a download manager (such as IDM), turn it off for this site and try again.",
  bank_in_use: "This bank has questions; archive it instead of deleting it.",
  exam_published: "This exam is published; its questions and timing can no longer change, and its end can only move later.",
  exam_in_progress: "Students have started this exam; close it instead of deleting it.",
  live_unavailable: "The live class service is not configured on the server or is unavailable.",
  live_removed: "Your teacher removed you from this class.",
  live_not_started: "The class has not started yet.",
  live_too_early: "It is not time to join this class yet.",
  live_session_closed: "This class has ended or was cancelled.",
  live_session_not_cancellable: "A class that has started or ended cannot be cancelled.",
  live_chat_disabled: "Chat is closed in this class.",
  live_private_chat_disabled: "The teacher has turned private messages off in this class.",
  live_private_students: "Students can write privately only to the teacher and class staff.",
  live_files_disabled: "The teacher has not allowed students to share files yet.",
  live_guests_disabled: "Guests are not allowed in this class.",
  live_guest_not_admitted: "A teacher has not admitted you yet.",
  live_guest_closed: "This guest was refused or removed.",
  ai_media_unavailable: "This photo or voice feature isn't set up for you on the server.",
  ai_media_failed: "The photo or voice engine didn't answer; try again.",
  breakouts_open: "Breakout rooms are still open; close them first.",
  poll_closed: "This poll is closed.",
  poll_not_draft: "This poll was already opened.",
  recording_not_ready: "The class cannot be recorded yet; check the recording conditions.",
  recording_running: "This class is already being recorded.",
  not_enough_questions: "The bank does not have enough questions that match.",
  attempt_limit: "You have used all the attempts allowed for this exam.",
  exam_not_open: "This exam is not open now.",
  attempt_closed: "Time is up for this exam; answers can no longer change.",
  attempt_in_progress: "This attempt is still in progress; grade it after it ends.",
  validation_error: "The information entered is not valid.",
  csrf_check_failed: "The request was not valid. Reload the page.",
  invalid_code: "The verification code is wrong or has already been used.",
  invalid_password_or_code: "The password or verification code is wrong, or the code has already been used.",
  mfa_required: "This action needs two-step sign-in. Turn on two-step verification first, then sign in again.",
  not_configured: "This feature is not configured on the server. Contact your system administrator.",
  invalid_password: "The current password is not correct.",
  password_unchanged: "The new password must differ from the current one.",
  cannot_erase_self: "You cannot erase your own account here.",
  cannot_erase_owner: "The organization owner cannot be erased; transfer the ownership first.",
  confirm_email_mismatch: "The email address typed does not match this person's email.",
  erasure_pending: "An erasure for this person is already waiting to run.",
  erasure_finished: "This erasure has already run or been cancelled.",
  reset_link_invalid: "This link is no longer valid; it may have been used or expired. Ask for a new one.",
  password_reset_unavailable: "Password reset by email is not set up on this server; contact your school admin.",
  password_change_required: "Change your temporary password first.",
  file_too_large: "The file is larger than 2 MB.",
  not_xlsx: "Only Excel files (.xlsx) are accepted.",
  credentials_gone: "The temporary passwords were already downloaded or their 24-hour window has passed.",
  policy_outdated: "The consent text has been updated. Reload the page and read the new text.",
  network_error: "Could not reach the server. Check your internet connection.",
  too_many_requests: "Too many requests. Try again a little later.",
  too_many_open_reports: "You have many open reports at this school; the school will answer them first.",
  report_closed: "This report is already closed.",
  no_match: "No student of this school has that number and date of birth.",
  invalid_token: "This link is not valid or has expired.",
  ai_disabled: "The AI assistant is turned off for this organization.",
  ai_unavailable: "The AI assistant isn't available right now. Try again shortly.",
  ai_provider_failed: "The AI assistant didn't answer. Try again shortly.",
  ai_rate_limited: "Too many questions in a row. Wait a minute and ask again.",
  ai_daily_limit: "Your AI allowance for today is used up; it renews tomorrow.",
  review_not_due: "This unit is not due for review yet.",
  prerequisite_cycle: "These prerequisites would make a loop; remove one.",
  ai_budget_exhausted: "The organization's monthly AI budget is used up. Contact your school admin.",
  ai_tutor_disabled: "The AI tutor is turned off for this organization.",
  ai_tutor_not_for_role: "The AI tutor is for students enrolled in a class and for teachers with a class.",
  ai_consent_required: "A guardian's consent is needed before you use the AI tutor.",
  ai_exam_in_progress: "The AI tutor is closed until the exam you started ends.",
  billing_off: "Plans and billing are not turned on for this platform.",
  billing_unavailable: "The payment gateway is unavailable right now. Try again shortly.",
  plan_unavailable: "This plan is not available.",
  plan_limit_reached: "You have reached a limit of your current plan. Upgrade to continue.",
  plan_feature_unavailable: "This feature is not in your organization's plan.",
  subscription_inactive: "Your organization's subscription is suspended; you can only read until the open invoice is paid.",
  usage_exceeds_plan: "Current usage is above that plan's limits; reduce it first.",
  invoice_not_open: "This invoice is not open.",
  refund_not_supported: "This gateway has no automatic refunds; record the refund by hand.",
  provider_unavailable: "This payment method is not configured on the server.",
  payment_gateway_error: "The payment gateway did not answer properly. Try again shortly.",
  duplicate_payment: "A payment with this bank reference is already recorded.",
  amount_mismatch: "The payment amount does not match the invoice.",
  currency_mismatch: "The currency does not match the invoice.",
  manual_has_no_checkout: "Manual payments are recorded from a bank transfer, not a gateway.",
  internal_error: "An unexpected error occurred. Give the reference code to support.",
});

export function messageFor(code: string): string {
  return byCode[code] ?? byCode.internal_error!;
}

export const roleLabels = localized({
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
}, {
  platform_super_admin: "Platform super admin",
  organization_owner: "Organization owner",
  organization_admin: "Organization admin",
  school_admin: "School admin",
  principal: "Principal",
  academic_deputy: "Academic deputy",
  regional_admin: "Regional admin",
  teacher: "Teacher",
  student: "Student",
  parent_guardian: "Parent / guardian",
  counselor: "Counselor",
  content_manager: "Content manager",
  auditor: "Auditor",
  support_agent: "Support agent",
});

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

export const regionKindLabels = localized({
  province: "استان",
  region: "منطقه",
  district: "ناحیه",
}, {
  province: "Province",
  region: "Region",
  district: "District",
});

/** The kind a region's parent must be (mirrors the API rule). */
export const regionParentKind: Record<string, string | null> = {
  province: null,
  region: "province",
  district: "region",
};

export const yearStatusLabels = localized({
  planned: "برنامه‌ریزی‌شده",
  active: "فعال",
  archived: "بایگانی",
}, {
  planned: "Planned",
  active: "Active",
  archived: "Archived",
});

export const enrollmentStatusLabels = localized({
  active: "حاضر در کلاس",
  transferred: "منتقل‌شده",
  withdrawn: "خارج‌شده",
}, {
  active: "In class",
  transferred: "Transferred",
  withdrawn: "Withdrawn",
});

export const relationshipLabels = localized({
  mother: "مادر",
  father: "پدر",
  legal_guardian: "سرپرست قانونی",
  other: "سایر",
}, {
  mother: "Mother",
  father: "Father",
  legal_guardian: "Legal guardian",
  other: "Other",
});

export const relationStatusLabels = localized({
  pending: "در انتظار تأیید",
  active: "تأییدشده",
  revoked: "لغوشده",
}, {
  pending: "Awaiting verification",
  active: "Verified",
  revoked: "Revoked",
});

export const verificationMethodLabels = localized({
  in_person_documents: "بررسی حضوری مدارک",
  school_records: "سوابق پرونده مدرسه",
  official_letter: "نامه رسمی",
}, {
  in_person_documents: "Documents checked in person",
  school_records: "School records",
  official_letter: "Official letter",
});

/** What each consent covers, shown to the guardian before deciding (policy 2026-12-1). */
export const consentTexts = localized({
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
}, {
  data_processing: {
    title: "Processing of educational data",
    body: "Recording and keeping the child's educational data (class, attendance, grades and assignments) in the school system, only to provide educational services.",
  },
  class_recording: {
    title: "Online class recording",
    body: "Recording audio and video of online classes the child attends, for review by students of the same class. Without this consent your child is not recorded.",
  },
  ai_tutoring: {
    title: "AI learning assistant",
    body: "The child's use of the AI learning assistant. The child's identifying data is not sent to an external provider.",
  },
  media_publication: {
    title: "Publishing images within the school",
    body: "Publishing photos or videos of school activities in which the child appears, only inside the school's own space.",
  },
});

export const consentStateLabels = localized({
  granted: "رضایت داده شده",
  withdrawn: "رضایت داده نشده",
  none: "هنوز تصمیمی ثبت نشده",
}, {
  granted: "Consent given",
  withdrawn: "Consent not given",
  none: "No decision yet",
});

export const importStatusLabels = localized({
  validating: "در حال بررسی",
  validated: "آماده ثبت",
  invalid: "نامعتبر",
  committing: "در حال ثبت",
  committed: "ثبت شد",
  failed: "خطا در پردازش",
}, {
  validating: "Checking",
  validated: "Ready to commit",
  invalid: "Invalid",
  committing: "Committing",
  committed: "Committed",
  failed: "Processing failed",
});

export const importKindLabels = localized({
  students: "دانش‌آموزان",
  teachers: "معلمان",
  school_setup: "اطلاعات کامل مدرسه (همه برگه‌ها)",
}, {
  students: "Students",
  teachers: "Teachers",
  school_setup: "All school data (every sheet)",
});

/** Sheets of the school setup workbook, as named in the Excel file (D-112). */
export const setupSheetLabels = localized({
  years: "سال‌های تحصیلی",
  grades: "پایه‌ها",
  fields: "رشته‌ها",
  subjects: "درس‌ها",
  classes: "کلاس‌ها",
  courses: "دوره‌ها",
  teachers: "معلمان",
  students: "دانش‌آموزان",
  guardians: "اولیا",
  assignments: "تخصیص معلم",
  timetable: "برنامه هفتگی",
  holidays: "تعطیلات",
}, {
  years: "Academic years",
  grades: "Grade levels",
  fields: "Fields",
  subjects: "Subjects",
  classes: "Classes",
  courses: "Courses",
  teachers: "Teachers",
  students: "Students",
  guardians: "Guardians",
  assignments: "Teacher assignments",
  timetable: "Weekly timetable",
  holidays: "Holidays",
});

/** Row results of a school setup workbook: what the row will do, then what it did. */
export const setupRowStatusLabels = localized({
  valid: "ثبت می‌شود",
  invalid: "خطا",
  skipped: "موجود است (بدون تغییر)",
  created: "ثبت شد",
  linked: "به حساب موجود وصل شد",
}, {
  valid: "Will be added",
  invalid: "Error",
  skipped: "Already exists (unchanged)",
  created: "Added",
  linked: "Linked to existing account",
});

export const importRowStatusLabels = localized({
  valid: "معتبر",
  invalid: "نامعتبر",
  skipped: "نادیده (عضو است)",
  created: "حساب جدید",
  linked: "وصل به حساب موجود",
}, {
  valid: "Valid",
  invalid: "Invalid",
  skipped: "Skipped (already a member)",
  created: "New account",
  linked: "Linked to existing account",
});

/** Row issues and whole-file errors reported by the import validation. */
export const importIssueLabels = localized({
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
  no_known_sheets: "هیچ برگه‌ای با نام‌های قالب پیدا نشد؛ از «دریافت قالب» استفاده کنید",
  not_allowed: "اجازه ورود این نوع اطلاعات را ندارید",
  missing_column: "ستون اجباری در این برگه نیست",
  required: "خالی است",
  too_long: "بیش از حد طولانی است",
  date_invalid: "تاریخ شمسی معتبر نیست (مثل ۱۴۰۵/۰۷/۰۱)",
  date_order: "تاریخ پایان باید بعد از تاریخ شروع باشد",
  time_invalid: "ساعت معتبر نیست (مثل ۰۷:۳۰)",
  time_order: "ساعت پایان باید بعد از ساعت شروع باشد",
  weekday_invalid: "روز هفته معتبر نیست (شنبه تا جمعه)",
  yes_no: "فقط «بله» یا «خیر»",
  level_invalid: "شماره پایه باید ۱ تا ۱۲ باشد",
  capacity_invalid: "ظرفیت باید عددی از ۱ تا ۲۰۰ باشد",
  code_invalid: "کد فقط حروف کوچک انگلیسی، عدد و خط تیره (مثل math-7)",
  year_unknown: "این سال تحصیلی نه در فایل است نه در برنامه",
  grade_unknown: "این پایه نه در فایل است نه در برنامه",
  field_unknown: "این رشته نه در فایل است نه در برنامه",
  subject_unknown: "این درس نه در فایل است نه در برنامه",
  subject_ambiguous: "چند درس با این نام هست؛ کد درس را بنویسید",
  subject_other_grade: "این درس برای پایه دیگری است",
  class_unknown: "این کلاس نه در فایل است نه در برنامه",
  class_ambiguous: "کلاس هم‌نام در چند سال تحصیلی هست؛ سال تحصیلی را بنویسید",
  class_full: "ظرفیت کلاس پر است",
  enrolled_elsewhere: "دانش‌آموز در این سال در کلاس دیگری ثبت‌نام است",
  already_enrolled: "قبلاً در همین کلاس ثبت‌نام است",
  teacher_unknown: "معلمی با این ایمیل در این مدرسه نیست",
  student_unknown: "دانش‌آموزی با این ایمیل در این مدرسه نیست",
  relationship_invalid: "نسبت باید پدر، مادر، سرپرست قانونی یا سایر باشد",
  relation_exists: "این ولی از قبل به این دانش‌آموز وصل است",
  self_guardian: "ولی و دانش‌آموز یک نفرند",
  holiday_kind_invalid: "نوع باید «رسمی» یا «مدرسه» باشد",
  membership_suspended: "نقش این شخص در مدرسه معلق است",
  schedule_conflict: "با زنگ دیگری از همان کلاس، معلم یا مکان هم‌زمان است",
  schedule_archived: "این برنامه بایگانی شده است",
  schedule_created: "برنامه هفتگی تازه (پیش‌نویس) ساخته می‌شود",
  assignment_created: "تخصیص معلم به درس هم ساخته می‌شود",
  activates_year: "این سال فعال و سال فعال قبلی بایگانی می‌شود",
  exists: "از قبل وجود دارد",
  plan_limit: "از سقف پلن اشتراک بیشتر می‌شود",
  archived: "سال یا کلاس بایگانی شده است",
  invalid_value: "مقدار معتبر نیست",
  rejected: "برنامه این ردیف را نپذیرفت",
  not_imported: "ثبت نشد",
}, {
  name_required: "Name is empty",
  name_too_long: "Name is longer than 200 characters",
  email_required: "Email is empty",
  email_invalid: "Email is not valid",
  email_duplicate_in_file: "This email appears twice in the file",
  phone_invalid: "Mobile number is not valid",
  phone_duplicate_in_file: "This number appears twice in the file",
  phone_taken: "This number belongs to another account",
  account_disabled: "The account for this email is disabled",
  already_member: "Already a member with this role",
  existing_account: "Account exists; only the role is added",
  not_xlsx: "Not a valid Excel (.xlsx) file",
  file_too_large: "The file is too large",
  missing_columns: "The \"Full name\" and \"Email\" columns were not found",
  empty_file: "The file has no rows",
  too_many_rows: "More than 2,000 rows; split the file",
  no_valid_rows: "No valid rows",
  processing_failed: "Processing stopped with an error; upload again",
  no_known_sheets: "No sheet has a template name; use \"Download template\"",
  not_allowed: "You may not import this kind of data",
  missing_column: "A required column is missing in this sheet",
  required: "is empty",
  too_long: "is too long",
  date_invalid: "Not a valid Jalali date (e.g. 1405/07/01)",
  date_order: "The end date must be after the start date",
  time_invalid: "Not a valid time (e.g. 07:30)",
  time_order: "The end time must be after the start time",
  weekday_invalid: "Not a weekday (Saturday to Friday)",
  yes_no: "Only \"yes\" or \"no\"",
  level_invalid: "Grade number must be 1 to 12",
  capacity_invalid: "Capacity must be a number from 1 to 200",
  code_invalid: "Codes use lowercase English letters, digits and dashes (e.g. math-7)",
  year_unknown: "This academic year is neither in the file nor in the platform",
  grade_unknown: "This grade level is neither in the file nor in the platform",
  field_unknown: "This field is neither in the file nor in the platform",
  subject_unknown: "This subject is neither in the file nor in the platform",
  subject_ambiguous: "Several subjects have this name; use the subject code",
  subject_other_grade: "This subject belongs to another grade",
  class_unknown: "This class is neither in the file nor in the platform",
  class_ambiguous: "Classes with this name exist in several years; give the academic year",
  class_full: "The class is full",
  enrolled_elsewhere: "The student is in another class this year",
  already_enrolled: "Already enrolled in this class",
  teacher_unknown: "No teacher with this email at this school",
  student_unknown: "No student with this email at this school",
  relationship_invalid: "Relationship must be father, mother, legal guardian or other",
  relation_exists: "This guardian is already linked to this student",
  self_guardian: "Guardian and student are the same person",
  holiday_kind_invalid: "Kind must be official or school",
  membership_suspended: "This person's role at the school is suspended",
  schedule_conflict: "Overlaps another period of the same class, teacher or room",
  schedule_archived: "This timetable is archived",
  schedule_created: "A new timetable (draft) is created",
  assignment_created: "The teacher assignment is created too",
  activates_year: "This year becomes active; the previous active year is archived",
  exists: "Already exists",
  plan_limit: "Goes past the subscription plan's limit",
  archived: "The year or class is archived",
  invalid_value: "Not a valid value",
  rejected: "The platform refused this row",
  not_imported: "Not imported",
});

/** "code:column" issues name the column: "Not a valid Jalali date (column «Start date»)". */
export function importIssueText(issue: string): string {
  const [code = issue, column] = issue.split(/:(.*)/s);
  const label = importIssueLabels[code] ?? code;
  if (!column) return label;
  return code === "missing_column" ? `${label}: «${column}»` : `«${column}»: ${label}`;
}

/** Iranian week order: index 0 = Saturday. */
export const weekdayLabels = localized(
  { "0": "شنبه", "1": "یکشنبه", "2": "دوشنبه", "3": "سه‌شنبه", "4": "چهارشنبه", "5": "پنجشنبه", "6": "جمعه" },
  { "0": "Saturday", "1": "Sunday", "2": "Monday", "3": "Tuesday", "4": "Wednesday", "5": "Thursday", "6": "Friday" },
);

export const scheduleStatusLabels = localized(
  { draft: "پیش‌نویس", active: "فعال", archived: "بایگانی" },
  { draft: "Draft", active: "Active", archived: "Archived" },
);

export const conflictKindLabels = localized(
  { classroom: "همان کلاس", teacher: "همان معلم", room: "همان مکان" },
  { classroom: "same class", teacher: "same teacher", room: "same room" },
);

export const holidayKindLabels = localized(
  { official: "رسمی", school: "مدرسه" },
  { official: "Official", school: "School" },
);

export const contentKindLabels = localized(
  { video: "ویدئو", audio: "صوت", pdf: "PDF", slide: "اسلاید", handout: "جزوه", image: "تصویر", lesson: "درسنامه" },
  { video: "Video", audio: "Audio", pdf: "PDF", slide: "Slides", handout: "Handout", image: "Image", lesson: "Lesson" },
);

export const contentStatusLabels = localized(
  { draft: "پیش‌نویس", published: "منتشرشده", archived: "بایگانی" },
  { draft: "Draft", published: "Published", archived: "Archived" },
);

export const workStatusLabels = localized(
  { not_submitted: "ارسال نشده", submitted: "ارسال شده", returned: "برگشت برای اصلاح", graded: "نمره داده شده" },
  { not_submitted: "Not sent", submitted: "Sent", returned: "Returned for correction", graded: "Graded" },
);

export const assignmentStatusLabels = localized(
  { draft: "پیش‌نویس", published: "منتشرشده", closed: "بسته" },
  { draft: "Draft", published: "Published", closed: "Closed" },
);

export const questionKindLabels = localized(
  {
    single_choice: "چهارگزینه‌ای",
    multi_choice: "چندپاسخی",
    essay: "تشریحی",
    fill_blank: "جای خالی",
    true_false: "درست/نادرست",
    matching: "جورکردنی",
    short_answer: "پاسخ کوتاه",
    image: "تصویری",
  },
  {
    single_choice: "Multiple choice",
    multi_choice: "Multiple answer",
    essay: "Essay",
    fill_blank: "Fill in the blank",
    true_false: "True/false",
    matching: "Matching",
    short_answer: "Short answer",
    image: "Image question",
  },
);

export const difficultyLabels = localized(
  { easy: "آسان", medium: "متوسط", hard: "دشوار" },
  { easy: "Easy", medium: "Medium", hard: "Hard" },
);

export const examStatusLabels = localized(
  { draft: "پیش‌نویس", published: "منتشرشده", closed: "بسته" },
  { draft: "Draft", published: "Published", closed: "Closed" },
);

export const attemptStatusLabels = localized(
  { in_progress: "در حال پاسخ", submitted: "پایان‌یافته، منتظر تصحیح", graded: "تصحیح‌شده" },
  { in_progress: "In progress", submitted: "Finished, awaiting grading", graded: "Graded" },
);

export const resultsPolicyLabels = localized(
  { after_submit: "بلافاصله پس از پایان هر دانش‌آموز", after_close: "پس از بسته شدن آزمون", manual: "وقتی معلم اعلام کند" },
  { after_submit: "As soon as each student finishes", after_close: "After the exam closes", manual: "When the teacher releases them" },
);

export const examStateLabels = localized(
  { upcoming: "هنوز شروع نشده", open: "باز", closed: "پایان‌یافته" },
  { upcoming: "Not open yet", open: "Open", closed: "Over" },
);

export const liveStatusLabels = localized(
  { scheduled: "برنامه‌ریزی‌شده", live: "در حال برگزاری", ended: "پایان‌یافته", cancelled: "لغوشده" },
  { scheduled: "Scheduled", live: "Live", ended: "Ended", cancelled: "Cancelled" },
);

export const liveRoleLabels = localized(
  { host: "معلم", moderator: "دستیار", student: "دانش‌آموز" },
  { host: "Teacher", moderator: "Moderator", student: "Student" },
);

export const liveQualityLabels = localized(
  { excellent: "عالی", good: "خوب", poor: "ضعیف", lost: "قطع" },
  { excellent: "Excellent", good: "Good", poor: "Poor", lost: "Lost" },
);

export const attendanceStatusLabels = localized(
  { present: "حاضر", absent: "غایب", removed: "اخراج‌شده" },
  { present: "Present", absent: "Absent", removed: "Removed" },
);

export const recordingStatusLabels = localized(
  { starting: "در حال شروع", active: "در حال ضبط", ending: "در حال پایان", complete: "کامل", failed: "ناموفق", deleted: "حذف‌شده" },
  { starting: "Starting", active: "Recording", ending: "Stopping", complete: "Complete", failed: "Failed", deleted: "Deleted" },
);

/** Why recording cannot start yet (RecordingReadiness.reasons). */
export const recordingReasonLabels = localized(
  {
    disabled: "ضبط کلاس روی این سرور غیرفعال است.",
    storage: "فضای ذخیره فایل پیکربندی نشده است.",
    provider: "سرویس کلاس زنده در دسترس نیست.",
    not_allowed: "ضبط برای این کلاس مجاز نشده است.",
    not_live: "کلاس هنوز در حال برگزاری نیست.",
    host_consent: "معلم هنوز با ضبط موافقت نکرده است.",
    student_consent: "برای همه دانش‌آموزان رضایت ضبط ثبت نشده است.",
  },
  {
    disabled: "Recording is turned off on this server.",
    storage: "File storage is not configured.",
    provider: "The live class service is unavailable.",
    not_allowed: "Recording is not allowed for this class.",
    not_live: "The class is not live yet.",
    host_consent: "The teacher has not agreed to recording yet.",
    student_consent: "Consent to recording is missing for some students.",
  },
);

// --- Phase 8: notifications, attendance and the guardian portal ----------------------------

export const categoryLabels = localized(
  {
    assignment_new: "تکلیف جدید",
    assignment_due_soon: "نزدیک‌شدن مهلت تکلیف",
    grade_recorded: "ثبت نمره",
    attendance_absent: "غیبت",
    attendance_late: "تأخیر",
    exam_new: "آزمون جدید",
    exam_results: "نتیجه آزمون",
    live_new: "کلاس زنده جدید",
    live_changed: "تغییر کلاس زنده",
    message: "پیام مدرسه و معلم",
    conversation: "پاسخ در گفتگو با مدرسه",
    academic_alert: "هشدار آموزشی",
    weekly_report: "گزارش هفتگی",
    guardian_link: "درخواست اتصال به فرزند",
    review_due: "یادآوری مرور درس‌ها",
  },
  {
    assignment_new: "New assignment",
    assignment_due_soon: "Assignment due soon",
    grade_recorded: "Grade recorded",
    attendance_absent: "Absence",
    attendance_late: "Late arrival",
    exam_new: "New exam",
    exam_results: "Exam results",
    live_new: "New live class",
    live_changed: "Live class changed",
    message: "Messages from school and teachers",
    conversation: "Replies in school conversations",
    academic_alert: "Academic alert",
    weekly_report: "Weekly report",
    guardian_link: "Child link request",
    review_due: "Review reminders",
  },
);

export const channelLabels = localized(
  { in_app: "داخل برنامه", push: "اعلان مرورگر", email: "ایمیل", sms: "پیامک" },
  { in_app: "In the app", push: "Browser push", email: "Email", sms: "SMS" },
);

export const deliveryStatusLabels = localized(
  { queued: "در صف", sending: "در حال ارسال", sent: "ارسال‌شده", failed: "ناموفق", skipped: "ارسال نشد" },
  { queued: "Queued", sending: "Sending", sent: "Sent", failed: "Failed", skipped: "Not sent" },
);

export const markStatusLabels = localized(
  { present: "حاضر", absent: "غایب", late: "تأخیر", excused: "غیبت موجه" },
  { present: "Present", absent: "Absent", late: "Late", excused: "Excused" },
);

export const audienceLabels = localized(
  { school: "کل مدرسه", grade_level: "یک پایه", classroom: "یک کلاس", teacher_assignment: "یک کلاس و درس من" },
  { school: "Whole school", grade_level: "A grade level", classroom: "A class", teacher_assignment: "One of my classes" },
);

export const broadcastStatusLabels = localized(
  { scheduled: "زمان‌بندی‌شده", sent: "ارسال‌شده", cancelled: "لغوشده" },
  { scheduled: "Scheduled", sent: "Sent", cancelled: "Cancelled" },
);

export const linkStatusLabels = localized(
  { pending: "در انتظار بررسی", approved: "تأییدشده", rejected: "ردشده", withdrawn: "پس‌گرفته‌شده" },
  { pending: "Awaiting review", approved: "Approved", rejected: "Rejected", withdrawn: "Withdrawn" },
);

// --- Phase 10: adaptive learning -----------------------------------------------------------

export const unitStatusLabels = localized(
  {
    not_started: "شروع نشده",
    insufficient_data: "داده کافی نیست",
    learning: "در حال یادگیری",
    developing: "رو به پیشرفت",
    mastered: "مسلط",
  },
  {
    not_started: "Not started",
    insufficient_data: "Not enough evidence",
    learning: "Learning",
    developing: "Developing",
    mastered: "Mastered",
  },
);

export const recKindLabels = localized(
  {
    teacher: "پیشنهاد معلم",
    prerequisite: "مرور پیش‌نیاز",
    remedial: "تمرین جبرانی",
    review: "مرور",
    practice: "تمرین بیشتر",
    next_content: "گام بعدی",
  },
  {
    teacher: "From your teacher",
    prerequisite: "Revisit a prerequisite",
    remedial: "Catch-up practice",
    review: "Review",
    practice: "More practice",
    next_content: "Next step",
  },
);

export const recReasonLabels = localized(
  {
    prerequisite_gap: "این سرفصل پایه سرفصل بعدی است و هنوز جا نیفتاده.",
    low_mastery: "نتیجه کارهای این سرفصل هنوز پایین است.",
    almost_mastered: "تقریباً مسلط شده‌اید؛ کمی تمرین دیگر کافی است.",
    review_due: "زمان مرور این سرفصل رسیده است.",
    start_course: "نقطه شروع این درس.",
    next_in_course: "پیش‌نیازهای این سرفصل آماده است.",
    teacher: "معلم این را پیشنهاد کرده است.",
  },
  {
    prerequisite_gap: "This unit underpins the next one and is not settled yet.",
    low_mastery: "Work on this unit is still scoring low.",
    almost_mastered: "Almost there; a little more practice will do.",
    review_due: "This unit is due for review.",
    start_course: "Where this course starts.",
    next_in_course: "Its prerequisites are in place.",
    teacher: "Your teacher suggested this.",
  },
);

export const recStatusLabels = localized(
  { open: "باز", done: "انجام‌شده", dismissed: "کنار گذاشته شد", overridden: "جایگزین شد", expired: "منقضی" },
  { open: "Open", done: "Done", dismissed: "Set aside", overridden: "Replaced", expired: "Expired" },
);

export const levelLabels = localized(
  { insufficient_data: "داده کافی نیست", none: "نیازی دیده نمی‌شود", watch: "زیر نظر", support: "نیاز به حمایت" },
  { insufficient_data: "Not enough evidence", none: "No need seen", watch: "Keep an eye on", support: "Needs support" },
);

export const levelReasonLabels = localized(
  { low_mastery_units: "سرفصل‌های با تسلط پایین", declining: "افت نسبت به قبل", low_attendance: "حضور کم در ۳۰ روز اخیر" },
  { low_mastery_units: "Units with low mastery", declining: "Lower than before", low_attendance: "Low attendance, 30 days" },
);

export const ratingLabels = localized(
  { again: "یادم نبود", hard: "سخت بود", good: "خوب بود", easy: "آسان بود" },
  { again: "Forgot", hard: "Hard", good: "Good", easy: "Easy" },
);

export const difficultyWordLabels = localized(
  { easy: "سطح آسان", medium: "سطح متوسط", hard: "سطح سخت" },
  { easy: "Easy level", medium: "Medium level", hard: "Hard level" },
);

export const classSuggestionLabels = localized(
  { reteach: "تدریس دوباره برای کل کلاس", group_practice: "تمرین گروهی برای چند نفر" },
  { reteach: "Reteach to the whole class", group_practice: "Group practice for a few" },
);

export const trendLabels = localized(
  { improving: "رو به بهبود", steady: "پایدار", declining: "کمی افت کرده", unknown: "هنوز کار کافی برای قضاوت نیست" },
  { improving: "Improving", steady: "Steady", declining: "A little lower lately", unknown: "Not enough work yet to tell" },
);

export const childSuggestionLabels = localized(
  {
    review_due: "چند سرفصل آماده مرور است؛ ده دقیقه مرور در خانه کمک می‌کند.",
    practice: "تمرین بیشتر در سرفصل‌های «نیازمند تمرین» مفید است.",
    teacher_suggestion: "معلم برای فرزندتان تمرینی پیشنهاد کرده است.",
    attendance: "حضور منظم در کلاس به پیشرفت کمک می‌کند.",
    talk_to_teacher: "معلم پیشنهاد می‌کند درباره پیشرفت فرزندتان گفتگو کنید.",
  },
  {
    review_due: "A few units are ready for review; ten minutes at home helps.",
    practice: "More practice on the units marked for practice will help.",
    teacher_suggestion: "The teacher has suggested some practice for your child.",
    attendance: "Coming to class regularly helps progress.",
    talk_to_teacher: "The teacher suggests a conversation about your child's progress.",
  },
);
