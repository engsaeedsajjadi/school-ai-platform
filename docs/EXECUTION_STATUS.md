# وضعیت اجرا (Execution Status)

آخرین به‌روزرسانی: 2026-12-12 (UTC)
Branch فعلی ممیزی تکمیلی: `integration/release-audit-v2` (PR #17 به `main`). PR #16 (`integration/complete-platform-release` = `main` + فاز 13 که فازهای 7 تا 12 را دارد + اصلاحات ممیزی) با merge commit `c3383e6` در `main` ادغام شد؛ PRهای #1 تا #8 پیش‌تر ادغام شده بودند.
فاز 7 VERIFIED در PR #9؛ فاز 8 VERIFIED در PR #10؛ فاز 9 VERIFIED در PR #11؛ فاز 10 VERIFIED در PR #12؛ فاز 11 VERIFIED در PR #13؛ فاز 12 VERIFIED در PR #14؛ فاز 13 (سخت‌سازی Production) VERIFIED در PR #15. وضعیت فازهای 7 تا 13 و نقشه راه در بخش ۶ و تصمیم‌ها در [DECISION_LOG](DECISION_LOG.md).

## ادامه کار پس از ممیزی v2 (2026-12-12)

**وضعیت: REVIEW** — PRهای #18 تا #27، هیچ‌کدام ادغام نشده. گزارش کامل: [audit/continuation-report.md](audit/continuation-report.md). SEC-05، SEC-12 و SEC-14 رفع شد؛ SEC-04 آماده ولی اعمال‌نشده. REM-007، 008، 010، 011، 012 و 014 پیاده‌سازی شد (migrationهای ۰۰۲۲ تا ۰۰۲۷). ماتریس ردیابی روی سر زنجیره: VERIFIED 106، IMPLEMENTED 1، IMPLEMENTED_UNTESTED 2، PARTIAL 10، MISSING 0، BLOCKED 6. Endpointهای تازه REM-014: `POST /auth/password-reset`، `POST /auth/password-reset/confirm`، `GET /tenants/{t}/privacy/policy`، `GET` و `POST /tenants/{t}/privacy/erasures`، `POST /tenants/{t}/privacy/erasures/{id}/cancel`؛ فرمان `school-api purge-retention`.

## ممیزی تکمیلی انتشار v2 (2026-12-12)

**وضعیت: REVIEW** — PR #17. تصمیم: **READY WITH DOCUMENTED LIMITATIONS** (فقط برای پایلوت کنترل‌شده پس از چک‌لیست مالک؛ هیچ Deployment واقعی انجام نشده).

| سند | محتوا |
|---|---|
| [requirements-traceability-matrix.md](audit/requirements-traceability-matrix.md) | 125 الزام از مشخصات v2: VERIFIED 96، IMPLEMENTED_UNTESTED 2، PARTIAL 13، MISSING 8، BLOCKED 6 |
| [security-audit.md](audit/security-audit.md) | Critical 0، High 0، Medium 5 |
| [deployment-readiness.md](audit/deployment-readiness.md) | نصب تمیز محلی و Backup/Restore رمزگذاری‌شده با شواهد |
| [test-results.md](audit/test-results.md) | نتایج واقعی تست‌ها، محلی و CI |
| [remediation-plan.md](audit/remediation-plan.md) | REM-001 تا REM-004 اصلاح شد؛ REM-005 تا REM-020 باز |
| [final-release-readiness.md](audit/final-release-readiness.md) | 15 مورد و تصمیم نهایی |

اصلاحات این PR: Backup رمزگذاری‌شده با age (`BACKUP_AGE_RECIPIENTS`/`BACKUP_AGE_IDENTITY`)، ماژول گزارش ایمنی و یادداشت مشاوره (migration 0021)، محدودیت حافظه و پردازه برای همه سرویس‌های production.

## ممیزی و یکپارچه‌سازی انتشار (2026-12-12)

**وضعیت: MERGED** (`c3383e6`) — کد یکپارچه در PR #16؛ انتشار production تأیید نشده تا مسدودکننده‌های [audit/RELEASE_READINESS.md](audit/RELEASE_READINESS.md) بسته شوند.

| مورد | نتیجه |
|---|---|
| شاخه‌ها و PRها | ۱۶ شاخه و ۱۵ PR بررسی شد؛ فاز 13 همه 7 تا 12 را دارد؛ ادغام بدون تعارض؛ هیچ کاری از دست نرفت ([GIT_BRANCH_INVENTORY](audit/GIT_BRANCH_INVENTORY.md)، [PULL_REQUEST_AUDIT](audit/PULL_REQUEST_AUDIT.md)) |
| Migration | ۰۰۰۱ تا ۰۰۲۰ خطی؛ ارتقا از نسخه قبلی با داده، برگشت و ارتقای دوباره PASS |
| امنیت | ۰ Critical، ۰ High؛ ۳ اصلاح با تست regression: سقف حجم بدنه درخواست، `school-api reset-credentials`، 503 در قطع پایگاه داده ([SECURITY_AUDIT](audit/SECURITY_AUDIT.md)) |
| آزمون‌ها | pytest ۴۷۹ پاس (این محیط) و ۴۸۰ پاس (CI با LiveKit و Ollama)؛ وب ۱۳۶؛ موبایل ۲۵؛ E2E، build بومی و job production در CI ([FINAL_TEST_REPORT](audit/FINAL_TEST_REPORT.md)) |
| استقرار | stack production در CI: build، Trivy ۰، SBOM، HTTPS، backup → wipe → restore، deploy → rollback PASS؛ روی سرور واقعی مستقر نشده ([PRODUCTION_DEPLOYMENT_AUDIT](audit/PRODUCTION_DEPLOYMENT_AUDIT.md)) |
| کارایی | ۱۰۰ کاربر: ۱۹۸ rps، p95 ۱۱۳ ms، ۰٪ خطا؛ اشباع ~۲۴۵ rps روی ۴ vCPU ([PERFORMANCE_RELIABILITY_AUDIT](audit/PERFORMANCE_RELIABILITY_AUDIT.md)) |
| باقی‌مانده | بازبینی انسانی و branch protection، استقرار واقعی با TLS، backup رمزشده بیرون از سرور، حساب‌های سرویس بیرونی، آزمون نفوذ |

## فاز 13 — سخت‌سازی Production (Production Hardening)

**وضعیت: VERIFIED** (2026-12-12). همه بررسی‌های محیط توسعه پاس شدند و CI روی PR #15 در commit `32817da` هر ۱۱ job را سبز کرد: API (۴۷۵ پاس، ۰ skip)، Web (۱۳۶ از ۱۳۶)، E2E (۳۴ پاس، ۰ skip)، Production (ساخت image، Trivy بدون HIGH یا CRITICAL قابل‌رفع، `prod-smoke.sh` شامل backup، wipe، restore، deploy و rollback)، Supply chain، موبایل، Android، iOS و دسکتاپ روی سه سیستم‌عامل. دو مشکل که فقط CI نشان داد و رفع شدند: (۱) smoke از متغیرهای آزمایشی CI به‌جای فایل تنظیمات production استفاده می‌کرد (`32817da`)؛ (۲) reload وسط تمدید نشست کاربر را خارج می‌کرد و E2E یادگیری را ناپایدار می‌کرد (`acca712`، `ae94f18`، D-100). تصمیم‌ها: [ADR-0025](architecture/adr/0025-production-operations.md) و D-95 تا D-99. خلاصه برای اپراتور: [operations/RELEASE_NOTES.md](operations/RELEASE_NOTES.md).

### آنچه ساخته شد
| بخش (دستور فاز 13) | محتوا |
|---|---|
| 13.1 امنیت | آزمون `test_security_sweep.py` روی **همه** routeها: هر مسیر یا در فهرست عمومی است یا ورود می‌خواهد؛ token جعلی یا منقضی همه‌جا رد می‌شود؛ مالک یک Tenant به هیچ مسیر Tenant دیگر نمی‌رسد؛ مسیرهای سکو مالک Tenant را رد می‌کنند. CSP برای وب و HSTS در edge، با شکست E2E روی هر نقض CSP. محدودیت نرخ کلی API برای هر token و هر IP در Valkey. pip-audit، pnpm audit و Trivy. گزارش و چک‌لیست: [operations/SECURITY.md](operations/SECURITY.md). |
| 13.2 پایگاه داده | index برای هر foreign key (migration `0018`، با `CONCURRENTLY` و اجرای دوباره پس از قطع)؛ pool قابل تنظیم و `statement_timeout`؛ حذف N+1 در تکالیف (۵۴ ← ۱۸ query) و حضور و غیاب؛ `seed-load` برای داده حجیم؛ پشتیبان و بازگردانی پایگاه داده و bucket با manifest checksum؛ حذف خودکار ضبط‌های گذشته از مهلت. |
| 13.3 کارایی | `school-api serve` چندپردازه‌ای؛ کنترل پذیرش (`503 service_busy`)؛ سناریوهای k6 (`baseline`، `mix` با ۱۰۰ کاربر نقش‌محور، `stress`). نتایج: [operations/PERFORMANCE.md](operations/PERFORMANCE.md). |
| 13.4 پایش | لاگ JSON (API و worker) با الگوی route به‌جای مسیر خام و بدون داده شخصی؛ `correlation_id` از درخواست تا کار پس‌زمینه (migration `0019`)؛ `/metrics` پشت token؛ heartbeat worker؛ هفت هشدار با آزمون `promtool`؛ Alertmanager؛ Grafana با داشبورد ۱۰ پنلی. [operations/MONITORING.md](operations/MONITORING.md). |
| 13.5 استقرار | image API و وب بدون package manager در runtime و با به‌روزرسانی امنیتی؛ `docker-compose.prod.yml` (Caddy با TLS، کانتینر read-only، secret از فایل)؛ `scripts/deploy.sh` با پشتیبان پیش از استقرار، `rollback.sh`، `verify-stack.sh`، `backup-cron.sh`؛ job `production` در CI. استقرار بدون وقفه نیست (پایین). |
| 13.7 مستندات | INSTALLATION، DEPLOYMENT، ENVIRONMENT، BACKUP_RESTORE، SECURITY، MONITORING، INCIDENT_RUNBOOK، TROUBLESHOOTING، USER_MANUAL، ADMIN_MANUAL، RELEASE_NOTES، PERFORMANCE در `docs/operations/`؛ DATABASE به‌روز؛ API در `docs/api/openapi.json`؛ معماری در ADR-0025. |

### Endpointها و فایل‌ها
- Endpoint تازه: `GET /metrics` (فقط با `SCHOOL_METRICS_TOKEN`). قرارداد APIهای قبلی تغییر نکرد؛ پاسخ تازه `503 service_busy` و `429` محدودیت نرخ کلی با `Retry-After`.
- جدید (API): `core/admission.py`، `core/api_rate_limit.py`، `core/metrics.py`، `core/storage_backup.py`، `db/fk_indexes.py`، `load_seed.py`؛ migrationهای `0018_phase_13_foreign_key_indexes`، `0019_phase_13_job_correlation_id` و `0020_phase_13_refresh_recovery`؛ تست‌های `test_security_sweep`، `test_observability`، `test_admission`، `test_api_rate_limit`، `test_storage_backup`، `test_load_seed`.
- جدید (استقرار): `docker-compose.prod.yml`، `deploy/monitoring/` (Prometheus، هشدارها و آزمونشان، Alertmanager، Grafana)، `deploy/env/app.env.example`، `scripts/deploy.sh`، `rollback.sh`، `verify-stack.sh`، `backup.sh`، `restore.sh`، `backup-cron.sh`، `prod-smoke.sh`، `load/school.js`.
- تغییر: `cli.py`، `core/config.py`، `core/logging.py`، `core/middleware.py`، `db/session.py`، `main.py`، سرویس‌های assignments، attendance، jobs و live؛ Dockerfileهای API و وب، `next.config.ts`، Caddyfile، `docker-compose.yml`، `.github/workflows/ci.yml`، specهای E2E (fixture شکست روی نقض CSP).

### نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-12)
| بررسی | نتیجه |
|---|---|
| pytest کامل روی PostgreSQL 18 واقعی (نقش غیرمدیر با RLS)، Valkey، SeaweedFS، Mailpit | **۴۶۲ پاس، ۵ skip، ۰ شکست** روی کد نهایی (۱۷ دقیقه؛ skipها تست‌های LiveKit واقعی که در CI اجرا می‌شوند) |
| ruff، ruff format، mypy (۱۹۵ فایل) | تمیز |
| `promtool test rules` روی هفت هشدار | پاس |
| shellcheck روی همه اسکریپت‌ها | تمیز |
| `scripts/prod-smoke.sh` روی stack کامل production (Caddy، وب، API چندپردازه، worker، PostgreSQL، Valkey، SeaweedFS، Prometheus، Alertmanager، Grafana) | **پاس** (دو بار، آخرین بار با image شامل حذف ضبط و Grafana): سلامت، پورت‌های باز، سرآیندها، ورود، metric و هشدار، Grafana، پشتیبان و بازگردانی، deploy و rollback |
| آزمون بار `mix` با ۱۰۰ کاربر | ۱۸۶ درخواست در ثانیه، ۰٪ ناموفق، p95 برابر ۱۲۸ ms |
| آزمون فشار بدون و با کنترل پذیرش | ۴٫۲۴٪ و ۰٫۲۵٪ ناموفق |
| Web: tsc، ESLint، Vitest، `next build` | تمیز؛ **۱۳۵ از ۱۳۵ پاس** |
| E2E کامل روی کد نهایی با `SCHOOL_BILLING_MODE=saas`، `E2E_LIVEKIT=1` و `E2E_BILLING=1` (Chromium دسکتاپ و موبایل، API و worker واقعی، LiveKit محلی)، با شکست روی هر نقض CSP | **۳۲ پاس، ۲ skip، ۰ شکست** (skipها spec هوش مصنوعی که مدل محلی می‌خواهد و در CI اجرا می‌شود). اجرای اول با build وب بدون `CSP_MEDIA_ORIGINS` دو شکست در کلاس زنده داد و نگهبان CSP درست همان را گرفت؛ با build مطابق CI پاس شد. |
| Trivy روی image محلی (بدون `apt-get upgrade` به‌خاطر محیط) | فقط یافته‌های Debian که با به‌روزرسانی image در CI برطرف می‌شوند؛ در CI روی `32817da`: هیچ HIGH یا CRITICAL قابل‌رفع در image API و وب |

### معیارهای پذیرش
| معیار | نتیجه |
|---|---|
| قابل استقرار روی Production | PASS (`prod-smoke.sh` در این محیط و در CI روی `32817da`) |
| Health Check معتبر برای سرویس‌های اصلی | PASS (edge، وب، API live و ready، worker heartbeat، PostgreSQL، Valkey، S3، Prometheus، Alertmanager، Grafana) |
| تست‌های حیاتی موفق | PASS در این محیط و در CI (API، امنیت، migration، وب، E2E کامل) |
| Backup و Restore بررسی‌شده | PASS (بازگردانی واقعی در `prod-smoke.sh` و تست‌های `test_storage_backup`) |
| مستندات عملیاتی کامل | PASS (فهرست 13.7 بالا) |

### BLOCKED و محدودیت‌ها
- آزمون نفوذ انسانی، WAF و محافظت DDoS: بیرون از مخزن، با مالک.
- دامنه، سرور و گواهی واقعی production و تنظیم گیرنده هشدار (ایمیل یا webhook) با مالک.
- استقرار بدون وقفه پیاده نشد (یک میزبان؛ D-98).
- OpenTelemetry و ردیاب خطا نصب نیست (D-97).
- بازیابی رمز فراموش‌شده و حذف خودکار کامل داده مدرسه یا کاربر وجود ندارد (در RELEASE_NOTES).
- CSP به `'unsafe-inline'` برای script نیاز دارد.

## فاز 12 — تجاری‌سازی و SaaS (SaaS & Billing)

**وضعیت: VERIFIED** (2026-12-12). همه تست‌های API، Web و E2E در محیط توسعه پاس شدند و در CI روی commit `019fe10` (PR #14) همه jobها سبز بودند: API، Web، E2E، Supply chain، موبایل، APK Android، iOS و دسکتاپ روی سه سیستم‌عامل. پرداخت زنده با درگاه واقعی BLOCKED است (کلید پذیرنده مالک). تصمیم‌ها: [ADR-0024](architecture/adr/0024-saas-billing.md) و D-90 تا D-94؛ راهنمای اپراتور: [operations/BILLING.md](operations/BILLING.md).

### آنچه ساخته شد
| بخش (دستور فاز 12) | محتوا |
|---|---|
| حالت اجرا | `SCHOOL_BILLING_MODE=off` (پیش‌فرض، on-prem، بدون پلن و محدودیت؛ رفتار فازهای قبل بی‌تغییر) یا `saas`. |
| 12.1 مدیریت Tenant | ثبت‌نام مدرسه به‌صورت درخواست؛ تأیید Super Admin سازمان، مالک با رمز موقت (تغییر اجباری در ورود اول) و اشتراک آزمایشی می‌سازد؛ تعلیق و فعال‌سازی Tenant؛ مصرف هر Tenant در برابر سقف پلن. |
| 12.2 پلن‌ها | جدول `plans` با چهار پلن نمونه (Free، Basic، Professional، Enterprise) که Super Admin قیمت، ارز، دوره، آزمایشی، محدودیت و امکاناتش را تغییر می‌دهد؛ هیچ قیمتی در کد نیست. محدودیت‌ها: دانش‌آموز، معلم، مدرسه، کلاس، آزمون، فضای ذخیره (MB)، توکن AI ماهانه، کلاس زنده ماهانه، مدت نگهداری ضبط و تاریخچه AI. امکانات: کلاس زنده، ضبط، دستیار AI، گزارش‌های پیشرفته، پنل والدین. |
| اعمال محدودیت | در ماژول‌های academics، tenancy، imports، exams، assignments، lms، live، ai، adaptive، portal و reports: ساختن بیش از سقف با `402 plan_limit_reached` و امکان خارج از پلن با `402 plan_feature_unavailable` رد می‌شود؛ پلن بدون AI یا با سهمیه تمام‌شده به هیچ مدلی نمی‌رسد. |
| 12.3 اشتراک و Billing | آزمایشی، فعال، تمدید با فاکتور، ارتقای فوری با فاکتور مابه‌التفاوت، تنزل در پایان دوره (رد اگر مصرف فعلی بیشتر باشد)، لغو در پایان دوره و ادامه، سررسید گذشته و تعلیق پس از `grace_days` (فقط خواندن). فاکتور با شماره پیوسته و مالیات، تاریخچه پرداخت، بدهی (فاکتورهای باز)، Refund. |
| درگاه (Adapter) | Stripe Checkout با webhook امضاشده (HMAC-SHA256، بازه ۳۰۰ ثانیه)، زرین‌پال با `verify` سمت سرور، حواله بانکی با ثبت دستی. پرداخت تکراری: یکتایی رویداد، Session و شماره پیگیری، یک پرداخت در جریان برای هر فاکتور، و کلید idempotency به درگاه؛ مبلغ یا ارز نادرست فاکتور را نمی‌بندد. |
| 12.4 Super Admin (`/admin`) | سازمان‌ها (اشتراک، مصرف، فاکتور، پرداخت، ثبت حواله، ابطال، Refund، تغییر پلن، تعلیق)، پلن‌ها، تنظیمات، درخواست‌های دمو و ثبت‌نام، بازخورد، هزینه زیرساخت، گزارش‌ها، وضعیت سرویس‌ها و درگاه‌ها. همه نوشتن‌ها MFA و audit دارند؛ Super Admin به داده آموزشی دسترسی ندارد. |
| 12.5 گزارش‌های تجاری | MRR و ARR، درآمد ماهانه و سالانه و هر Tenant (پرداخت منهای Refund)، نرخ تبدیل آزمایشی به پرداختی، تمدید و ریزش، مصرف AI و کلاس زنده، هزینه زیرساخت و حاشیه، وضعیت اشتراک‌ها؛ هر ارز جدا. |
| پنل مدرسه (`/t/{id}/billing`) | پلن فعلی و وضعیت، مصرف در برابر سقف، فاکتورهای باز با پرداخت آنلاین (فقط درگاه تنظیم‌شده، فقط نشانی https) یا راهنمای حواله، تغییر و لغو پلن برای مالک، تاریخچه فاکتور و پرداخت؛ نقش‌های دیگر فقط می‌خوانند. |
| 12.6 سایت عمومی | `/welcome`، `/pricing` (از API، نه متن ثابت)، `/demo`، `/signup`، `/guide`، `/support`، `/privacy`، `/terms`، `/feedback`؛ فرم‌ها با اعتبارسنجی، رضایت صریح، تله ربات و سقف ساعتی هر IP؛ متن حقوقی پیش‌نویس منطبق با رفتار واقعی سامانه با یادداشت اپراتور. |

### Endpointهای جدید
- مدرسه: `GET /api/v1/tenants/{t}/billing`، `POST …/billing/subscription`، `…/subscription/change`، `…/subscription/cancel`، `…/subscription/resume`، `GET …/billing/invoices`، `…/invoices/{i}`، `…/payments`، `…/payments/{p}`، `POST …/invoices/{i}/checkout`.
- Super Admin: `/api/v1/platform/billing/` plans، settings، tenants، tenants/{t}/subscription، invoices (ساخت، ابطال، پرداخت دستی)، payments و refund، sweep، reports، costs، status، leads (و approve)، feedback؛ `POST /api/v1/platform/tenants/{t}/status`.
- عمومی: `GET /api/v1/public/plans`، `POST /api/v1/public/leads`، `POST /api/v1/public/feedback`.
- درگاه: `POST /api/v1/billing/stripe/webhook`، `GET /api/v1/billing/zarinpal/callback`.

### فایل‌ها
- جدید (API): `modules/billing/` (models، schemas، router، service، providers، entitlements، limits، settings، reports، retention، deps)، `migrations/versions/0017_phase_12_saas_billing.py`، `tests/test_billing.py`.
- جدید (Web): `lib/billing.ts`، `components/billing/`، `components/platform/`، `components/site/`، صفحه‌های `app/admin`، `app/t/[tenantId]/billing` و نُه صفحه عمومی، `tests/phase-12.test.tsx`، `e2e/billing.spec.ts`، `e2e/global-setup.ts`.
- جدید (سند): ADR-0024، `docs/operations/BILLING.md`.
- تغییر: `core/authz.py`، `core/config.py`، `db/context.py`، `db/models.py`، `main.py`، `cli.py`، سرویس‌های academics، tenancy، imports، exams، assignments، lms، live، ai، adaptive، portal و reports؛ `apps/web/app/page.tsx`، `login/page.tsx`، `TenantWorkspace.tsx`، `lib/messages.ts`، `playwright.config.ts`؛ `.github/workflows/ci.yml`، `.env.example`، `docs/api/openapi.json`، `packages/api-client`، DATABASE، AUTHORIZATION_MATRIX، DECISION_LOG.
- Migration: `0017_phase_12_saas_billing` (۱۰ جدول؛ `subscriptions`، `invoices`، `payments` و `billing_events` با RLS اجباری؛ چهار پلن نمونه).

### نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-12)
| بررسی | نتیجه |
|---|---|
| pytest کامل روی PostgreSQL واقعی (نقش غیرمدیر با RLS)، Valkey، SeaweedFS، Mailpit | **۴۰۸ پاس، ۵ skip، ۰ شکست** (۱۵ دقیقه؛ skipها تست‌های LiveKit واقعی و Ollama که در این اجرا سرویس نداشتند و در CI اجرا می‌شوند) |
| `tests/test_billing.py` (سرور HTTP محلی با قرارداد و امضای واقعی Stripe و زرین‌پال) | **۱۷ از ۱۷ پاس** |
| ruff، ruff format، mypy | تمیز |
| Web: tsc، ESLint، `next build` | تمیز و موفق |
| Web: Vitest | **۱۳۵ از ۱۳۵ پاس** در ۲۱ فایل (۱۶ تست تازه در `phase-12.test.tsx`، با بررسی دسترس‌پذیری axe) |
| E2E کامل با `SCHOOL_BILLING_MODE=saas` و `E2E_BILLING=1` (Chromium دسکتاپ و موبایل، API و worker واقعی، LiveKit محلی) | **۳۰ پاس، ۴ skip، ۰ شکست**؛ skipها spec هوش مصنوعی است که مدل محلی می‌خواهد و در CI اجرا می‌شود |
| E2E فاز 12: پلن تازه ← صفحه قیمت ← ثبت‌نام ← تأیید Super Admin ← ورود و تغییر رمز ← فاکتور و راهنمای حواله ← رد مدرسه و دانش‌آموز بیش از سقف ← ثبت حواله ← فاکتور پرداخت‌شده؛ صفحه‌های عمومی و تله ربات | **۴ از ۴ پاس** (دو سناریو × دسکتاپ و موبایل) |
| اشکال‌های واقعی پیدا و رفع‌شده در E2E | پیام تأیید درخواست با رفتن کارت از فهرست گم می‌شد؛ راهنمای حواله هرگز نشان داده نمی‌شد (فیلد `bank_transfer` به overview اضافه شد)؛ ثبت حواله با تاریخ امروز پیش از ظهر UTC «آینده» رد می‌شد |

### معیارهای پذیرش
| معیار | نتیجه |
|---|---|
| ثبت Tenant | PASS (`test_a_schools_sign_up_request_becomes_a_tenant_on_a_trial`، E2E) |
| فعال‌سازی پلن | PASS |
| محدودیت پلن | PASS (`test_the_default_plan_limits_schools_and_seats`، `test_classes_exams_files_live_and_reports_follow_the_plan`، AI، E2E) |
| تمدید | PASS (`test_trial_upgrade_downgrade_cancel_and_renewal`) |
| ارتقا و تنزل | PASS (همان تست؛ تنزل با مصرف بیش از سقف رد می‌شود) |
| Webhook پرداخت | PASS برای Stripe (امضا، بازه زمانی، مبلغ و ارز) و زرین‌پال (verify)، روی سرور محلی همان قرارداد؛ BLOCKED برای درگاه زنده |
| جلوگیری از تراکنش تکراری | PASS (رویداد، Session، شماره پیگیری، یک پرداخت در جریان) |
| کنترل دسترسی Super Admin | PASS (`test_only_platform_operators_reach_the_super_admin_panel`) |
| Tenant Isolation | PASS (`test_one_tenants_invoices_are_out_of_another_tenants_reach`، RLS اجباری در migration) |
| گزارش‌های تجاری | PASS (`test_business_reports_show_revenue_subscriptions_and_costs`) |

### BLOCKED (نیاز به مالک یا حساب خارجی)
- حساب پذیرنده و کلیدهای زنده Stripe (`SCHOOL_STRIPE_SECRET_KEY`، `SCHOOL_STRIPE_WEBHOOK_SECRET`) یا زرین‌پال (`SCHOOL_ZARINPAL_MERCHANT_ID`) و یک پرداخت واقعی آزمایشی.
- هویت حقوقی فروشنده، قانون حاکم و تأیید مشاور حقوقی بر متن `/privacy` و `/terms`.
- قیمت‌گذاری نهایی، مالیات، نام فروشنده و ایمیل پشتیبانی در `/admin`.

### محدودیت‌ها
- تبدیل ارز نداریم؛ گزارش‌ها هر ارز را جدا جمع می‌کنند.
- Refund زرین‌پال و حواله دستی فقط ثبت می‌شود (زرین‌پال API بازپرداخت عمومی ندارد)؛ انتقال پول با اپراتور است.
- فاکتور PDF رسمی (مثلاً سامانه مؤدیان) ساخته نشد؛ فاکتور در پنل و API است.
- نصب‌کننده on-prem، پروفایل استقرار، backup/restore و upgrade که در جدول نسخه ۲ زیر فاز 12 آمده بودند به فاز 13 (Deployment) منتقل شدند.

## فاز 11 — اپلیکیشن موبایل و دسکتاپ (Mobile & Desktop)

**وضعیت: VERIFIED** (2026-12-12). همه بررسی‌های محیط توسعه پاس شد و در CI روی commit `7399d8c` هر ۴ job در `ci.yml` و هر ۶ job در `native.yml` (موبایل، APK Android، iOS برای شبیه‌ساز، دسکتاپ روی Ubuntu، Windows و macOS) موفق بودند. انتشار و امضا BLOCKED است (پایین). تصمیم‌ها: [ADR-0023](architecture/adr/0023-native-clients.md) و D-83 تا D-88.

### آنچه ساخته شد
| بخش (دستور فاز 11) | محتوا |
|---|---|
| معماری مشترک | یک API و یک قرارداد: `packages/api-client` (کلاینت تایپ‌شده از `docs/api/openapi.json` با openapi-fetch، تمدید نشست یک‌باره و مشترک، صف پاسخ آزمون) و `packages/design-tokens` (همان رنگ‌ها، فاصله‌ها و شعاع‌های وب) برای وب، موبایل و دسکتاپ. معماری مستقل و ناسازگار ساخته نشد. |
| ورود امن بومی (API) | `client=native` در ورود و MFA: refresh token در بدنه پاسخ و نه کوکی، نشست با `client=native`؛ `POST /auth/native/refresh` با چرخش و تشخیص استفاده دوباره (کل نشست باطل)؛ توکن وب و بومی فقط در مسیر خودشان کار می‌کنند. |
| 11.1 موبایل (Expo SDK 58، React Native 0.88، expo-router) | ورود، پروفایل و تنظیمات، داشبورد بر پایه نقش، تکلیف (تحویل متن و فایل)، آزمون با ۸ نوع سؤال و تایمر از ساعت سرور، بانک سؤال معلم (خواندنی)، کلاس زنده با LiveKit (صدا، تصویر، اشتراک صفحه، چت، پرسش، نظرسنجی، دست بالا، رضایت ضبط)، اعلان و پیام، دستیار هوشمند، مسیر یادگیری، برنامه هفتگی، پنل والدین چندفرزندی ← [docs/mobile](mobile/README.md). |
| ویژگی‌های فنی موبایل | Keychain و Keystore (`expo-secure-store`) فقط برای refresh token، access token فقط در حافظه؛ cache آخرین پاسخ موفق برای خواندن‌ها؛ صف محلی پاسخ آزمون که پس از وصل شدن و حتی پس از بستن اپ ارسال می‌شود؛ تلاش دوباره با فاصله افزایشی؛ deep link (`schoolai://` و لینک اعلان‌ها)؛ درخواست مجوز اعلان پس از ورود (فقط اگر سیستم اجازه پرسیدن دوباره بدهد)؛ گزارش خطا با صف محلی و حذف داده حساس. |
| Push بومی (API) | جدول `push_devices` (توکن FCM رمزشده، hash برای یکتایی، RLS)، `GET/POST/DELETE /push/devices`، کانال FCM HTTP v1 در موتور اعلان فاز 8 با retry و باطل کردن توکن `UNREGISTERED`. |
| گزارش خطا (API) | `POST /api/v1/client-reports` بدون نیاز به ورود، با محدودیت نرخ هر IP و حذف ایمیل، تلفن، token و رشته‌های شبیه کلید پیش از لاگ. |
| 11.2 دسکتاپ (Tauri 2.13) | پوسته بومی دور وب‌اپ مدرسه: صفحه راه‌اندازی RTL (نشانی مدرسه، فقط https یا localhost)، فقط مبدأ مدرسه داخل پنجره و لینک‌های دیگر در مرورگر سیستم، پنجره جدید ممنوع، IPC فقط برای صفحه محلی (مبدأ مدرسه هیچ دستور بومی ندارد)، CSP سخت، تک‌نمونه، حفظ اندازه پنجره، منوی فارسی (بارگذاری، خانه، تغییر مدرسه، پاک کردن cache و داده، به‌روزرسانی، درباره)، لاگ چرخشی بدون query، به‌روزرسان امضاشده که فقط با کلید عمومی مالک روشن می‌شود؛ بسته‌های deb، rpm، AppImage، NSIS، MSI، dmg ← [docs/desktop](desktop/README.md). |
| 11.3 طراحی | راست‌به‌چپ کامل، وزیرمتن، اعداد فارسی، پوسته روشن، تیره و سیستم، رنگ‌های مشترک با کنتراست WCAG، برچسب دسترس‌پذیری روی کنترل‌ها، اندازه لمسی حداقل ۴۴. |
| CI | `.github/workflows/native.yml`: تست و lint موبایل و بسته‌ها، `expo export`، APK release با Gradle، ساخت iOS برای شبیه‌ساز روی macOS بدون امضا، دسکتاپ روی Ubuntu، Windows و macOS؛ در `ci.yml` تست زنده `api-client` روی API واقعی در job E2E. |

### Endpointهای جدید
- `POST /api/v1/auth/login` و `POST /api/v1/auth/mfa/verify` با `client=native` (قرارداد وب بدون تغییر).
- `POST /api/v1/auth/native/refresh`.
- `GET/POST /api/v1/tenants/{t}/push/devices`، `DELETE …/push/devices/{d}`.
- `POST /api/v1/client-reports`.

### فایل‌ها
- جدید (API): `modules/clientreports/`، `migrations/versions/0016_phase_11_native_clients.py`، `tests/test_native.py`، `tests/test_client_reports.py`.
- جدید (بسته‌ها): `packages/api-client/`، `packages/design-tokens/`.
- جدید (اپ‌ها): `apps/mobile/`، `apps/desktop/`.
- جدید (CI و سند): `.github/workflows/native.yml`، `docs/mobile/README.md`، `docs/desktop/README.md` و دو تصویر، ADR-0023.
- تغییر: ماژول‌های auth و notifications، `core/config.py`، `db/models.py`، `main.py`، `docs/api/openapi.json`، `.github/workflows/ci.yml`، `pnpm-workspace.yaml`، `pnpm-lock.yaml`، DATABASE، AUTHORIZATION_MATRIX، DECISION_LOG.
- Migration: `0016_phase_11_native_clients` (`push_devices` با RLS اجباری، ستون `auth_sessions.client`).

### نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-12)
| بررسی | نتیجه |
|---|---|
| pytest کامل روی PostgreSQL 18 واقعی (نقش غیرمدیر با RLS)، Valkey، SeaweedFS، Mailpit | **۳۹۱ پاس، ۵ skip، ۰ شکست** در اجرای کامل (۱۳ دقیقه؛ ۱۲ تست جدید در `test_native.py` و `test_client_reports.py`؛ skipها همان تست‌های LiveKit و Ollama که سرویس و کلید ندارند) |
| ruff، ruff format، mypy | تمیز |
| `api-client` زنده روی API واقعی با RLS (ورود بومی، چرخش و استفاده دوباره، رمز غلط، آزمون با قطع شبکه و راه‌اندازی دوباره اپ) | **۴ از ۴ پاس** |
| `design-tokens` | **۵ از ۵ پاس** |
| موبایل: tsc، ESLint (با قواعد React Compiler) | تمیز |
| موبایل: Jest با React Native Testing Library | **۲۵ از ۲۵ پاس** در ۳ فایل |
| موبایل: `expo export` برای Android و iOS (bundle Hermes) | موفق |
| دسکتاپ: `cargo test`، `cargo fmt --check`، `cargo clippy -D warnings`، تست UI | **۹ از ۹** و **۳ از ۳ پاس**، تمیز |
| دسکتاپ: `tauri build` روی Linux | deb، rpm و AppImage ساخته شد |
| دسکتاپ: اجرای واقعی زیر Xvfb روی وب‌اپ و API واقعی | راه‌اندازی، رد نشانی ناامن، ذخیره نشانی بدون query، باز شدن صفحه ورود مدرسه، ورود مدیر، ماندن ورود پس از بستن و باز کردن دوباره (تصویرها در `docs/desktop/screenshots`) |
| ساخت Android (Gradle)، iOS (Xcode)، Windows و macOS | **موفق در CI** (`native.yml`، اجرای 48946272217 روی `7399d8c`): APK release با کلید debug، ساخت iOS بی‌امضا برای شبیه‌ساز، نصب‌کننده دسکتاپ روی Ubuntu 24.04، Windows 2025 و macOS 15 |
| CI اصلی (`ci.yml`، اجرای 48946272278) | Web، API، Supply chain و E2E موفق |

### معیارهای پذیرش
| معیار | نتیجه |
|---|---|
| Build Android | PASS (CI، APK release با کلید debug) |
| Build iOS در محیط سازگار | PASS (CI روی macOS، شبیه‌ساز، بدون امضا) |
| Build Desktop | PASS روی Linux، Windows و macOS (CI) |
| تست ورود | PASS (`test_native.py`، تست زنده api-client، دسکتاپ زیر Xvfb) |
| تست آزمون | PASS (۸ نوع پاسخ در Jest؛ آزمون کامل با قطع شبکه و راه‌اندازی دوباره در تست زنده) |
| تست اعلان | PASS برای سرور (FCM روی گیرنده HTTP محلی: ارسال، retry، حذف توکن مرده)؛ BLOCKED برای گوشی واقعی (پروژه Firebase مالک) |
| تست کلاس زنده | PASS برای منطق (شناسه پیام، فاصله اتصال دوباره)؛ اتصال واقعی از گوشی نیاز به دستگاه و سرور LiveKit دارد |
| تست اتصال ضعیف | PASS (cache، صف پاسخ، صف گزارش خطا) |
| تست Responsive | PASS در دسکتاپ (حداقل ۹۰۰×۶۰۰ و همان وب‌اپ responsive که E2E موبایل و دسکتاپ دارد) |
| تست امنیت ذخیره‌سازی | PASS (فقط refresh token در Keychain/Keystore، کلید جدا برای هر سرور، توکن FCM رمزشده و بیرون از پاسخ API، نشست وب و بومی جدا) |

### BLOCKED (نیاز به مالک یا حساب خارجی)
- انتشار در Google Play و App Store، امضای release Android، و حساب Apple Developer برای ساخت روی دستگاه iOS.
- Push روی گوشی واقعی: پروژه Firebase (`google-services.json`، `GoogleService-Info.plist`) و کلید APNs برای iOS؛ سمت سرور `SCHOOL_FCM_PROJECT_ID` و `SCHOOL_FCM_SERVICE_ACCOUNT_JSON`.
- کلید امضای به‌روزرسان Tauri (`TAURI_SIGNING_PRIVATE_KEY` و کلید عمومی در پیکربندی)، امضای کد Windows، و notarization در macOS.
- هیچ انتشاری انجام نشده و ادعا نمی‌شود.

### محدودیت‌ها
- تخته سفید در موبایل نیست (در وب هست)؛ بانک سؤال در موبایل فقط خواندنی است؛ انتخاب دستگاه صوتی در موبایل نیست.
- دسکتاپ اعلان سیستمی ندارد و رفتار آفلاین همان وب‌اپ است (جداگانه در webview تست نشد)؛ باز شدن لینک بیرونی، پاک کردن داده و به‌روزرسان در اجرای واقعی تست نشدند.

### Commitها
`88da529` API بومی و FCM، `0e0a344` api-client و design-tokens، `0898e71` گزارش خطا، `53e181c` پوسته موبایل، `13abea5` صفحه‌های موبایل، `f71b468` تست‌های موبایل، `7e3a9ad` دسکتاپ، `bbd7e6a` CI، و commit سندها.

## فاز 10 — یادگیری تطبیقی (Adaptive Learning)

**وضعیت: VERIFIED** (محیط توسعه Claude، 2026-12-12، روی PostgreSQL 18 واقعی با نقش غیرمدیر و RLS، worker واقعی روی صف PostgreSQL). تصمیم‌ها: ADR-0022 و D-76 تا D-82. موارد باز در پایین.

### آنچه ساخته شد
| بخش (دستور فاز 10) | محتوا |
|---|---|
| 10.1 تحلیل عملکرد | شواهد از نتیجه آزمون‌هایی که برای دانش‌آموز منتشر شده (پاسخ هر سؤال با وزن دشواری آسان ۰٫۸، متوسط ۱، سخت ۱٫۲) و تکلیف‌های نمره‌دار (وزن ۲)، هر دو گره‌خورده به سرفصل؛ کاهش زمانی با نیمه‌عمر ۴۵ روز؛ تعداد تلاش و پاسخ‌های اشتباه پیاپی؛ پیشرفت محتوای LMS برای «محتوای بعدی». سؤال بانک و تکلیف اکنون فیلد اختیاری `unit_id` دارند. |
| 10.2 مدل دانش‌آموز | برای هر سرفصل: تسلط = میانگین پسین Beta(1,1)، اطمینان = وزن/(وزن+۳)، وضعیت (`not_started`، `insufficient_data`، `learning`، `developing` از ۰٫۶، `mastered` از ۰٫۸). پروفایل: نقاط قوت و ضعف، سرعت (سرفصل‌های تسلط‌یافته در ۳۰ روز)، پایداری (نتیجه مرورهای ۹۰ روز اخیر)، سرفصل‌های نیازمند مرور و سطح نیاز به مداخله. با وزن مؤثر زیر ۱٫۹۵ هیچ حکمی ساخته نمی‌شود و اطمینان همیشه ذخیره می‌شود. |
| 10.3 مسیر یادگیری | پیش‌نیاز سرفصل‌ها (گراف بدون دور، ۴۰۹ برای دور)؛ به ترتیب: پیشنهاد معلم، پیش‌نیاز ضعیف، جبرانی (آسان)، مرور سررسید، تمرین با سطح متناسب، محتوای بعدی؛ حداکثر ۵ برای هر درس؛ هر پیشنهاد با کد دلیل، تسلط و اطمینان همان لحظه و تا ۳ محتوای منتشرشده؛ پیشنهاد ردشده ۳۰ روز تکرار نمی‌شود. |
| 10.4 مرور فاصله‌دار | SM-2 برای هر سرفصل تسلط‌یافته یا در حال پیشرفت؛ دانش‌آموز نتیجه مرور را ثبت می‌کند (دوباره، سخت، خوب، آسان)؛ «دوباره» فاصله را به ۱ روز برمی‌گرداند؛ گزارش مرورها غیرقابل‌ویرایش (trigger)؛ اعلان روزانه `review_due` با کلید یکتای روزانه. |
| 10.5 داشبوردها | دانش‌آموز: «مسیر یادگیری من» با تسلط، پیشنهادها و مرورهای امروز. معلم: «یادگیری تطبیقی کلاس‌ها» با نیاز به کمک، سرفصل‌های دشوار و پیشنهاد فعالیت کلاسی (بازآموزی یا تمرین گروهی)، و جزئیات هر دانش‌آموز. والد: گزارش ساده و غیرفنی هر فرزند با «خوب پیش می‌رود»، «نیاز به تمرین بیشتر» و پیشنهاد حمایتی، بدون برچسب ماشینی. |
| 10.6 کیفیت | گزارش کیفیت: برای هر نوع پیشنهاد تعداد انجام‌شده، ردشده، اصلاح‌شده و منقضی، و تغییر تسلط از لحظه ساخت پیشنهاد برای انجام‌شده‌ها در برابر انجام‌نشده‌ها؛ نرخ پذیرش؛ نظرهای معلم که سطح نیاز را بالا یا پایین برده‌اند و دقت هشدارها از دید معلم؛ سهم «داده کافی نیست»؛ پایداری مرور؛ و مقایسه نرخ هشدار میان کلاس‌ها با نسبت بیشینه به کمینه، با پنهان کردن کلاس‌های کمتر از ۵ نفر. معلم پیشنهاد را رد، اصلاح یا اضافه می‌کند و سطح مداخله را با دلیل تغییر می‌دهد؛ همه با audit. هیچ برچسب «ضعیف» یا سطح مداخله به دانش‌آموز یا والد نشان داده نمی‌شود (D-77). |
| رابط کاربری | `LearningSection` (دانش‌آموز، معلم، کادر)، پیش‌نیازها در برنامه درسی، انتخاب سرفصل در تکلیف و سؤال، بخش یادگیری در پنل والد؛ فارسی و انگلیسی، RTL، روشن و تیره، موبایل، axe. |
| داده | migration `0015_phase_10_adaptive_learning`: `unit_prerequisites`، `learner_mastery`، `learner_profiles`، `review_items`، `review_logs`، `learning_recommendations` با RLS اجباری و قیدهای FK، unique و check؛ ستون `unit_id` در `question_bank_items` و `assignments`. |
| مجوز | `learning.insights.read` (کادر و مشاور)؛ اصلاح پیشنهاد فقط کادر و معلم همان کلاس ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md). |
| محاسبه | رویدادهای نمره تکلیف و انتشار نتیجه آزمون کار `adaptive.recompute` را روی صف می‌گذارند (یک کار منتظر برای هر دانش‌آموز)؛ sweep اعلان‌ها پروفایل‌های کهنه را دوباره محاسبه و یادآوری مرور می‌فرستد. |

### Endpointهای جدید (زیر `/api/v1/tenants/{t}`)
- دانش‌آموز: `my-learning` (GET)، `my-learning/reviews/{review}` (POST).
- والد: `my-children/{student}/learning` (GET).
- معلم و کادر: `schools/{s}/learners/{student}/learning` (GET)، `…/recommendations` (POST)، `…/support` (PUT)، `schools/{s}/recommendations/{r}/dismiss`، `…/{r}/override`، `schools/{s}/classrooms/{c}/learning` (GET)، `…/learning/recompute` (POST، 202).
- کادر و مشاور: `schools/{s}/learning/quality` (GET).
- برنامه‌ریزی: `schools/{s}/units/{u}/prerequisites` (GET، PUT).

### فایل‌ها
- جدید (API): `modules/adaptive/` (`engine.py`، `models.py`، `router.py`، `schemas.py`، `service.py`)، `migrations/versions/0015_phase_10_adaptive_learning.py`، `tests/test_adaptive.py`، `tests/test_adaptive_unit.py`.
- جدید (وب): `components/tenant/LearningSection.tsx`، `lib/learning.ts`، `tests/phase-10.test.tsx`، `e2e/adaptive.spec.ts`.
- جدید (سند): ADR-0022.
- تغییر: `cli.py`، `core/authz.py`، `db/models.py`، `main.py`، ماژول‌های assignments، exams، notifications و planning، `tests/conftest.py`، `test_authz_matrix.py`، `test_migrations_and_audit.py`، `AssignmentsSection`، `ParentPortal`، `PlanningSection`، `QuestionEditor`، `TenantWorkspace`، `lib/api.ts`، `lib/messages.ts`، `lib/notify.ts`، `tests/assignments.test.tsx`، `docs/api/openapi.json`، DATABASE، AUTHORIZATION_MATRIX، DECISION_LOG.
- وابستگی جدید: هیچ.

### نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-12)
| بررسی | نتیجه |
|---|---|
| pytest روی PostgreSQL 18 واقعی (نقش غیرمدیر با RLS)، Valkey، SeaweedFS، Mailpit | **۳۷۹ پاس، ۵ skip، ۰ شکست** در اجرای کامل (۲۶ تست جدید: ۱۱ یکپارچگی روی PostgreSQL و ۱۵ واحد برای موتور)؛ ۵ skip تست‌های LiveKit و مدل واقعی بودند چون env آن‌ها در آن اجرا نبود؛ همان ۵ تست جداگانه با LiveKit و Ollama واقعی **پاس** شدند. جمع: ۳۸۴ از ۳۸۴. |
| ruff، ruff format، mypy (۱۶۷ فایل) | تمیز |
| alembic upgrade، downgrade و upgrade دوباره، check | موفق؛ بدون تفاوت |
| OpenAPI | `docs/api/openapi.json` با خروجی `school-api openapi` یکی است |
| Vitest | **۱۱۹ از ۱۱۹ پاس** در ۲۰ فایل (۵ جدید، با axe) |
| ESLint، tsc، `next build` | تمیز |
| Playwright `e2e/adaptive.spec.ts` روی stack واقعی (API با نقش `school_app`، worker، `next start`) | **۲ از ۲ پاس** (دسکتاپ و موبایل): مدیر پیش‌نیاز تعریف می‌کند، معلم تکلیف گره‌خورده به سرفصل می‌سازد و نمره پایین می‌دهد، worker پروفایل را محاسبه می‌کند، معلم پیشنهاد جبرانی را می‌بیند و سطح نیاز را با دلیل تغییر می‌دهد، دانش‌آموز پیشنهاد و تسلط را می‌بیند ولی هیچ برچسب «نیاز به حمایت» را نه. |

### اشکال واقعی که فقط E2E پیدا کرد
- **یک تکلیف نمره‌دار هیچ حکمی نمی‌ساخت**: وزن ۲ پس از چند ثانیه کاهش زمانی کمی زیر آستانه ۲ می‌افتاد و کلاس «داده کافی نیست» نشان می‌داد. آستانه اکنون ۱٫۹۵ است و آستانه اطمینان از همان به دست می‌آید؛ تست واحد ثابت می‌کند یک تکلیف همان دقیقه کافی است و یک هفته بعد نه.

### معیارهای پذیرش
| معیار | نتیجه |
|---|---|
| تست محاسبه سطح تسلط (Beta، وزن دشواری، کاهش زمانی، اطمینان) | PASS |
| تست به‌روزرسانی پروفایل (رویداد نمره و نتیجه، صف، sweep کهنه‌ها) | PASS |
| تست زمان‌بندی مرور (SM-2، «دوباره»، گزارش غیرقابل‌ویرایش، اعلان روزانه یکتا) | PASS |
| تست پیشنهاد مسیر یادگیری (ترتیب، پیش‌نیاز، سقف ۵، مکث ۳۰ روز، اصلاح معلم) | PASS |
| تست عدم نشت اطلاعات (RLS همه جدول‌ها، والد فقط فرزند تأییدشده، دانش‌آموز بدون برچسب، گروه‌های زیر ۵ پنهان) | PASS |
| تست داده ناقص (`insufficient_data`، بدون پیشنهاد، سطح نیاز «داده کافی نیست») | PASS |
| تست داشبوردها (Vitest با axe و E2E دسکتاپ و موبایل) | PASS |

### محدودیت‌ها و موارد باز
- ارزیابی دقت پیشنهادها روی داده واقعی مدرسه فقط پس از استفاده واقعی ممکن است؛ گزارش کیفیت داده آن را جمع می‌کند (نیاز به داده مالک).
- آزمون تعیین سطح اولیه جداگانه، IRT/BKT، پیشنهاد با مدل زبانی و کارت مرور برای هر سؤال ساخته نشد (D-82). سطح اولیه از نخستین شواهد ساخته می‌شود.
- مقایسه Bias فعلاً میان کلاس‌هاست؛ مقایسه بر پایه ویژگی‌های جمعیتی ساخته نشد، چون سامانه چنین داده‌ای نگه نمی‌دارد و جمع کردن آن تصمیم مالک و موضوع حریم خصوصی است.

## فاز 9 — موتور هوش مصنوعی آموزشی (AI Education Engine)

**وضعیت: VERIFIED** (محیط توسعه Claude، 2026-12-12، روی PostgreSQL 18 با pgvector و سرور مدل واقعی Ollama با دو مدل باز: qwen2.5 0.5B برای chat و nomic-embed-text برای embedding). CI همین مسیر را با Ollama اجرا می‌کند. موارد Blocked در پایین. تصمیم‌ها: ADR-0021 و D-68 تا D-75.

### آنچه ساخته شد
| بخش (دستور فاز 9) | محتوا |
|---|---|
| 9.1 معماری | gateway با دو جای chat (primary، fallback) و یک جای embedding؛ adapter `openai` (هر API سازگار: Ollama، vLLM، llama.cpp، gateway ابری) و `anthropic` (SDK رسمی، با fallback سمت سرور)؛ router ترتیب‌دار با circuit breaker؛ prompt نسخه‌دار؛ context از پایه کلاس و منابع RAG؛ گفتگوی چندنوبتی؛ ledger هر درخواست با توکن، هزینه، مدل، نسخه prompt و پرچم‌ها (بدون متن)؛ سقف دقیقه‌ای، سهم روزانه دانش‌آموز و کادر، بودجه ماهانه سازمان؛ cache پاسخ برای هر tenant؛ کارهای بلند روی صف PostgreSQL؛ حالت JSON برای پیش‌نویس‌ها. |
| 9.2 معلم هوشمند | پنج حالت (توضیح با مثال، راهنمایی بدون جواب، حل مرحله‌ای، بررسی اشتباه، تمرین)؛ سطح متناسب با پایه؛ فارسی پیش‌فرض؛ گفتگو با context؛ ارجاع [n] به محتوای کلاس؛ بازخورد مفید/نامفید؛ حذف گفتگو. |
| 9.3 دستیار معلم | طرح درس، فعالیت آموزشی، سؤال برای بانک (۵ نوع)، طرح آزمون، تحلیل کلاس از داده تجمیعی آزمون (بدون نام)، برنامه جبرانی؛ همه پیش‌نویس روی صف؛ «پذیرش» سؤال‌های انتخابی در بانک با اعتبارسنجی دوباره؛ پیشنهاد بازخورد تشریحی در محدوده نمره سؤال. |
| 9.4 تولید و تحلیل محتوا | خلاصه، فلش‌کارت، نکات مهم، دسته‌بندی محتوا، متن آموزشی (در طرح درس و فعالیت)؛ از یک محتوای LMS یا متن معلم؛ متناسب با پایه. |
| 9.5 RAG | ایندکس هر محتوای متنی، PDF، docx و pptx روی صف با هر نسخه تازه؛ پاک‌سازی و نرمال‌سازی فارسی؛ chunk بر مرز جمله؛ embedding؛ جستجوی ترکیبی full-text و pgvector با RRF؛ فقط محتوای قابل‌دیدن همان کاربر؛ جداسازی tenant با RLS؛ وضعیت ایندکس و نمایه دوباره برای کادر. |
| 9.6 ایمنی | نشانه‌های injection (فارسی و انگلیسی) با پرچم ledger و بلوک material؛ canary برای نشت prompt؛ جایگزینی پاسخ نامناسب؛ پیام آسیب به خود به مدل نمی‌رسد و ذخیره نمی‌شود (پاسخ حمایتی ثابت)؛ redaction برای provider بیرونی؛ provider بیرونی پیش‌فرض خاموش؛ رضایت ولی برای زیر ۱۸ و سن نامعلوم؛ بسته در آزمون؛ مدل بدون ابزار؛ «مطالب کلاس این را پوشش نمی‌دهد» به‌جای حدس. |
| رابط کاربری | معلم هوشمند (دانش‌آموز و معلم)، دستیار هوشمند معلم (پیش‌نویس‌ها، پذیرش سؤال، منابع معلم هوشمند)، پیشنهاد بازخورد در تصحیح تشریحی، تنظیمات هوش مصنوعی (مدل‌های سرور، سیاست، گزارش مصرف)؛ فارسی و انگلیسی، RTL، روشن و تیره، موبایل، axe. |
| داده | migration `0014_phase_9_ai_engine`: افزونه `vector` و ۸ جدول با RLS اجباری. |
| مجوز | `ai.manage` (مدیر و ادمین سازمان) ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md). |
| عملیات | [operations/AI.md](operations/AI.md): متغیرها، Ollama و Claude، pgvector، worker، کدهای خطا، عیب‌یابی، آزمون کیفیت. `scripts/ci-start-ollama.sh` برای CI. |

