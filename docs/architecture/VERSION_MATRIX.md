# ماتریس نسخه و dependency

بررسی‌شده: 2026-12-10، از روی PyPI، npm registry و Docker Hub در همان روز. همه نسخه‌ها pin شده‌اند و lockfile دارند (`apps/api/uv.lock`، `pnpm-lock.yaml`).

قاعده: هر dependency جدید باید در این جدول با دلیل، مجوز و جایگزین ثبت شود؛ license gate در CI (`scripts/check_licenses.py`) هر مجوز خارج از سیاست را رد می‌کند.

## Runtime و زیرساخت

| مؤلفه | نسخه | مجوز | چرا | ملاحظات |
|---|---|---|---|---|
| Python | 3.13 (محلی 3.13.18؛ ایمیج `python:3.13-slim-trixie`) | PSF | پایدار، پشتیبانی تا 2029 | 3.14 موجود است؛ پس از سازگاری کامل wheelها ارتقا |
| Node.js | 22 LTS (محلی 22.23.5) | MIT | Next.js 16؛ LTS | |
| pnpm | 10.28.0 (`packageManager`) | MIT | workspace و lockfile سخت‌گیر | |
| uv | 0.11.32 | MIT/Apache-2.0 | lockfile و build سریع Python | |
| PostgreSQL | `pgvector/pgvector:1.0.0-pg18` (Compose/CI)؛ تست محلی روی 16.15 | PostgreSQL | منبع حقیقت؛ pgvector برای فاز AI از الان در ایمیج | |
| Valkey | `valkey/valkey:9.2.2-alpine` | BSD-3-Clause | rate limit، بعداً cache/queue | به‌جای Redis server، ADR-0006 |

## Backend (`apps/api`) — production

| Package | نسخه | مجوز | نقش | جایگزین بررسی‌شده |
|---|---|---|---|---|
| fastapi | 0.166.0 | MIT | HTTP API و OpenAPI | Litestar (اکوسیستم کوچک‌تر) |
| uvicorn[standard] | 0.56.0 | BSD-3 | ASGI server | Granian |
| sqlalchemy | 2.1.10 | MIT | ORM / Core | — (تصمیم مرجع) |
| alembic | 1.20.1 | MIT | migration | — |
| psycopg[binary] | 3.3.10 | **LGPL-3.0** | درایور PostgreSQL | asyncpg (Apache-2.0)؛ استثنای مستند در LICENSE_POLICY |
| pydantic / pydantic-settings | 2.14.4 / 2.16.4 | MIT | validation و config | — |
| email-validator | 2.4.0 | Unlicense | `EmailStr` | — |
| argon2-cffi | 25.1.0 | MIT | Argon2id | passlib (نگهداری‌نشده) |
| pyjwt | 2.15.1 | MIT | access JWT | joserfc |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | AES-256-GCM برای راز TOTP (فاز C)؛ از PyCA، نگهداری فعال | pynacl (بدون AES-GCM استاندارد)؛ پیاده‌سازی دستی رد شد |
| redis (redis-py) | 8.2.0 | MIT | کلاینت Valkey/Redis | valkey-py |

## Backend — development فقط

pytest 9.2.0 (MIT)، httpx2 2.18.1 (BSD-3؛ جانشین httpx که Starlette توصیه می‌کند)، ruff 0.17.7 (MIT)، mypy 2.4.1 (MIT)، pip-licenses 6.0.1 (MIT)، pip-audit 2.10.1 (Apache-2.0، از طریق `uvx`)، hatchling 1.33.0 (MIT، build backend).

## Frontend (`apps/web`) — production

| Package | نسخه | مجوز | نقش |
|---|---|---|---|
| next | 16.5.1 | MIT | App Router، rewrite هم‌مبدأ به API |
| react / react-dom | 19.3.1 | MIT | UI |
| @fontsource-variable/vazirmatn | 5.3.1 | OFL-1.1 | فونت فارسی self-hosted (بدون CDN؛ مناسب On-Premise) |

## Frontend — development فقط

| Package | نسخه | مجوز | یادداشت |
|---|---|---|---|
| typescript | **6.0.3** | Apache-2.0 | 7.0.2 منتشر شده، ولی `eslint-config-next` 16.5.1 فقط `typescript <6.1` را پشتیبانی می‌کند (ADR-0007) |
| eslint | **9.39.5** | MIT | 9.x پایان پشتیبانی است؛ pluginهای Next هنوز ESLint 10 را نمی‌پذیرند (ADR-0007) |
| eslint-config-next | 16.5.1 | MIT | |
| tailwindcss / @tailwindcss/postcss | 4.3.5 | MIT | design tokens با CSS variables |
| vitest | 5.1.2 | MIT | تست واحد |
| @testing-library/react / user-event | 16.3.3 / 14.6.15 | MIT | |
| jsdom | 31.1.0 | MIT | |
| axe-core | 4.14.1 | MPL-2.0 | فقط تست دسترس‌پذیری؛ در bundle نیست |
| @playwright/test | 1.65.2 | Apache-2.0 | E2E |
| @types/node / react / react-dom | 22.20.8 / 19.3.3 / 19.3.0 | MIT | |

## CI

`actions/checkout@v7`، `actions/setup-node@v7`، `pnpm/action-setup@v6`، `astral-sh/setup-uv@v7`، gitleaks 8.30.1 (باینری با checksum SHA-256 بررسی‌شده).

## عمداً اضافه نشده (هنوز)

TanStack Query، Zod، Turborepo، structlog، OpenTelemetry SDK، MinIO، LiveKit، Celery/Arq: هر کدام در فازی اضافه می‌شوند که واقعاً به آن نیاز دارد.
