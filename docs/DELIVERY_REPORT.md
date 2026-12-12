# گزارش جامع تحویل — School AI Platform، فازهای 7 تا 13

تاریخ: 2026-12-12. این گزارش بر پایه اجرای واقعی تست‌ها در محیط توسعه Claude و نتیجه CI در GitHub است. جزئیات هر فاز در [EXECUTION_STATUS.md](EXECUTION_STATUS.md) آمده است. هر جا نتیجه‌ای فقط در این محیط دیده شده یا به حساب بیرونی وابسته است، همین‌جا گفته شده.

## ۱. معماری نهایی
- **Core API**: Python 3.13، FastAPI، SQLAlchemy 2.1، Alembic، Pydantic؛ یک monolith ماژولار با ۲۲ ماژول دامنه در `apps/api/src/school_api/modules/`.
- **پایگاه داده**: PostgreSQL 18 با Row Level Security اجباری روی همه جدول‌های مدرسه و pgvector برای RAG. برنامه با نقش غیرمدیر و بدون `BYPASSRLS` وصل می‌شود.
- **صف و cache**: صف کار پس‌زمینه در خود PostgreSQL (ADR-0012)؛ Valkey برای محدودیت نرخ، نشست و cache.
- **فایل**: SeaweedFS سازگار با S3، لینک امضاشده کوتاه‌عمر.
- **رسانه**: LiveKit (Cloud یا self-hosted) فقط برای صدا و تصویر؛ مجوز، حضور و داده کلاس در پایگاه داده اصلی (ADR-0019).
- **AI**: gateway چند-provider (هر API سازگار با OpenAI و Anthropic) با fallback، سهمیه و ledger (ADR-0021).
- **کلاینت‌ها**: Next.js و React برای وب (همان مبدأ، `/api/v1` به API پراکسی می‌شود)، Expo برای Android و iOS، Tauri برای دسکتاپ؛ API client و design tokens مشترک در `packages/`.
- **استقرار**: Docker Compose روی یک میزبان، Caddy با TLS، Prometheus، Alertmanager و Grafana (ADR-0025).

## ۲. قابلیت‌های پیاده‌سازی‌شده
فهرست کامل هر فاز در جدول «آنچه ساخته شد» همان فاز در EXECUTION_STATUS است. خلاصه برای اپراتور: [RELEASE_NOTES.md](operations/RELEASE_NOTES.md).

## ۳. وضعیت هر فاز
| فاز | PR | وضعیت | توضیح |
|---|---|---|---|
| 6b آزمون و بانک سؤال | #8 | **VERIFIED، ادغام‌شده در `main`** | |
| 7 کلاس زنده | #9 | **VERIFIED** | CI سبز؛ اتصال LiveKit تولیدی BLOCKED |
| 8 اعلان و پنل والدین | #10 | **VERIFIED** | CI سبز؛ SMS و push واقعی BLOCKED |
| 9 موتور AI | #11 | **VERIFIED** | CI با مدل باز Ollama سبز؛ Claude زنده BLOCKED (کلید) |
| 10 یادگیری تطبیقی | #12 | **VERIFIED** | CI سبز |
| 11 موبایل و دسکتاپ | #13 | **VERIFIED** | build هر سه پلتفرم در CI سبز؛ انتشار و امضا BLOCKED |
| 12 SaaS و Billing | #14 | **VERIFIED** | CI سبز؛ پرداخت زنده BLOCKED |
| 13 Production | #15 | **VERIFIED** | CI سبز روی `32817da` (۱۱ از ۱۱ job)؛ استقرار روی دامنه و سرور واقعی BLOCKED |

PRهای #9 تا #15 روی هم چیده شده‌اند و پیش‌نویس‌اند. ادغام با مالک مخزن است و باید به ترتیب انجام شود. چون #8 ادغام شده، base در PR #9 هنوز `feat/phase-6b-exams` است و پیش از ادغام باید به `main` تغییر کند.