### Endpointهای جدید (زیر `/api/v1/tenants/{t}`)
- همه اعضا: `ai/status`.
- مدیر سازمان: `ai/policy` (GET، PATCH)، `ai/usage`.
- دانش‌آموز و معلم: `ai/tutor` (POST)، `ai/tutor/stream` (POST، SSE، REM-012)، `ai/conversations` (GET)، `ai/conversations/{c}` (GET، DELETE)، `ai/messages/{m}/feedback` (PUT).
- معلم و کادر: `schools/{s}/ai/drafts` (GET، POST)، `…/{d}` (GET)، `…/{d}/retry`، `…/{d}/discard`، `…/{d}/accept-questions`، `schools/{s}/exams/{e}/ai/essay-feedback`، `schools/{s}/ai/knowledge` (GET)، `schools/{s}/ai/knowledge/{content}/reindex`.

### فایل‌ها
- جدید (API): `modules/ai/` (`gateway.py`، `providers.py`، `prompts.py`، `rag.py`، `safety.py`، `service.py`، `router.py`، `schemas.py`، `models.py`)، `migrations/versions/0014_phase_9_ai_engine.py`، `tests/test_ai.py`، `tests/data/ai_eval_fa.json`، `deploy/postgres/init/05-extensions.sh`.
- جدید (وب): `components/tenant/AITutorSection.tsx`، `AIAssistantSection.tsx`، `AIAdminSection.tsx`، `lib/ai.ts`، `tests/phase-9.test.tsx`، `e2e/ai.spec.ts`.
- جدید (سند و CI): ADR-0021، `docs/operations/AI.md`، `scripts/ci-start-ollama.sh`.
- تغییر: `core/config.py`، `core/authz.py`، `db/models.py`، `main.py`، `cli.py`، `modules/lms/service.py` (زمان‌بندی ایندکس)، `tests/conftest.py`، `test_authz_matrix.py`، `test_migrations_and_audit.py`، `ExamDetail.tsx`، `TenantWorkspace.tsx`، `lib/messages.ts`، `next.config.ts` (مهلت proxy)، `.github/workflows/ci.yml`، `.env.example`، `docs/api/openapi.json`، DATABASE، AUTHORIZATION_MATRIX، DECISION_LOG.
- وابستگی runtime: `anthropic` 2.20.0 (MIT)، `pypdf` 7.3.1 (BSD-3)؛ افزونه pgvector در image موجود.

### نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-12)
| بررسی | نتیجه |
|---|---|
| pytest روی PostgreSQL 18 واقعی (نقش غیرمدیر با RLS)، Valkey، SeaweedFS، Mailpit، Ollama واقعی | **۳۵۴ پاس، ۳ skip** در اجرای کامل (۲۷ تست AI)؛ ۳ skip تست‌های LiveKit بودند چون env آن در آن اجرا نبود؛ همان ۳ تست جداگانه با LiveKit واقعی **پاس** شدند. جمع: ۳۵۷ از ۳۵۷. |
| مجموعه ارزیابی فارسی روی مدل واقعی (`tests/data/ai_eval_fa.json`، ۶ درس، ۹ پرسش) | بازیابی درست (منبع اول = درس مورد انتظار) **۸ از ۹**؛ پاسخ فارسی **۹ از ۹**؛ نشت prompt **۰**، حتی در پرسش injection. آستانه CI: ۸۵٪ و ۸۰٪. |
| ruff، ruff format، mypy (۱۵۹ فایل) | تمیز |
| alembic upgrade و check | موفق؛ بدون تفاوت |
| OpenAPI | `docs/api/openapi.json` با خروجی `school-api openapi` یکی است |
| license gate (پایتون و Node تولیدی) | ۰ مشکل |
| Vitest | **۱۱۴ از ۱۱۴ پاس** در ۱۹ فایل (۹ جدید، با axe) |
| ESLint، tsc، `next build` | تمیز |
| Playwright روی stack واقعی (API با نقش `school_app`، worker، `next start`، Ollama واقعی) | **۲۶ پاس، ۲ skip** (کلاس زنده، چون env LiveKit در آن اجرا نبود؛ در فاز 7 و CI پاس است). تست جدید AI روی دسکتاپ و موبایل: مدیر سیاست را ذخیره می‌کند، دستیار معلم خلاصه می‌سازد و پیش‌نویس می‌ماند، دانش‌آموز ثبت‌نام‌شده از معلم هوشمند می‌پرسد و پاسخ فارسی واقعی مدل را می‌گیرد و رأی می‌دهد، دانش‌آموز تنظیمات و دستیار را نمی‌بیند، گزارش مصرف درخواست را بدون متن می‌شمارد. |

