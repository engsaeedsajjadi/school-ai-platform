# راهنمای استقرار: به‌روزرسانی، بازگشت نسخه و بررسی سلامت

نصب اول در [INSTALLATION.md](INSTALLATION.md) است. این سند انتشار نسخه بعدی را شرح می‌دهد. همه فرمان‌ها از ریشه مخزن روی سرور اجرا می‌شوند و فرمان compose را از متغیر `COMPOSE` می‌خوانند:

```bash
export COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file .env.production --profile monitoring"
```

## ۱. اجزای stack

| سرویس | image | نقش | بررسی سلامت |
|---|---|---|---|
| `edge` | Caddy | تنها ورودی از اینترنت؛ TLS، HSTS، فشرده‌سازی | API مدیریتی Caddy |
| `web` | `SCHOOL_WEB_IMAGE` | Next.js؛ درخواست‌های `/api` را به API می‌رساند | صفحه `/login` |
| `api` | `SCHOOL_API_IMAGE` | FastAPI با `SCHOOL_API_WORKERS` پردازه | `/api/v1/platform/health/live` |
| `worker` | `SCHOOL_API_IMAGE` | صف کارهای پس‌زمینه (اعلان، ورود گروهی، AI، صورتحساب) | heartbeat (`school-api worker-health`) |
| `migrate` | `SCHOOL_API_IMAGE` | یک‌باره: migration، دسترسی نقش برنامه، ساخت bucket | کد خروج 0 |
| `postgres` | pgvector (PostgreSQL 18) | پایگاه داده با RLS | `pg_isready` |
| `valkey` | Valkey | محدودیت نرخ، نشست‌ها، cache | `PING` |
| `objectstore` | SeaweedFS (S3) | فایل‌ها (محتوا، تکلیف، ضبط) | پاسخ نقطه S3 |
| `prometheus`، `alertmanager` | profile `monitoring` | پایش و هشدار، فقط روی 127.0.0.1 | Alertmanager: `/-/ready` |

فقط `edge` پورتی روی شبکه باز می‌کند. PostgreSQL، Valkey و ذخیره‌ساز فایل فقط در شبکه داخلی `backend` (`internal: true`) هستند: نه به اینترنت راه دارند و نه edge و web به آن‌ها می‌رسند؛ فقط API، worker و migrate عضو آن‌اند. API فقط از نشانی ثابت کانتینر web (`WEB_IPV4`) به `X-Forwarded-For` اعتماد می‌کند، نه از کل بازه Docker (SEC-09، REM-018). کانتینرها read-only، بدون capability اضافه و با `no-new-privileges` اجرا می‌شوند و لاگ هر کدام به ۵ فایل ۲۰ مگابایتی محدود است.

هر سرویس سقف حافظه (`mem_limit`) و سقف تعداد پردازه (`pids_limit`، پیش‌فرض ۱۰۲۴ با `PIDS_LIMIT`) دارد تا یک پردازه کنترل‌نشده کل میزبان را از کار نیندازد. سرویسی که از سقف بگذرد، Docker آن را می‌بندد و `restart: unless-stopped` آن را دوباره بالا می‌آورد. پیش‌فرض‌ها برای میزبان ۸ گیگابایتی‌اند و با متغیرهای `.env.production` عوض می‌شوند:

| متغیر | پیش‌فرض | متغیر | پیش‌فرض |
|---|---|---|---|
| `API_MEM_LIMIT` | `3g` (با `SCHOOL_API_WORKERS=2`؛ با پردازه بیشتر بالا ببرید) | `POSTGRES_MEM_LIMIT` | `4g` |
| `WORKER_MEM_LIMIT` | `1g` | `OBJECTSTORE_MEM_LIMIT` | `2g` |
| `WEB_MEM_LIMIT` | `1g` | `VALKEY_MEM_LIMIT` | `1g` |
| `MIGRATE_MEM_LIMIT` | `1g` | `EDGE_MEM_LIMIT` | `512m` |

## ۲. انتشار نسخه جدید

