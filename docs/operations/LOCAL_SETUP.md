# راه‌اندازی محلی

## پیش‌نیازها
- Python 3.13 و [uv](https://docs.astral.sh/uv/) 0.11.x
- Node.js 22 LTS و pnpm 10.28 (`corepack enable`)
- Docker با Compose v2 (برای PostgreSQL و Valkey)، یا PostgreSQL 16+ و Redis/Valkey نصب‌شده

## روش ۱: کل stack با Docker Compose

```bash
cp .env.example .env
# SCHOOL_JWT_SECRET و POSTGRES_PASSWORD را پر کنید، مثلاً: openssl rand -base64 48
docker compose up --build -d          # postgres، valkey، migrate، api، web، edge (Caddy)
docker compose exec -e SCHOOL_BOOTSTRAP_ADMIN_PASSWORD='<رمز ≥ 12 نویسه>' api \
  school-api bootstrap-admin --email admin@example.com --display-name "مدیر پلتفرم"
```
سپس http://localhost:8080 را باز کنید. مرورگر فقط از پراکسی لبه (Caddy) وارد می‌شود؛ web منتشر نمی‌شود. همه پورت‌ها فقط روی `127.0.0.1` باز می‌شوند (`EDGE_BIND`، `EDGE_HTTP_PORT`).

در production متغیر `SITE_ADDRESS` را نام دامنه بگذارید (مثلاً `school.example.ir`) و `EDGE_BIND=0.0.0.0`، `EDGE_HTTP_PORT=80`، `EDGE_HTTPS_PORT=443`؛ Caddy گواهی TLS را خودکار می‌گیرد و تمدید می‌کند. پراکسی لبه `X-Forwarded-For` را با نشانی واقعی کاربر بازنویسی می‌کند (مقدار ارسالی کاربر دور ریخته می‌شود)، web آن را به API می‌رساند و API فقط از داخل شبکه compose به آن اعتماد می‌کند؛ پس محدودیت ورود هر کاربر جدا شمرده می‌شود و قابل جعل نیست. web به‌تنهایی این سرآیند را نمی‌سازد و مقدار کاربر را عبور می‌دهد، پس web را هرگز بدون پراکسی لبه منتشر نکنید.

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
uv run alembic upgrade head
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
SCHOOL_DATABASE_URL=postgresql+psycopg://<user>:<pass>@localhost:5432/school_test \
SCHOOL_REDIS_URL=redis://localhost:6379/15 \
  uv run pytest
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
| `FORWARDED_ALLOW_IPS` | 127.0.0.1 | فقط آدرس reverse proxy/وب |

متغیر وب: `API_INTERNAL_URL` (هنگام **build**، پیش‌فرض `http://localhost:8000`).

## Backup و restore (حداقلی، تا فاز I)
```bash
docker compose exec postgres pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" > backup.dump
docker compose exec -T postgres pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean < backup.dump
```
restore را در محیط آزمایشی تمرین کنید؛ این دستورالعمل هنوز drill نشده است.