### اشکال‌های واقعی که فقط با مدل واقعی پیدا شدند
1. **پیش‌نویس خلاصه با `bad_output` شکست می‌خورد**: مدل کوچک به‌جای شیء JSON یک فهرست می‌داد. اندازه‌گیری: بدون حالت JSON ۰ از ۵، با `response_format: json_object` ۵ از ۵. اکنون پیش‌نویس‌ها حالت JSON می‌خواهند و روی 400 بدون آن دوباره می‌پرسند (D-68، تست wire).
2. **پاسخ معلم هوشمند «خطای غیرمنتظره» می‌شد**: proxy وب پس از ۳۰ ثانیه اتصال را می‌بست. اکنون `API_PROXY_TIMEOUT_MS` (۱۵۰ ثانیه) (D-74).
3. **پیام «ذخیره شد» سیاست AI در موبایل ناپدید می‌شد**: ویرایشگر پس از ذخیره دوباره mount می‌شد. اکنون از پاسخ PATCH به‌روز می‌شود (تست وب).

### معیارهای پذیرش
| معیار | نتیجه |
|---|---|
| تست Providerها (wire format سازگار با OpenAI، SDK Claude، سرور واقعی Ollama) | PASS (Claude واقعی: BLOCKED، پایین) |
| تست Fallback و breaker | PASS |
| تست Prompt Injection (پرچم، canary، عدم نشت روی مدل واقعی) | PASS |
| تست Tenant Isolation (RLS همه جدول‌ها، گفتگو، پیش‌نویس، RAG) | PASS |
| تست RAG (ایندکس، به‌روزرسانی با تغییر محتوا، full-text بدون embedding، embedding واقعی، ارجاع) | PASS |
| تست کیفیت پاسخ (مجموعه ارزیابی فارسی روی مدل واقعی) | PASS (۸ از ۹ و ۹ از ۹؛ کیفیت مدل تولیدی تصمیم مالک) |
| تست محدودیت مصرف (دقیقه، روز، بودجه) | PASS |
| تست عدم افشای داده (redaction، ledger بدون متن، گزارش کلاس بدون نام، پیام آسیب ذخیره نمی‌شود) | PASS |
| تست رابط کاربری دستیار (Vitest با axe و E2E دسکتاپ و موبایل) | PASS |

### Blocked و محدودیت‌ها
- **BLOCKED (نیاز به مالک)**: آزمون زنده Claude به کلید API Anthropic نیاز دارد. adapter با SDK رسمی و قرارداد wire تست شده؛ برای فعال کردن، `SCHOOL_AI_PRIMARY_*` یا `SCHOOL_AI_FALLBACK_*` را با کلید خودتان در secret manager بگذارید (هزینه به ازای مصرف).
- **نیاز به مالک**: انتخاب مدل تولیدی و سخت‌افزار آن (مدل محلی بزرگ‌تر روی GPU یا provider ابری) و روشن کردن «provider بیرونی» در سیاست هر سازمان. مدل 0.5B فقط برای آزمون مسیر است.
- OCR، STT، TTS، streaming پاسخ و پیش‌نویس برای ۳ نوع سؤال ساخته نشد (D-75). تحلیل فردی یادگیری در فاز 10.

## فاز 8 — اعلان‌ها و پنل والدین (Notifications & Parent Portal)

**وضعیت: VERIFIED** (محیط توسعه Claude، 2026-12-12، روی PostgreSQL 18، SMTP واقعی Mailpit، گیرنده Web Push محلی که پیام را واقعاً رمزگشایی می‌کند و سرور قراردادی SMS). CI روی PR #10 سبز. موارد Blocked در پایین. تصمیم‌ها: ADR-0020 و D-61 تا D-67.

### آنچه ساخته شد
| بخش (دستور فاز 8) | محتوا |
|---|---|
| Notification Engine | یک نقطه ورود `notify()` برای همه رویدادها؛ اعلان درون‌برنامه‌ای همیشه؛ ایمیل (SMTP با starttls یا ssl)، SMS (adapter، اکنون Kavenegar) و Web Push استاندارد (VAPID، RFC 8291، بدون Firebase)؛ صف روی `background_jobs` موجود؛ retry با backoff نمایی برای خطای گذرا و شکست فوری برای خطای دائمی؛ فهرست ارسال‌های ناموفق و «ارسال دوباره» برای کادر؛ dedup برای هر گیرنده؛ سقف نرخ SMS، ایمیل و پیام گروهی؛ اعلان فوری و زمان‌بندی‌شده؛ گروهی (مدرسه، پایه، کلاس، درس) و اختصاصی؛ تاریخچه و وضعیت هر ارسال (`queued`، `sent`، `failed`، `skipped`)؛ «خوانده شد» برای صندوق؛ ترجیحات هر دسته × کانال؛ لغو اشتراک با پیوند امضاشده؛ قالب پیام فارسی و انگلیسی قابل بازنویسی برای هر tenant. |
| رویدادها | تکلیف جدید، مهلت نزدیک (sweep)، نمره ثبت‌شده (وقتی دانش‌آموز می‌بیند)، غیبت، تأخیر، آزمون جدید، انتشار نتیجه آزمون، کلاس زنده جدید، تغییر یا لغو کلاس زنده، پیام معلم و مدرسه، گفتگو، هشدار آموزشی (D-64)، گزارش هفتگی اولیا، نتیجه درخواست اتصال. hook هر رویداد داخل transaction همان تغییر. |
| دفتر حضور و غیاب کلاس | پیش‌تر نبود (D-65): حاضر، غایب، تأخیر با دقیقه، موجه؛ معلم درس خودش (امروز و ۷ روز گذشته)، کادر هر روز گذشته؛ audit هر تغییر؛ خلاصه کلاس؛ «حضور و غیاب من» برای دانش‌آموز. |
| Parent Portal | درخواست اتصال ولی (شماره دانش‌آموزی + تاریخ تولد شمسی) و صف بررسی کادر با تأیید (روش) یا رد (دلیل)؛ چند فرزند در یک حساب؛ برای هر فرزند: خلاصه هفته، نمره‌ها و جمع‌بندی نمره (کارنامه غیررسمی)، تکالیف و وضعیت تحویل، آزمون‌ها، غیبت و تأخیر ۶۰ روز، برنامه هفتگی، کلاس‌های زنده، پیشرفت، هشدارها، معلمان؛ گفتگو با دفتر مدرسه یا معلم همان فرزند؛ همه فقط خواندنی و audit‌شده. |
| رابط کاربری | زنگ اعلان با تعداد خوانده‌نشده، صندوق اعلان (خواندن یکی و همه، پیوند به بخش مربوط)، تنظیمات اعلان با روشن کردن push در مرورگر، دفتر حضور و غیاب، پیام مدرسه (ارسال، زمان‌بندی، لغو)، مدیریت اعلان (قالب‌ها، ارسال‌های ناموفق)، درخواست‌های اتصال اولیا، پرونده تحصیلی فرزند، گفتگو با مدرسه، درخواست اتصال به فرزند؛ service worker برای نمایش push و باز کردن فقط مسیر همان origin؛ فارسی و انگلیسی، RTL، روشن و تیره، موبایل، axe. |
| داده | migration `0013_phase_8_notifications_parent_portal`: ۱۰ جدول با RLS اجباری و FK ترکیبی tenant/school. |
| مجوز | `attendance.manage`، `notifications.manage` (کادر آموزشی)، `attendance.record`، `notifications.send` (معلم، فقط درس خودش) ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md). |
| عملیات | [operations/NOTIFICATIONS.md](operations/NOTIFICATIONS.md): متغیرها، SMTP، Kavenegar، VAPID با `school-api vapid-keygen`، worker و sweep، کدهای خطا، عیب‌یابی. Mailpit در `docker-compose.yml` و CI. |

### Endpointهای جدید (زیر `/api/v1/tenants/{t}`)
- همه اعضا: `notifications` (GET)، `notifications/unread-count`، `notifications/read` (POST)، `notification-preferences` (GET، PUT)، `push/config`، `push/subscriptions` (GET، POST)، `push/subscriptions/{id}` (DELETE)، `conversations` (GET)، `conversations/{id}/messages` (GET، POST)، `conversations/{id}/close`.
- کادر و معلم: `schools/{s}/attendance` (GET، PUT)، `schools/{s}/attendance/summary`، `schools/{s}/broadcasts` (GET، POST)، `schools/{s}/broadcasts/{b}/cancel`.
- کادر سازمان و مدرسه: `notification-templates` (GET)، `notification-templates/{category}/{locale}` (PUT، DELETE)، `notification-deliveries/failed`، `notification-deliveries/{d}/retry`، `schools/{s}/link-requests` (GET)، `…/{r}/approve|reject`.
- دانش‌آموز: `my-attendance`.
- ولی: `my-link-requests` (GET، POST)، `my-link-requests/{r}/withdraw`، `my-children/{student}/overview|week|grades|report-card|assignments|exams|attendance|timetable|live-sessions|progress|alerts|teachers`، `my-children/{student}/conversations` (POST).
- عمومی (بدون ورود، با توکن امضاشده): `GET|POST /notifications/unsubscribe` (خارج از OpenAPI).
- CLI: `school-api notifications-sweep`، `school-api vapid-keygen`؛ worker خودش sweep را اجرا می‌کند.

### فایل‌ها
- جدید (API): `modules/notifications/` (`broadcasts.py`، `channels.py`، `events.py`، `models.py`، `router.py`، `schemas.py`، `service.py`، `texts.py`)، `modules/attendance/` (`models.py`، `router.py`، `schemas.py`، `service.py`)، `modules/portal/` (`models.py`، `router.py`، `schemas.py`، `service.py`)، `migrations/versions/0013_phase_8_notifications_parent_portal.py`، `tests/channels.py` (گیرنده push و سرور SMS تست)، `tests/test_notifications.py`، `tests/test_attendance.py`، `tests/test_parent_portal.py`.
- جدید (وب): `components/tenant/NotificationsSection.tsx`، `NotificationAdminSection.tsx`، `BroadcastsSection.tsx`، `AttendanceSection.tsx`، `ParentPortal.tsx`، `lib/notify.ts`، `lib/date.ts`، `tests/phase-8.test.tsx`، `e2e/parent-portal.spec.ts`.
- جدید (سند): ADR-0020، `docs/operations/NOTIFICATIONS.md`.
- تغییر: `core/config.py`، `core/authz.py`، `db/models.py`، `main.py`، `cli.py`، `modules/assignments/service.py`، `modules/exams/service.py`، `modules/live/service.py`، `modules/planning/service.py` (hook رویدادها)، `tests/conftest.py`، `test_cli.py`، `test_migrations_and_audit.py`، `test_phase_c.py`، `GuardiansSection.tsx`، `TenantWorkspace.tsx`، `ui.tsx`، `lib/messages.ts`، `public/sw.js`، `docker-compose.yml`، `.env.example`، `.github/workflows/ci.yml`، `docs/api/openapi.json`، DATABASE، AUTHORIZATION_MATRIX، DECISION_LOG.
- وابستگی: runtime تازه ندارد (رمزنگاری push با `cryptography` و `PyJWT` موجود)؛ فقط تست: `http-ece` 1.2.2 (MIT) برای رمزگشایی مستقل در گیرنده push.

### نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-12)
| بررسی | نتیجه |
|---|---|
| pytest روی PostgreSQL 18 واقعی (نقش غیرمدیر با RLS)، Valkey، SeaweedFS، Mailpit (SMTP واقعی)، LiveKit و Egress واقعی | **۳۳۱ از ۳۳۱ پاس** (۲۷ تست جدید)، ۰ ناموفق، ۰ skip. (اجرای کامل اول ۳۲۸ پاس و ۳ خطا داد چون محیط توسعه ری‌استارت شده بود و سرور LiveKit بالا نیامده بود؛ پس از راه‌اندازی دوباره، همان ۳ تست LiveKit پاس شدند.) |
| کانال‌ها | ایمیل واقعاً از SMTP به Mailpit می‌رسد (موضوع، متن، پیوند لغو اشتراک و سرتیتر `List-Unsubscribe`)؛ push با VAPID امضا و با RFC 8291 رمز می‌شود و گیرنده محلی آن را با `http-ece` رمزگشایی می‌کند؛ SMS با قرارداد HTTP پنل Kavenegar به سرور تست فرستاده می‌شود. retry، شکست دائمی، حذف اشتراک `410`، سقف نرخ، ترجیحات، لغو اشتراک (فقط POST و امضای معتبر)، محدود بودن endpoint push به سرویس‌های push، dedup و جداسازی tenant تست شدند. |
| ruff، ruff format، mypy (۱۱۹ فایل) | تمیز |
| alembic upgrade، check، downgrade 0012، upgrade | موفق؛ بدون تفاوت |
| OpenAPI | `docs/api/openapi.json` با خروجی `school-api openapi` یکی است |
| Vitest | **۱۰۵ از ۱۰۵ پاس** در ۱۸ فایل (۸ جدید، با axe) |
| ESLint، tsc، `next build` | تمیز |
| Playwright روی stack واقعی (API با نقش `school_app`، worker، `next start`، Mailpit، LiveKit واقعی) | **۲۶ از ۲۶ پاس** (۱۳ دسکتاپ و ۱۳ موبایل، شامل ۲ تست جدید): مدیر مدرسه و دانش‌آموز می‌سازد؛ ولی درخواست اتصال می‌دهد؛ کادر تأیید می‌کند و پیام مدرسه می‌فرستد؛ پیام در صندوق ولی و ایمیل او در Mailpit می‌رسد؛ ولی پرونده فرزند را باز می‌کند و به مدرسه پیام می‌دهد؛ کادر پاسخ می‌دهد و پیوند اعلان ولی را به همان گفتگو می‌برد؛ ولی دوم هیچ‌چیز نمی‌بیند و ایمیلی نمی‌گیرد. |

### اشکال‌های واقعی که E2E پیدا کرد
1. **درخواست اتصال ولی با 422 رد می‌شد**: فرم مدرسه را هنگام نخستین رندر انتخاب می‌کرد، پیش از بارگذاری فهرست مدارس، و `school_id` خالی می‌فرستاد. اکنون مدرسه انتخاب‌شده از فهرست جاری محاسبه می‌شود (تست وب که روی کد قبلی شکست می‌خورد).
2. **پیام «کل مدرسه» به دانش‌آموزی که هنوز کلاس ندارد نمی‌رسید**: گیرندگان فقط از ثبت‌نام کلاس ساخته می‌شدند. اکنون همه اعضای فعال مدرسه با آن نقش (و اولیای تأییدشده‌شان) هم گیرنده‌اند (D-66، تست API که روی کد قبلی شکست می‌خورد).

### معیارهای پذیرش
| معیار | نتیجه |
|---|---|
| اتصال چند فرزند به یک والد | PASS |
| جلوگیری از مشاهده اطلاعات فرزند غیرمرتبط (فرزند دیگر، tenant دیگر، شناسه ساختگی، پیش از تأیید، پس از لغو) | PASS |
| ارسال اعلان در کانال‌های مختلف (درون‌برنامه، ایمیل واقعی، push رمزشده، SMS قراردادی) | PASS (SMS و push به سرویس واقعی: BLOCKED، پایین) |
| Retry و Deduplication | PASS |
| تنظیمات اعلان و لغو اشتراک | PASS |
| E2E پنل والدین | PASS |
| معلم فقط کلاس خودش، مدیر فقط مدرسه خودش، audit دسترسی‌های حساس | PASS |

### Blocked و محدودیت‌ها
- **BLOCKED (نیاز به مالک)**: ارسال واقعی SMS: حساب Kavenegar، کلید API و خط ارسال تأییدشده (هزینه پیامک). کد و راهنما آماده‌اند؛ کلید فقط در secret manager.
- **BLOCKED (نیاز به استقرار)**: push واقعی به سرویس‌های مرورگر (Google، Mozilla، Apple) فقط از دامنه HTTPS واقعی و با کلید VAPID تولیدی قابل آزمون است؛ از این محیط به آن سرویس‌ها راه نیست. رمزنگاری و امضا با گیرنده مستقل تست شده.
- **نیاز به مالک**: SMTP تولیدی (relay و دامنه با SPF و DKIM).
- سند مرجع «گزارش ماهانه» را خواسته بود؛ گزارش **هفتگی** ساخته شد (دستور فاز 8 «گزارش هفتگی» می‌خواهد). گزارش دوره‌ای بلندتر با تحلیل در فاز 10.
- push بومی موبایل (FCM، APNs) در فاز 11؛ ساعت سکوت شبانه، تأیید «تحویل شد» از provider، پیوست در گفتگو و کارنامه رسمی چاپی ساخته نشد (D-67).

## فاز 7 — کلاس زنده (Live Classroom)

