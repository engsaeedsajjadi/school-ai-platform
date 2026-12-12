import type { Translator } from "./i18n";

export function workStatusLabel(status: string, t: Translator["t"]): string {
  const map: Record<string, [string, string]> = {
    not_submitted: ["تحویل نشده", "Not submitted"],
    submitted: ["تحویل شده", "Submitted"],
    returned: ["برگشت برای اصلاح", "Returned"],
    graded: ["نمره داده شده", "Graded"],
  };
  const pair = map[status];
  return pair ? t(...pair) : status;
}

export function examStateLabel(state: string, t: Translator["t"]): string {
  return state === "open" ? t("باز", "Open") : state === "upcoming" ? t("به‌زودی", "Upcoming") : t("بسته", "Closed");
}

export function liveStatusLabel(status: string, t: Translator["t"]): string {
  const map: Record<string, [string, string]> = {
    scheduled: ["برنامه‌ریزی‌شده", "Scheduled"],
    live: ["در حال برگزاری", "Live now"],
    ended: ["پایان یافته", "Ended"],
    cancelled: ["لغو شده", "Cancelled"],
  };
  const pair = map[status];
  return pair ? t(...pair) : status;
}

type Pairs = Record<string, [string, string]>;
const pick = (m: Pairs, key: string, t: Translator["t"]) => (m[key] ? t(...m[key]) : key);

/** The same wording as apps/web/lib/messages.ts, so a child and a parent read the same thing. */
const UNIT_STATUS: Pairs = {
  not_started: ["شروع نشده", "Not started"],
  insufficient_data: ["داده کافی نیست", "Not enough evidence"],
  learning: ["در حال یادگیری", "Learning"],
  developing: ["رو به پیشرفت", "Developing"],
  mastered: ["مسلط", "Mastered"],
};
const REC_KIND: Pairs = {
  teacher: ["پیشنهاد معلم", "From your teacher"],
  prerequisite: ["مرور پیش‌نیاز", "Revisit a prerequisite"],
  remedial: ["تمرین جبرانی", "Catch-up practice"],
  review: ["مرور", "Review"],
  practice: ["تمرین بیشتر", "More practice"],
  next_content: ["گام بعدی", "Next step"],
};
const REC_REASON: Pairs = {
  prerequisite_gap: ["این سرفصل پایه سرفصل بعدی است و هنوز جا نیفتاده.", "This unit underpins the next one and is not settled yet."],
  low_mastery: ["نتیجه کارهای این سرفصل هنوز پایین است.", "Work on this unit is still scoring low."],
  almost_mastered: ["تقریباً مسلط شده‌اید؛ کمی تمرین دیگر کافی است.", "Almost there; a little more practice will do."],
  review_due: ["زمان مرور این سرفصل رسیده است.", "This unit is due for review."],
  start_course: ["نقطه شروع این درس.", "Where this course starts."],
  next_in_course: ["پیش‌نیازهای این سرفصل آماده است.", "Its prerequisites are in place."],
  teacher: ["معلم این را پیشنهاد کرده است.", "Your teacher suggested this."],
};

export const unitStatusLabel = (s: string, t: Translator["t"]) => pick(UNIT_STATUS, s, t);
export const recKindLabel = (s: string, t: Translator["t"]) => pick(REC_KIND, s, t);
export const recReasonLabel = (s: string, t: Translator["t"]) => (REC_REASON[s] ? t(...REC_REASON[s]) : "");

const KINDS: Record<string, [string, string]> = {
  single_choice: ["چهارگزینه‌ای", "Multiple choice"],
  multi_choice: ["چندپاسخی", "Multiple answer"],
  essay: ["تشریحی", "Essay"],
  fill_blank: ["جای خالی", "Fill in the blank"],
  true_false: ["درست/نادرست", "True/false"],
  matching: ["جورکردنی", "Matching"],
  short_answer: ["پاسخ کوتاه", "Short answer"],
  image: ["تصویری", "Image question"],
};

export function kindLabel(kind: string, t: Translator["t"]): string {
  const pair = KINDS[kind];
  return pair ? t(...pair) : kind;
}
