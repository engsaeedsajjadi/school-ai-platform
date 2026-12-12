# راه‌اندازی محلی

## پیش‌نیازها
- Python 3.13 و [uv](https://docs.astral.sh/uv/) 0.11.x
- Node.js 22 LTS و pnpm 10.28 (`corepack enable`)
- Docker با Compose v2 (برای PostgreSQL و Valkey)، یا PostgreSQL 16+ و Redis/Valkey نصب‌شده

## روش ۱: کل stack با Docker Compose

```bash
cp .env.example .env
# SCHOOL_JWT_SECRET، POSTGRES_PASSWORD، SCHOOL_APP_DB_PASSWORD، VALKEY_PASSWORD و SCHOOL_DATA_ENCRYPTION_KEY را پر کنید:
#   openssl rand -hex 32      (VALKEY_PASSWORD: فقط حرف و رقم)
#   openssl rand -base64 48   (JWT و رمزها)
#   openssl rand -base64 32   (SCHOOL_DATA_ENCRYPTION_KEY، دقیقاً ۳۲ بایت)
docker compose up --build -d          # postgres، valkey، migrate، api، web، edge (Caddy)
docker compose exec -e SCHOOL_BOOTSTRAP_ADMIN_PASSWORD='<رمز ≥ 12 نویسه>' api \
  school-api bootstrap-admin --email admin@example.com --display-name "مدیر پلتفرم"
```
سپس http://localhost:8080 را باز کنید. مرورگر فقط از پراکسی لبه (Caddy) وارد می‌شود؛ web منتشر نمی‌شود. همه پورت‌ها فقط روی `127.0.0.1` باز می‌شوند (`EDGE_BIND`، `EDGE_HTTP_PORT`).

در production متغیر `SITE_ADDRESS` را نام دامنه بگذارید (مثلاً `school.example.ir`) و `EDGE_BIND=0.0.0.0`، `EDGE_HTTP_PORT=80`، `EDGE_HTTPS_PORT=443`؛ Caddy گواهی TLS را خودکار می‌گیرد و تمدید می‌کند. پراکسی لبه `X-Forwarded-For` را با نشانی واقعی کاربر بازنویسی می‌کند (مقدار ارسالی کاربر دور ریخته می‌شود)، web آن را به API می‌رساند و API فقط از داخل شبکه compose به آن اعتماد می‌کند؛ پس محدودیت ورود هر کاربر جدا شمرده می‌شود و قابل جعل نیست. web به‌تنهایی این سرآیند را نمی‌سازد و مقدار کاربر را عبور می‌دهد، پس web را هرگز بدون پراکسی لبه منتشر نکنید.

داده نمونه (فقط development؛ همه نام‌ها و ایمیل‌ها ساختگی‌اند و یک رمز مشترک از env دارند):
```bash
docker compose exec -e SCHOOL_SEED_PASSWORD='<رمز ≥ 12 نویسه>' api school-api seed-dev
# owner@demo.example.com، admin@…، teacher1..3@…، student1..3@…، parent1..2@demo.example.com
```

### نقش دیتابیس
- `POSTGRES_USER` مالک schema است و فقط سرویس `migrate` با آن وصل می‌شود.
- API با `SCHOOL_APP_DB_USER` (پیش‌فرض `school_app`، NOSUPERUSER، NOBYPASSRLS) وصل می‌شود تا RLS اعمال شود. این نقش را `deploy/postgres/init/10-app-role.sh` **فقط هنگام ساخت اولین volume** می‌سازد؛ `migrate` پس از هر migration دسترسی جدول‌ها را با `school-api grant-app-role` می‌دهد.
- اگر volume از فاز A/B دارید، نقش را یک بار دستی بسازید:
  `docker compose exec postgres sh /docker-entrypoint-initdb.d/10-app-role.sh` (متغیرهای `SCHOOL_APP_DB_*` در سرویس postgres تنظیم‌اند).

> وضعیت: فایل Compose با `docker compose config` اعتبارسنجی شده، ولی در محیطی که این مرحله ساخته شد Docker daemon نبود و `up --build` اجرا نشده است. اولین اجرای واقعی را در `docs/EXECUTION_STATUS.md` ثبت کنید.

## روش ۲: توسعه روزمره (hot reload)

```bash
docker compose up -d postgres valkey

# API
cd apps/api
uv sync
export SCHOOL_DATABASE_URL=postgresql+psycopg://school:<POSTGRES_PASSWORD>@localhost:5432/school
export SCHOOL_REDIS_URL=redis://localhost:6379/0
export SCHOOL_JWT_SECRET=<32+ random chars>
export SCHOOL_COOKIE_SECURE=false SCHOOL_ENVIRONMENT=development
export SCHOOL_DATA_ENCRYPTION_KEY=<openssl rand -base64 32>
# فایل‌های محتوا (فاز 5، ADR-0015): هر سرویس سازگار با S3؛ در Compose سرویس objectstore (SeaweedFS)
export SCHOOL_STORAGE_ENDPOINT_URL=http://localhost:8333 SCHOOL_STORAGE_BUCKET=school-content
export SCHOOL_STORAGE_ACCESS_KEY=<کلید> SCHOOL_STORAGE_SECRET_KEY=<راز>
uv run alembic upgrade head
uv run school-api storage-init   # ساخت bucket خصوصی
# برای اجرای API با RLS واقعی: نقش school_app را بسازید، grant-app-role را اجرا کنید و
# SCHOOL_DATABASE_URL را برای uvicorn به آن نقش تغییر دهید (مثل docker-compose.yml).
SCHOOL_BOOTSTRAP_ADMIN_PASSWORD='<رمز>' uv run school-api bootstrap-admin --email admin@example.com --display-name "مدیر پلتفرم"
uv run uvicorn school_api.asgi:app --reload --port 8000
# OpenAPI: http://localhost:8000/api/v1/docs (فقط development/test)

# Web (ترمینال دیگر، از ریشه repo)
pnpm install
pnpm --filter @school/web dev        # http://localhost:3000، /api/v1 به :8000 پروکسی می‌شود
```

## تست‌ها

```bash
# API: به PostgreSQL و Redis واقعی نیاز دارد. یک دیتابیس جدا بسازید؛ تست‌ها آن را پاک می‌کنند.
createdb school_test
cd apps/api
# آدرس مالک schema (superuser یا مالک دیتابیس). تست‌ها خودشان نقش school_app_test
# (NOSUPERUSER، NOBYPASSRLS) را می‌سازند و API را با آن اجرا می‌کنند تا RLS آزموده شود.
SCHOOL_TEST_ADMIN_DATABASE_URL=postgresql+psycopg://<user>:<pass>@localhost:5432/school_test \
SCHOOL_REDIS_URL=redis://localhost:6379/15 \
SCHOOL_STORAGE_ENDPOINT_URL=http://localhost:8333 SCHOOL_STORAGE_BUCKET=school-test \
SCHOOL_STORAGE_ACCESS_KEY=<کلید> SCHOOL_STORAGE_SECRET_KEY=<راز> \
  uv run pytest
# بدون SCHOOL_STORAGE_* تست‌های فایل skip می‌شوند؛ با SCHOOL_TEST_REQUIRE_STORAGE=1 (مثل CI) شکست می‌خورند.
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run mypy tests

# Web
pnpm --filter @school/web lint
pnpm --filter @school/web typecheck
pnpm --filter @school/web test
pnpm --filter @school/web build

# E2E (API و وب باید در حال اجرا باشند)
pnpm --filter @school/web exec playwright install chromium
E2E_ADMIN_EMAIL=admin@example.com E2E_ADMIN_PASSWORD='<رمز>' pnpm --filter @school/web test:e2e
# اگر دانلود مرورگر مسدود است: PLAYWRIGHT_CHROME_PATH=/usr/bin/google-chrome
```

> هشدار: تست‌های API جدول‌ها را TRUNCATE می‌کنند و Redis DB شماره ۱۵ را flush می‌کنند. هرگز آن‌ها را به دیتابیس واقعی وصل نکنید.

## فرمان‌های عملیاتی
| فرمان | کار |
|---|---|
| `uv run alembic upgrade head` | اجرای migrationها (در Compose: سرویس `migrate`) |
| `uv run alembic downgrade -1` | برگشت یک migration (فقط پس از backup) |
| `uv run school-api bootstrap-admin` | ساخت اولین مدیر پلتفرم؛ رمز از `SCHOOL_BOOTSTRAP_ADMIN_PASSWORD` یا prompt |
| `uv run school-api reset-credentials --email <e> [--clear-mfa]` | رمز یک‌بار مصرف برای کاربر قفل‌شده (از `SCHOOL_RESET_PASSWORD` یا prompt)، بستن همه نشست‌ها، و در صورت نیاز خاموش کردن MFA |
| `uv run school-api grant-app-role --role school_app` | دادن دسترسی جدول‌ها به نقش runtime (با آدرس مالک schema اجرا شود؛ superuser/BYPASSRLS را رد می‌کند) |
| `uv run school-api storage-init` | ساخت bucket خصوصی فایل‌ها (در Compose: سرویس `migrate`) |
| `uv run school-api seed-dev` | داده نمونه ساختگی؛ فقط development/test؛ رمز از `SCHOOL_SEED_PASSWORD` |
| `uv run school-api openapi > ../../docs/api/openapi.json` | به‌روزرسانی قرارداد API (تست، هم‌خوانی را بررسی می‌کند) |

## متغیرهای محیطی API
| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `SCHOOL_DATABASE_URL` | — (الزامی) | `postgresql+psycopg://...` |
| `SCHOOL_REDIS_URL` | — (الزامی) | Valkey/Redis |
| `SCHOOL_JWT_SECRET` | — (الزامی، ≥ ۳۲) | از secret manager |
| `SCHOOL_ENVIRONMENT` | development | development/test/staging/production؛ OpenAPI UI فقط در development/test |
| `SCHOOL_COOKIE_SECURE` | true | در staging/production نمی‌تواند false باشد |
| `SCHOOL_ACCESS_TOKEN_TTL_SECONDS` | 600 | ۶۰ تا ۳۶۰۰ |
| `SCHOOL_REFRESH_TOKEN_TTL_SECONDS` | 1209600 | ۱۴ روز |
| `SCHOOL_LOGIN_MAX_FAILURES_PER_ACCOUNT` / `_PER_IP` | 5 / 30 | در پنجره `SCHOOL_LOGIN_FAILURE_WINDOW_SECONDS` (900) |
| `SCHOOL_DATA_ENCRYPTION_KEY` | — (الزامی در production) | base64 از ۳۲ بایت؛ رمزنگاری راز TOTP؛ از دست رفتن آن یعنی ثبت دوباره MFA همه |
| `SCHOOL_MFA_REQUIRED_FOR_ADMINS` | false | در production باید true باشد |
| `SCHOOL_MFA_CHALLENGE_TTL_SECONDS` / `SCHOOL_MFA_MAX_FAILURES` | 300 / 5 | مرحله دوم ورود |
| `SCHOOL_SUPPORT_GRANT_MAX_HOURS` | 72 | سقف مدت دسترسی پشتیبانی |
| `SCHOOL_STORAGE_ENDPOINT_URL` / `_REGION` / `_BUCKET` | — / us-east-1 / — | object storage سازگار با S3؛ بدون آن، endpointهای فایل 503 می‌دهند |
| `SCHOOL_STORAGE_ACCESS_KEY` / `SCHOOL_STORAGE_SECRET_KEY` | — | از secret manager؛ هرگز در repo |
| `SCHOOL_CONTENT_MAX_UPLOAD_MB` | 500 | سقف حجم هر فایل |
| `SCHOOL_ASSIGNMENT_MAX_UPLOAD_MB` | 25 | سقف حجم هر فایل پیوست یا ارسال تکلیف |
| `SCHOOL_ASSIGNMENT_MAX_FILES` | 10 | بیشترین تعداد فایل در هر ارسال یا پیوست تکلیف |
| `SCHOOL_EXAM_GRACE_SECONDS` | 30 | مهلت اضافه برای تأخیر شبکه پس از پایان زمان آزمون (۰ تا ۳۰۰ ثانیه) |
| `SCHOOL_FILE_URL_TTL_SECONDS` | 3600 | عمر token دانلود فایل |
| `SCHOOL_OFFLINE_TTL_DAYS` | 14 | اعتبار فایل ذخیره‌شده برای آفلاین روی دستگاه |
| `FORWARDED_ALLOW_IPS` | 127.0.0.1 | فقط آدرس reverse proxy/وب |

متغیر وب: `API_INTERNAL_URL` (هنگام **build**، پیش‌فرض `http://localhost:8000`).

## Backup و restore
پشتیبان‌گیری و بازگردانی با `scripts/backup.sh` و `scripts/restore.sh` انجام می‌شود. روش کامل، زمان‌بندی و تمرین بازگردانی در [BACKUP_RESTORE.md](BACKUP_RESTORE.md) آمده است.