```bash
scripts/deploy.sh registry.example/school-api:1.4.0 registry.example/school-web:1.4.0
```

این اسکریپت به‌ترتیب:

1. اگر imageها روی سرور نیستند آن‌ها را pull می‌کند.
2. imageهای نسخه در حال اجرا را در `.deploy/previous` می‌نویسد.
3. با `scripts/backup.sh` از پایگاه داده و فایل‌ها پشتیبان می‌گیرد (`backups/pre-deploy-<زمان>`؛ با `SKIP_BACKUP=1` حذف می‌شود، که توصیه نمی‌شود). اگر `BACKUP_AGE_RECIPIENTS` تنظیم باشد، این پشتیبان هم رمز می‌شود و برای بازیابی آن `BACKUP_AGE_IDENTITY` لازم است.
4. stack را با imageهای جدید بالا می‌آورد. compose ابتدا `migrate` را اجرا می‌کند و API و worker فقط وقتی شروع می‌شوند که migration بدون خطا تمام شود.
5. با `scripts/verify-stack.sh` صبر می‌کند تا همه سرویس‌ها سالم شوند و API پاسخ ready بدهد (پایگاه داده در دسترس و migrate‌شده، Valkey در دسترس).
6. نسخه جدید را در `.deploy/current` ثبت می‌کند.

اگر مرحله‌ای شکست بخورد، اسکریپت با خطا تمام می‌شود، وضعیت سرویس‌ها را چاپ می‌کند و فرمان بازگشت را نشان می‌دهد. پوشه `.deploy` و `backups` در Git نادیده گرفته می‌شوند؛ `backups` اطلاعات شخصی دارد و باید به جای امن منتقل شود ([BACKUP_RESTORE.md](BACKUP_RESTORE.md)).

### ارتقای سروری که پیش از رمز Valkey نصب شده است

از این نسخه compose بدون `VALKEY_PASSWORD` بالا نمی‌آید (SEC-14). پیش از اجرای `scripts/deploy.sh` یک بار:

```bash
printf 'VALKEY_PASSWORD=%s\n' "$(openssl rand -hex 32)" >> .env.production
```

Valkey فقط محدودیت نرخ، cache و قفل‌ها را نگه می‌دارد، پس راه‌اندازی دوباره با رمز داده‌ای از دست نمی‌دهد. اگر `SCHOOL_REDIS_URL` را خودتان در `SCHOOL_APP_ENV_FILE` گذاشته‌اید، رمز را در آن هم بگذارید؛ API در production بدون رمز اجرا نمی‌شود.

## ۳. بازگشت به نسخه قبل (rollback)

```bash
scripts/rollback.sh --yes
```

API، worker و وب را با imageهای ثبت‌شده در `.deploy/previous` دوباره بالا می‌آورد و با `verify-stack.sh` بررسی می‌کند. پایگاه داده دست نمی‌خورد و `migrate` اجرا نمی‌شود، چون image قدیمی revision جدیدتر را نمی‌شناسد. این کار فقط به این دلیل امن است که قاعده migration (بخش ۴) رعایت شود.

اگر نسخه قبلی روی پایگاه داده جدید سالم بالا نیاید، اسکریپت مسیر پشتیبان پیش از استقرار را چاپ می‌کند؛ در آن صورت آن پشتیبان را بازیابی کنید (`scripts/restore.sh <مسیر> --yes`). این کار داده‌های ثبت‌شده بعد از استقرار را از بین می‌برد.

`scripts/prod-smoke.sh` (job `production` در CI) هر بار یک استقرار و یک بازگشت واقعی روی stack کامل انجام می‌دهد و بررسی می‌کند که image در حال اجرا عوض شده، پشتیبان گرفته شده و ورود پیش و پس از بازگشت کار می‌کند.

## ۴. قاعده migration