## ۴. ساختار Backend
`apps/api/src/school_api/`: `core/` (تنظیمات، مجوز، خطا، لاگ، metric، محدودیت نرخ، کنترل پذیرش، ذخیره‌ساز)، `db/` (session با RLS، مدل‌ها، index کلید خارجی)، `modules/` (academics، adaptive، ai، assignments، attendance، audit، billing، clientreports، exams، grading، identity، imports، jobs، live، lms، notifications، planning، platform، portal، profiles، reports، tenancy)، `cli.py` (serve، worker، migrate، bootstrap، backup، seed-load و غیره). تست‌ها در `apps/api/tests/`.

## ۵. ساختار Frontend
- وب (`apps/web/app`): ورود، فضای کار مدرسه `/t/[tenantId]` (همه ماژول‌ها بر پایه نقش)، کلاس زنده `/t/[tenantId]/live/[sessionId]`، صورت‌حساب `/t/[tenantId]/billing`، دانش‌آموز `/learn`، Super Admin `/admin`، صفحه‌های عمومی (`/welcome`، `/pricing`، `/demo`، `/signup`، `/guide`، `/support`، `/privacy`، `/terms`، `/feedback`).
- موبایل (`apps/mobile`)، دسکتاپ (`apps/desktop`)، API client و design tokens مشترک (`packages/`).

## ۶. پایگاه داده و Migrationها
۲۰ migration از `0001` تا `0020`؛ مستند در [DATABASE.md](architecture/DATABASE.md). فازهای این گزارش: `0011` آزمون، `0012` کلاس زنده، `0013` اعلان و والدین، `0014` AI، `0015` یادگیری تطبیقی، `0016` دستگاه‌های push، `0017` SaaS، `0018` index کلیدهای خارجی، `0019` شناسه پیگیری کارها، `0020` نشانه recovery نشست. هر migration در تست‌ها از base تا head و برعکس روی PostgreSQL واقعی اجرا می‌شود و تطابق مدل و schema بررسی می‌شود.

## ۷. APIها
۲۶۴ مسیر و ۳۳۹ عملیات در [openapi.json](api/openapi.json): ۲۱۸ مسیر زیر `/api/v1/tenants/{t}/…`، ۲۸ مسیر سکو، ۱۰ مسیر احراز هویت، ۳ مسیر عمومی، webhookهای LiveKit و درگاه‌ها، و `/metrics`. آزمون `test_security_sweep.py` هر مسیر را از نظر ورود، token جعلی، دسترسی بین Tenant و دسترسی سکو بررسی می‌کند.

## ۸. صفحات و داشبوردها
داشبورد بر پایه نقش برای مدیر، معاون، معلم، دانش‌آموز و والد؛ کلاس زنده معلم و دانش‌آموز؛ پنل والدین؛ دستیار AI و معلم هوشمند؛ مسیر یادگیری و داشبورد تطبیقی کلاس؛ پنل صورت‌حساب مدرسه؛ پنل Super Admin با گزارش‌های تجاری؛ داشبورد عملیاتی Grafana (۱۰ پنل).

## ۹. اپلیکیشن موبایل
Expo SDK 58 و React Native 0.88. build اندروید (APK) و iOS برای شبیه‌ساز در CI سبز. انتشار در Google Play و App Store و Push روی گوشی واقعی **BLOCKED**: حساب توسعه‌دهنده، پروژه Firebase و گواهی Apple با مالک.

## ۱۰. اپلیکیشن دسکتاپ
Tauri 2.13 روی Windows، macOS و Linux؛ build در CI سبز. امضای کد و به‌روزرسانی خودکار امضاشده **BLOCKED**: گواهی امضا با مالک.

## ۱۱. AI Engine
VERIFIED با مدل باز واقعی (Ollama). provider، fallback، سهمیه، RAG با منبع، محافظت injection و جداسازی Tenant تست شده‌اند. Claude زنده با کلید API مالک **BLOCKED**؛ adapter با SDK رسمی و قرارداد wire تست شده است.

