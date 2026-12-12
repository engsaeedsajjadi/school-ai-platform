# مدل تهدید انتشار (Release Threat Model)

تاریخ: 2026-12-12 (UTC). این سند مدل تهدید پایه ([security/THREAT_MODEL.md](../security/THREAT_MODEL.md)، STRIDE برای هویت و Tenant) را برای کل سکوی یکپارچه (فاز 0 تا 13) گسترش می‌دهد و هر تهدید را به شاهد آزمون یا یافته [SECURITY_AUDIT.md](SECURITY_AUDIT.md) وصل می‌کند.

## دارایی‌ها به ترتیب حساسیت
1. داده شخصی کودکان: هویت، تماس، رابطه با ولی، حضور، نمره، پیشرفت تطبیقی.
2. گفت‌وگوهای AI دانش‌آموز، ضبط کلاس زنده، فایل‌های بارگذاری‌شده (تکلیف، محتوا، تصویر سؤال).
3. اعتبارنامه‌ها و کلیدها: hash رمز، refresh token (کوکی وب و keystore بومی)، `SCHOOL_JWT_SECRET`، `SCHOOL_DATA_ENCRYPTION_KEY`، کلید LiveKit، کلید provider AI، راز webhook پرداخت، کلید VAPID و حساب سرویس FCM.
4. مرز Tenant و مرز مدرسه درون Tenant.
5. صورتحساب و وضعیت اشتراک (اثر مالی).
6. audit log و backup.

## مرزهای اعتماد
```
مرورگر / اپ موبایل / دسکتاپ (نامعتمد)
   │ HTTPS (Caddy: TLS، HSTS، بازنویسی X-Forwarded-For)
   ▼
Web (Next.js، فقط پراکسی هم‌مبدأ و CSP) ──► Core API (تنها نقطه تصمیم) ──► PostgreSQL (RLS، نقش NOBYPASSRLS)
                                              │        ├──► Valkey (rate limit، نشست MFA)
                                              │        └──► SeaweedFS S3 (bucket خصوصی، لینک امضاشده)
                                              ├──► Worker (همان پایگاه داده، Tenant از payload کار)
                                              ├──► LiveKit (token صادره API؛ webhook امضاشده برمی‌گردد)
                                              ├──► Provider AI (OpenAI-سازگار / Anthropic)
                                              ├──► SMTP، Kavenegar، Web Push، FCM
                                              └──► Stripe / زرین‌پال (webhook امضاشده / verify سمت سرور)
اپراتور ── CLI school-api (پایگاه داده با نقش مالک) ── backup / restore / reset-credentials
```

