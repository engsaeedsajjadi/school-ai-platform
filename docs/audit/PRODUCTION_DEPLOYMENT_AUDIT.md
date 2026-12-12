# ممیزی استقرار Production (Production Deployment Audit)

تاریخ: 2026-12-12 (UTC). کد: `integration/complete-platform-release`. راهنماهای اپراتور: [INSTALLATION](../operations/INSTALLATION.md)، [DEPLOYMENT](../operations/DEPLOYMENT.md)، [BACKUP_RESTORE](../operations/BACKUP_RESTORE.md)، [MONITORING](../operations/MONITORING.md).

**هیچ استقراری روی سرور واقعی انجام نشد و ادعا نمی‌شود.** «تأییدشده» در این سند یعنی روی stack کامل production در runner مجزای GitHub Actions (job `production`، روی همین شاخه، PR #16) یا در این محیط اجرا و دیده شد. سرور production، دامنه و گواهی واقعی در اختیار این ممیزی نبود.

## خلاصه
| بخش | وضعیت |
|---|---|
| Dockerfileها | PASS (چندمرحله‌ای، غیر root، بدون package manager، healthcheck) |
| Compose production | PASS با یافته‌های LOW (سقف منابع، شبکه تخت، Valkey بی‌رمز) |
| HTTPS و Caddy | PASS در CI با گواهی داخلی Caddy (HTTPS، تغییر مسیر HTTP به HTTPS، HSTS، CSP، `/metrics` بسته)؛ گواهی عمومی ACME NOT VERIFIED (دامنه لازم است) |
| پایگاه داده | PASS (نقش حداقلی، RLS، pool، statement timeout، migration فقط‌افزودنی) |
| Backup و restore | **PASS، آزمون واقعی**: backup، پاک کردن همه volumeها، restore و بررسی داده در CI |
| Deploy و rollback | **PASS، آزمون واقعی** در CI |
| CI/CD | PASS؛ CD خودکار عمداً نیست |
| پایش | PASS (۷ قاعده هشدار با `promtool test`، Alertmanager، Grafana)؛ گیرنده هشدار واقعی BLOCKED |

## ۱. Docker
| معیار | API (`apps/api/Dockerfile`) | Web (`apps/web/Dockerfile`) |
|---|---|---|
| چندمرحله‌ای | `uv` → `build` → `runtime` | `deps` → `build` → `runtime` (standalone) |
| کاربر غیر root | `school` (uid 10001) | `web` (uid 10001) |
| image پایه | `python:3.13-slim-trixie` | `node:22-trixie-slim` |
| نسخه سنجاق | tag (نه digest، SEC-08) | tag |
| به‌روزرسانی امنیتی | `apt-get upgrade` در runtime | همان |
| package manager در runtime | pip و ensurepip حذف | npm، npx، corepack، yarn حذف |
| راز در لایه‌ها | ندارد (فقط build-arg غیرمحرمانه `CSP_MEDIA_ORIGINS`، `API_INTERNAL_URL`) | همان؛ gitleaks و Trivy در CI |
| Healthcheck | `HEALTHCHECK` روی `/health/live` | در compose |
| سیگنال و توقف | uvicorn با `--timeout-graceful-shutdown 20`، `stop_grace_period` ۲۵ و ۳۰ ثانیه | Node مستقیم (PID 1) |
| Trivy | ۰ آسیب‌پذیری (Debian 13.8) | ۰ |

## ۲. Compose production (`docker-compose.yml` + `docker-compose.prod.yml`)
بررسی با `docker compose ... config --format json` روی متغیرهای ساختگی:

| سرویس | پورت منتشرشده | read-only | cap_drop | healthcheck |
|---|---|---|---|---|
| edge (Caddy 2.11.9) | `0.0.0.0:80`، `443/tcp`، `443/udp` | بله | ALL | بله |
| web | — | بله | ALL | بله |
| api | — | بله | ALL | در Dockerfile |
| worker | — | بله | ALL | بله (heartbeat) |
| migrate | — | بله | ALL | (یک‌باره) |
| postgres (pgvector 1.0.0-pg18) | — | خیر | — | بله |
| valkey 9.2.2 | — | خیر | — | بله |
| objectstore (SeaweedFS 4.57) | — | خیر | — | بله |
| prometheus، alertmanager، grafana (profile `monitoring`) | فقط `127.0.0.1` | — | — | بله |

همه سرویس‌ها `no-new-privileges`، `restart: unless-stopped` و چرخش لاگ (`20m × 5`) دارند. فقط edge عمومی است؛ `prod-smoke.sh` در CI همین را بررسی می‌کند.

یافته‌ها:
- **DEP-01 (LOW):** سقف حافظه، CPU و pids ندارد (SEC-07). اعداد مصرف این ماشین زیر بار در [PERFORMANCE_RELIABILITY_AUDIT.md](PERFORMANCE_RELIABILITY_AUDIT.md) برای تعیین سقف آمده است.
- **DEP-02 (LOW):** همه سرویس‌ها روی یک شبکه `default`؛ edge مستقیم به postgres و valkey راه دارد. پیشنهاد: شبکه `edge` (edge، web) و `backend` (web، api، worker، داده) با `internal: true`.
- **DEP-03 (LOW):** Valkey بدون رمز (فقط درون شبکه). پیشنهاد: `--requirepass` از env همراه با DEP-02.
- **DEP-04 (LOW):** Trivy فقط imageهای خود پروژه را می‌سنجد، نه postgres، valkey، seaweedfs، caddy و monitoring.

## ۳. HTTPS و reverse proxy
`deploy/caddy/Caddyfile`: با `SITE_ADDRESS` = نام میزبان، Caddy گواهی ACME می‌گیرد و تمدید می‌کند و HTTP را به HTTPS می‌برد (رفتار پیش‌فرض Caddy)؛ HSTS یک‌ساله با `includeSubDomains`؛ حذف `Server` و `X-Powered-By`؛ `X-Forwarded-For` با نشانی اتصال بازنویسی می‌شود؛ WebSocket لازم نیست (رسانه کلاس زنده مستقیم با LiveKit است). سقف بدنه در API است (SEC-01)، نه edge. محدودیت نرخ در API (Valkey). **آزموده در CI** (`prod-smoke.sh`): پاسخ HTTPS روی edge، تغییر مسیر HTTP به HTTPS، وجود HSTS، CSP و nosniff، حذف `X-Powered-By`، 404 برای `/metrics` از بیرون، و اینکه هیچ کانتینری جز edge پورت بیرون از `127.0.0.1` منتشر نمی‌کند. **NOT VERIFIED:** گواهی عمومی ACME و امتیاز TLS (نیازمند دامنه).

## ۴. پایگاه داده
- نقش runtime `school_app` غیر superuser و بدون `BYPASSRLS` (`deploy/postgres/init`، `grant-app-role` نقش superuser را رد می‌کند). RLS با FORCE روی جدول‌های Tenant (`test_rls.py`).
- Pool قابل تنظیم (`SCHOOL_DB_POOL_SIZE`، overflow)، `statement_timeout` پیش‌فرض ۶۰ ثانیه، بودجه اتصال در overlay production.
- Migration: ۲۰ migration خطی، یک head، `alembic check` تمیز، رفت و برگشت در تست. **آزمون این ممیزی:** پایگاه داده نسخه قبلی (`main` = `0011`) با `seed-dev` ساخته شد (۱۶ جدول با داده)، با کد یکپارچه به `0020` ارتقا یافت (۱٫۴ ثانیه)، `alembic check` = «No new upgrade operations»، شمار ردیف همه جدول‌های قبلی بدون تغییر (فقط ۴ ردیف `plans` تازه از migration 0017)، سپس downgrade به `0011` و upgrade دوباره به `0020` موفق. downgrade زیر `0011` جدول‌های فازهای بعد را با داده‌شان حذف می‌کند؛ قاعده production: فقط پس از backup و ترجیحاً rollback با image قبلی و migration فقط‌افزودنی ([DEPLOYMENT](../operations/DEPLOYMENT.md)).
- index برای هر foreign key (migration 0018 با `CONCURRENTLY`، قابل اجرای دوباره).
- رمزنگاری در حالت سکون: فیلدهای حساس (راز TOTP، رمز موقت، کلیدهای push) با AES-256-GCM در برنامه؛ رمزنگاری دیسک پایگاه داده با میزبان (NOT VERIFIED).

## ۵. Backup، restore و بازیابی فاجعه
**آزمون واقعی (CI، job `production`، PR #16):** `scripts/prod-smoke.sh` stack کامل production را با imageهای ساخته‌شده بالا آورد، کاربر و داده ساخت، `scripts/backup.sh` (pg_dump custom + `storage-backup` با manifest و `SHA256SUMS`)، **همه volumeها را پاک کرد**، بررسی کرد ورود دیگر کار نمی‌کند، `scripts/restore.sh` (بررسی checksum، توقف برنامه، بازگردانی پایگاه داده، migration و grant، بازگردانی فایل‌ها، شروع دوباره) و سپس داده و ورود را دوباره بررسی کرد: `prod-smoke: PASS`، `restore: done ... (schema at backup time 0020)`.

| معیار | وضعیت |
|---|---|
| backup پایگاه داده و فایل‌ها | PASS |
| یکپارچگی (checksum) | PASS (`SHA256SUMS`، manifest اشیا) |
| نگهداری | `backup-cron.sh` با `BACKUP_KEEP_DAYS` (پیش‌فرض ۱۴) |
| رمزنگاری backup | **OPEN** (SEC-06): با ابزار اپراتور |
| کپی بیرون از سرور | با اپراتور (rsync، restic، rclone) |
| RPO | با backup شبانه: تا ۲۴ ساعت. کمتر از آن نیازمند WAL archiving است که پیکربندی نشده |
| RTO | در CI کل restore کمتر از یک دقیقه برای داده کوچک؛ برای داده واقعی باید روی سرور اندازه‌گیری شود |

## ۶. CI/CD
- `ci.yml`: API (ruff، mypy، alembic check، pytest روی PostgreSQL 18 + Valkey + SeaweedFS + LiveKit + Egress + Ollama)، Web (lint، tsc، vitest، build)، E2E (Playwright روی stack واقعی)، Supply chain (license، pip-audit، pnpm audit، gitleaks)، Production (build، Trivy، **SBOM جدید**، shellcheck، promtool و amtool، prod-smoke با backup/wipe/restore و deploy/rollback).
- `native.yml`: موبایل (type، lint، test، bundle)، Android APK، iOS شبیه‌ساز، دسکتاپ روی سه سیستم‌عامل.
- امنیت CI: فقط رویداد `pull_request` (کد fork به راز نمی‌رسد)، `permissions: contents: read`، هیچ `secrets.*`، gitleaks با checksum.
- CD خودکار و تأیید استقرار وجود ندارد؛ استقرار دستی با `scripts/deploy.sh` (backup پیش از استقرار، بررسی سلامت، `rollback.sh`). smoke پس از استقرار با `verify-stack.sh`.
- **DEP-05 (MEDIUM، SEC-04):** `main` محافظت نمی‌شود، پس «CI سبز پیش از ادغام» فقط قرارداد است.

## ۷. پایش
لاگ JSON با `correlation_id` (از درخواست تا کار پس‌زمینه)، الگوی route به‌جای مسیر خام؛ `/metrics` پشت token؛ readiness (DB و Valkey) و liveness جدا؛ heartbeat worker؛ ۷ قاعده هشدار با آزمون `promtool test rules` (`SUCCESS: 7 rules found`)؛ `amtool check-config` موفق؛ Grafana با داشبورد ۱۰ پنلی. **BLOCKED:** گیرنده واقعی هشدار (ایمیل یا پیام‌رسان مالک). ردیاب خطا و OpenTelemetry نصب نیست (مستند).

## اقدام‌های لازم پیش از اولین استقرار واقعی
1. دامنه، DNS و `SITE_ADDRESS`؛ بررسی گواهی و HSTS در مرورگر.
2. ساخت همه رازها تازه (چک‌لیست [SECURITY.md](../operations/SECURITY.md))؛ `chmod 600`.
3. کپی رمزشده backup بیرون از سرور و یک آزمون restore روی میزبان جدا.
4. گیرنده هشدار در `deploy/monitoring/alertmanager.yml`.
5. تعیین سقف منابع پس از اندازه‌گیری روی سخت‌افزار واقعی.
6. فعال کردن branch protection.
