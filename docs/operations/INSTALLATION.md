# راهنمای نصب (Production، یک سرور)

این راهنما نصب اول را روی یک سرور لینوکسی شرح می‌دهد. به‌روزرسانی و بازگشت نسخه در [DEPLOYMENT.md](DEPLOYMENT.md) است و راه‌اندازی محیط توسعه در [LOCAL_SETUP.md](LOCAL_SETUP.md).

## ۱. پیش‌نیازها

- لینوکس ۶۴ بیتی با Docker Engine و Compose v2 (`docker compose version`).
- حداقل ۴ هسته و ۸ گیگابایت حافظه برای یک مدرسه متوسط. آزمون بار روی ۴ هسته و همه سرویس‌ها روی همان ماشین انجام شد ([PERFORMANCE.md](PERFORMANCE.md)).
- یک نام دامنه که به IP سرور اشاره کند، و پورت‌های 80 و 443 (TCP، و UDP برای HTTP/3) باز از اینترنت؛ Caddy گواهی TLS را خودش می‌گیرد و تمدید می‌کند.
- یک رله ایمیل با TLS (SMTP). API در حالت production بدون آن بالا نمی‌آید، چون بازیابی رمز و دعوت‌نامه‌ها با ایمیل فرستاده می‌شوند.
- اختیاری: سرور LiveKit برای کلاس زنده ([LIVE_CLASSROOM.md](LIVE_CLASSROOM.md))، سرویس هوش مصنوعی ([AI.md](AI.md))، پیامک، Push و درگاه پرداخت.

## ۲. گرفتن کد و imageها

```bash
git clone https://github.com/engsaeedsajjadi/school-ai-platform.git
cd school-ai-platform
```

imageها را یا در CI بسازید و در registry خودتان بگذارید، یا روی خود سرور بسازید:

```bash
docker build -t school-api:1.0.0 apps/api
docker build -t school-web:1.0.0 -f apps/web/Dockerfile \
  --build-arg CSP_MEDIA_ORIGINS=wss://live.school.example .
```

`CSP_MEDIA_ORIGINS` نشانی LiveKit است و در زمان build در Content-Security-Policy وب نوشته می‌شود؛ اگر کلاس زنده ندارید خالی بگذارید. برای هر نسخه یک tag ثابت بگذارید (نه `latest`)، چون بازگشت نسخه با همین tag انجام می‌شود.

## ۳. ساختن فایل‌های تنظیمات

دو فایل لازم است و هر دو در Git نادیده گرفته می‌شوند:

1. **`.env.production`**: زیرساخت و secretهای اصلی. از روی [.env.example](../../.env.example) بسازید و مجوزش را ببندید:
   ```bash
   cp .env.example .env.production && chmod 600 .env.production
   ```
   این‌ها را پر کنید (فهرست کامل در [ENVIRONMENT.md](ENVIRONMENT.md)):
   - `POSTGRES_USER`، `POSTGRES_PASSWORD`، `POSTGRES_DB` (مالک پایگاه داده) و `SCHOOL_APP_DB_PASSWORD` (نقش اجرای برنامه).
   - `VALKEY_PASSWORD` (`openssl rand -hex 32`؛ فقط حرف و رقم).
   - `SCHOOL_JWT_SECRET`، `SCHOOL_DATA_ENCRYPTION_KEY`، `SCHOOL_METRICS_TOKEN`، `SCHOOL_STORAGE_ACCESS_KEY`، `SCHOOL_STORAGE_SECRET_KEY`.
   - `SITE_ADDRESS` (مثلاً `school.example.ir`)، `SCHOOL_PUBLIC_WEB_URL` (مثلاً `https://school.example.ir`).
   - `SCHOOL_SMTP_HOST`، `SCHOOL_SMTP_FROM` و در صورت نیاز نام کاربری و رمز SMTP.
   - `SCHOOL_API_IMAGE` و `SCHOOL_WEB_IMAGE` با tag نسخه.
