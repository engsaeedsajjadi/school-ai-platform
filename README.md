# School AI Platform

پلتفرم یکپارچه آموزش هوشمند برای مدارس و سازمان‌ها؛ با پشتیبانی از کلاس زنده، آموزش آفلاین، مدیریت مدرسه، یادگیری تطبیقی و استقرار ابری یا درون‌سازمانی.

> وضعیت اولیه: مخزن در زمان بررسی خالی بود. این commit مستندات تصمیم‌گیری و دستورالعمل توسعه را اضافه می‌کند؛ هنوز کد خارجی در پروژه ادغام نشده است.

## اسناد اصلی
- [ممیزی مخازن متن‌باز و تصمیم ادغام](docs/research/OPEN_SOURCE_AUDIT.md)
- [تصمیمات معماری و طراحی فنی](docs/architecture/TECHNICAL_DECISIONS.md)
- [نقشه راه توسعه و معیارهای پذیرش](docs/roadmap/IMPLEMENTATION_PLAN.md)
- [پرامپت جامع Claude Code](docs/CLAUDE_CODE_MASTER_PROMPT.md)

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

## شروع
فایل docs/CLAUDE_CODE_MASTER_PROMPT.md را در Claude Code به‌عنوان دستور اصلی پروژه ارائه کن. از Claude بخواه ابتدا repository audit را انجام دهد و سپس مرحله‌ای، با commitهای کوچک و تست‌شده پیش برود.