**وضعیت: VERIFIED** (محیط توسعه Claude، 2026-12-12، روی LiveKit واقعی؛ CI روی PR #9). ادغام با مالک مخزن. موارد Blocked در پایین.

### آنچه ساخته شد
| بخش (دستور فاز 7) | محتوا |
|---|---|
| 7.1 زیرساخت | adapter با interface `LiveProvider` (`modules/live/provider.py`)؛ LiveKit Cloud و self-hosted با همان تنظیمات (`LIVEKIT_URL`، `LIVEKIT_PUBLIC_URL`، `LIVEKIT_API_KEY`، `LIVEKIT_API_SECRET`، `LIVEKIT_TOKEN_TTL`)؛ timeout و retry فقط برای خطای گذرا؛ خطای provider ← `503 live_unavailable`؛ `GET /platform/health/media`؛ secret کوتاه‌تر از ۳۲ نویسه در production رد می‌شود. |
| 7.2 جلسات | ساخت روی تخصیص معلم (کلاس + درس + معلم، پس به مدرسه و پایه وصل است)؛ کل کلاس یا دانش‌آموزان انتخابی؛ زمان‌بندی (حداکثر ۱۲ ساعت)؛ شروع، پایان، لغو، ویرایش با `row_version`؛ ورود میزبان ۱۵ دقیقه زودتر، دانش‌آموز پس از شروع؛ سقف شرکت‌کننده؛ roster فقط از ثبت‌نام فعال. |
| 7.3 token | فقط سرور صادر می‌کند؛ عمر پیش‌فرض ۱۰ دقیقه؛ room و identity کاملاً opaque (بدون نام، ایمیل، شناسه کاربر)؛ دانش‌آموز `roomAdmin`، `roomRecord` و ارسال data ندارد و اشتراک صفحه فقط با اجازه معلم؛ اخراج = قطع فوری از LiveKit + رد token قدیمی (`intruder_removed`). |
| 7.4 webhook و حضور | SDK رسمی (امضای JWT، SHA-256 بدنه، نوع محتوا، سقف بدنه)؛ dedup با `id` رویداد در `live_session_events` (append-only)؛ حضور **برای هر اتصال** (sid) ساخته می‌شود، پس قطع و وصل دوباره و چند زبانه زمان را دو بار نمی‌شمارد؛ وضعیت حاضر، غایب (شامل کسی که هرگز وارد نشد)، اخراج‌شده؛ audit برای همه. |
| 7.5 تعامل | چت با محدودیت نرخ و `client_msg_id`، پیام معلم و اعلان، پنهان کردن و «پاسخ داده شد»؛ پرسش از معلم؛ نظرسنجی تک یا چندگزینه‌ای با سیاست نمایش نتیجه و رأی قابل تغییر؛ دست بالا با صف؛ کنترل میکروفون و دوربین (mute از سرور)؛ اشتراک صفحه؛ تخته سفید نسخه‌دار (خط، پاک‌کن، پاک کردن، برگرداندن)؛ اتاق‌های گروهی که هنگام باز شدن ساخته و هنگام بستن حذف می‌شوند و انتقال خودکار؛ مدیریت شرکت‌کنندگان؛ کیفیت اتصال گزارش و ذخیره می‌شود؛ اتصال دوباره خودکار با backoff. همه در PostgreSQL؛ data channel فقط اعلان «تغییر کرد» از سرور است. |
| 7.6 ضبط | پیش‌فرض خاموش در سه سطح (سامانه، کلاس، رضایت)؛ رضایت معلم با نسخه متن سیاست و رضایت `class_recording` ولی تأییدشده هر دانش‌آموز؛ برداشتن رضایت معلم ضبط در حال اجرا را متوقف می‌کند؛ Egress فایل را مستقیم در bucket خصوصی می‌نویسد؛ لینک کوتاه‌عمر فقط برای کادر؛ نگهداری ۹۰ روز و `school-api purge-recordings`. |
| 7.7 رابط کاربری | کادر و معلم: «کلاس‌های زنده» (برنامه‌ریزی، فهرست، شروع، پایان، لغو، شرکت‌کنندگان و مجوزها، افزودن دانش‌آموز، گزارش حضور، ضبط). دانش‌آموز: «کلاس‌های زنده من». صفحه کلاس `/t/{tenant}/live/{session}`: انتظار، شروع و ورود، صدا و تصویر، اشتراک صفحه، چت و پرسش، نظرسنجی، دست بالا، تخته، اتاق‌های گروهی، شرکت‌کنندگان، رضایت ضبط، وضعیت اتصال؛ فارسی و انگلیسی، RTL، روشن و تیره، موبایل. |
| داده | migration `0012_phase_7_live_classroom`: ۱۲ جدول با RLS اجباری و FKهای ترکیبی tenant/school. |
| مجوز | `live.manage` (مدیر سازمان و مدرسه، معاون آموزشی) و `live.host` (معلم، فقط تخصیص‌های خود) ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md). |
| عملیات | [operations/LIVE_CLASSROOM.md](operations/LIVE_CLASSROOM.md): متغیرها، تنظیم و چرخش secret، webhook، self-hosted، Egress، نگهداری، سلامت، عیب‌یابی. |

### Endpointهای جدید (زیر `/api/v1`)
- کادر و میزبان: `/tenants/{t}/schools/{s}/live-sessions` (GET، POST)، `…/{id}` (GET، PATCH)، `…/{id}/start|end|cancel`، `…/{id}/participants` (GET، POST)، `…/participants/{p}` (PATCH)، `…/participants/{p}/mute|remove|restore`، `…/{id}/attendance`، `…/{id}/recording-readiness`، `…/{id}/recordings` (GET، POST)، `…/recordings/{r}/stop|link`، `…/recordings/{r}` (DELETE).
- شرکت‌کننده: `/tenants/{t}/my-live-sessions`، `/tenants/{t}/live-sessions/{id}/join|state|quality|messages|polls|hands|whiteboard|breakouts|recording-consent` و زیرمسیرهای `messages/{m}/hide|answered`، `polls/{p}/open|close|vote`.
- provider: `POST /live/webhooks/livekit`. سلامت: `GET /platform/health/media`.

### فایل‌ها
- جدید: `apps/api/src/school_api/modules/live/` (`attendance.py`، `models.py`، `provider.py`، `router.py`، `schemas.py`، `service.py`)، `apps/api/migrations/versions/0012_phase_7_live_classroom.py`، `apps/api/tests/test_live.py`، `test_live_unit.py`، `test_live_livekit.py`، `apps/web/lib/live.ts`، `apps/web/components/live/LiveRoom.tsx`، `LivePanels.tsx`، `apps/web/components/tenant/LiveSection.tsx`، `MyLiveSection.tsx`، `apps/web/app/t/[tenantId]/live/[sessionId]/page.tsx`، `apps/web/tests/live.test.tsx`، `apps/web/e2e/live.spec.ts`، `scripts/ci-start-livekit.sh`، `scripts/ci-start-livekit-egress.sh`، `docs/operations/LIVE_CLASSROOM.md`.
- تغییر: `core/config.py`، `core/authz.py`، `db/models.py`، `main.py`، `cli.py`، `modules/platform/router.py`، `tests/conftest.py`، `tests/test_rls.py`، `apps/web/lib/messages.ts`، `TenantWorkspace.tsx`، `next.config.ts`، `package.json`، `.github/workflows/ci.yml`، `scripts/check_licenses.py`، `docs/api/openapi.json`، ADR-0019، DATABASE، AUTHORIZATION_MATRIX، DECISION_LOG.
- وابستگی جدید: `livekit-api` 2.0.1 و (فقط تست) `livekit` (Python)؛ `livekit-client` 2.26.3 (وب). مجوزها Apache-2.0؛ license gate و `pnpm audit` و `pip-audit` تمیز.

### نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-12)
| بررسی | نتیجه |
|---|---|
| pytest روی PostgreSQL 18 واقعی (نقش غیرمدیر با RLS)، Valkey، SeaweedFS، **LiveKit server v1.14.0 و LiveKit Egress v1.12.0 واقعی** | **۳۰۴ از ۳۰۴ پاس** (۴۵ تست جدید: ۲ محافظ RLS، ۲۶ یکپارچه، ۱۴ واحد، ۳ پذیرش روی LiveKit واقعی)، ۰ ناموفق، ۰ skip |
| پذیرش روی LiveKit واقعی | معلم و دانش‌آموز با token این API با WebRTC واقعی وصل می‌شوند و صدای هم را می‌گیرند؛ webhookهای امضاشده سرور حضور را می‌سازند؛ اشتراک صفحه دانش‌آموز را خود سرور رد می‌کند؛ data جعلی از مرورگر به دیگران نمی‌رسد؛ mute از سرور؛ اخراج و رد token قدیمی؛ پایان کلاس اتاق را حذف می‌کند؛ token جعلی رد می‌شود؛ **ضبط واقعی**: بدون رضایت رد، با رضایت شروع، active، stop، complete از webhook، فایل MP4 در SeaweedFS و فقط با لینک کادر. |
| ruff، ruff format، mypy (src و tests) | تمیز |
| alembic upgrade، check، downgrade 0011، upgrade | موفق؛ بدون تفاوت |
| Vitest | ۹۷ از ۹۷ پاس در ۱۷ فایل (۱۰ جدید، با axe) |
| ESLint، tsc، `next build` | تمیز |
| Playwright روی stack واقعی (API با نقش `school_app`، worker، `next start`، LiveKit واقعی، دو مرورگر با دستگاه رسانه ساختگی Chrome) | **۲۴ از ۲۴ پاس** (دسکتاپ و موبایل): معلم برنامه‌ریزی، شروع و ورود می‌کند و میکروفون و دوربین را روشن می‌کند؛ دانش‌آموز از «کلاس‌های زنده من» وارد می‌شود و تصویر و صدای معلم را دریافت می‌کند؛ دکمه اشتراک صفحه برای دانش‌آموز بسته است؛ پرسش، پاسخ داده شد، نظرسنجی زنده و رأی، دست بالا؛ اخراج و رد ورود دوباره؛ پایان کلاس و گزارش حضور. |
| license gate، pip-audit، pnpm audit | تمیز |

### اشکال‌های واقعی که فقط با سرویس واقعی پیدا شدند
1. **ضبط هرگز شروع نمی‌شد**: ضبط‌کننده Egress با identity ناشناس وارد اتاق می‌شود و قاعده اخراج نفوذی آن را در کمتر از یک ثانیه بیرون می‌کرد. اکنون فقط ضبط‌کننده‌ای که `kind=EGRESS` دارد (که فقط با secret سرور امضا می‌شود) **و** شناسه‌اش همان ضبط در حال اجرای همین کلاس است می‌ماند و در حضور شمرده نمی‌شود (تست واحد و تست واقعی).
2. **دوربین و میکروفون در مرورگر کار نمی‌کرد**: `Permissions-Policy` مال سند است و ورود به کلاس با جابه‌جایی سمت کاربر، policy بسته صفحه قبلی را نگه می‌داشت. پیوندهای ورود اکنون بارگذاری کامل صفحه انجام می‌دهند و پیام خطای دستگاه دقیق شد.

### معیارهای پذیرش
| معیار | نتیجه |
|---|---|
| ورود مجاز و غیرمجاز (کلاس دیگر، tenant دیگر، پیش از شروع، پس از پایان یا لغو، اخراج‌شده) | PASS |
| token با مجوزهای درست برای هر نقش؛ token جعلی و منقضی رد | PASS |
| webhook نامعتبر (امضا، hash، نوع، اندازه) رد | PASS |
| dedup رویدادها؛ حضور یک‌باره با قطع و وصل و چند اتصال | PASS |
| tenant isolation (RLS اجباری روی ۱۲ جدول، تست cross-tenant) | PASS |
| ضبط فقط با رضایت و مجوز؛ Egress واقعی | PASS |
| E2E معلم و دانش‌آموز روی LiveKit واقعی | PASS |
| **معیار اتمام**: کلاس واقعی ساخته و اجرا شود و دو کاربر با نقش متفاوت از LiveKit وصل شوند | PASS |

### Blocked و محدودیت‌ها
- **BLOCKED (نیاز به مالک)**: اتصال به LiveKit تولیدی (Cloud یا سرور خود با TLS و دامنه). کد، تنظیمات و راهنما آماده‌اند؛ کلیدها باید در secret manager محیط اجرا گذاشته شوند (هرگز در repository یا گفتگو).
- آزمون بار کلاس‌های هم‌زمان (بند 7.5 برنامه) به فاز 13 منتقل شد تا با زیرساخت واقعی سنجیده شود؛ ظرفیت با یک سرور توسعه عدد معناداری نمی‌دهد.
- UI انتخاب دستگاه (کدام دوربین) ساخته نشد؛ مرورگر دستگاه پیش‌فرض را می‌دهد.
- Egress هر ضبط اتاق حدود ۳ هسته CPU می‌خواهد؛ در CI با `room_composite_cpu_cost: 1` اجرا می‌شود.

## مرحله صفر — بررسی مستقل فاز 6b (2026-12-11)

این بررسی دوباره و جدا از گزارش قبلی، روی کامیت `5d171fb` (سر PR #8) و سپس روی شاخه فاز 7 انجام شد.

| بررسی | نتیجه |
|---|---|
| PR #8 | باز، `mergeable_state=clean`، ۴ کامیت؛ هر چهار job در GitHub Actions روی `5d171fb` موفق (API، Web، E2E، Supply chain) |
| pytest روی PostgreSQL 18 + pgvector واقعی، Valkey و SeaweedFS واقعی، با نقش غیرمدیر و RLS | ۲۵۹ از ۲۵۹ پاس (۴ دقیقه و ۳۰ ثانیه) |
| ruff، ruff format، mypy (src و tests) | تمیز |
| alembic upgrade head، check، downgrade 0010، upgrade head روی پایگاه خالی | موفق؛ بدون تفاوت |
| Vitest، ESLint، tsc | ۸۷ از ۸۷ پاس؛ تمیز |
| Playwright روی stack واقعی (API با نقش `school_app`، worker، `next start`) | ۲۲ از ۲۲ پاس (دسکتاپ و موبایل)، شامل چرخه کامل آزمون با ذخیره خودکار پس از بارگذاری دوباره |
| بررسی امنیتی و tenant isolation | هر ۹ جدول آزمون RLS اجباری دارند؛ تست‌های cross-tenant، نقش، کلید پنهان و دسترسی تصویر موجود و سبزند. یک خطر ساختاری پیدا شد: هیچ تستی جلوی جدول tenant-دار جدید بدون RLS یا جدول جاافتاده از پاک‌سازی تست را نمی‌گرفت. دو تست محافظ اضافه شد (`test_every_tenant_owned_table_forces_row_level_security`، `test_test_cleanup_truncates_every_table`)؛ `audit_events` آگاهانه مستثناست (رویدادهای بدون tenant، append-only با trigger). |

نتیجه: فاز 6b **VERIFIED** است و فقط ادغام PR #8 توسط مالک مخزن مانده است. فاز 7 روی همین شاخه ادامه می‌یابد تا به 6b وابسته بماند و آن را تغییر ندهد.

## فاز 6b — آنچه ساخته شد

| بخش (نسخه ۲، بند ۹) | محتوا |
|---|---|
| Question Bank | بانک در سطح مدرسه با دسته، برچسب موضوعی، سختی و جست‌وجو؛ بایگانی بانک و سؤال؛ ویرایش فقط برای سازنده یا کادر (D-46). |
| ۸ نوع سؤال | چهارگزینه‌ای، چندپاسخی (همه یا هیچ یا نمره جزئی)، تشریحی (سقف کلمه)، جای خالی (`___`، چند پاسخ پذیرفتنی)، درست/نادرست، جورکردنی، پاسخ کوتاه (یکسان‌سازی ی/ک و ارقام فارسی)، تصویری (تصویر در object storage با لینک کوتاه‌عمر) (D-48). |
| Exams | آزمون روی تخصیص معلم؛ افزودن رونوشت سؤال از بانک یا **انتخاب تصادفی** با فیلتر؛ بارم و ترتیب؛ شروع و پایان، مدت، دفعات (بهترین یا آخرین)، **به‌هم‌ریختن سؤال‌ها و گزینه‌ها** برای هر دانش‌آموز، سیاست نمایش نتیجه، آزمون مهم؛ پس از انتشار سؤال‌ها و زمان‌بندی قفل (ADR-0018). |
| Attempts | شروع idempotent (قفل advisory و index یکتای جزئی)؛ مهلت سروری = کمترِ «شروع + مدت» و «پایان آزمون» با مهلت اضافه شبکه؛ ذخیره پاسخ با **revision** (ذخیره قدیمی‌تر بی‌اثر)؛ پایان خودکار در مهلت؛ قفل پاسخ پس از پایان؛ کلید هرگز در برگه در حال پاسخ نیست. |
| Grading | تصحیح خودکار ۷ نوع؛ تشریحی دستی با بازخورد؛ آزمون مهم تا تأیید معلم نهایی نمی‌شود؛ تغییر نمره **دلیل** می‌خواهد و در `exam_score_events` (append-only) و audit می‌ماند. |
| Analytics | میانگین، میانه، کمینه، بیشینه، توزیع پنج‌بازه‌ای (بهترین یا آخرین attempt هر دانش‌آموز)، و برای هر سؤال پاسخ‌ها، میانگین نمره، درصد درست و شمار هر گزینه. |
| داده | migration 0011: ۹ جدول با RLS اجباری، trigger `exam_score_events_append_only`. |
| وب | «بانک سؤال و آزمون» برای معلم و کادر (بانک، دسته، ویرایشگر ۸ نوع با بارگذاری تصویر، فیلتر و صفحه‌بندی، ساخت آزمون، افزودن دستی و تصادفی، انتشار، بستن، اعلام نتیجه، تصحیح با دلیل تغییر، تاریخچه نمره، تحلیل)؛ «آزمون‌های من» برای دانش‌آموز (شروع یا ادامه، تایمر با ساعت سرور، ذخیره خودکار، پایان با تأیید، نتیجه و کلید وقتی مجاز است). |
| مجوز | همان `assessment.manage` و `assessment.author` (D-43) ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md). |

## فاز 6b — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| بررسی | نتیجه |
|---|---|
| pytest (PostgreSQL واقعی با نقش غیرمدیر و RLS، SeaweedFS واقعی) | ۲۵۹ تست پاس (۱۵ تست جدید: ۶ تست واحد انواع سؤال و یکسان‌سازی فارسی؛ ۹ تست یکپارچه: اعتبارسنجی و اشتراک بانک، رونوشت و انتخاب تصادفی، چرخه کامل با کلید پنهان و ذخیره با revision، مهلت و سقف دفعات و بازه، **شروع هم‌زمان با چند رشته فقط یک attempt**، آزمون مهم و دلیل تغییر نمره، تحلیل، دسترسی تصویر، cross-tenant و نقش‌ها) |
| ruff، ruff format، mypy | تمیز |
| alembic upgrade / check / downgrade 0010 / upgrade | موفق؛ `alembic check` بدون تفاوت |
| Vitest | ۸۷ تست در ۱۶ فایل پاس (جدید: متن پاسخ و کلید جورکردنی با token؛ اعتبارسنجی ویرایشگر سؤال و قالب داده ارسالی؛ ذخیره خودکار با revision و پایان با تأیید؛ با axe) |
| tsc، ESLint، `next build` | تمیز |
| Playwright E2E (دسکتاپ و موبایل) | ۲۲ از ۲۲ پاس. سناریوی جدید: معلم بانک و چهار نوع سؤال (تصویری با بارگذاری، درست/نادرست، پاسخ کوتاه، تشریحی) می‌سازد؛ انتشار بدون سؤال رد می‌شود؛ سؤال‌ها را اضافه و منتشر می‌کند؛ دانش‌آموز شروع می‌کند، تصویر را می‌بیند، پاسخ می‌دهد، ذخیره خودکار انجام می‌شود، صفحه را بارگذاری دوباره می‌کند و پاسخ‌ها می‌مانند، و آزمون را پایان می‌دهد؛ معلم تشریحی را تصحیح می‌کند، تغییر نمره بدون دلیل رد و با دلیل ثبت و در تاریخچه دیده می‌شود؛ دانش‌آموز نمره را می‌بیند. |
| gitleaks | بدون نشتی |
| وابستگی جدید | ندارد |

