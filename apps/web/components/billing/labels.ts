import type { FeatureKey, LimitKey, Plan, PublicPlan, SubscriptionStatus } from "@/lib/billing";
import { formatMoney } from "@/lib/billing";
import { toPersianDigits } from "@/lib/date";
import { localized, tr } from "@/lib/i18n";

export const limitLabels = localized<LimitKey>(
  {
    students: "دانش‌آموز فعال",
    teachers: "معلم فعال",
    schools: "مدرسه",
    classrooms: "کلاس",
    exams: "آزمون",
    storage_mb: "فضای فایل (مگابایت)",
    ai_tokens_monthly: "توکن هوش مصنوعی در ماه",
    live_sessions_monthly: "کلاس زنده در ماه",
    data_retention_days: "نگهداری ضبط‌ها و سوابق هوش مصنوعی (روز)",
  },
  {
    students: "Active students",
    teachers: "Active teachers",
    schools: "Schools",
    classrooms: "Classes",
    exams: "Exams",
    storage_mb: "File storage (MB)",
    ai_tokens_monthly: "AI tokens a month",
    live_sessions_monthly: "Live classes a month",
    data_retention_days: "Recordings and AI history kept (days)",
  },
);

export const featureLabels = localized<FeatureKey>(
  {
    live_classroom: "کلاس زنده",
    live_recording: "ضبط کلاس زنده",
    ai_assistant: "معلم هوشمند و دستیار معلم",
    advanced_reports: "گزارش‌های پیشرفته و تحلیل یادگیری",
    parent_portal: "پنل والدین",
  },
  {
    live_classroom: "Live classes",
    live_recording: "Live class recording",
    ai_assistant: "AI tutor and teacher assistant",
    advanced_reports: "Advanced reports and learning insights",
    parent_portal: "Guardian portal",
  },
);

export const subscriptionStatusLabels = localized<SubscriptionStatus>(
  { trialing: "دوره آزمایشی", active: "فعال", past_due: "سررسید گذشته", suspended: "معلق", canceled: "لغوشده" },
  { trialing: "Trial", active: "Active", past_due: "Past due", suspended: "Suspended", canceled: "Canceled" },
);

export const invoiceStatusLabels = localized(
  { open: "پرداخت‌نشده", paid: "پرداخت‌شده", void: "باطل" },
  { open: "Unpaid", paid: "Paid", void: "Void" },
);

export const paymentStatusLabels = localized(
  { pending: "در انتظار", succeeded: "موفق", failed: "ناموفق", canceled: "لغوشده" },
  { pending: "Pending", succeeded: "Succeeded", failed: "Failed", canceled: "Canceled" },
);

export const providerLabels = localized(
  { stripe: "کارت بین‌المللی (Stripe)", zarinpal: "درگاه زرین‌پال", manual: "حواله بانکی" },
  { stripe: "Card (Stripe)", zarinpal: "Zarinpal", manual: "Bank transfer" },
);

export const leadStatusLabels = localized(
  { new: "جدید", contacted: "پیگیری‌شده", approved: "تأییدشده", rejected: "ردشده" },
  { new: "New", contacted: "Contacted", approved: "Approved", rejected: "Rejected" },
);

export function statusTone(s: SubscriptionStatus | null | undefined): "neutral" | "success" | "danger" {
  if (s === "active" || s === "trialing") return "success";
  if (s === "past_due" || s === "suspended") return "danger";
  return "neutral";
}

export function planName(p: Pick<Plan | PublicPlan, "name" | "name_fa">): string {
  return tr(p.name_fa, p.name);
}

export function planDescription(p: Pick<Plan | PublicPlan, "description" | "description_fa">): string {
  return tr(p.description_fa, p.description);
}

/** "۱٬۰۰۰" for a limit; "نامحدود" for null; a number in the reader's digits. */
export function limitText(v: number | null | undefined): string {
  if (v === null || v === undefined) return tr("نامحدود", "Unlimited");
  return tr(toPersianDigits(v.toLocaleString("en-US")), v.toLocaleString("en-US"));
}

export function priceText(p: Pick<Plan | PublicPlan, "price_minor" | "currency" | "interval" | "contact_sales">): string {
  if (p.contact_sales) return tr("تماس با فروش", "Contact sales");
  if (p.price_minor === 0) return tr("رایگان", "Free");
  const per = p.interval === "year" ? tr("سالانه", "a year") : tr("ماهانه", "a month");
  return `${formatMoney(p.price_minor, p.currency)} ${per}`;
}