2. **`deploy/env/app.env`**: تنظیمات اختیاری برنامه (LiveKit، AI، پیامک، Push، پرداخت). از [deploy/env/app.env.example](../../deploy/env/app.env.example) کپی کنید و `chmod 600` بزنید. فقط متغیرهای `SCHOOL_*` و `LIVEKIT_*` در این فایل بنشینند، چون همه آن به کانتینرهای API و worker می‌رسد.

ساختن secretها:

```bash
openssl rand -base64 48        # JWT، رمزهای پایگاه داده، توکن metrics، کلیدهای ذخیره‌ساز، رمز Grafana
openssl rand -base64 32        # SCHOOL_DATA_ENCRYPTION_KEY (دقیقاً ۳۲ بایت)
docker run --rm school-api:1.0.0 school-api vapid-keygen   # فقط اگر Web Push می‌خواهید
```

`SCHOOL_DATA_ENCRYPTION_KEY` را جدا از سرور و جدا از پشتیبان‌ها نگه دارید. بدون آن، رمزهای دومرحله‌ای کاربران و کلیدهای Push در پشتیبان قابل خواندن نیستند ([BACKUP_RESTORE.md](BACKUP_RESTORE.md)).

## ۴. بالا آوردن

```bash
export COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file .env.production"
# با پایش (Prometheus، Alertmanager و Grafana روی 127.0.0.1؛ GRAFANA_ADMIN_PASSWORD را در .env.production بگذارید):
export COMPOSE="$COMPOSE --profile monitoring"

$COMPOSE up -d --no-build
scripts/verify-stack.sh
```

ترتیب بالا آمدن خودکار است: PostgreSQL، Valkey و ذخیره‌ساز فایل؛ سپس سرویس `migrate` که migrationها را اجرا می‌کند، به نقش برنامه دسترسی می‌دهد و bucket فایل‌ها را می‌سازد؛ سپس API، worker و وب؛ و در آخر لبه (Caddy). `verify-stack.sh` صبر می‌کند تا همه سرویس‌ها سالم باشند، migration بدون خطا تمام شده باشد و API از داخل کانتینر خودش پاسخ ready بدهد.

اگر API بالا نیامد، لاگ آن را ببینید (`$COMPOSE logs api`). در حالت production، API با تنظیم ناامن (مثلاً secret کوتاه، کوکی غیر Secure، SMTP بدون TLS) عمداً شروع نمی‌شود و دلیل را در لاگ می‌نویسد ([TROUBLESHOOTING.md](TROUBLESHOOTING.md)).

## ۵. ساختن مدیر پلتفرم

```bash
$COMPOSE exec -e SCHOOL_BOOTSTRAP_ADMIN_PASSWORD='<رمزی با دست‌کم ۱۲ نویسه>' api \
  school-api bootstrap-admin --email admin@school.example.ir --display-name "مدیر پلتفرم"
```

رمز از متغیر محیطی خوانده می‌شود تا در تاریخچه shell و فهرست پردازش‌ها نماند. در اولین ورود، سامانه برای مدیران ورود دومرحله‌ای (TOTP) را الزامی می‌کند. ادامه کار (ساخت سازمان، مدرسه و کاربران) در [ADMIN_MANUAL.md](ADMIN_MANUAL.md) است.

## ۶. پس از نصب

1. پشتیبان‌گیری خودکار را تنظیم کنید و یک بار بازیابی را روی سرور دیگری آزمایش کنید ([BACKUP_RESTORE.md](BACKUP_RESTORE.md)).
2. گیرنده هشدارها (ایمیل یا webhook) را در Alertmanager تنظیم کنید ([MONITORING.md](MONITORING.md)). فایل پیش‌فرض هشدارها را فقط نشان می‌دهد.
3. صفحه `https://<دامنه>/login` را باز کنید و با مدیر وارد شوید.
4. اگر درگاه پرداخت یا اشتراک می‌خواهید، [BILLING.md](BILLING.md) را ببینید (`SCHOOL_BILLING_MODE`).
