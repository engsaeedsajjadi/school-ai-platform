# Threat Model

تاریخ: 2026-12-10 (به‌روزرسانی فاز C) — روش: STRIDE روی جریان‌های موجود، به‌علاوه تهدیدهای شناخته‌شده فازهای بعد.
وضعیت هر کنترل: **پیاده و تست‌شده** / **پیاده** / **برنامه‌ریزی‌شده (فاز)**.

## 1. دارایی‌ها
1. داده شخصی دانش‌آموز (کودک)، والدین و کارکنان — بالاترین حساسیت.
2. نمره، حضور و غیاب، سوابق انضباطی (فازهای بعد).
3. اعتبارنامه‌ها: hash رمز، refresh token، `SCHOOL_JWT_SECRET`، رمز دیتابیس، کلیدهای LiveKit/AI (بعدی).
4. مرز tenant: اعتماد مدرسه به اینکه داده‌اش از مدرسه دیگر جداست.
5. audit log به‌عنوان شاهد.

## 2. بازیگران
مهاجم اینترنتی ناشناس؛ کاربر مجاز کنجکاو یا بدخواه (دانش‌آموز، والد، معلم) که می‌خواهد از محدوده‌اش فراتر برود؛ مدیر tenant بدخواه؛ اپراتور پلتفرم یا حساب سرقت‌شده او؛ dependency یا ایمیج آلوده (supply chain)؛ محتوای مخرب در اسناد RAG (فاز H).

## 3. مرزهای اعتماد

```
Browser ──HTTPS──> Web (Next.js) ──rewrite──> Core API ──> PostgreSQL
                                               └──────> Valkey/Redis
Operator ──CLI (school-api)──> PostgreSQL
```
مرورگر نامعتمد است. وب فقط پروکسی هم‌مبدأ است و تصمیم امنیتی نمی‌گیرد. API تنها نقطه enforcement است.

## 4. تهدیدها و کنترل‌ها (STRIDE)