## ۱۲. Adaptive Learning
VERIFIED: مدل تسلط با اطمینان، مسیر بر پایه پیش‌نیاز، مرور SM-2، داشبوردهای سه نقش، اصلاح معلم و گزارش کیفیت.

## ۱۳. SaaS و Billing
VERIFIED: پلن قابل تنظیم، محدودیت‌ها، اشتراک کامل، فاکتور، Stripe و زرین‌پال روی سرور محلی با قرارداد و امضای واقعی، جلوگیری از پرداخت تکراری، Super Admin و گزارش‌ها. پرداخت زنده و متن حقوقی نهایی **BLOCKED** (مالک).

## ۱۴. گزارش Security Audit
[SECURITY.md](operations/SECURITY.md): کنترل‌های هر مورد دستور 13.1، نتیجه pip-audit (بدون آسیب‌پذیری شناخته‌شده)، pnpm audit (۸ مورد متوسط در ابزار تست موبایل، ریسک پذیرفته‌شده، صفر مورد high)، Trivy. آزمون نفوذ انسانی انجام نشده است.

## ۱۵. گزارش Performance
[PERFORMANCE.md](operations/PERFORMANCE.md): سناریوی `mix` با ۱۰۰ کاربر نقش‌محور ۱۸۶ درخواست در ثانیه، ۰٪ خطا، p95 برابر ۱۲۸ ms. در فشار، کنترل پذیرش خطا را از ۴٫۲۴٪ به ۰٫۲۵٪ رساند. queryهای صفحه تکالیف از ۵۴ به ۱۸. این اعداد روی سخت‌افزار محیط توسعه است و روی سرور واقعی باید دوباره اندازه گرفته شود.

## ۱۶. گزارش تست‌ها (PASS / FAIL / BLOCKED)
| مجموعه | نتیجه |
|---|---|
| API (pytest روی PostgreSQL 18، Valkey، SeaweedFS، Mailpit؛ نقش غیرمدیر با RLS) | PASS: در CI ۴۷۵ پاس، ۰ skip، ۰ شکست (در این محیط ۵ تست LiveKit واقعی skip می‌شود) |
| Web (tsc، ESLint، Vitest، build) | PASS: ۱۳۶ از ۱۳۶ |
| E2E (Playwright، Chromium دسکتاپ و موبایل، LiveKit واقعی، saas و billing) | PASS: در CI ۳۴ پاس، ۰ skip، ۰ شکست (در این محیط ۳۲ پاس و ۲ skip، چون spec AI مدل محلی می‌خواهد) |
| Security sweep همه مسیرها | PASS |
| Migration رفت و برگشت و تطابق schema | PASS |
| Mobile و Desktop build | PASS (CI فاز 11 و 12) |
| Load و stress (k6) | PASS طبق آستانه‌های `load/school.js` |
| Production smoke (deploy، backup، restore، rollback روی stack کامل) | PASS در این محیط و در CI روی #15 |
| هشدارها (`promtool test rules`) و shellcheck | PASS |
| Regression | PASS: همه تست‌های فازهای قبلی در همان اجراها |
| Claude زنده، SMS، push گوشی و مرورگر واقعی، LiveKit تولیدی، پرداخت زنده، انتشار در فروشگاه‌ها | BLOCKED (حساب یا کلید مالک) |

## ۱۷. وضعیت CI/CD
`.github/workflows/ci.yml`: API، Web، E2E، Supply chain (license، gitleaks، audit)، و از فاز 13 job `production` (build image، Trivy، `prod-smoke.sh`). `native.yml`: موبایل، Android، iOS، دسکتاپ روی سه سیستم‌عامل. CD خودکار به سرور عمداً وجود ندارد؛ استقرار با `scripts/deploy.sh` روی سرور انجام می‌شود.

