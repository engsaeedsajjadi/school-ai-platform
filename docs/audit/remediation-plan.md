# برنامه اصلاح (Remediation Plan)

تاریخ: 2026-12-12. منابع: [security-audit.md](security-audit.md)، [requirements-traceability-matrix.md](requirements-traceability-matrix.md)، [deployment-readiness.md](deployment-readiness.md).

## اولویت‌بندی

- **Critical و High:**
  - امنیت: هیچ آسیب‌پذیری Critical یا High یافت نشد.
  - کارکرد: هیچ قابلیت ضروری بند ۳.۱ BROKEN یا کاملاً MISSING نیست.
  - **پس هیچ مورد Critical یا High بازی وجود ندارد.**
- **شدت کارکردی شکاف‌ها:** شکاف قابلیت‌ها Medium یا Low ارزیابی شد:
  - Medium: بخشی از یک بند الزامی سند که نبودنش داده یا امنیت را به خطر نمی‌اندازد ولی کاربر هدف از آن محروم است.
  - Low: جزئیات یا بخش «در صورت نیاز».

## اصلاح‌شده در این PR

| شناسه | اولویت | علت ریشه‌ای | تغییر | تست بازگشتی | نتیجه |
|---|---|---|---|---|---|
| REM-001 (SEC-06، RTM-110) | Medium | `backup.sh` فقط dump و فایل را کپی می‌کرد و رمزنگاری به اپراتور سپرده شده بود. بند ۲۱.۲ «Backup رمزنگاری‌شده» می‌خواهد. | رمزنگاری با age (`BACKUP_AGE_RECIPIENTS`)، رمزگشایی در پوشه موقت خصوصی (`BACKUP_AGE_IDENTITY`)، اجباری بودن در `backup-cron.sh`، مستندات (`514d8c5`). | `prod-smoke.sh`: پشتیبان رمزشده، بررسی نبود فایل رمزنشده، رد بازیابی بدون کلید، بازیابی با کلید. آزمون محلی: حذف کامل DB و bucket، سپس بازیابی؛ فایل دست‌کاری‌شده رد شد. | PASS محلی؛ CI در PR #17 |
| REM-002 (SEC-16، RTM-113) | Medium | ماژولی برای گزارش رفتار نامناسب ساخته نشده بود (بند ۲۱.۴). | ماژول `safeguarding`، جدول `safety_reports` با RLS، API ثبت، صف کادر و تصمیم، UI (`bd8f0ed`). | `test_safeguarding.py` (۳ تست گزارش)، `safeguarding.test.tsx` (۲ تست)، sweep امنیتی خودکار | PASS |
| REM-003 (RTM-009) | Medium | نقش مشاور فقط اجازه خواندن داشت و «ثبت گزارش مشاوره با دسترسی محدود» (بند ۴.۱) ساخته نشده بود. | جدول `counseling_notes` (رمزشده، RLS)، permission `counseling.notes` فقط برای مشاور، UI (`bd8f0ed`). | `test_counseling_notes_are_for_the_schools_counselors_only`، تست vitest | PASS |
| REM-004 (SEC-07) | Low | compose سقف حافظه و پردازه نداشت. | `mem_limit` و `pids_limit` برای هر سرویس production، قابل تغییر با env. | prod-smoke در CI | CI در PR #17 |

## باقی‌مانده، به ترتیب اولویت

