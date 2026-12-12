# گزارش نهایی آمادگی انتشار

تاریخ: 2026-12-12.
- شاخه integration: `integration/release-audit-v2` ([PR #17](https://github.com/engsaeedsajjadi/school-ai-platform/pull/17)).
- پایه: `main` در `c3383e6`، شامل [PR #16](https://github.com/engsaeedsajjadi/school-ai-platform/pull/16) و فازهای ۰ تا ۱۳.

## تصمیم نهایی انتشار

# READY WITH DOCUMENTED LIMITATIONS

**چرا READY FOR PRODUCTION نیست:**
- ۱۳ الزام PARTIAL، ۸ الزام MISSING و ۶ الزام BLOCKED است.
- محصول هرگز روی سرور، دامنه یا حساب‌های واقعی مستقر نشده است.
- `main` محافظت نمی‌شود (SEC-04).

**چرا NOT READY نیست:**
- هیچ آسیب‌پذیری Critical یا High باز نیست.
- هیچ قابلیتی BROKEN نیست.
- همه ۲۰ قابلیت ضروری بند ۳.۱ کار می‌کنند و با تست تأیید شده‌اند.
- همه تست‌های ضروری پاس‌اند.
- نصب تمیز، پشتیبان رمزشده، پاک کردن کامل و بازیابی روی stack کامل production در CI موفق بود.

**دامنه این تصمیم:** این تصمیم برای استقرار آزمایشی (pilot) کنترل‌شده است، روی سرور مالک و پس از انجام فهرست «پیش از اولین استقرار واقعی» در [deployment-readiness.md](deployment-readiness.md). برای استقرار گسترده یا عمومی تأیید نمی‌شود، تا موارد BLOCKED و REM-005 تا REM-009 بسته شوند.

## ۱. وضعیت تطبیق با پرامپت اصلی

**تأییدشده.** متن کامل سند مشخصات نسخه ۲ (پرامپت اصلی، ۲۷۳۷ خط) در فایل‌های پروژه بود و بند به بند با کد، تست و اجرای تست تطبیق داده شد. جزئیات در [requirements-traceability-matrix.md](requirements-traceability-matrix.md). متن کامل سند به تصمیم مالک در مخزن عمومی نیست.

## ۲ و ۳. تعداد الزامات و وضعیت‌ها

| کل | VERIFIED | IMPLEMENTED_UNTESTED | PARTIAL | MISSING | BROKEN | BLOCKED |
|---:|---:|---:|---:|---:|---:|---:|
| 125 | 96 | 2 | 13 | 8 | 0 | 6 |

**MISSING:**
- برندینگ سازمان.
- انتقال دانش‌آموز بین مدارس.
- چت خصوصی کلاس.
- ارسال فایل در کلاس.
- ورود مهمان.
- OCR.
- STT.
- TTS.

## ۴. وضعیت فازهای ۱ تا ۱۳

| فاز | وضعیت | توضیح |
|---|---|---|
| 1 Foundation | VERIFIED | monorepo، FastAPI، Next.js، PostgreSQL، Valkey، Compose، Alembic، health، CI. |
| 2 Identity و Multi-Tenancy | VERIFIED | عضویت چندگانه، RBAC با scope، RLS، audit، MFA. |
| 3 School Management | VERIFIED با PARTIAL | انتقال بین مدارس و برندینگ نیست. |
| 4 Academic Planning | VERIFIED | برنامه هفتگی با تشخیص تداخل در API و DB، تقویم شمسی. |
| 5 LMS و Offline | VERIFIED | PWA، IndexedDB، sync idempotent، conflict. |
| 6 Assignments و Assessment | VERIFIED | چرخه کامل تکلیف و آزمون، تأیید معلم برای نمره AI. |
| 7 Live Classroom | VERIFIED با PARTIAL | LiveKit و Egress واقعی در CI. چت خصوصی، فایل و مهمان نیست. LiveKit تولیدی BLOCKED. |
| 8 Notifications و Parent Portal | VERIFIED | ارسال واقعی SMS و Push BLOCKED (حساب مالک). |
| 9 AI Engine | VERIFIED با PARTIAL | gateway، tutor، RAG، ایمنی و ارزیابی فارسی. OCR، STT، TTS و streaming نیست. |
| 10 Adaptive و School Intelligence | VERIFIED | IRT و BKT برازش‌شده نه (D-82). |
| 11 Mobile و Desktop | VERIFIED با BLOCKED | buildها در CI سبز. امضا و انتشار فروشگاه BLOCKED. iOS Push پشتیبانی نمی‌شود. |
| 12 SaaS، On-Premise و Billing | VERIFIED | درگاه زنده BLOCKED. |
| 13 Production Hardening | VERIFIED | load test، observability، DR test، SBOM. ظرفیت کلاس آنلاین NOT_RUN. |

## ۵. آسیب‌پذیری‌ها به تفکیک شدت

| Critical | High | Medium | Low | Info |
|---:|---:|---:|---:|---:|
| 0 | 0 | 5 (۳ رفع، ۱ پذیرفته، ۱ باز با اقدام مالک) | 7 (۲ رفع، ۱ پذیرفته، ۴ باز) | 4 (باز) |

جزئیات در [security-audit.md](security-audit.md).

## ۶. مشکلات اصلاح‌شده

**در PR #16 (دور اول، اکنون در `main`):**
- سقف حجم بدنه (SEC-01).
- `school-api reset-credentials` (SEC-02).
- 503 در قطع پایگاه داده (SEC-03).
- SBOM در CI.

**در PR #17 (این دور):**

| شناسه | اصلاح | commit |
|---|---|---|
| REM-001 / SEC-06 | پشتیبان رمزشده با age، اجباری برای پشتیبان زمان‌بندی‌شده | `514d8c5` |
| REM-002 / SEC-16 | گزارش رفتار نامناسب برای هر عضو و صف حفاظت مدرسه | `bd8f0ed` |
| REM-003 | یادداشت محرمانه و رمزشده مشاور | `bd8f0ed` |
| REM-004 / SEC-07 | سقف حافظه و پردازه برای هر سرویس production، و بررسی آن در prod-smoke | `3dfb884` و `9825e74` |

## ۷. مشکلات باقی‌مانده

REM-005 تا REM-020 در [remediation-plan.md](remediation-plan.md). مهم‌ترین‌ها:
- محافظت `main` (مالک).
- CSP با nonce.
- OCR، STT و TTS.
- چت خصوصی، فایل و مهمان در کلاس.
- آزمون ظرفیت کلاس آنلاین.
- RPO پانزده‌دقیقه‌ای با WAL archiving.

## ۸. نتایج تست‌ها

جزئیات در [test-results.md](test-results.md).
- **pytest محلی:** ۴۸۲ پاس، ۵ skip (LiveKit و Ollama در این محیط نیستند و در CI اجباری‌اند)، ۱ شکست محیطی. آن یک تست با رفع مسیر venv پاس شد و در CI پاس است.
- **وب:** vitest ۱۳۹ پاس؛ lint و tsc تمیز.
- **API:** mypy و ruff تمیز روی ۲۰۴ فایل.
- **CI روی کد ادغام‌شده:** ۱۱ از ۱۱ job سبز (API ۴۸۰، E2E ۳۴).
- **CI روی PR #17 (`9825e74`):** ۱۱ از ۱۱ job سبز (API ۴۸۸ پاس و ۰ skip، Web ۱۳۹، E2E ۳۴، prod-smoke PASS با پشتیبان رمزشده).

## ۹. وضعیت نصب تمیز

PASS.
- **CI:** stack کامل Docker با secretهای تازه.
- **محلی:** لایه برنامه روی پایگاه داده و bucket خالی با `SCHOOL_ENVIRONMENT=production` (migration تا 0021، ساخت مدیر، readiness 200، ورود 200 و 401).

## ۱۰. وضعیت Backup و Restore

PASS، با آزمون واقعی بازیابی و رمزنگاری.
- **محلی:** حذف کامل پایگاه داده و bucket، سپس بازیابی با کلید. ۱۲ کاربر و فایل‌ها بایت‌به‌بایت برگشتند. بدون کلید و با فایل دست‌کاری‌شده رد شد.
- **CI:** پاک کردن همه volumeها و بازیابی رمزشده روی stack کامل (`prod-smoke: PASS`).
- **محدودیت:** RPO فعلی تا ۲۴ ساعت است، نه ۱۵ دقیقه.

## ۱۱. وضعیت Cloud Deployment

**BLOCKED / NOT DEPLOYED.** روش (یک میزبان با Compose و Caddy) مستند و در CI تکرارپذیر است. هیچ استقرار ابری واقعی انجام نشده است.

## ۱۲. وضعیت On-Premise Deployment

**مستند و تکرارپذیر؛ روی سرور مشتری اجرا نشده.**
- `INSTALLATION.md`، پشتیبان و بازیابی، deploy و rollback در CI آزموده شده‌اند.
- حالت `SCHOOL_BILLING_MODE=off` با تست پوشش دارد.

## ۱۳. وضعیت Frontend و Backend

- **Backend:** ۳۴۵ عملیات API، ۲۱ migration، و RLS اجباری روی همه جدول‌های tenant.
- **Frontend:**
  - وب فارسی RTL و انگلیسی، با حالت روشن و تیره و نسخه PWA.
  - موبایل Expo با ۲۴ صفحه بومی.
  - دسکتاپ Tauri.
  - client تولیدشده از OpenAPI با قرارداد همگام (`test_committed_openapi_contract_is_current`).
- **بررسی بند ۸ دستور تکمیلی:**
  - هیچ قابلیتی حذف نشد. این PR فقط اضافه می‌کند. تست‌های قبلی همه پاس‌اند و هیچ تستی ضعیف یا حذف نشد.
  - migrationها خطی‌اند.
  - جداسازی مدارس با تست‌های sweep و RLS بررسی شده است.
  - هیچ مسیر آزمایشی یا mock در production استفاده نمی‌شود. `seed-dev` و `seed-load` بیرون از development و test اجرا نمی‌شوند (`seed_dev_refuses_outside_development`). Mailpit فقط ابزار توسعه است.

## ۱۴. محدودیت‌های محیط تست

- Docker daemon در محیط ممیزی نیست. آزمون‌های Docker فقط در CI اجرا شدند.
- LiveKit، Egress و Ollama محلی نیستند و فقط در CI اجرا شدند.
- سرویس‌های بیرونی در دسترس نیستند: Kavenegar، FCM، APNs، Stripe و زرین‌پال زنده، Claude، و دامنه و گواهی ACME.
- گوشی و سیستم‌عامل واقعی برای آزمون اپ‌ها نبود. فقط build و تست واحد اجرا شد.
- load test روی یک ماشین ۴ هسته‌ای اجرا شد، نه سخت‌افزار تولیدی. آزمون ظرفیت WebRTC اجرا نشد.
- در venv محلی، پردازه‌های spawn مسیر venv را نمی‌یابند. این موضوع در image Docker نیست.

## ۱۵. تصمیم نهایی

**READY WITH DOCUMENTED LIMITATIONS**

تا انجام موارد زیر، هیچ ادعای «آماده برای تولید» یا «مستقرشده» وجود ندارد:
- فهرست کارهای مالک در [deployment-readiness.md](deployment-readiness.md).
- یک استقرار آزمایشی واقعی روی سرور مالک با پشتیبان و بازیابی آزمایشی.

## فهرست commitهای این دور (PR #17)

| commit | شرح |
|---|---|
| `514d8c5` | پشتیبان رمزشده با age |
| `bd8f0ed` | گزارش رفتار نامناسب و یادداشت مشاور (migration 0021) |
| `3dfb884` | سقف حافظه و پردازه سرویس‌های production |
| `9825e74` | این گزارش‌ها، بررسی سقف منابع در prod-smoke، به‌روزرسانی EXECUTION_STATUS (CI: ۱۱ از ۱۱ سبز) |
| commit پایانی | ثبت نتایج CI در test-results.md |