## ۱۸. روش نصب و اجرا
توسعه: [LOCAL_SETUP.md](operations/LOCAL_SETUP.md). Production: [INSTALLATION.md](operations/INSTALLATION.md).

## ۱۹. روش Deployment
[DEPLOYMENT.md](operations/DEPLOYMENT.md): `scripts/deploy.sh` با پشتیبان پیش از استقرار و بررسی سلامت، `scripts/rollback.sh` برای بازگشت، قاعده migration فقط-افزودنی.

## ۲۰. متغیرهای محیطی
همه در [ENVIRONMENT.md](operations/ENVIRONMENT.md)؛ تستی جلوی تنظیم مستندنشده را می‌گیرد. secretها فقط از فایل یا متغیر محیطی خوانده می‌شوند و در مخزن نیستند.

## ۲۱. سرویس‌های خارجی موردنیاز
الزامی: هیچ سرویس پولی. اختیاری و با حساب مالک: LiveKit Cloud (یا سرور خود)، provider مدل AI (Anthropic یا هر API سازگار)، Kavenegar برای SMS، SMTP، Firebase و Apple برای push موبایل، Stripe یا زرین‌پال، حساب‌های Google Play، App Store و گواهی امضای دسکتاپ، گیرنده هشدار.

## ۲۲. محدودیت‌ها و موارد باقی‌مانده
- استقرار بدون وقفه نیست (یک میزبان).
- OpenTelemetry و ردیاب خطا نصب نیست؛ لاگ JSON با شناسه پیگیری و هشدار ۵xx جایگزین است.
- بازیابی رمز فراموش‌شده و حذف خودکار کامل داده مدرسه یا کاربر وجود ندارد.
- CSP برای script به `'unsafe-inline'` نیاز دارد.
- آزمون نفوذ انسانی، WAF و DDoS بیرون از مخزن.
- فاکتور رسمی (سامانه مؤدیان) ساخته نشده؛ تبدیل ارز نداریم.
- همه موارد BLOCKED بند ۱۶.

## ۲۳. Commitها و Pull Requestها
| فاز | Branch | PR | آخرین commit |
|---|---|---|---|
| 6b | `feat/phase-6b-exams` | #8 (ادغام‌شده) | `5d171fb` |
| 7 | `feat/phase-7-live-classroom` | #9 | `cf7c7c3` |
| 8 | `feat/phase-8-notifications-parent-portal` | #10 | `d589ca8` |
| 9 | `feat/phase-9-ai-engine` | #11 | `d7bf8af` |
| 10 | `feat/phase-10-adaptive-learning` | #12 | `bec16ba` |
| 11 | `feat/phase-11-mobile-desktop` | #13 | `334aa3a` |
| 12 | `feat/phase-12-saas-commercialization` | #14 | `019fe10` |
| 13 | `feat/phase-13-production-hardening` | #15 | head همین branch |

فهرست commitهای هر فاز در EXECUTION_STATUS و در خود PR آمده است.

## ۲۴. راهنمای بهره‌برداری و نگهداری
[ADMIN_MANUAL.md](operations/ADMIN_MANUAL.md)، [USER_MANUAL.md](operations/USER_MANUAL.md)، [MONITORING.md](operations/MONITORING.md)، [INCIDENT_RUNBOOK.md](operations/INCIDENT_RUNBOOK.md)، [TROUBLESHOOTING.md](operations/TROUBLESHOOTING.md)، [BACKUP_RESTORE.md](operations/BACKUP_RESTORE.md).

## نتیجه
کد و آزمون فازهای 7 تا 13 کامل است. فازهای 7 تا 13 همه VERIFIED هستند (CI سبز روی هر PR). پروژه تا وقتی موارد BLOCKED با حساب‌های مالک آزموده نشده‌اند و PRها ادغام نشده‌اند، «منتشرشده» حساب نمی‌شود.
