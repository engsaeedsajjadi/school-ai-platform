# راهنمای امنیت در Production و گزارش بررسی امنیتی فاز ۱۳

مدل تهدید و کنترل‌های طراحی در [THREAT_MODEL.md](../security/THREAT_MODEL.md) و ماتریس دسترسی نقش‌ها در [AUTHORIZATION_MATRIX.md](../security/AUTHORIZATION_MATRIX.md) است. این سند می‌گوید در production چه چیزی را چطور تنظیم کنید و بررسی فاز ۱۳ چه چیزی را آزمود.

## چک‌لیست استقرار

- [ ] همه secretها تصادفی و تازه‌اند (`openssl rand -base64 48`)؛ هیچ‌کدام در مخزن یا image نیست. فایل‌های `.env.production` و `deploy/env/app.env` با `chmod 600`.
- [ ] `SCHOOL_ENVIRONMENT=production`. در این حالت برنامه بدون `SCHOOL_COOKIE_SECURE=true`، بدون `SCHOOL_MFA_REQUIRED_FOR_ADMINS=true` و بدون کلید رمزنگاری داده (`SCHOOL_DATA_ENCRYPTION_KEY`) بالا نمی‌آید.
- [ ] فقط edge (Caddy) پورت عمومی دارد (۸۰ و ۴۴۳). Prometheus، Alertmanager و Grafana فقط روی `127.0.0.1`؛ دیتابیس، Valkey، API و worker هیچ پورتی منتشر نمی‌کنند (`scripts/prod-smoke.sh` بررسی می‌کند).
- [ ] API با نقش دیتابیس غیر superuser و بدون `BYPASSRLS` اجرا می‌شود تا Row-Level Security روی هر درخواست اعمال شود (`school-api grant-app-role` نقش superuser را رد می‌کند).
- [ ] `SCHOOL_METRICS_TOKEN` (حداقل ۳۲ کاراکتر) تنظیم شده؛ بدون آن `/metrics` همیشه 404 است.
- [ ] رمز Grafana (`GRAFANA_ADMIN_PASSWORD`) تنظیم شده؛ بدون آن Grafana بالا نمی‌آید و رمز پیش‌فرض `admin` پذیرفته نمی‌شود.
- [ ] backup رمزنگاری‌شده بیرون از سرور نگه داشته می‌شود و کلید رمزنگاری داده جدا از backup ([BACKUP_RESTORE.md](BACKUP_RESTORE.md)).
- [ ] کلید storage برای LiveKit Egress فقط اجازه نوشتن در پیشوند `live/` دارد ([LIVE_CLASSROOM.md](LIVE_CLASSROOM.md)).

## secretها

| secret | اثر تعویض |
| --- | --- |
| `SCHOOL_JWT_SECRET` | همه توکن‌های دسترسی باطل می‌شوند؛ کاربران دوباره وارد می‌شوند. |
| `SCHOOL_DATA_ENCRYPTION_KEY` | داده‌های رمزشده (رمز TOTP، رمزهای موقت import گروهی، کلید push، توکن FCM) دیگر خوانده نمی‌شوند. فقط با برنامه: کاربران باید TOTP را دوباره ثبت کنند و دستگاه‌های push دوباره ثبت شوند. |
| رمز دیتابیس، `SCHOOL_METRICS_TOKEN`، کلیدهای LiveKit، SMTP، پیامک، AI، پرداخت | فقط سرویس مربوط؛ بعد از تعویض `scripts/deploy.sh` با همان imageها. |

نام همه متغیرها در [ENVIRONMENT.md](ENVIRONMENT.md) است و تستی در CI شکست می‌خورد اگر تنظیمی بدون مستند اضافه شود.

## کنترل‌های فعال