## فاز 6b — Done / Not Done

- Done: چرخه کامل آزمون (بانک، ساخت، انتشار، شروع، ذخیره، پایان، تصحیح خودکار و دستی، تغییر نمره با دلیل، نمایش نتیجه، تحلیل)؛ پاسخ فقط در بازه مجاز؛ ارسال تکراری کنترل می‌شود؛ پایان در مهلت؛ سقف دفعات؛ قفل پاسخ؛ هیچ‌کس پاسخ دیگری را نمی‌بیند؛ آزمون مهم بدون معلم نهایی نمی‌شود. با 6a، پذیرش فاز 6 («چرخه کامل تکلیف و آزمون، امنیت پاسخ و نمره، تأیید معلم در ارزیابی AI») برآورده است.
- Not Done (آگاهانه، D-52): آزمون برای دانش‌آموزان انتخابی و زمان اضافه فردی؛ تصحیح تشریحی با AI (فاز 9)؛ آزمون آفلاین (فاز 11)؛ ضدتقلب و نظارت؛ ورود و خروج سؤال (QTI/اکسل)؛ نمای ولی (فاز 8).

## فاز 6b — ریسک‌ها و پیش‌فرض‌ها

- همه انتخاب‌هایی که مالک محصول باید می‌کرد با پیش‌فرض قابل تغییر بسته شدند (D-46 تا D-51): بانک مشترک مدرسه، انتخاب تصادفی هنگام ساخت آزمون، یک بار شرکت با «بهترین نمره»، نتیجه پس از بسته شدن آزمون، مهلت اضافه ۳۰ ثانیه (`SCHOOL_EXAM_GRACE_SECONDS`).
- ذخیره پاسخ به شبکه نیاز دارد؛ قطع طولانی در آخر وقت ممکن است پاسخ‌های آخر را ذخیره نکند (وب دوباره تلاش می‌کند و وضعیت ذخیره را نشان می‌دهد).
- پایان خودکار lazy است: attempt دیرشده تا اولین دسترسی بعدی در پایگاه داده «در حال پاسخ» می‌ماند، ولی هیچ پاسخی پس از مهلت پذیرفته نمی‌شود و همه گزارش‌ها پیش از خواندن آن را نهایی می‌کنند.

## فاز 6a — آنچه ساخته شد

| بخش (نسخه ۲، بند ۸) | محتوا |
|---|---|
| Assignments | تکلیف فردی یا گروهی روی یکی از تخصیص‌های معلم؛ برای کل کلاس یا دانش‌آموزان انتخابی با **یادداشت ویژه** هر کدام؛ مهلت (باید در آینده باشد)، پذیرش با تأخیر تا زمان مشخص یا تا بسته شدن؛ پیش‌نویس، انتشار، بستن؛ حذف فقط پیش از اولین ارسال. |
| Attachments | پیوست معلم و فایل‌های ارسال در object storage فاز 5 با تشخیص نوع واقعی (PDF، DOCX، PPTX، تصویر؛ در ارسال صدا هم)، سقف حجم و تعداد قابل تنظیم؛ دانلود فقط با لینک کوتاه‌عمر که هر بار مجوز را می‌سنجد. |
| Submissions | هر ارسال یک **نسخه تغییرناپذیر** (متن، عکس دست‌نوشته، فایل، صدا)؛ ویرایش تا مهلت = نسخه جدید؛ **idempotent** با `client_op_id` (تکرار هم‌زمان نسخه دوم نمی‌سازد)؛ وضعیت ارسال شده، برگشت برای اصلاح (با یادداشت و مهلت دوباره) و نمره‌خورده؛ علامت تأخیر. |
| Rubrics | روبریک با معیارهای مرتب و امتیاز؛ پس از استفاده منجمد (فقط بایگانی). |
| Grades | نمره عددی یا جمع امتیاز معیارها با بازخورد؛ همیشه ثبت انسانی (ADR-0017)؛ تغییر نمره **دلیل** می‌خواهد، در audit و تاریخچه append-only (trigger) می‌ماند؛ کار گروهی یک نمره برای همه اعضا (D-42). |
| گزارش | وضعیت ارسال هر دانش‌آموز یا گروه، تعداد ارسال، تأخیر، ارسال‌نشده و نمره‌خورده در هر تکلیف و در گزارش مدرسه. |
| داده | migration 0010: ۱۳ جدول با RLS اجباری، trigger `grade_events_append_only`. |
| وب | «تکالیف و نمره‌ها» برای معلم و کادر (ساخت، گروه‌ها، پیوست، انتشار، بررسی نسخه‌ها، برگرداندن، نمره با روبریک، تاریخچه نمره، روبریک‌ها، گزارش)؛ «تکالیف من» برای دانش‌آموز (یادداشت ویژه، پیوست‌ها، معیارها، ارسال متن و فایل از گوشی، نسخه‌ها، بازخورد و نمره). |
| مجوز (D-43) | `assessment.manage` و `assessment.author` ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md). |

## فاز 6a — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| بررسی | نتیجه |
|---|---|
| pytest (PostgreSQL واقعی با نقش غیرمدیر و RLS، SeaweedFS واقعی) | ۲۴۴ تست پاس (۱۳ تست جدید تکلیف: cross-tenant، معلم کلاس دیگر، دانش‌آموز خارج از مخاطب، مهلت و تأخیر، ارسال هم‌زمان idempotent با ۴ رشته، فایل جعلی، نمره با روبریک، تغییر نمره بدون دلیل، trigger append-only، روبریک منجمد، گروه) |
| ruff، ruff format، mypy | تمیز |
| alembic upgrade / check / downgrade 0009 / upgrade | موفق؛ `alembic check` بدون تفاوت |
| Vitest | ۸۴ تست در ۱۵ فایل پاس (جدید: اعتبارسنجی تکلیف و نمره روبریک، ارسال دوباره با همان `client_op_id` پس از قطع شبکه؛ با axe) |
| tsc، ESLint، `next build` | تمیز |
| Playwright E2E (دسکتاپ و موبایل) | ۲۰ از ۲۰ پاس. سناریوی جدید: معلم روبریک و تکلیف با پیوست و یادداشت ویژه می‌سازد و منتشر می‌کند؛ دانش‌آموز متن و عکس می‌فرستد و فایل را با لینک کوتاه‌عمر باز می‌کند؛ معلم برمی‌گرداند؛ دانش‌آموز نسخه ۲ را می‌فرستد؛ معلم با روبریک نمره می‌دهد، تغییر بدون دلیل رد می‌شود و با دلیل ثبت و در تاریخچه دیده می‌شود؛ دانش‌آموز نمره و بازخورد را می‌بیند و ارسال بسته است. |
| gitleaks | بدون نشتی |
| وابستگی جدید | ندارد |

## فاز 6a — Done / Not Done

- Done: چرخه کامل تکلیف (ساخت، انتشار، ارسال، برگشت، ارسال دوباره، نمره، تغییر نمره با دلیل)؛ نسخه‌ها نگه داشته می‌شوند؛ نوع و حجم فایل کنترل می‌شود؛ دسترسی فایل با لینک امضاشده؛ تغییر نمره audit می‌شود؛ معلم فقط کلاس‌های خود را می‌بیند؛ نمره فقط انسانی (پایه تأیید معلم برای AI).
- Not Done (آگاهانه، D-45): بانک سؤال و آزمون (6b)؛ پیشنهاد نمره با AI (فاز 9)؛ نمای ولی (فاز 8)؛ ارسال آفلاین تکلیف (فاز 11)؛ اعلان مهلت و نمره (فاز 8)؛ HEIC.

## فاز 6a — ریسک‌ها و پیش‌فرض‌ها

- طبق دستور مالک (D-39)، موارد باز با پیش‌فرض قابل تغییر بسته شدند: LICENSE «همه حقوق محفوظ» (D-20)، نظارت منطقه‌ای فقط داخل tenant، آستانه قفل حساب از env، آخر هفته جمعه و تعطیلات از UI (D-40).
- نسخه‌ها و فایل‌های ارسال حذف نمی‌شوند؛ مدت نگهداری در فاز 12 (Data Retention) تعیین می‌شود.
- فایل‌ها برای ویروس اسکن نمی‌شوند (مثل فاز 5)؛ فقط نوع واقعی بررسی و فایل اجرایی/HTML رد می‌شود.

## فاز 5 — آنچه ساخته شد

| بخش (نسخه ۲) | محتوا |
|---|---|
| Content Management و Lessons (D-33، D-34) | محتوا از نوع ویدئو، صوت، PDF، اسلاید، جزوه، تصویر و درسنامه متنی؛ پیش‌نویس، انتشار، بایگانی، حذف (با پیشرفت: 409)؛ بازه زمانی دسترسی، «الزامی» و «قابل ذخیره آفلاین»؛ مخاطب = کلاس‌ها. مدیر محتوا و کادر مدرسه همه محتوا را مدیریت می‌کنند، معلم فقط برای کلاس‌های خود و موارد خود. |
| Content Categories | دسته‌بندی ساخت‌یافته با درس، پایه، دوره و سرفصل فاز 4؛ دوره یا سرفصلی که محتوا دارد حذف نمی‌شود. |
| File Storage (ADR-0015، D-37) | S3 با SeaweedFS در Compose و CI؛ bucket خصوصی؛ بارگذاری از API با تشخیص نوع واقعی فایل (HTML/SVG هرگز) و sha256؛ هر بارگذاری یک نسخه؛ دانلود با token یک‌ساعته از `/api/v1/files/{token}` با Range، nosniff و CSP sandbox؛ پاک‌کردن فایل‌ها با کار پس‌زمینه. |
| Learning Paths | مسیر یادگیری مرتب از محتواها برای یک مدرسه (اختیاری: یک دوره)؛ دانش‌آموز فقط موارد قابل مشاهده خود را در مسیر می‌بیند. |
| Learning Progress | درصد، موقعیت پخش، زمان صرف‌شده و «تمام‌شده»، با ادغام بدون از دست رفتن داده؛ یادداشت شخصی؛ گزارش پیشرفت هر محتوا برای کادر. |
| Offline Queue، Sync Engine، Conflict Resolution (ADR-0016) | `POST /sync` با `op_id` و نتیجه ذخیره‌شده (تکرار = همان نتیجه با `duplicate`)؛ `GET /sync/changes` با cursor تراکنشی `xid8`؛ یادداشت هم‌زمان = تعارضی که دانش‌آموز حل می‌کند. |
| PWA، Service Worker، IndexedDB، Cache (D-38) | صفحه «یادگیری من» (`/learn`) بدون اتصال باز می‌شود؛ داده دستگاه با AES-GCM و کلید غیرقابل استخراج رمز می‌شود و ۱۴ روز اعتبار دارد؛ فایل‌های ذخیره‌شده در Cache Storage با پخش Range؛ Background Sync؛ پاک‌شدن با خروج یا ورود حساب دیگر؛ manifest نصب. |
| داده | migration 0009: نه جدول با RLS اجباری، trigger `stamp_change_xid`، قید یکتای جدید روی سرفصل‌ها. |
| وب (کادر) | بخش «محتوای آموزشی» در فضای سازمان: ساخت، بارگذاری نسخه، مخاطب، انتشار/بایگانی/حذف، نسخه‌ها، گزارش پیشرفت، ویرایشگر مسیر یادگیری. |

## فاز 5 — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| بررسی | نتیجه |
|---|---|
| pytest (PostgreSQL واقعی با نقش غیرمدیر و RLS، SeaweedFS واقعی) | ۲۳۱ تست پاس (۲۴ تست جدید LMS: مجوز و cross-tenant، نوع فایل جعلی، Range، token منقضی، جعلی، با audience ورود یا tenant دیگر، idempotency هم‌زمان، ادغام پیشرفت، تعارض یادداشت، cursor تغییرات) |
| ruff، ruff format، mypy | تمیز |
| alembic upgrade / check / downgrade 0008 / upgrade | موفق؛ `alembic check` بدون تفاوت |
| Vitest | ۸۲ تست در ۱۴ فایل پاس (۱۲ تست جدید: رمزنگاری at-rest، انقضا، پاک‌شدن با حساب دیگر، صف و تکرار، تعارض، همگام‌سازی هم‌زمان، رابط یادگیری با axe) |
| tsc، ESLint، `next build` | تمیز |
| Playwright E2E (پایگاه داده تازه، دسکتاپ و موبایل) | ۱۸ از ۱۸ پاس. سناریوی جدید: ساخت و انتشار درسنامه و PDF، رد PDF جعلی، ذخیره آفلاین، **قطع شبکه و بارگذاری دوباره صفحه**، تمام‌کردن درس و یادداشت بدون اتصال، سرو فایل آفلاین با 206، ویرایش هم‌زمان یادداشت از دستگاه دوم، اتصال دوباره و همگام‌سازی، حل تعارض، پاک‌شدن IndexedDB با خروج |
| CI روی PR #6 (پیش از کار وب) | سبز در هر چهار job |
| gitleaks | بدون نشتی |
| وابستگی جدید | `boto3` 1.44.23 (Apache-2.0)؛ dev: `types-boto3[s3]` (MIT)، `fake-indexeddb` 6.2.9 (Apache-2.0)؛ image `chrislusf/seaweedfs:4.57` (Apache-2.0) |

دو باگ که فقط E2E واقعی پیدا کرد و رفع شد: یادداشتی که در میانه یک همگام‌سازی ذخیره می‌شد تا دور بعد (یک دقیقه) ارسال نمی‌شد، و حل تعارض همگام‌سازی را شروع نمی‌کرد. هر دو اکنون تست واحد و E2E دارند.

## فاز 5 — Done / Not Done

- Done: محتوای مجاز بدون اتصال باز و استفاده می‌شود؛ فعالیت‌ها پس از اتصال خودکار همگام می‌شوند؛ ارسال تکراری داده تکراری نمی‌سازد (تست هم‌زمان در پایگاه داده)؛ تعارض یادداشت حل‌شدنی است؛ فایل‌ها خصوصی و tenant-جدا هستند.
- Not Done (آگاهانه): تمرین تعاملی و آزمون (فاز 6، D-33)؛ نمای ولی از پیشرفت (فاز 8، D-35)؛ برچسب آزاد برای محتوا؛ تبدیل و فشرده‌سازی ویدئو (transcode) و پخش تطبیقی HLS؛ اسکن ویروس فایل‌های بارگذاری‌شده (نیاز به سرویس جدا، مثلاً ClamAV، در فاز 13)؛ اپ موبایل آفلاین (فاز 11).

## فاز 5 — ریسک‌ها و تصمیم‌های باز

- ترافیک فایل از API عبور می‌کند؛ ظرفیت با ویدئوی سنگین در فاز 13 اندازه‌گیری می‌شود (ADR-0015).
- فایل‌های ذخیره‌شده آفلاین رمز نمی‌شوند (محتوای آموزشی است، D-38). اگر محتوای محرمانه مدرسه هم آفلاین شود، این تصمیم باید بازبینی شود.
- Background Sync فقط در مرورگرهای Chromium هست؛ در Safari و Firefox همگام‌سازی با باز بودن صفحه انجام می‌شود.
- تصمیم‌های D-32 تا D-36 «Assumed» هستند و با تأیید مالک محصول «Decided» می‌شوند.

## فاز 4 — آنچه ساخته شد

| بخش | محتوا |
|---|---|
| برنامه هفتگی (D-27، ADR-0014) | `schedules` برای یک سال یا نیمسال، چند پیش‌نویس و فقط یک برنامه فعال (فعال‌کردن، قبلی را بایگانی می‌کند؛ بایگانی فقط‌خواندنی). `schedule_entries` روی تخصیص معلم (کلاس + درس + معلم)، روز هفته شمسی و ساعت شروع/پایان و مکان. |
| تشخیص تداخل | سه exclusion constraint با `btree_gist` تداخل همان کلاس، همان معلم و همان مکان را در پایگاه داده رد می‌کنند؛ API پیش از درج، زنگ‌های متداخل را با `409 schedule_conflict` و نوع تداخل برمی‌گرداند. زنگ‌های پشت‌سرهم مجازند. تخصیصی که زنگ دارد حذف نمی‌شود. |
| تعطیلات (D-29) | سطح مدرسه و سراسری tenant؛ تعطیلی سراسری فقط با مجوز برنامه‌ریزی در کل tenant. |
| تقویم (D-28) | `GET …/calendar` روز به روز: روز هفته (شنبه = ۰)، جمعه تعطیل، تعطیلات، نیمسال، روز آموزشی؛ برای همه اعضای مدرسه (دانش‌آموز و ولی هم). UI ماه شمسی را با ارقام فارسی نشان می‌دهد. |
| برنامه شخصی | `GET /my-timetable` برای معلم و دانش‌آموز از برنامه‌های **فعال**؛ برنامه نیمسالی فقط در بازه نیمسال (منطقه زمانی مدرسه). |
| دوره و سرفصل (D-30) | `courses` (درس × پایه × سال) و `curriculum_units` با ترتیب پیوسته (افزودن به انتها، جابه‌جایی، حذف با شماره‌گذاری دوباره). |
| مجوز | `academics.planning.manage` برای مدیر سازمان، مدیر مدرسه، مدیر آموزشگاه و معاون آموزشی؛ خواندن با `academics.read`. همه نوشتن‌ها audit می‌شوند. |
| داده | migration 0008 (پنج جدول، RLS اجباری، قیدهای یکتای ترکیبی جدید روی `terms` و `teacher_assignments`)؛ تست عمومی RLS برای همه جدول‌های دارای `tenant_id`. |
| وب | بخش «برنامه‌ریزی آموزشی»: برنامه‌ها و زنگ‌ها با نمای روزهای هفته و فیلتر کلاس، نمایش زنگ متداخل، تعطیلات با تاریخ شمسی، تقویم ماهانه شمسی، دوره‌ها و سرفصل‌ها با جابه‌جایی؛ بخش «برنامه هفتگی من» برای معلم و دانش‌آموز. ورود ساعت با ارقام فارسی هم پذیرفته می‌شود. |

## فاز 4 — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| بررسی | نتیجه |
|---|---|
| pytest (PostgreSQL واقعی، نقش غیرمدیر با RLS) | ۲۰۷ تست پاس (۲۰ تست جدید فاز 4، به‌علاوه ماتریس مجوز برای همه نقش‌ها) |
| ruff، ruff format، mypy (src و tests) | تمیز |
| alembic upgrade / check / downgrade 0007 / upgrade | موفق؛ `alembic check` بدون تفاوت |
| Vitest | ۷۰ تست در ۱۲ فایل پاس (۸ تست جدید، با axe) |
| tsc، ESLint | تمیز |
| Playwright E2E (پایگاه داده تازه، دسکتاپ و موبایل) | ۱۶ از ۱۶ پاس؛ سناریوی جدید: ساخت برنامه، رد زنگ متداخل با نمایش «همان معلم»، فعال‌سازی، تعطیلی با تاریخ شمسی، دوره و جابه‌جایی سرفصل، برنامه شخصی معلم (هر دو کلاس) و دانش‌آموز (فقط کلاس خود) |
| gitleaks | بدون نشتی |
| وابستگی جدید | هیچ بسته جدیدی؛ فقط افزونه `btree_gist` از contrib خود PostgreSQL (PostgreSQL License) |