| # | تهدید | کنترل | وضعیت |
|---|---|---|---|
| S1 | حدس رمز / credential stuffing | Argon2id؛ ۵ شکست/حساب و ۳۰/IP در ۱۵ دقیقه؛ پیام خطای یکسان؛ زمان پاسخ یکسان برای حساب ناموجود | پیاده و تست‌شده |
| S2 | سرقت refresh token | HttpOnly + SameSite=Strict + Path محدود؛ rotation؛ reuse ← revoke کل session + audit. اگر پاسخ تمدید به مرورگر نرسد (reload وسط درخواست)، وب با هدر `X-Refresh-Recover: 1` فقط یک بار و فقط ظرف مهلت ۱۰ ثانیه همان توکن قبلی را می‌چرخاند؛ دومین recovery پشت سر هم reuse حساب می‌شود و نشست را می‌بندد (D-100). | پیاده و تست‌شده |
| S3 | جعل JWT | HS256 با secret ≥ ۳۲ نویسه از env؛ بررسی iss/aud/exp/typ؛ session زنده در DB | پیاده و تست‌شده |
| S4 | تصاحب حساب مدیر | TOTP (RFC 6238) با راز رمزشده AES-256-GCM؛ جلوگیری از replay؛ محدودیت تلاش؛ سیاست `mfa_required_for_admins` (در production اجباری) | پیاده و تست‌شده؛ هشدار دستگاه جدید و کدهای بازیابی: باز |
| S5 | قفل کردن عمدی حساب مدیر با تلاش‌های ناموفق | قفل ۱۵ دقیقه‌ای فعلی؛ MFA تصاحب را سخت می‌کند ولی قفل را نه. backoff تدریجی/CAPTCHA | ریسک باز (تصمیم مالک محصول) |
| S6 | جعل IP در `X-Forwarded-For` برای دور زدن محدودیت IP، یا یک سطل IP مشترک برای همه کاربران پشت web | پراکسی لبه (Caddy) سرآیند را با نشانی اتصال بازنویسی می‌کند و مقدار کاربر را دور می‌ریزد؛ Next.js آن را عبور می‌دهد (بدون افزودن)؛ uvicorn فقط به `FORWARDED_ALLOW_IPS` (شبکه compose) اعتماد می‌کند؛ web منتشر نمی‌شود؛ محدودیت حساب مستقل از IP | پیاده؛ رفتار Caddy و Next با سرور echo آزموده شد |
| T1 | دستکاری audit log | trigger دیتابیس UPDATE/DELETE/TRUNCATE را رد می‌کند | پیاده و تست‌شده |
| T2 | دستکاری `tenant_id` در درخواست | tenant از body پذیرفته نمی‌شود (`extra=forbid`)؛ path فقط با membership معتبر | پیاده و تست‌شده |
| T3 | migration مخرب/ناقص | `alembic check` و round-trip downgrade/upgrade در تست؛ مدل = migration | پیاده و تست‌شده |
| R1 | انکار عملیات حساس | audit برای login (موفق/ناموفق)، logout، reuse، ایجاد tenant، اعطای نقش، رد دسترسی؛ همراه correlation id | پیاده و تست‌شده |
| I1 | نشت داده بین tenantها (IDOR) | `require_tenant_permission` مرکزی؛ 404 یکسان؛ تست منفی برای هر endpoint | پیاده و تست‌شده |
| I2 | باگ query که فیلتر tenant را جا بیندازد | PostgreSQL RLS (ENABLE + FORCE) روی schools، memberships، guardian_student_relations، support_access_grants؛ API با نقش غیر superuser و بدون BYPASSRLS؛ `app.tenant_id` با `set_config(..., true)` فقط در همان تراکنش | پیاده و تست‌شده؛ جدول‌های tenants/users/audit هنوز RLS ندارند |
| I3 | دسترسی اپراتور پلتفرم به داده مدرسه | بدون دسترسی ضمنی (ADR-0009)؛ support grant صریح، زمان‌دار (حداکثر ۷۲ ساعت)، فقط‌خواندنی، قابل لغو، هر استفاده audit (ADR-0011) | پیاده و تست‌شده |
| I4 | نشت رمز در لاگ یا پاسخ خطا | validation مقدار ورودی را بازتاب نمی‌دهد؛ access log بدون body؛ audit بدون رمز | پیاده و تست‌شده |
| I5 | افشای اطلاعات زیرساخت در health | فقط ok/fail برای هر مؤلفه، بدون hostname و متن خطا | پیاده |
| I6 | PII کودک به AI provider خارجی | policy engine، redaction، تأیید صریح tenant | برنامه‌ریزی‌شده (H) |
| I7 | فایل خصوصی با URL عمومی | signed URL کوتاه‌عمر، object path با tenant | برنامه‌ریزی‌شده (E) |
| I8 | secret در git | `.gitignore` برای `.env`؛ gitleaks روی کل تاریخچه در CI | پیاده |
| D1 | اشباع login یا Redis down | fail-closed با 503 (عمداً)؛ readiness، Redis را گزارش می‌کند | پیاده و تست‌شده |
| D2 | درخواست‌های سنگین / صفحه‌بندی نامحدود | `limit` حداکثر ۱۰۰/۲۰۰؛ طول فیلدها محدود | پیاده و تست‌شده |
| D3 | DoS عمومی، اتصال هم‌زمان کلاس زنده | rate limit سراسری در لبه، تست بار | برنامه‌ریزی‌شده (F، I) |
| E1 | ارتقای نقش (مالک tenant ← پلتفرم) | permissionهای پلتفرم فقط از `users.platform_role` با check constraint | پیاده و تست‌شده |
| E2 | انتقال نقش بین tenantها | permission فقط از نقش‌های همان tenant محاسبه می‌شود | پیاده و تست‌شده |
| E5 | مدیر مدرسه نقش بالاتر یا مدرسه دیگر را اعطا کند | `GRANTABLE_ROLES` + scope مدرسه؛ CHECK دیتابیس برای نقش/مدرسه | پیاده و تست‌شده |
| E6 | مدیر خودش را تعلیق یا مالک را حذف کند | تغییر membership خود ممنوع؛ owner فقط توسط owner | پیاده و تست‌شده |
| I9 | ولی داده کودکی که به او مربوط نیست را ببیند | `my-children` فقط از رابطه فعال همان ولی؛ لغو رابطه فوری | پیاده و تست‌شده |
| I10 | افشای راز TOTP از دیتابیس یا backup | رمزنگاری AES-256-GCM با AAD شناسه کاربر؛ کلید فقط در env/secret manager؛ نبود کلید ← 503 (fail closed) | پیاده و تست‌شده؛ چرخش کلید: باز |
| E3 | ساخت super admin دوم از مسیر bootstrap | CLI در صورت وجود super admin امتناع می‌کند | پیاده و تست‌شده |
| E4 | super admin یا مدیر tenant کاربر موجود را عضو کند | فقط دسترسی به همان tenant را می‌دهد؛ رمز کاربر موجود تغییر نمی‌کند؛ audit می‌شود؛ تأیید ایمیل کاربر | audit پیاده؛ تأیید ایمیل: باز (provider ایمیل انتخاب نشده) |
| X1 | XSS که token را بدزدد | React escaping؛ access token فقط در حافظه؛ refresh غیرقابل‌خواندن؛ CSP برای وب | ۲ مورد اول پیاده؛ CSP سخت‌گیر وب: باز (نیاز به nonce در Next.js) |
| X2 | CSRF روی refresh | SameSite=Strict + هدر `X-Requested-With` + نبود CORS | پیاده و تست‌شده |
| X3 | clickjacking | `X-Frame-Options: DENY` روی وب و API | پیاده |
| SC1 | dependency آلوده یا مجوز ناسازگار | lockfile، `--frozen`، pip-audit، pnpm audit، license gate | پیاده (CI) |
| SC2 | ایمیج پایه تغییرکرده | pin با digest و اسکن ایمیج (Trivy/Grype) | برنامه‌ریزی‌شده (I) |
| AI1 | prompt injection در اسناد بازیابی‌شده | سند = داده نامعتمد؛ policy خارج از context مدل؛ تست adversarial فارسی | برنامه‌ریزی‌شده (H) |
| AI2 | تقلب در آزمون فعال با tutor | policy قطع/محدودسازی در زمان آزمون | برنامه‌ریزی‌شده (G، H) |
| LV1 | webhook جعلی LiveKit یا تکرار آن | بررسی امضا، replay window، idempotency key | برنامه‌ریزی‌شده (F) |

## 5. داده کودک و حریم خصوصی (اصول برای فازهای بعد)
data minimization؛ نگهداری حداقلی IP و user-agent (فعلاً فقط user-agent کوتاه‌شده در session، IP ذخیره نمی‌شود و فقط به‌صورت شمارنده موقت در Redis است)؛ retention و حذف مستند برای هر جدول؛ export و حذف بنا به درخواست ولی؛ AI بدون تصمیم نهایی درباره دانش‌آموز.

## 6. بازبینی
این سند با هر فاز، هر endpoint حساس جدید و هر integration خارجی به‌روز می‌شود.