## تهدیدها، کنترل‌ها و شاهد
| # | تهدید | کنترل | شاهد | وضعیت |
|---|---|---|---|---|
| A1 | دسترسی بین Tenant از API | `require_tenant_permission`، RLS FORCE روی همه جدول‌های Tenant | `test_security_sweep.py` (هر عملیات)، `test_rls.py` | VERIFIED |
| A2 | IDOR درون Tenant (دانش‌آموز ← دانش‌آموز، والد ← کودک دیگر، معلم ← کلاس دیگر) | بررسی رابطه در سرویس؛ 404 یکسان | `test_authz_matrix.py`، `test_parent_portal.py`، آزمون پویای این ممیزی (۱۵ مسیر والد) | VERIFIED |
| A3 | ارتقای امتیاز (دانش‌آموز ← کارکنان، مالک Tenant ← سکو) | مجوز سمت API؛ مسیرهای `/platform` فقط سکو | sweep؛ آزمون پویا (۴۲ مسیر × ۴ نقش) | VERIFIED |
| A4 | پشتیبانی سکو دسترسی پنهان بگیرد | مدیر سکو دسترسی ضمنی ندارد؛ grant زمان‌دار، audit | `test_phase_c.py` | VERIFIED |
| B1 | کار پس‌زمینه بدون Tenant درست اجرا شود | Tenant و correlation id در payload کار؛ `set_tenant` پیش از اجرا | `test_imports.py`، `test_observability.py` | VERIFIED |
| C1 | دسترسی به فایل دیگران | bucket خصوصی؛ کلید ساخته سرور؛ لینک امضاشده با TTL؛ Tenant از ادعای token | `test_lms.py` (منقضی، جعلی)، `test_exams.py` (تصویر سؤال فقط برای شرکت‌کننده) | VERIFIED |
| C2 | فایل مخرب (HTML/SVG با اسکریپت، نوع جعلی) | تشخیص نوع از محتوا؛ `nosniff`؛ CSP sandbox روی هر فایل جز PDF؛ attachment برای نوع غیر inline | `serve_file`، `test_lms.py` | VERIFIED؛ اسکن بدافزار نیست (OPEN) |
| C3 | خستگی حافظه با بدنه بزرگ | سقف بدنه | `test_body_limit.py` | FIXED (SEC-01) |
| D1 | توکن LiveKit با امتیاز زیاد یا عمر طولانی | API تنها صادرکننده؛ TTL ۱۰ دقیقه (۶۰ تا ۳۶۰۰)؛ publish فقط منابع نقش؛ `can_publish_data=false`؛ `can_update_own_metadata=false` | `test_live_unit.py`، `test_live_livekit.py` | VERIFIED |
| D2 | webhook جعلی LiveKit | امضای JWT و hash بدنه با `WebhookReceiver` رسمی؛ سقف ۶۴ KiB؛ audit رد | `test_live.py` | VERIFIED |
| D3 | ضبط بدون رضایت یا دسترسی به ضبط | رضایت append-only؛ حذف خودکار پس از مهلت؛ لینک امضاشده | `test_live.py`، `test_live_livekit.py` (CI) | VERIFIED در CI |
| E1 | نشت داده با RAG یا تاریخچه AI بین Tenant یا کلاس | بازیابی محدود به `lms._visible(access)` و Tenant؛ RLS روی جدول‌های AI؛ ledger بدون متن | `test_ai.py` | VERIFIED |
| E2 | prompt injection مستقیم و غیرمستقیم | جداسازی متن منبع از دستور؛ محافظ injection؛ بدون ابزار و بدون عامل (agency) | `test_ai.py`؛ E2E `ai` با Ollama در CI | VERIFIED با مدل کوچک؛ مدل بزرگ آزموده نشد |
| E3 | سوءاستفاده هزینه AI | سهمیه Tenant و کاربر، محدودیت نرخ، cache، ledger | `test_ai.py` | VERIFIED |
| E4 | fallback ناامن به provider دیگر | fallback فقط بین providerهای پیکربندی‌شده اپراتور؛ سیاست Tenant | `test_ai.py` | VERIFIED |
| F1 | webhook یا callback پرداخت جعلی، پرداخت تکراری | HMAC-SHA256 با تحمل زمانی (Stripe)؛ verify سمت سرور (زرین‌پال)؛ یکتایی پرداخت | `test_billing.py` | VERIFIED (قرارداد محلی) |
| G1 | SSRF از endpoint push کاربر | فهرست مجاز میزبان + CHECK https | `test_notifications.py` | VERIFIED |
| G2 | لینک لغو اشتراک ایمیل جعلی | امضا + POST | `test_notifications.py` | VERIFIED |
| H1 | سرقت refresh token بومی | keystore سیستم‌عامل؛ چرخش و reuse | `test_native.py` | VERIFIED در API |
| I1 | قفل شدن دائمی مدیر (گم شدن TOTP) | `reset-credentials` اپراتور با audit | `test_cli.py` | FIXED (SEC-02) |
| J1 | نشت backup | `umask 077`؛ انتقال رمزشده با اپراتور | — | OPEN (SEC-06) |
| K1 | زنجیره تأمین (بسته آلوده، image) | lockfile، pip-audit، pnpm audit، license gate، gitleaks، Trivy، SBOM | [SUPPLY_CHAIN_AUDIT.md](SUPPLY_CHAIN_AUDIT.md) | VERIFIED |
| K2 | کد PR نامعتمد به راز CI برسد | فقط `pull_request` (نه `pull_request_target`)، `permissions: contents: read`، هیچ `secrets.*` در workflowها | بازبینی `.github/workflows/` | VERIFIED |
| K3 | تغییر بی‌بازبینی در `main` | — | `branches/main/protection` = 404 | OPEN (SEC-04) |
| L1 | نشت داده در لاگ | لاگ JSON با الگوی route، بدون بدنه، توکن یا رمز؛ متن AI در ledger نیست | `test_observability.py` | VERIFIED |
| M1 | محافظت سنی دانش‌آموز | محتوای AI با سیاست ایمنی Tenant؛ ارتباط ولی فقط پس از تأیید؛ رضایت‌ها append-only | `test_ai.py`، `test_guardian_consent.py` | VERIFIED در حد کد؛ بازبینی حقوقی متن‌ها با مالک |

## ریسک‌های باقی‌مانده که مالک باید بپذیرد یا رفع کند
SEC-04 (محافظت شاخه)، SEC-05 (CSP inline)، SEC-06 (رمز backup)، SEC-07 (سقف منابع)، نبود اسکن بدافزار فایل، نبود آزمون نفوذ انسانی، و قفل ۱۵ دقیقه‌ای عمدی حساب (S5 در مدل پایه).