| شناسه | اولویت | موضوع | منبع | علت و راه پیشنهادی | مالک |
|---|---|---|---|---|---|
| REM-005 | Medium | محافظت شاخه `main` و بازبینی انسانی | SEC-04 | تنظیمات GitHub: الزام PR، CI سبز و یک بازبین. عامل خودکار نمی‌تواند و نباید این را تغییر دهد. | مالک مخزن |
| REM-006 | Medium | CSP بدون `unsafe-inline` | SEC-05 | nonce برای اسکریپت‌های Next.js (middleware). ریسک پذیرفته‌شده است، چون ورودی کاربر هرگز HTML نمی‌شود. | توسعه |
| REM-007 | Medium | OCR، STT و TTS | RTM-084 تا RTM-086 | **پیاده‌سازی شد** در شاخه `feat/ai-ocr-stt-tts` (migration 0023، D-104): Tesseract، eSpeak NG و adapter سازگار با OpenAI برای Whisper و Piper. PaddleOCR و صدای طبیعی پیش‌فرض باز ماندند. | توسعه |
| REM-008 | Medium | چت خصوصی، فایل در کلاس، ورود مهمان | RTM-035، RTM-036، RTM-042 | **پیاده‌سازی شد** در شاخه `feat/live-private-chat-files-guests` (migration 0022، D-101، D-102). اسکن ویروس فایل‌ها همچنان باز است (REM-020). | توسعه |
| REM-009 | Medium | آزمون ظرفیت کلاس آنلاین (۲۰ تا ۲۰۰۰ جلسه) | RTM-124 | خوشه LiveKit واقعی و ابزار بار WebRTC (مثل `lk load-test`). | مالک (زیرساخت) |
| REM-010 | Low | لوگو و برندینگ سازمان | RTM-018، RTM-076 | **پیاده‌سازی شد** در شاخه `feat/branding` (migration 0024، D-105): نام، رنگ و لوگوی سازمان و هر مدرسه با ارث‌بری، نمایش در وب (روشن و تیره) و سربرگ ایمیل. | توسعه |
| REM-011 | Low | انتقال دانش‌آموز بین مدارس | RTM-026 | **پیاده‌سازی شد** در شاخه `feat/school-transfers` (migration 0025، D-106): درخواست مدرسه مبدأ، پذیرش یا رد مدرسه مقصد، پس‌گرفتن، تاریخچه کامل و audit. | توسعه |
| REM-012 | Low | streaming پاسخ tutor | RTM-080 | **پیاده‌سازی شد** در شاخه `feat/ai-tutor-streaming` (D-107، بدون migration): `POST /ai/tutor/stream` با SSE، stream واقعی در adapterهای OpenAI-compatible و Anthropic، نگه‌داشتن انتهای متن برای بررسی نشت، fallback پیش از نخستین قطعه، و نمایش تدریجی در وب. | توسعه |
| REM-013 | Low | Prompt Registry با rollback و محیط آزمایشی | RTM-094 | جدول نسخه prompt با فعال‌سازی و مقایسه روی dataset ارزیابی. | توسعه |
| REM-014 | Low | حذف داده به درخواست (حق حذف) و بازیابی رمز با ایمیل | RTM-114، SEC-12 | **پیاده‌سازی شد.** بخش ۱ در شاخه `feat/password-reset-email` (migration 0026، D-108): پیوند یک‌بارمصرف ایمیل، صفحه‌های `/forgot-password` و `/reset-password`. بخش ۲ در شاخه `feat/data-erasure-retention` (migration 0027، D-109): پاک‌سازی و ناشناس‌سازی یک شخص در یک سازمان با مهلت لغو و گزارش، و حذف زمان‌بندی‌شده با قواعد نگهداری (`school-api purge-retention`). حذف کل یک سازمان عمداً ابزار ندارد. | توسعه |
| REM-015 | Low | RPO پانزده‌دقیقه‌ای | بند ۲۳ | WAL archiving (pgBackRest یا wal-g) به ذخیره‌ساز بیرونی. | عملیات |
| REM-016 | Low | Valkey با رمز، شبکه backend جدا | SEC-14، DEP-02 | **پیاده‌سازی شد.** رمز در شاخه `feat/sec-valkey-auth`؛ شبکه `backend` با `internal: true` در شاخه `feat/sec-trusted-proxy-network`. | توسعه + عملیات |
| REM-017 | Low | image با digest و Trivy برای imageهای شخص ثالث | SEC-08، DEP-04 | Renovate یا Dependabot برای digest، و Trivy روی postgres، valkey، seaweedfs و caddy. | توسعه |
| REM-018 | Low | `FORWARDED_ALLOW_IPS` دقیق | SEC-09 | **پیاده‌سازی شد** در شاخه `feat/sec-trusted-proxy-network`: نشانی ثابت `WEB_IPV4` برای web در شبکه compose و بررسی آن در `scripts/prod-smoke.sh`. | عملیات |
| REM-019 | Low | تست مستقل کیفیت ارتباط کلاس زنده و Background Sync | RTM-039، RTM-058 | تست webhook کیفیت، و E2E با شبیه‌سازی offline. | توسعه |
| REM-020 | Info | آزمون نفوذ انسانی، WAF و DDoS | SEC-13 | پیش از انتشار عمومی، با شرکت مستقل. | مالک |

## BLOCKED (نیاز به حساب یا زیرساخت مالک)

- استقرار تولیدی واقعی و دامنه (RTM-122).
- LiveKit تولیدی با TURN (RTM-048).
- ارسال واقعی SMS، Push و FCM، و درگاه پرداخت زنده (RTM-120).
- امضا و انتشار اپ‌ها و کلید به‌روزرسانی دسکتاپ (RTM-101، RTM-121).
- ارزیابی AI روی مدل تولیدی با کلید API مالک.
- متن حقوقی نهایی `/privacy` و `/terms` (D-94).
