# School AI Platform

پلتفرم یکپارچه آموزش هوشمند برای مدارس و سازمان‌ها؛ با پشتیبانی از کلاس زنده، آموزش آفلاین، مدیریت مدرسه، یادگیری تطبیقی و استقرار ابری یا درون‌سازمانی.

> وضعیت: فاز B (سلامت سامانه، ورود/session، ایجاد tenant) و فاز C (مدارس، مدیریت اعضا، رابطه ولی–دانش‌آموز، ورود دومرحله‌ای TOTP، دسترسی زمان‌دار پشتیبانی، PostgreSQL RLS) و فاز 3a (مناطق و مدیر منطقه، معاون آموزشی، سال و نیمسال تحصیلی، پایه، رشته، درس، کلاس، ثبت‌نام، تخصیص معلم) از UI فارسی تا پایگاه داده ساخته شده‌اند. جزئیات، نتایج واقعی تست و کارهای باقی‌مانده در [وضعیت اجرا](docs/EXECUTION_STATUS.md). هیچ کد خارجی وارد پروژه نشده است.

## اسناد اصلی
- [ممیزی مخازن متن‌باز و تصمیم ادغام](docs/research/OPEN_SOURCE_AUDIT.md)
- [تصمیمات معماری و طراحی فنی](docs/architecture/TECHNICAL_DECISIONS.md)
- [نقشه راه توسعه و معیارهای پذیرش](docs/roadmap/IMPLEMENTATION_PLAN.md)
- [پرامپت جامع Claude Code](docs/CLAUDE_CODE_MASTER_PROMPT.md)
- [وضعیت اجرا و برنامه مرحله‌ای](docs/EXECUTION_STATUS.md)
- [Decision Log: تعارض‌ها و فرض‌ها](docs/DECISION_LOG.md)
- [ماتریس نسخه‌ها](docs/architecture/VERSION_MATRIX.md) و [ADRها](docs/architecture/adr/README.md)
- [Threat model](docs/security/THREAT_MODEL.md)، [Authorization matrix](docs/security/AUTHORIZATION_MATRIX.md)، [سیاست مجوز](docs/security/LICENSE_POLICY.md)
- [قرارداد API](docs/api/README.md)
- [راه‌اندازی محلی و تست](docs/operations/LOCAL_SETUP.md)

## ساختار
```
apps/api    Core API (FastAPI, SQLAlchemy 2, Alembic)  — uv
apps/web    وب فارسی RTL (Next.js)                       — pnpm workspace
docs/       معماری، ADR، امنیت، API، عملیات
scripts/    ابزارهای CI (license gate)
```

## تصمیم فنی
- توسعه ترکیبی: هسته محصول اختصاصی، استفاده کنترل‌شده از اجزای متن‌باز.
- Modular Monolith برای هسته تجاری، به‌علاوه سرویس مستقل AI و زیرساخت کلاس زنده.
- Frontend: Next.js + TypeScript.
- Core Backend: FastAPI + SQLAlchemy 2 + Alembic.
- Database: PostgreSQL؛ pgvector برای بازیابی دانش AI.
- Cache / Jobs: Redis و worker.
- Live classroom: LiveKit از طریق adapter اختصاصی.
- Storage: S3-compatible؛ MinIO برای self-hosted.
- Deployment: Docker Compose برای توسعه و نصب اولیه.
- Delivery: SaaS چندمستاجری و On-Premise.

## اصول غیرقابل مذاکره
1. قبل از پیاده‌سازی، وضعیت واقعی مخزن را بررسی کن.
2. هیچ کد یا وابستگی خارجی بدون بررسی مجوز، امنیت، نگهداری و تناسب معماری وارد نشود.
3. داده دانش‌آموز، به‌خصوص داده کودک، بدون سیاست و مجوز روشن به AI provider خارجی ارسال نشود.
4. tenant isolation در تمام لایه‌ها enforce شود.
5. API، تست، migration، مستندات و observability جزئی از قابلیت هستند.
6. قابلیت ناقص با mock دائمی به‌عنوان قابلیت واقعی معرفی نشود.
7. رابط فارسی‌محور، RTL، responsive و سازگار با تاریخ شمسی باشد؛ زمان در backend به UTC ذخیره شود.
8. برای هر فاز، تست و معیار پذیرش قابل‌اجرا ارائه شود.

## شروع سریع
```bash
cp .env.example .env   # secretها را پر کنید
docker compose up --build -d   # سپس http://localhost:8080
```
جزئیات و روش توسعه بدون Docker: [LOCAL_SETUP](docs/operations/LOCAL_SETUP.md).

## کار با Claude Code
فایل docs/CLAUDE_CODE_MASTER_PROMPT.md را در Claude Code به‌عنوان دستور اصلی پروژه ارائه کن. از Claude بخواه ابتدا repository audit را انجام دهد و سپس مرحله‌ای، با commitهای کوچک و تست‌شده پیش برود.
