# ممیزی امنیتی (Security Audit)

تاریخ: 2026-12-12 (UTC). کد: `integration/complete-platform-release` (PR #16). مدل تهدید: [THREAT_MODEL.md](THREAT_MODEL.md). زنجیره تأمین: [SUPPLY_CHAIN_AUDIT.md](SUPPLY_CHAIN_AUDIT.md). کنترل‌های طراحی و چک‌لیست استقرار از پیش در [operations/SECURITY.md](../operations/SECURITY.md) است و اینجا تکرار نمی‌شود.

## نتیجه
- **CRITICAL: ۰، HIGH: ۰.** هیچ یافته قابل بهره‌برداری Critical یا High پیدا نشد.
- **MEDIUM: ۵** (۲ رفع‌شده در این ممیزی، ۳ باز و نیازمند اقدام مالک یا عملیات).
- **LOW: ۵** (۱ رفع‌شده). **INFORMATIONAL: ۳.**
- این ممیزی آزمون نفوذ انسانی نیست. آنچه آزموده نشده در پایان آمده است.

## روش و پوشش
| روش | ابزار و دامنه | نتیجه |
|---|---|---|
| آزمون خودکار امنیت در مخزن | `test_security_sweep.py` (هر ۳۳۹ عملیات: بی‌توکن، توکن جعلی، Tenant دیگر، مسیر سکو)، `test_rls.py`، `test_authz_matrix.py`، `test_auth.py`، `test_security_unit.py`، تست‌های webhook و امضا در live و billing | همه PASS (pytest کامل) |
| آزمون پویا روی API در حال اجرا (این ممیزی) | uvicorn با نقش `NOBYPASSRLS` روی پایگاه داده‌ای که از نسخه قبلی ارتقا یافته و داده نمونه دارد؛ اسکریپت `probe.py` و `probe2.py` | پایین |
| تحلیل ایستا | Bandit 1.x (۳۶ مورد: ۰ High، ۶ Medium، ۳۰ Low)، Semgrep با قواعد `semgrep-rules` (python، typescript، generic/secrets؛ ۴۸ مورد) | همه بررسی شد؛ هیچ مورد قابل بهره‌برداری نبود (جدول پایین) |
| اسرار | Gitleaks 8.30 روی **کل تاریخچه** (۱۷۵+ commit همه شاخه‌ها) | بدون نشتی |
| وابستگی‌ها | pip-audit، pnpm audit، Trivy روی image | [SUPPLY_CHAIN_AUDIT.md](SUPPLY_CHAIN_AUDIT.md) |
| بازبینی دستی | احراز هویت، کوکی و CSRF، JWT، صدور token و webhook LiveKit، امضای Stripe، تأیید زرین‌پال، SSRF در Web Push و providerها، سرو فایل (CSP، nosniff، disposition)، RAG و دامنه دید، پنل والد، CLI | پایین |

## آزمون پویا (نتیجه واقعی)
| آزمون | انتظار | نتیجه |
|---|---|---|
| JWT با `alg: none` | 401 | 401 |
| JWT با `sub` عوض‌شده و امضای قدیمی | 401 | 401 |
| JWT امضاشده با راز حدسی (`secret`)، معتبر یا منقضی | 401 | 401 / 401 |
| سرآیندهای امنیتی پاسخ API | nosniff، DENY، no-referrer، CSP `default-src 'none'` | همه موجود؛ `Cache-Control: no-store` |
| CORS از `https://evil.example` (preflight و ساده) | بدون `Access-Control-Allow-Origin` | بدون سرآیند CORS؛ preflight 405 |
| بدنه 10 MiB به `/auth/login` بدون ورود | رد پیش از خواندن | **پیش از رفع: پذیرفته و تجزیه می‌شد**؛ پس از رفع 413 |
| ۴۲ مسیر GET سطح Tenant با چهار نقش (مدیر، معلم، دانش‌آموز، والد) | مسیر کارکنان برای دانش‌آموز و والد 403 | اعضا، واردات، گزارش، رضایت‌ها، ارتباط اولیا، صورتحساب، ارسال‌های ناموفق: 403 برای دانش‌آموز و والد. `/schools` به دانش‌آموز فقط مدرسه خودش را نشان داد. |
| والد: ۱۵ مسیر پنل فرزند، برای فرزند خود و دانش‌آموز دیگر | خود 200، دیگری 404 | همه درست (۳۰ مورد 200، ۱۵ مورد 404) |
| دانش‌آموز: ساخت عضو | 403 | 403 |
| پایگاه داده خاموش | readiness 503، درخواست‌ها 503 | readiness 503 درست؛ **درخواست‌ها 500 بدون correlation id** (SEC-03، رفع شد) |
| Valkey خاموش | readiness 503، ورود fail-closed | 503 / 503 `service_unavailable` |

## یافته‌ها
| شناسه | شدت | عنوان | وضعیت |
|---|---|---|---|
| SEC-01 | MEDIUM | نبود سقف حجم بدنه درخواست | **FIXED** (`2ccffc1`) |
| SEC-02 | MEDIUM | هیچ راه بازیابی برای رمز فراموش‌شده یا TOTP گم‌شده | **FIXED** برای اپراتور (`3ff757c`)؛ بازیابی خودکار باز |
| SEC-03 | LOW | قطع پایگاه داده = 500 بدون correlation id | **FIXED** (`1a01054`) |
| SEC-04 | MEDIUM | `main` محافظت نمی‌شود؛ PRها بی‌بازبینی انسانی ادغام شده‌اند؛ مخزن عمومی است | OPEN (اقدام مالک) |
| SEC-05 | MEDIUM | CSP وب `script-src 'unsafe-inline'` دارد | OPEN، ریسک پذیرفته‌شده و مستند |
| SEC-06 | MEDIUM | اسکریپت backup فایل را رمز نمی‌کند (داده شخصی دانش‌آموز) | OPEN (اقدام عملیات) |
| SEC-07 | LOW | سقف حافظه، CPU و تعداد پردازه برای کانتینرها در compose نیست | OPEN |
| SEC-08 | LOW | image پایه با tag سنجاق شده، نه digest | OPEN |
| SEC-09 | LOW | `FORWARDED_ALLOW_IPS=172.16.0.0/12` به کل بازه شبکه Docker اعتماد می‌کند | OPEN |
| SEC-10 | LOW | ۵ آسیب‌پذیری moderate در ابزار توسعه موبایل (`glob`، `minimatch`) | ACCEPTED (در runtime نیست) |
| SEC-11 | INFO | `prometheus-client>=0.21` تنها وابستگی بازه‌دار (lock دقیق است) | OPEN |
| SEC-12 | INFO | بازیابی خودکار رمز با ایمیل و حذف خودکار داده (حق حذف) نیست | OPEN (قابلیت) |
| SEC-13 | INFO | آزمون نفوذ انسانی، WAF و DDoS بیرون از مخزن | OPEN |

### SEC-01 — نبود سقف حجم بدنه درخواست (MEDIUM، FIXED)
- **شرح:** uvicorn و Starlette سقف بدنه ندارند و `max_body_size` در FastAPI به‌طور پیش‌فرض خاموش است؛ FastAPI بدنه JSON را کامل در حافظه می‌خواند و بعد اعتبارسنجی می‌کند. پراکسی Next.js و Caddy هم سقفی نمی‌گذارند. `/auth/login`، `/public/leads`، `/public/feedback` و `/client-reports` بدون ورود JSON می‌پذیرند.
- **اثر:** هر کس بی‌ورود می‌توانست با چند درخواست چندصدمگابایتی حافظه پردازه‌های API را تمام کند (محدودیت نرخ ۳۰۰ درخواست در دقیقه برای هر IP مانع نیست). دسترس‌پذیری، نه محرمانگی؛ به همین دلیل MEDIUM.
- **شاهد:** تست‌های `tests/test_body_limit.py` روی کد پیش از رفع: ۳ شکست (بدنه 65 KiB با سقف 64 KiB، بدنه chunked، Content-Length نامعتبر همه به route رسیدند).
- **رفع:** `core/body_limit.py`: Content-Length بزرگ‌تر از سقف بی‌خواندن 413 می‌گیرد؛ بدنه chunked هنگام جریان شمرده و قطع می‌شود. JSON و فرم: `SCHOOL_API_MAX_BODY_KB` (پیش‌فرض 2048). multipart: بزرگ‌ترین بارگذاری مجاز تنظیمات + ۲ MiB؛ سقف هر فایل همچنان در route. webhookها سقف کوچک‌تر خود را دارند. آزمون پویا پس از رفع: بدنه 10 MiB → 413.

### SEC-02 — راه بازیابی حساب نبود (MEDIUM، FIXED برای اپراتور)
- **شرح:** هیچ مسیر API یا دستوری رمز یا MFA کاربر دیگری را بازنشانی نمی‌کرد؛ بازیابی با ایمیل هم نیست. در production، `SCHOOL_MFA_REQUIRED_FOR_ADMINS=true` اجباری است؛ مدیری که گوشی را گم کند تنها با ویرایش مستقیم پایگاه داده برمی‌گشت، که خطرناک‌تر از یک ابزار ممیزی‌شده است.
- **رفع:** `school-api reset-credentials --email E [--clear-mfa]`: رمز یک‌بار مصرف از `SCHOOL_RESET_PASSWORD` یا prompt (نه از آرگومان)، الزام تغییر در ورود بعدی، در صورت درخواست خاموش کردن MFA، بستن همه نشست‌ها، رویداد audit `platform.credentials_reset` بدون رمز. تست: `test_cli.py`. مستند: TROUBLESHOOTING. احراز هویت شخص پیش از اجرا با اپراتور است.

### SEC-03 — قطع پایگاه داده = 500 (LOW، FIXED)
- **شاهد:** با PostgreSQL خاموش، `/auth/login` پاسخ `500 internal_error` با `correlation_id: null` داد.
- **رفع:** `OperationalError` → `503 service_unavailable` با `Retry-After: 5` درون زمینه درخواست. `tests/test_db_unavailable.py` بدون رفع شکست می‌خورد.

### SEC-04 — محافظت شاخه و بازبینی (MEDIUM، OPEN)
`GET /branches/main/protection` → 404 «Branch not protected»؛ ruleset صفر. PR #5 تا #15 هیچ review ندارند. مخزن عمومی است (تصمیم مالک تا پایان پروژه). **اقدام مالک:** فعال کردن protection روی `main` با الزام چک‌های CI و یک بازبینی؛ بازبینی انسانی PR #16 پیش از ادغام. این تنظیم در این ممیزی تغییر داده نشد چون تنظیم حساب مالک است.

### SEC-05 — CSP با `'unsafe-inline'` (MEDIUM، ACCEPTED)
Next.js بدون nonce اسکریپت inline می‌سازد؛ nonce همه صفحه‌ها را پویا می‌کند. React خروجی را escape می‌کند، تنها `dangerouslySetInnerHTML` در کد وب اسکریپت ثابت `bootScript` (`lib/i18n.ts`) بدون داده کاربر است، و E2E با هر نقض CSP شکست می‌خورد. پیشنهاد: پس از انتشار، CSP مبتنی بر nonce در `proxy.ts`.

### SEC-06 — backup رمزنشده (MEDIUM، OPEN)
`scripts/backup.sh` با `umask 077` می‌نویسد ولی `db.dump` و فایل‌ها رمز نمی‌شوند؛ چک‌لیست امنیت انتقال رمزشده بیرون از سرور را به اپراتور واگذار کرده است. **اقدام عملیات:** کپی شبانه با ابزار رمزکننده (مثلاً `restic` با مخزن بیرون از سرور)، کلید جدا از `SCHOOL_DATA_ENCRYPTION_KEY`، و آزمون بازگردانی ماهانه از همان کپی.

### SEC-07 تا SEC-09 (LOW)
- **SEC-07:** در `docker-compose.prod.yml` هیچ `mem_limit`، `cpus` یا `pids_limit` نیست (خروجی `docker compose config`). یک پردازه نشت‌دار می‌تواند کل میزبان را بخواباند. پیشنهاد: سقف قابل تنظیم با env، پس از اندازه‌گیری روی سرور واقعی (اعداد این ماشین در [PERFORMANCE_RELIABILITY_AUDIT.md](PERFORMANCE_RELIABILITY_AUDIT.md)).
- **SEC-08:** `python:3.13-slim-trixie`، `node:22-trixie-slim`، `ghcr.io/astral-sh/uv:0.11.32` با tag. CI هر بار با `apt-get upgrade` می‌سازد و با Trivy می‌سنجد، پس tag متحرک عمداً به‌روز می‌ماند؛ برای بازتولیدپذیری کامل digest لازم است.
- **SEC-09:** هر کانتینر روی شبکه compose می‌تواند `X-Forwarded-For` جعل کند. فقط edge و web روی آن شبکه با API حرف می‌زنند و Caddy سرآیند ورودی را دور می‌ریزد؛ ریسک فقط در صورت نفوذ به کانتینر دیگر.

## موارد ابزار که مثبت کاذب بودند
| ابزار و قاعده | محل | دلیل |
|---|---|---|
| Bandit B105/B106، Semgrep secrets | `cli.py:23`، `dev_seed.py:36`، `imports/service.py:56`، `channels.py:451` | نام متغیر محیطی یا الفبای تولید رمز، نه راز |
| Bandit B310، Semgrep dynamic-urllib | `ai/providers.py`، `billing/providers.py`، `notifications/channels.py` | آدرس از تنظیمات اپراتور؛ scheme بررسی می‌شود؛ تنها آدرس کاربر (Web Push) با فهرست مجاز میزبان (`webpush_allowed_hosts`) و CHECK https |
| Semgrep avoid-sqlalchemy-text | `cli.py:165-169`، `planning/models.py:61` | نام نقش با regex و quote پایگاه داده؛ ثابت UUID در index |
| Bandit B606، Semgrep os-exec | `cli.py:225` | `execvp` با برنامه ثابت |
| Bandit B104 | `cli.py:472` | گوش دادن API روی همه رابط‌ها درون کانتینر؛ پورت منتشر نمی‌شود |
| Bandit B311 | `load_seed.py:134` | داده ساختگی بار، فقط development/test |
| Semgrep insufficient-ec-key-size | `cli.py:432`، `channels.py:227` | P-256 که VAPID (RFC 8292) الزام می‌کند |
| Semgrep useless-inner-function، is-function-without-parentheses و مشابه | چند فایل | الگوی decorator در FastAPI؛ کیفیت، نه امنیت |

## آنچه آزموده نشد
- آزمون نفوذ انسانی و fuzzing گسترده؛ WebSocket مستقیم LiveKit (رسانه بیرون از API است؛ token و webhook آزموده شد).
- اتصال واقعی به LiveKit تولیدی، Claude، Kavenegar، FCM/APNs، Stripe و زرین‌پال زنده (BLOCKED؛ قرارداد و امضا روی سرور محلی آزموده شده).
- نفوذ prompt با مدل بزرگ واقعی (در CI با مدل کوچک Ollama آزموده می‌شود).
