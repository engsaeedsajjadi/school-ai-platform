# آمادگی استقرار و زیرساخت (دستور تکمیلی، بند ۵)

تاریخ: 2026-12-12. شاخه: `integration/release-audit-v2`. جزئیات دور اول در [PRODUCTION_DEPLOYMENT_AUDIT.md](PRODUCTION_DEPLOYMENT_AUDIT.md) است. این سند هر مورد بند ۵ را با وضعیت تازه می‌آورد.

**محدودیت محیط:** این محیط ممیزی Docker daemon ندارد. هر چیزی که به Docker نیاز دارد در job `production` در CI اجرا می‌شود (`scripts/prod-smoke.sh` روی GitHub Actions با Docker واقعی). در محیط محلی، نصب تمیز و پشتیبان و بازیابی روی همان PostgreSQL 16، Valkey و SeaweedFS واقعی، بدون کانتینر، اجرا شد.

**استقرار واقعی:** هیچ استقرار واقعی روی سرور، دامنه یا محیط تولیدی انجام نشده و ادعا نمی‌شود.

## جدول وضعیت

| مورد | وضعیت | شواهد و توضیح |
|---|---|---|
| Dockerfile همه سرویس‌ها | PASS | API و Web چندمرحله‌ای، کاربر غیر root (uid 10001)، بدون package manager در runtime، HEALTHCHECK. Trivy: ۰ آسیب‌پذیری HIGH و CRITICAL. SBOM CycloneDX در CI. |
| Docker Compose و وابستگی سرویس‌ها | PASS | `depends_on` با `condition: service_healthy`. `migrate` یک‌باره پیش از api و worker اجرا می‌شود. |
| تنظیمات Production و Development | PASS | overlay جدا (`docker-compose.prod.yml`). در production، secret اجباری است (`:?`) و تنظیمات ناامن رد می‌شوند: `SCHOOL_COOKIE_SECURE`، `SCHOOL_MFA_REQUIRED_FOR_ADMINS`، کلید رمزگذاری، طول secret LiveKit، SMTP بدون TLS. این رد شدن در نصب تمیز محلی دیده شد. |
| Health و Readiness | PASS | liveness و readiness جدا (DB و Valkey). heartbeat برای worker. آزمون قطع DB و Valkey: readiness 503، liveness 200. |
| PostgreSQL و Migrationها | PASS | ۲۱ migration خطی. 0021 در این PR اضافه شد. upgrade، `alembic check`، downgrade به 0020 و upgrade دوباره پاس شد. ارتقای پایگاه داده نسخه قبلی (0011 با داده) به head در دور اول آزموده شد. |
| Redis و Valkey و Workerها | PASS، یک یافته Low | worker با قفل advisory و retry. Valkey رمز ندارد (SEC-14). |
| سرویس LiveKit | PASS در CI، BLOCKED برای تولید | LiveKit و Egress واقعی در CI. سرور تولیدی با TLS، TURN و دامنه به مالک نیاز دارد. |
| S3 (SeaweedFS به‌جای MinIO) | PASS | ADR-0015: MinIO CE بایگانی‌شده و AGPL است. bucket خصوصی است و `storage-init` منتظر آماده شدن ذخیره‌ساز می‌ماند. |
| مدیریت Environment Variables | PASS | `docs/operations/ENVIRONMENT.md`. تست `every_setting_is_documented` هر تنظیم را با مستندش می‌سنجد. |
| Reverse Proxy | PASS | Caddy تنها ورودی است. `X-Forwarded-For` بازنویسی می‌شود. `FORWARDED_ALLOW_IPS` بازه گسترده‌ای دارد (SEC-09). |
| HTTPS و TLS | PASS در CI با گواهی داخلی Caddy | گواهی ACME عمومی NOT VERIFIED، چون دامنه لازم است. |
| CORS و دامنه‌ها | PASS | API سرآیند CORS نمی‌فرستد. وب و API هم‌مبدأ پشت edge هستند. |
| Persistent Volumes | PASS | volume نام‌دار برای postgres، valkey، objectstore، caddy و monitoring. prod-smoke همه را پاک می‌کند و از پشتیبان برمی‌گرداند. |
| Backup و Restore | **PASS، آزمون واقعی رمزشده** | پایین‌تر: «سناریوی پشتیبان و بازیابی». |
| Logging و Monitoring | PASS | لاگ JSON با `correlation_id`، چرخش ۲۰ مگابایت × ۵. Prometheus، Alertmanager (۷ قاعده با `promtool test`) و Grafana (۱۰ پنل) در prod-smoke بررسی می‌شوند. گیرنده هشدار واقعی BLOCKED است. |
| مدیریت خطا و Restart Policy | PASS | `restart: unless-stopped`. 503 به‌جای 500 در قطع DB و پر شدن pool. `stop_grace_period` و graceful shutdown در uvicorn. |
| محدودیت منابع CPU و RAM | **PASS پس از این PR** | `mem_limit` برای هر سرویس، قابل تغییر با env، و `pids_limit` (SEC-07). سقف CPU عمداً گذاشته نشد، چون کند کردن API زیر بار بدتر از سهم‌بندی پیش‌فرض است. با `cpus:` قابل افزودن است. |
| CI/CD و GitHub Actions | PASS، یک یافته Medium | ۱۱ job. `permissions: contents: read`. CD خودکار عمداً نیست. `main` محافظت نمی‌شود (SEC-04). |
| امنیت Image و Dependency | PASS | Trivy، pip-audit، pnpm audit، cargo-audit، gitleaks و gate مجوز. imageهای شخص ثالث با tag سنجاق شده‌اند، نه digest (SEC-08). |
| روش استقرار Cloud | مستند، اجرا نشده | `docs/operations/DEPLOYMENT.md`: یک میزبان با Compose (D-95). Kubernetes در این نسخه نیست (بند ۲۲.۵ آن را الزامی نمی‌داند). |
| روش استقرار On-Premise | مستند و تکرارپذیر در CI | `docs/operations/INSTALLATION.md`. همان فایل‌ها و همان اسکریپت‌ها، با `SCHOOL_BILLING_MODE=off`. |
| به‌روزرسانی بدون از دست رفتن داده | PASS در CI | `deploy.sh` پیش از migration پشتیبان می‌گیرد. migrationها فقط اضافه می‌کنند (D-98). `rollback.sh` image قبلی را برمی‌گرداند. prod-smoke استقرار و rollback را اجرا می‌کند و داده را بررسی می‌کند. استقرار بدون وقفه نیست. |

