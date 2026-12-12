# ممیزی کارایی و پایداری (Performance & Reliability Audit)

تاریخ: 2026-12-12 (UTC). کد: `integration/complete-platform-release` (پیش از commitهای مستند این ممیزی؛ کد API همان commit `1a01054` با اصلاحات SEC-01 و SEC-03). همه اعداد این سند از اجرای واقعی در همین محیط است؛ هیچ عددی برآورد یا نقل از سند دیگر نیست. نتایج قبلی فاز 13 در [operations/PERFORMANCE.md](../operations/PERFORMANCE.md) است.

## محیط آزمون
| مورد | مقدار |
|---|---|
| سخت‌افزار | یک VM با ۴ vCPU (Intel Xeon 2.30GHz) و ۱۵ GB حافظه |
| هم‌زمان روی همان VM | API، PostgreSQL 16.15 + pgvector، redis-server 7.0.15 به‌جای Valkey، k6 و پایش. مولد بار و پایگاه داده از CPU سهم API برمی‌دارند، پس اعداد کف‌اند. |
| API | `school-api serve` با `SCHOOL_API_WORKERS=3`، نقش پایگاه داده `NOBYPASSRLS` (RLS فعال)، pool پیش‌فرض (۱۰ + overflow)، `SCHOOL_LOG_LEVEL=WARNING` |
| داده | `school-api seed-load --schools 4 --classes 25 --students 30 --days 60 --notifications 30` (۲۱ ثانیه): ۳٬۰۰۰ ثبت‌نام، ۱۸۰٬۰۰۰ رکورد حضور، ۱٬۵۰۰ تکلیف، ۹۰٬۰۰۰ اعلان؛ سپس `ANALYZE` |
| ابزار | k6 1.4.2 (ساخته‌شده از سورس)، اسکریپت `load/school.js` بدون تغییر، `--summary-trend-stats avg,med,p(90),p(95),p(99),max` |
| تفاوت با production | PostgreSQL 16 به‌جای 18 (image production)؛ بدون Caddy و Next.js در مسیر (مستقیم به API) |

## نتایج
| سناریو | پیکربندی | مدت | درخواست | RPS | p50 | p90 | p95 | p99 | max | خطا |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | liveness، ۲۰۰ در ثانیه ثابت | 60s | 12,001 | 200.0 | 0.8 ms | 1.1 ms | 1.2 ms | (جمع‌آوری نشد) | 12.3 ms | 0% |
| mix (بار عادی) | تا ۱۰۰ کاربر نقش‌محور با ۱ تا ۳ ثانیه مکث؛ ۳۰s بالا، ۲m ثابت، ۱۵s پایین | 2m45s | 35,515 | 197.7 | 25.1 ms | 88.4 ms | 112.6 ms | 160.1 ms | 413.3 ms | 0% |
| stress (اوج و فشار کنترل‌شده) | نرخ ورود ۱۰ تا ۳۰۰ تکرار در ثانیه، بدون مکث، حداکثر ۶۰۰ VU | ~2m50s | 41,437 | 244.6 | 1.84 s | 2.30 s | 2.44 s | 2.73 s | 3.18 s | 0% |

آستانه‌های `load/school.js` برای mix (`p(95)<500ms`، خطا `<1%`، checks `>99%`) **پاس** شد. در stress، k6 پس از رسیدن به سقف ۶۰۰ VU، ۱۱٬۸۰۸ تکرار را اجرا نکرد (`dropped_iterations`): یعنی ظرفیت این ماشین حدود **۲۴۵ درخواست در ثانیه** است و بالاتر از آن صف و تأخیر رشد می‌کند، نه خطا. اجرای اول stress (پیش از اجرای ثبت‌شده بالا، همان پیکربندی بدون p99) ۰٫۱۳٪ خطا داشت (۵۳ درخواست از ۴۱٬۳۸۵، در چک‌های `me`، `notifications`، `unread_count`، `my_attendance`، `my_assignments` و …)؛ اجرای دوم ۰٪. هر دو گزارش شد.