| حوزه | کنترل |
| --- | --- |
| احراز هویت | Argon2id؛ قفل ورود پس از ۵ شکست برای هر حساب و ۳۰ برای هر IP در ۱۵ دقیقه؛ TOTP دوعاملی؛ refresh token در کوکی `HttpOnly`، `Secure`، `SameSite=Strict` با چرخش و ابطال کل نشست در استفاده دوباره. |
| JWT | توکن دسترسی کوتاه‌عمر؛ هر درخواست نشست را در دیتابیس بررسی می‌کند، پس خروج یا ابطال فوری است. |
| مجوز | RBAC در API، Row-Level Security در PostgreSQL بر اساس tenant، و بررسی مالکیت هر شیء (IDOR). |
| Rate limit | سقف کل API برای هر توکن (`SCHOOL_API_RATE_LIMIT_PER_MINUTE`) و هر IP ناشناس (`..._ANONYMOUS_...`) در Valkey؛ سقف‌های جدا برای ورود، AI و ارسال پیام. |
| فشار بار | کنترل پذیرش: وقتی صف درخواست‌ها پر است پاسخ فوری 503 با کد `service_busy` به‌جای انتظار طولانی ([PERFORMANCE.md](PERFORMANCE.md)). |
| CSRF | API فقط Bearer token می‌پذیرد؛ تنها کوکی (refresh) `SameSite=Strict` و محدود به مسیر auth است. |
| XSS | React خروجی را escape می‌کند؛ Content-Security-Policy در وب همه منابع را به مبدأ خود و مبدأ رسانه LiveKit محدود می‌کند (بدون `unsafe-eval` در production)، `X-Frame-Options: DENY`، `nosniff`؛ تست‌های E2E با هر نقض CSP شکست می‌خورند. HSTS یک‌ساله در edge. `script-src` فقط اسکریپت دارای nonce تازه هر درخواست را اجرا می‌کند (`'nonce-…' 'strict-dynamic'`، `script-src-attr 'none'`؛ `apps/web/proxy.ts` و `lib/csp.ts`، SEC-05). به همین دلیل همه صفحه‌ها در هر درخواست render می‌شوند. باقی‌مانده: `style-src` هنوز `'unsafe-inline'` دارد، چون React صفت `style` می‌نویسد و nonce صفت را پوشش نمی‌دهد؛ style inline کد اجرا نمی‌کند. |
| SQL Injection | فقط کوئری پارامتری SQLAlchemy؛ تنها SQL ساخته‌شده با رشته در CLI است و نام نقش را هم با regex و هم با quote دیتابیس پاک می‌کند. |
| SSRF | سرور فقط به آدرس‌هایی که اپراتور تنظیم کرده (AI، پرداخت، پیامک، FCM) درخواست می‌فرستد. تنها آدرس از سمت کاربر، endpoint اعلان push مرورگر، با فهرست مجاز سرویس‌های push مرورگرها بررسی و در دیتابیس با CHECK به https محدود می‌شود. |
| Command Injection | هیچ فراخوانی shell با ورودی کاربر نیست. |
| Path Traversal و آپلود | کلید فایل در storage را سرور می‌سازد (شناسه‌ها، بدون نام فایل کاربر)؛ سقف حجم (`SCHOOL_CONTENT_MAX_UPLOAD_MB`، `SCHOOL_ASSIGNMENT_MAX_UPLOAD_MB`)؛ نوع واقعی فایل از محتوای آن تشخیص داده می‌شود (نه از نام یا Content-Type کلاینت) و فایل با `nosniff` برگردانده می‌شود؛ فایل فقط با لینک امضاشده کوتاه‌عمر باز می‌شود. |
| CORS | وب و API هم‌مبدأند (وب درخواست را به API پروکسی می‌کند)؛ API هیچ سرآیند CORS نمی‌فرستد، پس مرورگر درخواست مبدأ دیگر را با اعتبارنامه اجازه نمی‌دهد. |
| لاگ | بدون بدنه درخواست، توکن، رمز یا محتوای خصوصی دانش‌آموز؛ مسیر با الگوی route ([MONITORING.md](MONITORING.md)). |
| Imageها | کاربر غیر root، root file system فقط‌خواندنی، `cap_drop: ALL`، `no-new-privileges`، بدون package manager در image نهایی. |
| Supply chain | lockfileهای قفل‌شده؛ در CI: `pip-audit` با hash، `pnpm audit --audit-level high`، `gitleaks` روی کل تاریخچه، بررسی مجوز (license) وابستگی‌ها و Trivy روی imageها (HIGH و CRITICAL قابل‌رفع، job را می‌شکند). |

## گزارش بررسی فاز ۱۳ (۱۲ دسامبر ۲۰۲۶)

**روش:** تست خودکار روی PostgreSQL واقعی، اسکن وابستگی‌ها و imageها، و بازبینی کد برای هر مورد فهرست فاز ۱۳.

| بررسی | نتیجه |
| --- | --- |
| همه عملیات OpenAPI (`tests/test_security_sweep.py`) | هر عملیات یا در فهرست بازبینی‌شده عمومی با دلیل است، یا درخواست بی‌توکن و توکن جعلی را رد می‌کند. هر مسیر `/tenants/{tenant_id}` مالک tenant دیگر را رد می‌کند و هر مسیر `/platform` مالک tenant را. PASS |
| `pip-audit` روی همه وابستگی‌های Python | هیچ آسیب‌پذیری شناخته‌شده‌ای نیست. PASS |
| `pnpm audit` | ۸ مورد با شدت moderate (`glob` و `minimatch`) و صفر مورد high یا critical. همه از زنجیره `expo-router` به ابزار تست `jest` در اپ موبایل‌اند و در bundle اجرایی اپ یا سرور نیستند. **ریسک پذیرفته‌شده**؛ با به‌روزرسانی بعدی Expo دوباره بررسی شود. |
| Trivy روی image API و وب | job `production` در CI imageها را با به‌روزرسانی امنیتی Debian (`apt-get upgrade`) می‌سازد و با هر HIGH یا CRITICAL قابل‌رفع شکست می‌خورد. در محیط توسعه، imageهای بدون این مرحله ۹ (API) و ۳ (وب) یافته در بسته‌های پایه Debian (`openssl`، `libc-bin`، `libzstd1`) نشان دادند که همگی با همان به‌روزرسانی رفع می‌شوند؛ پس ساخت image بدون `apt-get upgrade` را برای production استفاده نکنید. در CI روی commit `32817da` هر دو image بدون یافته HIGH یا CRITICAL قابل‌رفع پاس شدند. |
| Header امنیتی و CSP | تست وب و E2E. PASS |
| Rate limit و کنترل پذیرش | تست API و تست بار (stress بدون آن ۴٫۲۴٪ شکست و انتظار ۶۰ ثانیه، با آن ۰٫۲۵٪ و حداکثر ۴٫۶ ثانیه). PASS |

**محدودیت‌ها:** تست نفوذ مستقل انسانی انجام نشده و پیش از عرضه تجاری توصیه می‌شود. WAF یا محافظت DDoS لایه شبکه بخشی از این مخزن نیست و باید در زیرساخت میزبان تنظیم شود.

## گزارش آسیب‌پذیری

آسیب‌پذیری را به‌صورت خصوصی به مالک مخزن گزارش کنید، نه در issue عمومی.