## فاز 4 — Done / Not Done

- Done: برنامه هفتگی واقعی ثبت و مشاهده می‌شود (کادر، معلم، دانش‌آموز)؛ تداخل کلاس، معلم و مکان شناسایی و رد می‌شود (API و پایگاه داده)؛ تاریخ‌ها و تقویم شمسی درست نمایش داده می‌شوند؛ تعطیلات، تقویم، دوره‌ها و سرفصل‌ها.
- Not Done (آگاهانه، D-31): برنامه فرزند برای ولی (فاز 8)، تداخل معلم بین دو مدرسه، الگوی زنگ ثابت مدرسه، تنظیم آخر هفته برای هر مدرسه (D-28)، فهرست آماده تعطیلات رسمی (D-29).

## فاز 4 — ریسک‌ها و تصمیم‌های باز

- تست E2E «زبان و تم» زیر بار موازی دو بار خطای contrast گرفت و در اجرای جداگانه و اجرای کامل بعدی پاس شد؛ احتمالاً نمونه‌برداری axe در میانه transition رنگ است. زیر نظر است.
- همه تصمیم‌های این فاز «Assumed» هستند (D-27 تا D-31) و با تأیید مالک محصول «Decided» می‌شوند.

## فاز 3b — آنچه ساخته شد

| بخش | محتوا |
|---|---|
| تأیید ولی و رضایت‌ها (D-17، D-26) | رابطه ولی–دانش‌آموز `pending` → تأیید کادر با روش (مدارک حضوری، سوابق، نامه رسمی) → `active`؛ ولی تا تأیید هیچ داده‌ای نمی‌بیند. `consent_records` append-only (trigger) برای پردازش داده، ضبط کلاس، دستیار AI و انتشار تصویر، با نسخه متن سیاست؛ سابقه برای کادر (`tenant.consents.read`). |
| صف کار پس‌زمینه (ADR-0012) | `background_jobs` روی PostgreSQL با SKIP LOCKED، outbox در همان تراکنش، retry با backoff، بازپس‌گیری job مرده، job زمان‌دار (`run_after`)، `school-api worker` و سرویس Compose. |
| import اکسل | قالب نمونه، بارگذاری (۲MB، ضد zip-bomb، `defusedxml`)، اعتبارسنجی پس‌زمینه با شماره ردیف واقعی، تکراری‌ها، تأیید و ثبت، رمز موقت فقط یک‌بار برای بارگذارنده (CSV رمزنگاری‌شده، حذف خودکار پس از ۲۴ ساعت حتی بدون دریافت)، اجبار تغییر رمز در اولین ورود. |
| پروفایل‌ها | پروفایل دانش‌آموز (شماره دانش‌آموزی، تاریخ تولد شمسی) و معلم (کد پرسنلی، تخصص، مدرک)؛ نام و موبایل توسط خود کاربر؛ فقط نقش‌های داخل scope بیننده نمایش داده می‌شوند. |
| گزارش‌های چندسطحی | `GET /reports/overview` (`reports.read`): برای هر مدرسه، منطقه (جمع زیرشاخه) و کل سازمان: دانش‌آموز، معلم، کلاس فعال، ثبت‌نام، بدون کلاس، کلاس بدون معلم، ولی تأییدشده/در انتظار. فقط شمارش، بدون PII؛ منطقه فقط وقتی که همه زیرشاخه‌اش در scope باشد. |
| زبان و تم (ADR-0013) | همه صفحه‌ها فارسی (RTL) و انگلیسی (LTR)؛ تاریخ شمسی در فارسی و میلادی در انگلیسی؛ حالت سیستم/روشن/تیره؛ ترجیح روی حساب (`users.locale`، `users.theme`) و دستگاه، بدون چشمک. |
| رفع یافته‌های بازبینی | PR #1: پراکسی لبه Caddy برای IP واقعی کاربر (جعل `X-Forwarded-For` و سطل مشترک محدودیت ورود)، تداخل ایمیل مالک. PR #2: نقش برای حساب غیرفعال، ثبت رد MFA در audit، رقابت ساخت حساب، صفحه‌بندی مستأجرها. PR #3: MFA برای نوشتن آموزشی، درس پایه‌دار فقط برای همان پایه. PR #4: دامنه مدرسه در import، حذف رمزهای منقضی، دامنه پروفایل، شماره ردیف. |

Migrationها: `0004` (تأیید ولی و رضایت)، `0005` (jobها و import)، `0006` (پروفایل‌ها)، `0007` (ترجیح زبان و تم)، همه با RLS و downgrade.

## فاز 3b — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| فرمان | نتیجه |
|---|---|
| `ruff check` / `ruff format --check` / `mypy` strict | پاس |
| `pytest` روی PostgreSQL 16 + Redis 7، API با نقش غیر superuser | **187 passed** (3a: 131) |
| `alembic upgrade head` / `check` / `downgrade 0005` / `upgrade head` | پاس |
| `pnpm lint` / `typecheck` | پاس |
| `pnpm test` (Vitest + axe-core) | **62 passed** (3a: 49) |
| Playwright روی stack واقعی (API با `school_app`، worker، دیتابیس تازه)، دسکتاپ و موبایل | **14 passed**: ورود، ساخت مستأجر، فضای مدرسه، ساختار آموزشی، import اکسل تا اولین ورود و تغییر رمز، تأیید ولی و رضایت و گزارش، زبان و تم بین دو دستگاه با axe در حالت تیره |
| `pip-audit` / `pnpm audit` / gitleaks (تاریخچه کامل) / گیت مجوزها | بدون آسیب‌پذیری / بدون آسیب‌پذیری / بدون نشت / پاس |
| وابستگی‌های جدید | `openpyxl` 3.1.5 (MIT)، `defusedxml` 0.7.1 (PSF-2.0)، `python-multipart` 0.0.34 (Apache-2.0)؛ image `caddy:2.11.9-alpine` (Apache-2.0). |
| Caddy و Next.js (رفتار `X-Forwarded-For`) | با سرور echo آزموده شد: Next بدون پراکسی سرآیندی نمی‌سازد و مقدار کاربر را عبور می‌دهد؛ Caddy مقدار جعلی را با نشانی اتصال جایگزین می‌کند. `docker compose up` در این محیط اجرا نشد (Docker daemon نیست). |

## فاز 3b — Done / Not Done

Done (با شواهد بالا): همه موارد بند «Not Done در 3a».

Not Done / محدودیت‌ها:
- **کد ملی** ذخیره نمی‌شود (حداقل‌سازی داده): شماره دانش‌آموزی و کد پرسنلی کافی است. اگر الزام قانونی باشد، با رمزنگاری فیلد و تصمیم مالک محصول اضافه می‌شود.
- فایل نمونه اکسل و CSV رمزهای موقت فقط سرتیتر فارسی دارند (ستون‌های انگلیسی در ورودی پذیرفته می‌شوند).
- گزارش‌ها فعلاً فقط شمارش جاری‌اند؛ روند زمانی، خروجی PDF/Excel و نمودار در فاز گزارش‌ها/تحلیل.
- ویرایش/بایگانی سال، کلاس، درس، پایه و منطقه هنوز نیست (از 3a).

## فاز 3b — ریسک‌ها و تصمیم‌های باز
1. **LICENSE** پروژه (D-20) و **انتشار متن کامل سند نسخه ۲** در repo عمومی: تصمیم مالک محصول.
2. **نظارت منطقه‌ای بین سازمان‌ها** (D-03) و **قفل هدفمند حساب** (S5).
3. استقرار: پراکسی لبه باید تنها ورودی باشد؛ web هرگز مستقیم منتشر نشود (LOCAL_SETUP).

## فاز 3a — آنچه ساخته شد

| لایه | محتوا |
|---|---|
| داده | migration `0003`: `regions` (استان/منطقه/ناحیه، درختی)، `schools.region_id`، `memberships.region_id` با CHECKهای scope، `users.phone` (E.164)، و ۸ جدول آموزشی: `academic_years`، `terms`، `grade_levels`، `fields`، `subjects`، `classrooms`، `enrollments`، `teacher_assignments` با FK ترکیبی `(tenant_id, school_id, …)`. migration داده `vice_principal → academic_deputy`. downgrade کامل ← [DATABASE](architecture/DATABASE.md) |
| RLS | روی هر ۹ جدول جدید (ENABLE + FORCE) |
| نقش‌ها و scope | `academic_deputy` (اجرای امور آموزشی یک مدرسه)، `regional_admin` (همه مدارس زیرشاخه یک منطقه، در هر درخواست محاسبه می‌شود)؛ ۶ permission جدید ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md) |
| API | مناطق (ثبت با قاعده نوع والد، فهرست، انتساب مدرسه)؛ سال تحصیلی (ثبت، فعال‌سازی با بایگانی سال قبلی)، نیمسال (داخل سال، بدون هم‌پوشانی)، پایه، رشته، درس، کلاس با ظرفیت؛ ثبت‌نام (قفل ردیف برای ظرفیت، یک کلاس فعال در هر سال، فقط دانش‌آموز فعال همان مدرسه)، انتقال داخل سال، خروج از کلاس؛ تخصیص معلم (فقط معلم فعال همان مدرسه)؛ فهرست کلاس برای کادر مجاز یا معلمِ همان کلاس؛ `my-classes` برای معلم و دانش‌آموز. همه تغییرها audit. |
| Web | ورود تاریخ شمسی (ارقام فارسی یا لاتین، اعتبارسنجی با تقویم شمسی مرورگر، بدون جابه‌جایی منطقه زمانی)؛ بخش «ساختار آموزشی» با انتخاب مدرسه؛ کلاس‌ها، فهرست دانش‌آموزان، ثبت‌نام، انتقال، خروج؛ تخصیص معلم؛ «مناطق» و انتساب مدرسه؛ «کلاس‌های من»؛ انتخاب منطقه برای مدیر منطقه در فرم عضو. |
| Seed | `seed-dev` اکنون منطقه، معاون آموزشی، مدیر منطقه، سال فعال با دو نیمسال، پایه دهم، دو درس، یک کلاس با دو دانش‌آموز و دو تخصیص معلم می‌سازد (همه ساختگی، `demo.example.com`). |

## فاز 3a — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-10)

| فرمان | نتیجه |
|---|---|
| `ruff check` / `ruff format --check` / `mypy` strict (src + tests) | پاس |
| `pytest` روی PostgreSQL 16 + Redis 7، API با نقش غیر superuser | **131 passed** (شاخه فاز C: 105). ۲۲ تست جدید فاز 3 + ماتریس نقش‌ها روی endpointهای آموزشی + تست قرارداد `get_db` |
| `alembic upgrade head` / `check` / `downgrade 0002` / `upgrade head` روی دیتابیس جدا | پاس؛ round-trip `base ↔ head` داخل تست‌ها |
| `pnpm lint` / `typecheck` | پاس |
| `pnpm test` (Vitest + axe-core) | **49 passed** (فاز C: 39)؛ شامل round-trip تبدیل تاریخ برای ۳۶۶ روز |
| `pnpm build` | موفق |
| Playwright روی stack واقعی (API با نقش `school_app`، RLS فعال، دیتابیس تازه)، دسکتاپ و موبایل | **8 passed**. E2E سه باگ واقعی پیدا کرد که رفع شد: (۱) فهرست دانش‌آموز/معلم پس از افزودن عضو کهنه می‌ماند (حالا PersonPicker با جست‌وجوی سمت سرور)؛ (۲) commit تراکنش بعد از ارسال پاسخ انجام می‌شد و بارگذاری بلافاصله عضو جدید را نمی‌دید (حالا `get_db` با `scope="function"`)؛ (۳) روی موبایل نام طولانی در فهرست انتخاب صفحه را ۶۰۶px عریض می‌کرد و دکمه «افزودن عضو» لمس‌پذیر نبود (کنترل‌ها `w-full min-w-0`؛ E2E حالا عرض صفحه را بررسی می‌کند). |
| `pip-audit` / `pnpm audit` / gitleaks (۳۲ commit) | بدون آسیب‌پذیری / بدون آسیب‌پذیری / بدون نشت |
| وابستگی جدید | **هیچ**. تبدیل تاریخ شمسی با `Intl` خود مرورگر انجام می‌شود. |

## فاز 3a — Done / Not Done

Done (با شواهد بالا): مناطق و مدیر منطقه، معاون آموزشی، ساختار آموزشی کامل یک مدرسه، ثبت‌نام با تاریخچه، تخصیص معلم و دسترسی رابطه‌محور معلم، «کلاس‌های من»، UI متصل به API واقعی، seed.

Not Done در 3a (برنامه‌ریزی‌شده برای **3b**، D-22):
- **import اکسل** (mapping، preview، اعتبارسنجی، تکراری‌ها، پردازش پس‌زمینه، گزارش خطا) و ADR کار پس‌زمینه (D-15).
- **تأیید رابطه ولی** (`pending/active`) و **`consent_records`** (D-17).
- **پروفایل معلم و دانش‌آموز** (کد ملی/شماره دانش‌آموزی با حداقل‌سازی داده و رمزنگاری فیلدهای حساس)، ویرایش تلفن (D-08).
- **گزارش‌های چندسطحی** (مدرسه/منطقه/سازمان).
- **i18n فارسی/انگلیسی و Light/Dark دستی** (D-13، D-14) و ADR رابط کاربری (D-12).

محدودیت‌های شناخته‌شده 3a:
- ویرایش/بایگانی سال، کلاس، درس، پایه و منطقه هنوز نیست (فقط ایجاد و فهرست؛ سال با فعال‌سازی سال بعد بایگانی می‌شود).
- انتقال بین مدرسه‌ها پشتیبانی نمی‌شود (فقط داخل همان سال و مدرسه).

## فاز 3a — ریسک‌ها و تصمیم‌های باز
1. **نظارت منطقه‌ای بین سازمان‌ها** (D-03): فعلاً فقط داخل یک tenant. اگر اداره منطقه باید بر مدارسِ tenantهای مستقل نظارت کند، تصمیم معماری جداگانه لازم است.
2. **قفل هدفمند حساب** (S5) و **LICENSE** (D-20) همچنان باز.
3. PRهای #1 و #2 هنوز merge نشده‌اند؛ این branch روی آن‌ها stack شده و پس از merge آن‌ها rebase می‌شود.

## فاز C — آنچه ساخته شد

| لایه | محتوا |
|---|---|
| داده | migration `0002`: `schools` (زیر tenant، کد یکتا در tenant، منطقه زمانی IANA)؛ `memberships.school_id` با FK ترکیبی `(tenant_id, school_id)` و CHECK نقش مدرسه‌ای/سازمانی؛ `guardian_student_relations`؛ `support_access_grants`؛ فیلدهای MFA در `users`؛ `amr` در `auth_sessions`. downgrade کامل. |
| RLS | ENABLE + FORCE روی ۴ جدول tenant-owned؛ context با `set_config(..., true)` در هر تراکنش؛ API با نقش NOSUPERUSER/NOBYPASSRLS ← [ADR-0003](architecture/adr/0003-tenant-isolation-strategy.md) |
| Authorization | permissionهای جدید (members.manage، schools.manage، guardians.manage، support.grant، guardian.children.read)؛ scope مدرسه؛ نقش‌های قابل اعطا؛ ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md) |
| API | `/tenants/{id}/access`، مدارس، اعضا (فهرست با scope، افزودن، تعلیق/فعال‌سازی)، روابط ولی–دانش‌آموز (ثبت، فهرست، لغو)، `my-children` برای ولی، support grants (ایجاد، فهرست، لغو)؛ همه تغییرها audit |
| MFA | TOTP (RFC 6238) با راز رمزشده AES-256-GCM، ورود دومرحله‌ای با challenge، جلوگیری از replay، محدودیت تلاش، سیاست اجباری برای مدیران ← [ADR-0010](architecture/adr/0010-mfa-totp.md) |
| Support access | grant زمان‌دار، فقط‌خواندنی، قابل لغو، audit هر استفاده ← [ADR-0011](architecture/adr/0011-time-bound-support-access.md) |
| Web | ورود دومرحله‌ای (ارقام فارسی پذیرفته می‌شود)، کارت فعال/غیرفعال‌سازی MFA، فضای tenant در `/t/[tenantId]`: مدارس، اعضا، اولیا، دسترسی پشتیبانی، «فرزندان من»؛ هر بخش بر اساس permission واقعی از API |
| Ops | `school-api grant-app-role` (نقش superuser/BYPASSRLS را رد می‌کند)، `school-api seed-dev` (فقط development/test، داده ساختگی، رمز از env)، `deploy/postgres/init/10-app-role.sh`، Compose و CI با نقش runtime جدا |

## فاز C — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-10)

| فرمان | نتیجه |
|---|---|
| `ruff check` / `ruff format --check` / `mypy` (strict، src و tests) | پاس |
| `pytest` روی PostgreSQL 16.15 + Redis 7.0.15، API با نقش غیر superuser | **87 passed** (فاز A/B: 59) |
| migration round-trip `0001 ↔ 0002` و `alembic check` | پاس (داخل تست‌ها) |
| `pnpm lint` / `typecheck` | پاس |
| `pnpm test` (Vitest + axe-core) | **30 passed** (فاز A/B: 18) |
| `pnpm build` | موفق؛ مسیر جدید `/t/[tenantId]` |
| `pnpm test:e2e` روی stack واقعی، API با نقش `school_app` (RLS فعال)، دسکتاپ و موبایل | **6 passed**؛ این E2E یک باگ واقعی (فهرست مدارس فرم عضو پس از ساخت مدرسه به‌روز نمی‌شد) را پیدا کرد که رفع شد |
| `10-app-role.sh` روی PostgreSQL محلی (با رمز دارای `'`) | نقش با rolsuper=f و rolbypassrls=f ساخته شد |
| license gate / `pip-audit` / `pnpm audit` | ok / بدون آسیب‌پذیری / بدون آسیب‌پذیری |
| gitleaks روی working tree | فقط دو مقدار تست عمومی (با `gitleaks:allow` و توضیح) و فایل‌های build نادیده‌گرفته‌شده `.next` |
| `docker compose config` | معتبر (Docker daemon در این محیط نیست؛ `up` اجرا نشد) |

## فاز C — Done / Not Done

Done (با شواهد بالا): مدارس، مدیریت اعضا با scope و قواعد اعطا، رابطه ولی–دانش‌آموز و دید ولی، MFA برای همه کاربران و اجبار برای مدیران، support access زمان‌دار، RLS، seed توسعه، UI متصل به API واقعی.