### منابع (نمونه هر ~۳ ثانیه)
| سناریو | CPU میانگین / بیشینه (کل VM) | حافظه RSS بیشینه (همه پردازه‌های Python و PostgreSQL) | اتصال پایگاه داده بیشینه |
|---|---|---|---|
| mix | 57% / 100% | 3,460 MB | 37 |
| stress | 74% / 96% | 4,971 MB | 61 |

RSS شامل همه پردازه‌های Python ماشین است (از جمله ابزارهای جانبی)، پس سقف بالاست، نه دقیق. در بخشی از stress، آزمون کوتاه `test_cli.py` (۱۵ ثانیه) و ruff/mypy هم‌زمان اجرا شد و CPU گرفت.

### ناحیه‌هایی که اندازه‌گیری نشد (NOT RUN)
WebSocket و رسانه کلاس زنده (رسانه با LiveKit است، نه API)، توان عملیاتی AI (به مدل واقعی نیاز دارد)، بارگذاری فایل هم‌زمان، تأخیر صف کار پس‌زمینه زیر بار، و کل مسیر از طریق Caddy و Next.js. اعداد [operations/PERFORMANCE.md](../operations/PERFORMANCE.md) (فاز 13، همین ماشین: mix ۱۸۶ rps، p95 ۱۲۸ ms) با نتیجه این ممیزی هم‌خوان است.

## پایداری (آزمون واقعی)
| آزمون | نتیجه |
|---|---|
| PostgreSQL متوقف | readiness `503` با `database: fail` در ۳ ms؛ liveness 200 (کانتینر بی‌دلیل restart نمی‌شود). درخواست ورود: **پیش از رفع `500 internal_error` بدون correlation id** → پس از رفع `503 service_unavailable` با `Retry-After` (SEC-03). |
| PostgreSQL دوباره روشن | readiness در کمتر از ۳ ثانیه 200، بدون restart API (pool اتصال تازه می‌گیرد). |
| Valkey متوقف | readiness 503 با `redis: fail`؛ ورود fail-closed با `503 service_unavailable` (محدودیت نرخ ورود را دور نمی‌زند). محدودیت نرخ کلی API عمداً fail-open است و هشدار لاگ می‌کند. |
| Valkey دوباره روشن | readiness 200. |
| pool پر | `503 service_busy` با `Retry-After` به‌جای 500 (`test_admission.py`) |
| restart کامل stack، backup، wipe، restore، deploy و rollback | PASS در CI (`prod-smoke.sh`) |
| کار پس‌زمینه: retry با backoff، صرف‌نظر از خطای دائمی، heartbeat worker | `test_notifications.py`، `test_imports.py`، `worker-health` |
| idempotency پرداخت و webhook | `test_billing.py`، `test_live.py` (رویداد تکراری) |
| timeout providerها | AI، پرداخت، SMS و push همه timeout صریح دارند؛ AI با fallback |
| circuit breaker | ندارد؛ fallback AI و retry محدود جایگزین‌اند (INFO) |

## یافته‌ها
| شناسه | شدت | شرح |
|---|---|---|
| PERF-01 | LOW | ظرفیت یک VM چهارهسته‌ای که همه چیز را اجرا می‌کند ~۲۴۵ rps است؛ برای مدرسه‌های بزرگ‌تر API و پایگاه داده جدا شوند و با `SCHOOL_API_WORKERS` و pool دوباره اندازه‌گیری شود. |
| PERF-02 | LOW | زیر فشار شدید، تأخیر تا ~۳ ثانیه رشد می‌کند پیش از آنکه کنترل پذیرش 503 بدهد؛ `SCHOOL_API_MAX_IN_FLIGHT` و `SCHOOL_API_ADMISSION_WAIT_SECONDS` (پیش‌فرض ۳ ثانیه) را برای SLA مورد نظر تنظیم کنید. |
| REL-01 | LOW | قطع پایگاه داده 500 می‌داد — **FIXED** (SEC-03). |