## سناریوی نصب تمیز

### ۱. stack کامل با Docker (CI)

job `production`، اسکریپت `scripts/prod-smoke.sh`، روی هر PR. این آخرین مدرک برای کد ادغام‌شده است (commit `d7229a3`). CI همین PR (#17) همین سناریو را با سقف منابع تازه و پشتیبان رمزشده اجرا می‌کند و نتیجه‌اش در [test-results.md](test-results.md) آمده است. مراحل:

1. ساخت imageها و secretهای تازه و تصادفی.
2. `docker compose up` با overlay production و monitoring.
3. همه سرویس‌ها healthy.
4. HTTPS و redirect HTTP، HSTS و CSP.
5. فقط پورت‌های edge باز.
6. ساخت مدیر و ورود.
7. `/metrics` در edge بسته و در Prometheus scrape شده.
8. Grafana داده Prometheus را می‌خواند.

### ۲. لایه برنامه بدون Docker (محلی، همین ممیزی)

پایگاه داده خالی `school_clean` و bucket خالی، با `SCHOOL_ENVIRONMENT=production`. لاگ کامل در `/tmp/clean_install.log` محیط ممیزی ماند. خلاصه:

| گام | نتیجه |
|---|---|
| `alembic upgrade head` (مالک schema) | exit 0، schema = 0021 |
| `school-api grant-app-role --role school_app_test` | «Granted table access» |
| `school-api storage-init` | «Bucket school-clean is ready» |
| `school-api bootstrap-admin` (رمز از env) | مدیر ارشد ساخته شد |
| `school-api serve --workers 2` با نقش غیرمالک | readiness 200 پس از ۴ ثانیه |
| ورود با رمز درست / نادرست | 200 / 401 |
| `/metrics` بدون token / با token | 404 / 200 |
| اولین اجرای production بدون `SCHOOL_MFA_REQUIRED_FOR_ADMINS=true` | رد شد با پیام روشن (رفتار درست) |

یادداشت محیط: در venv محلی این ماشین، پردازه‌های فرزند `serve --workers 2` (spawn) بسته‌های venv را پیدا نمی‌کنند، مگر با `PYTHONPATH=src:.venv/lib/python3.13/site-packages`. این مشکل در image Docker نیست، چون prod-smoke با `SCHOOL_API_WORKERS=2` سبز است. همین علت شکست محلی `test_serve_with_several_processes_adds_up_their_metrics` است، که در CI پاس می‌شود.

## سناریوی پشتیبان و بازیابی

### الف) محلی، رمزشده با age، روی PostgreSQL و SeaweedFS واقعی

از یک shim محلی به‌جای `docker compose` استفاده شد که همان فرمان‌های `pg_dump`، `pg_restore`، `psql` و `school-api storage-*` را روی سرویس‌های واقعی اجرا می‌کند. خود اسکریپت‌های `scripts/backup.sh` و `scripts/restore.sh` بدون تغییر اجرا شدند.

| گام | نتیجه |
|---|---|
| داده: `seed-dev` (۱۲ کاربر) و دو فایل (متن فارسی و ۲۵۶ کیلوبایت دودویی)، schema 0020 | — |
| `BACKUP_AGE_RECIPIENTS=… scripts/backup.sh` | پوشه فقط `backup.tar.age` (۱٫۴ مگابایت) و `SHA256SUMS`؛ هیچ فایل رمزنشده‌ای نماند. |
| پاک کردن bucket (۰ شیء) و **حذف کامل پایگاه داده** (`dropdb`، ۰ جدول) | — |
| `restore.sh` بدون کلید | کد خروج ۲، پیش از توقف هیچ سرویسی |
| `restore.sh` با فایل رمزشده دست‌کاری‌شده | checksum FAILED، کد خروج ۱ |
| `BACKUP_AGE_IDENTITY=… scripts/restore.sh … --yes` | موفق. ۱۲ کاربر، schema 0020، هر دو فایل بایت‌به‌بایت برگشتند. پوشه موقت رمزگشایی پاک شد. |
| `backup-cron.sh` بدون `BACKUP_AGE_RECIPIENTS` | کد خروج ۲ |

### ب) stack کامل Docker در CI

prod-smoke در PR #17 روی کانتینرهای واقعی این چرخه را اجرا می‌کند:

1. پشتیبان رمزشده.
2. بررسی اینکه فقط فایل رمزشده مانده است.
3. پاک کردن همه volumeها و بررسی اینکه سامانه خالی مدیر را نمی‌شناسد.
4. رد بازیابی بدون کلید.
5. بازیابی با کلید.
6. بررسی ورود و فایل‌ها.

نتیجه در [test-results.md](test-results.md).

### RPO و RTO

- **RPO:** با پشتیبان شبانه تا ۲۴ ساعت است. هدف بند ۲۳ (۱۵ دقیقه) بدون WAL archiving برآورده نمی‌شود. این محدودیت مستند است (REM-015).
- **RTO:** برای داده آزمون، زیر یک دقیقه. برای داده واقعی باید روی سرور اندازه‌گیری شود.

## پیش از اولین استقرار واقعی (کار مالک)

1. دامنه، DNS و `SITE_ADDRESS`، و بررسی گواهی و HSTS.
2. secretهای تازه طبق `docs/operations/SECURITY.md`.
3. ساخت کلید age بیرون از سرور، تنظیم `BACKUP_AGE_RECIPIENTS` در cron، و یک بازیابی آزمایشی روی میزبان جدا.
4. گیرنده هشدار در `deploy/monitoring/alertmanager.yml`.
5. تنظیم `*_MEM_LIMIT` با سخت‌افزار واقعی.
6. فعال کردن branch protection روی `main` (SEC-04).
7. LiveKit تولیدی با TLS و TURN، حساب‌های SMS، Firebase و درگاه پرداخت.
8. اگر پایگاه داده یا ذخیره‌ساز روی میزبان دیگری است، TLS داخلی (SEC-15).