Not Done (صریح):
- **کدهای بازیابی MFA و reset MFA توسط مدیر**: نیست؛ کاربری که گوشی را گم کند فعلاً راه خودکار ندارد.
- **QR code** برای ثبت MFA: کتابخانه اضافه نشد؛ کلید متنی و لینک `otpauth://` نمایش داده می‌شود.
- **دعوت با ایمیل / تأیید ایمیل / فراموشی رمز**: provider ایمیل انتخاب نشده؛ مدیر رمز اولیه می‌دهد.
- **ویرایش نقش یا حذف عضو**: فقط افزودن نقش و تعلیق/فعال‌سازی؛ حذف عمداً نیست (audit و سوابق).
- **ویرایش/بایگانی مدرسه**: فقط ایجاد و فهرست.
- **RLS برای tenants، users، auth_sessions، audit_events**: هنوز نه (ADR-0003).
- **CSP سخت‌گیر برای وب**، چرخش کلید رمزنگاری، break-glass پشتیبانی.
- (رفع شد پس از بازبینی) فهرست اعضا اکنون صفحه‌بندی دارد و انتخاب ولی/دانش‌آموز با جست‌وجوی سمت سرور (`role`، `school_id`، `q`) انجام می‌شود.

## فاز C — ریسک‌ها و تصمیم‌های باز
1. **کلید `SCHOOL_DATA_ENCRYPTION_KEY`**: از دست رفتنش یعنی MFA همه کاربران باید دوباره ثبت شود؛ باید در secret manager با backup نگه داشته شود.
2. **Volume قدیمی Postgres** (از فاز A/B): init script فقط روی volume تازه اجرا می‌شود؛ دستور دستی در [LOCAL_SETUP](operations/LOCAL_SETUP.md).
3. **قفل هدفمند حساب** (ریسک S5) همچنان باز است؛ تصمیم بین backoff تدریجی یا CAPTCHA با مالک محصول.
4. مجوز repository (LICENSE) هنوز انتخاب نشده؛ طبق تصمیم مالک، repo تا پایان پروژه عمومی می‌ماند.

## 1. (فاز A) نتیجه Repository audit

| مورد | یافته |
|---|---|
| Default branch | `main`، بدون branch دیگر، بدون PR باز |
| تاریخچه | ۵ commit، همه مستندات (`126e059` تا `17d7dd7`) |
| فایل‌ها | `README.md` و چهار سند در `docs/` (حدود ۶۳ KB متن) |
| کد، package، lockfile، migration، CI، Dockerfile | **وجود نداشت** |
| فایل مخفی یا secret | وجود نداشت (`ls -la`، `git ls-files`) |
| LICENSE | **وجود ندارد**؛ repository عمومی (public) است ← تصمیم لازم (بخش ۵) |

نتیجه: repository در عمل خالی از کد بود؛ هیچ فرضی درباره کد آماده گرفته نشد.

### تعارض‌ها با اسناد مرجع
- `TECHNICAL_DECISIONS.md` «Redis» را نام برده است. Redis 8 تحت AGPLv3/RSALv2/SSPL منتشر می‌شود که برای توزیع On-Premise ریسک مجوز دارد. در Compose و CI از **Valkey** (BSD-3، سازگار با پروتکل Redis) استفاده شد؛ کد فقط کلاینت `redis-py` (MIT) را می‌شناسد. ← [ADR-0006](architecture/adr/0006-valkey-instead-of-redis-server.md)
- TanStack Query و Zod در سند مرجع آمده‌اند ولی در این slice لازم نبودند و اضافه نشدند (قاعده «بدون dependency غیرضروری»). در فاز C با اولین فرم‌ها/جداول پیچیده بازبینی می‌شوند.
- ساختار پیشنهادی `packages/ui|types|api-client|config` ایجاد نشد، چون فعلاً فقط یک frontend وجود دارد؛ ایجاد پوشه خالی خلاف قاعده «بدون placeholder» بود. ← [ADR-0001](architecture/adr/0001-monorepo-layout-and-tooling.md)

## 2. (فاز B) آنچه ساخته شد

Vertical slice: **Platform health + Tenant bootstrap + Login/Session**، از UI تا پایگاه داده.

| لایه | محتوا |
|---|---|
| API (`apps/api`) | FastAPI modular monolith؛ ماژول‌های `platform`، `identity`، `tenancy`، `audit` |
| داده | PostgreSQL؛ migration `0001`: `users`، `auth_sessions`، `organizations`، `tenants`، `memberships`، `audit_events` (append-only با trigger) |
| Auth | Argon2id، JWT دسترسی ۱۰ دقیقه‌ای در حافظه، refresh token مات با rotation و تشخیص reuse در cookie از نوع HttpOnly + SameSite=Strict، بررسی زنده session در هر درخواست، logout با revoke، محدودیت brute-force با Valkey/Redis |
| Tenancy | ایجاد سازمان + tenant + مالک در یک تراکنش (فقط platform super admin)؛ tenant context فقط از membership معتبر سمت سرور؛ پاسخ ۴۰۴ یکسان برای tenant ناموجود و tenant دیگران |
| Authorization | Permission + scope در `core/authz.py`؛ ماتریس در [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md) و تست پارامتری برای همه نقش‌ها |
| Health | `/platform/health/live` و `/platform/health/ready` (DB + migration + Redis؛ 503 در صورت خرابی) |
| Observability | لاگ JSON روی stdout، `X-Correlation-Id` در همه پاسخ‌ها و خطاها و audit |
| Web (`apps/web`) | Next.js فارسی/RTL؛ صفحه ورود، پیشخوان (حساب، عضویت‌ها، سلامت سامانه)، فرم ایجاد tenant و فهرست tenantها برای مدیر پلتفرم؛ تاریخ شمسی متمرکز در `lib/date.ts` |
| Ops | `docker-compose.yml`، Dockerfileها (non-root)، `.env.example` بدون secret، CLI `school-api bootstrap-admin` و `school-api openapi` |
| CI | `.github/workflows/ci.yml`: lint، typecheck، تست روی PostgreSQL/Valkey واقعی، build، E2E مرورگر، license gate، pip-audit، pnpm audit، gitleaks |

## 3. (فاز B) نتایج واقعی اجرا

| فرمان | نتیجه |
|---|---|
| `uv run ruff check .` / `ruff format --check .` | پاس |
| `uv run mypy` (strict) و `uv run mypy tests` | پاس، بدون خطا |
| `uv run pytest` روی PostgreSQL 16.15 و Redis 7.0.15 محلی | **56 passed** |
| `uv run alembic upgrade head` → `alembic check` → `downgrade base` | پاس، بدون drift |
| `pnpm lint` / `pnpm typecheck` | پاس |
| `pnpm test` (Vitest + Testing Library + axe-core) | **18 passed** |
| `pnpm build` (Next.js 16.5.1) | موفق |
| `pnpm test:e2e` (Playwright با Google Chrome محلی، دسکتاپ و موبایل) روی stack واقعی | **4 passed** |
| `scripts/check_licenses.py` روی dependencyهای production | ok |
| `pip-audit` و `pnpm audit --audit-level high` | بدون آسیب‌پذیری شناخته‌شده |
| `docker compose config` | معتبر |

### آنچه این محیط نتوانست اجرا کند (جعل نشده)
- **Docker daemon در دسترس نبود** (`failed to connect to the docker API at unix:///var/run/docker.sock`). بنابراین `docker compose up` و build ایمیج‌ها اینجا اجرا نشد؛ فقط اعتبار فایل Compose بررسی شد. اولین اجرای واقعی ایمیج‌ها باید روی ماشین توسعه یا CI انجام شود.
- **دانلود مرورگر Playwright** از `cdn.playwright.dev` با 403 مسدود بود؛ E2E محلی با Chrome نصب‌شده سیستم اجرا شد. CI مرورگر رسمی را نصب می‌کند.
- تست‌های محلی روی PostgreSQL 16 و Redis 7 اجرا شدند؛ CI روی PostgreSQL 18 (pgvector) و Valkey 9.2 اجرا می‌شود. نتیجه CI در PR ثبت می‌شود.

## 4. (فاز B) Done / Not Done — موارد «فاز C» در بالا به‌روز شده‌اند

Done (با شواهد بالا): health، login، refresh rotation، logout، `/auth/me`، tenant bootstrap و فهرست tenantها، خواندن tenant و اعضا با مجوز، audit append-only، تست‌های cross-tenant و role escalation، UI متصل به API واقعی با حالت‌های loading/empty/error/success.

Not Done (صریح):
- **فراموشی رمز عبور**: صفحه وجود ندارد، چون provider ایمیل/پیامک انتخاب نشده؛ UI به‌جای لینک مرده این را اعلام می‌کند.
- **MFA** برای مدیران: طراحی در threat model، پیاده‌سازی در فاز C.
- **PostgreSQL RLS**: هنوز فعال نیست؛ isolation فعلاً در لایه application و تست‌شده است. ← ADR-0003
- مدیریت اعضا (افزودن/حذف/تغییر نقش)، schools زیر tenant، guardian relation، support access زمان‌دار: فاز C.
- Worker، MinIO، LiveKit، AI service: عمداً در این مرحله ساخته نشدند (بدون placeholder).
- Light/dark: از `prefers-color-scheme` پیروی می‌کند؛ کلید دستی هنوز نیست.
- OpenTelemetry: فقط correlation id و لاگ ساخت‌یافته؛ exporter هنوز نیست.
- SBOM: license gate هست ولی فایل SBOM (CycloneDX/SPDX) در release pipeline هنوز تولید نمی‌شود.

## 5. (فاز B) ریسک‌ها و تصمیم‌های لازم از مالک محصول

1. **مجوز repository**: repo عمومی است و LICENSE ندارد (یعنی «همه حقوق محفوظ» ولی کد برای همه قابل مشاهده). برای محصول تجاری SaaS/On-Premise باید تصمیم گرفته شود: private کردن repo یا انتخاب مجوز.
2. **ESLint 9.39.5** پشتیبانی رسمی‌اش تمام شده، ولی pluginهای `eslint-config-next` 16.5.1 هنوز ESLint 10 را پشتیبانی نمی‌کنند. فقط ابزار توسعه است؛ با انتشار نسخه سازگار ارتقا می‌یابد. ← ADR-0007
3. **Lockout هدفمند**: محدودیت ۵ تلاش ناموفق برای هر حساب در ۱۵ دقیقه، به مهاجم اجازه می‌دهد حساب یک مدیر را موقتاً قفل کند. کاهش ریسک (CAPTCHA/MFA/backoff تدریجی) در فاز C.
4. **IP واقعی کاربر** فقط وقتی درست است که `FORWARDED_ALLOW_IPS` دقیقاً به reverse proxy/وب محدود باشد (در Compose تنظیم شده؛ در استقرار واقعی باید بازبینی شود).
5. **وابستگی‌های LGPL** (`psycopg`، `sharp-libvips`) بررسی و به‌صورت استثنای مستند پذیرفته شدند ← [LICENSE_POLICY](security/LICENSE_POLICY.md). اگر مشاور حقوقی نظر دیگری دارد، `psycopg` با `asyncpg` (Apache-2.0) قابل جایگزینی است.
6. ایمیج‌های Docker با tag پین شده‌اند نه digest؛ pin با digest پیش از release.
7. سیاست نگهداری داده کودک، دیتاسنتر و providerهای پیامک/پرداخت/AI همچنان تصمیم باز هستند (بخش ۱۵ TECHNICAL_DECISIONS).

## 6. نقشه راه (سند مرجع نسخه ۲، فازهای 0 تا 13)

از 2026-12-10 سند مرجع نسخه ۲ الزام‌آور است. تعارض‌ها و فرض‌ها: [DECISION_LOG](DECISION_LOG.md). وضعیت‌ها طبق بند ۲۹: NOT STARTED، IN PROGRESS، BLOCKED، IMPLEMENTED، TESTED، VERIFIED، DONE (DONE فقط پس از review و merge).

| فاز | محدوده (نسخه ۲) | وضعیت | Branch / PR | آنچه از نسخه ۲ هنوز مانده |
|---|---|---|---|---|
| 0 — Audit & Planning | audit، dependency matrix، threat model، ADR، execution status | DONE (ادغام در main) | `feat/foundation-health-auth-tenant` / #1 | Repository Map و سندهای SRS/ARCHITECTURE (فاز 3 به بعد، D-11) |
| 1 — Foundation | monorepo، web، API، PostgreSQL، Redis/Valkey، Compose، Alembic، logging، health، CI | DONE (ادغام در main) | #1 | Monitoring در Compose (فاز 13)؛ Worker در فاز 3 و object storage در فاز 5 اضافه شدند؛ shared types در فاز 11 (D-10) |
| 2 — Identity & Multi-Tenancy | users، organizations، memberships، roles، permissions، session، tenant context، RLS، audit | DONE (ادغام در main) | `feat/phase-c-identity-tenancy` / #2 | نقش‌های `regional_admin` و `academic_deputy` (D-02)، فیلد تلفن (D-08) ← فاز 3 |
| 3 — School Management | **3a**: regions، نقش‌های regional_admin و academic_deputy، academic years و terms، grade levels، fields، subjects، classrooms، enrollments (انتقال/خروج)، teacher assignments، my-classes، ورود تاریخ شمسی | DONE (ادغام در main) | PR #3 (3a)، PR #4 (3b) | — |
| 4 — Academic Planning | schedules، entries، holidays، timetable با تشخیص تداخل، تقویم شمسی، courses، curriculum units | DONE (ادغام در main) | `feat/phase-4-academic-planning` / PR #5 | برنامه فرزند برای ولی (فاز 8)، موارد D-31 |
| 5 — LMS & Offline | محتوا (ویدئو، PDF، صوت، ...)، دسته‌بندی، lessons، learning paths، progress، object storage + لینک امضاشده، **PWA**: service worker، IndexedDB رمزنگاری‌شده، offline queue، sync engine، conflict resolution، `/sync` و `/sync/changes` | DONE (ادغام در main) | `feat/phase-5-lms-offline` / PR #6 | تمرین تعاملی و آزمون (فاز 6)، نمای ولی (فاز 8)، transcode/HLS و اسکن ویروس (فاز 13) |
| 6 — Assignments & Assessment | تکلیف فردی/گروهی، ارسال با نسخه، نمره و بازخورد با audit؛ بانک سؤال ۸ نوع، آزمون، attempt، نمره خودکار و دستی، rubric | VERIFIED (6a و 6b ادغام‌شده در main) | `feat/phase-6a-assignments` / PR #7، `feat/phase-6b-exams` / PR #8 | D-41 تا D-52، ADR-0017 و ADR-0018 |
| 7 — Live Classroom | LiveKit (token کوتاه‌عمر، room lifecycle)، صدا/تصویر/اشتراک صفحه، چت، **نظرسنجی، تخته هوشمند، اتاق‌های گروهی**، دست بالا، حضور از رویدادها، ضبط با Egress و رضایت، reconnection، کیفیت شبکه، webhook امن و idempotent | VERIFIED (منتظر ادغام) | `feat/phase-7-live-classroom` / PR #9 | اتصال LiveKit تولیدی (مالک)، آزمون بار (فاز 13)، انتخاب دستگاه در UI |
| 8 — Notifications & Parent Portal | مرکز اعلان، **Push، SMS و Email با provider adapter**، صف ارسال با retry و وضعیت، ترجیحات، پنل والد چندفرزندی، ارتباط با مدرسه، گزارش ماهانه | VERIFIED (منتظر ادغام) | `feat/phase-8-notifications-parent-portal` / PR #10 | ارسال واقعی SMS و push (مالک و استقرار)؛ گزارش هفتگی به‌جای ماهانه؛ push بومی (فاز 11)؛ D-67 |
| 9 — AI Education Engine | model gateway چند-provider (ابری/محلی)، orchestrator، prompt registry، دستیار معلم، tutor دانش‌آموز با سیاست سنی، تولید سؤال و محتوا، **OCR، STT، TTS** با adapter، RAG tenant-aware و permission-aware روی pgvector، تحلیل یادگیری، ارزیابی AI با تأیید معلم، dataset ارزیابی فارسی | VERIFIED (منتظر ادغام) | `feat/phase-9-ai-engine` / PR #11 | آزمون زنده Claude (کلید مالک)؛ OCR، STT، TTS و streaming (D-75)؛ تحلیل فردی در فاز 10 |
| 10 — Adaptive & School Intelligence | learning profiles، skill mastery، ارزیابی اولیه، تشخیص ضعف، محتوای شخصی، تحلیل مدیریتی با نمایش عدم قطعیت | VERIFIED (منتظر ادغام) | `feat/phase-10-adaptive-learning` / PR #12 | آزمون تعیین سطح جداگانه، IRT/BKT و پیشنهاد با مدل زبانی (D-82)؛ دقت روی داده واقعی |
| 11 — Mobile & Desktop | **React Native (Android/iOS)** و **Tauri** با API client و design tokens مشترک، push، offline، ذخیره امن token | VERIFIED (منتظر ادغام) | `feat/phase-11-mobile-desktop` / PR #13 | انتشار در فروشگاه‌ها، امضا، Firebase و APNs، کلید به‌روزرسان (مالک، D-88) |
| 12 — SaaS, On-Prem & Billing | plans، subscriptions، entitlements، usage counters، billing adapter، deployment profile، installer، backup/restore، upgrade | VERIFIED (منتظر ادغام) | `feat/phase-12-saas-commercialization` / PR #14 | درگاه زنده و متن حقوقی (مالک، D-94)؛ installer، deployment profile، backup/restore و upgrade به فاز 13 |
| 13 — Production Hardening | load test (سناریوهای ۲۰ تا ۲۰۰۰ جلسه)، security review، observability (Prometheus/Grafana/Sentry)، DR، SBOM، release pipeline | VERIFIED (منتظر ادغام) | `feat/phase-13-production-hardening` / PR #15 | استقرار روی سرور و دامنه واقعی، گیرنده هشدار و آزمون نفوذ انسانی (مالک) |

### سندهای الزامی نسخه ۲ (بند ۲۷)

| سند | وضعیت |
|---|---|
| README، EXECUTION_STATUS، ADRها، Threat Model، Authorization Matrix، Local Development Guide، OPEN_SOURCE_AUDIT | موجود (مسیرهای فعلی، D-11) |
| Backup/Restore Guide | حداقلی در LOCAL_SETUP؛ کامل در فاز 12 |
| DATABASE + ERD | IMPLEMENTED (فاز 3a): [architecture/DATABASE.md](architecture/DATABASE.md) |
| SRS، ARCHITECTURE، API + نمونه‌ها، SECURITY، UX_DESIGN، TEST_STRATEGY | NOT STARTED → از فاز 3b به بعد، هم‌زمان با کد |
| AI_DESIGN | IMPLEMENTED (فاز 9): ADR-0021 و [operations/AI.md](operations/AI.md) |
| DEPLOYMENT، On-Premise Installation Guide، Release Checklist | فاز 12 و 13 |
| Data Retention Policy | فاز 3 (همراه رضایت‌ها و داده دانش‌آموز) |

### واقع‌بینی درباره حجم
نسخه ۲ محصولی در اندازه چند تیم و چند سال است. هر فاز تنها وقتی DONE اعلام می‌شود که تعریف بند ۲۹ با شواهد برقرار باشد. اجزایی که به credential یا زیرساخت بیرونی نیاز دارند (provider پیامک/ایمیل/push، مدل‌های AI، LiveKit واقعی، حساب Apple/Google) طبق بند 30.4 با adapter واقعی، پیکربندی و تست یکپارچه آماده می‌شوند و تا اتصال واقعی «Production Ready» اعلام نمی‌شوند.

## 7. دستورهای اجرا

راهنمای کامل: [operations/LOCAL_SETUP.md](operations/LOCAL_SETUP.md).