- هر migration در یک نسخه فقط **اضافه** می‌کند: جدول، ستون nullable یا با پیش‌فرض، index، constraint تازه. نسخه قبلی برنامه روی schema جدید درست کار می‌کند، و بازگشت بدون downgrade پایگاه داده ممکن است.
- حذف یا تغییر نام ستون و جدول در دو انتشار انجام می‌شود: اول کد از آن استفاده نمی‌کند، در انتشار بعد migration آن را برمی‌دارد.
- indexهای جدول‌های بزرگ با `CREATE INDEX CONCURRENTLY` ساخته می‌شوند تا نوشتن متوقف نشود (migration 0018). اگر چنین migrationی وسط کار قطع شود، اجرای دوباره آن کار را کامل می‌کند.
- هر migration روی PostgreSQL واقعی آزمایش می‌شود: رفت و برگشت کامل از base تا head، تطابق مدل‌ها با schema، و index برای هر foreign key (`tests/test_migrations_and_audit.py`).
- `downgrade` برای توسعه و آزمون است. در production به جای downgrade از بازگشت نسخه (بخش ۳) یا بازیابی پشتیبان استفاده کنید.

## ۵. قطعی هنگام استقرار

این stack روی یک سرور است و هر سرویس یک نمونه دارد. هنگام استقرار، کانتینرهای API و وب دوباره ساخته می‌شوند و در آن چند ثانیه درخواست‌ها پاسخ 502 می‌گیرند؛ صفحه‌های وب پس از چند ثانیه دوباره کار می‌کنند و آزمون در حال انجام پاسخ‌های ذخیره‌نشده را دوباره می‌فرستد. استقرار **بدون هیچ قطعی** (zero-downtime) در این ساختار پیاده نشده است. برای آن دست‌کم دو نمونه API و وب پشت یک load balancer لازم است که یکی‌یکی جایگزین شوند؛ کد برای این کار آماده است (API بدون وضعیت است و نشست‌ها در Valkey و پایگاه داده‌اند)، اما compose یک سرور آن را انجام نمی‌دهد. انتشارها را در ساعت کم‌کار (بیرون از ساعت کلاس و آزمون) انجام دهید.

## ۶. بررسی سلامت

| نشانی | معنا | چه کسی می‌خواند |
|---|---|---|
| `GET /api/v1/platform/health/live` | پردازه زنده است | healthcheck کانتینر API، لبه |
| `GET /api/v1/platform/health/ready` | پایگاه داده (و migration) و Valkey در دسترس‌اند؛ در غیر این صورت 503 | `verify-stack.sh`، load balancer |
| `GET /metrics` (روی API، با توکن) | سنجه‌های Prometheus | Prometheus؛ از لبه بسته است |
| `school-api worker-health` | worker در ۳۰۰ ثانیه اخیر به پایگاه داده رسیده | healthcheck کانتینر worker |

پاسخ ready فقط وضعیت هر جزء را برمی‌گرداند (`ok`/`fail`) و نام میزبان، نسخه وابستگی‌ها یا متن خطا را نشان نمی‌دهد.

## ۷. CI

job `production` در `.github/workflows/ci.yml` روی هر push:

1. imageهای API و وب را می‌سازد.
2. آن‌ها را با Trivy اسکن می‌کند؛ هر آسیب‌پذیری HIGH یا CRITICAL که اصلاحیه دارد job را رد می‌کند.
3. اسکریپت‌های عملیاتی را با shellcheck، قوانین هشدار را با promtool (و آزمون واحد آن‌ها) و تنظیمات Alertmanager را با amtool بررسی می‌کند.
4. `scripts/prod-smoke.sh` را اجرا می‌کند: stack تولیدی با secretهای تازه، سلامت همه سرویس‌ها، TLS و سرآیندهای امنیتی لبه، ورود، بسته بودن `/metrics` روی لبه، scrape و قوانین Prometheus و اتصال به Alertmanager، سپس پشتیبان‌گیری، پاک کردن همه volumeها، بازیابی، و در آخر یک استقرار و بازگشت نسخه.

CI image را در registry منتشر نمی‌کند، چون registry و دسترسی آن به سازمان شما بستگی دارد. برای انتشار، گامی اضافه کنید که پس از قبول شدن این job، imageها را با tag نسخه push کند؛ secret آن registry را فقط در GitHub Secrets بگذارید.
