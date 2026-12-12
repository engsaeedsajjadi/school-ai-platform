# ADR-0025: اجرای Production روی یک میزبان با Docker Compose، پایش Prometheus و استقرار با پشتیبان و بازگشت دستی

- وضعیت: Accepted
- تاریخ: 2026-12-12
- فاز: 13 — Production Hardening

## زمینه
دستور فاز 13 می‌خواهد سامانه امن، پایدار، قابل پایش و قابل استقرار باشد: بررسی امنیت، index و query، pool اتصال، backup و restore، آزمون بار، لاگ ساختاریافته، metric، tracing، هشدار، داشبورد، image production، CI/CD، rollback و در صورت امکان استقرار بدون وقفه.

محدودیت‌ها:
1. مشتری اول یک مدرسه یا یک مجموعه کوچک است و اغلب یک سرور دارد؛ تیم عملیات جدا ندارد.
2. سرویس پولی بیرونی نباید شرط کار باشد (دستور، بخش ۱۵) و برخی سرویس‌های ابری در ایران در دسترس نیستند.
3. پشته موجود: FastAPI، PostgreSQL 18 با RLS، Valkey، SeaweedFS، صف کار در PostgreSQL (ADR-0012)، لاگ JSON با `correlation_id` (ADR-0008).

## گزینه‌ها
1. **Kubernetes با Helm، OpenTelemetry Collector، Sentry و استقرار rolling**: برای یک سرور سنگین است، نگه‌داری آن تخصص می‌خواهد و Sentry یا سرویس ابری ردیابی وابستگی بیرونی می‌سازد. رد شد برای این نسخه.
2. **Docker Compose روی یک میزبان، Prometheus، Alertmanager و Grafana محلی، اسکریپت استقرار با پشتیبان و بازگشت** (انتخاب شد).

## تصمیم
### اجرا و ظرفیت
- `school-api serve` چند پردازه uvicorn بالا می‌آورد (`SCHOOL_API_WORKERS`، حدود یکی برای هر هسته). metricهای هر پردازه در حالت multiprocess کتابخانه `prometheus_client` در یک پوشه مشترک جمع می‌شوند.
- هر پردازه pool محدود دارد (`SCHOOL_DB_POOL_SIZE` و `SCHOOL_DB_MAX_OVERFLOW`) و هر دستور SQL سقف زمان دارد (`SCHOOL_DB_STATEMENT_TIMEOUT_MS`).
- **کنترل پذیرش**: هر پردازه حداکثر `SCHOOL_API_MAX_IN_FLIGHT` درخواست را هم‌زمان انجام می‌دهد (پیش‌فرض اندازه pool). درخواست اضافه تا `SCHOOL_API_ADMISSION_WAIT_SECONDS` صبر می‌کند و بعد `503 service_busy` با `Retry-After` می‌گیرد. در آزمون فشار، خطا از ۴٫۲۴٪ به ۰٫۲۵٪ رسید ([PERFORMANCE.md](../../operations/PERFORMANCE.md)). جایگزین، صف نامحدود در uvicorn، همه کاربران را هم‌زمان کند می‌کرد.
- **محدودیت نرخ کلی** API در Valkey، برای هر token یا هر IP، علاوه بر محدودیت‌های هر قابلیت. سلامت، `/metrics` و webhookهای امضاشده مستثنا هستند.
- index برای هر foreign key (migration `0018`، با `CONCURRENTLY`) و تستی که FK بی‌index را رد می‌کند.

### پایش
- `/metrics` پشت توکن `SCHOOL_METRICS_TOKEN` (بدون آن 404؛ وب فقط `/api` را به API می‌رساند، پس از بیرون هم در دسترس نیست): درخواست‌ها بر پایه الگوی مسیر (نه نشانی کامل، تا شناسه‌ها برچسب نشوند)، تأخیر، صف کار، تحویل اعلان، heartbeat worker.
- هفت قاعده هشدار در `deploy/monitoring/alerts.yml` با آزمون `promtool`؛ Alertmanager با گیرنده‌ای که اپراتور تنظیم می‌کند؛ Grafana با datasource و داشبورد provision‌شده، رمز مدیر از Docker secret.
- ردیابی: `correlation_id` از درخواست به کار پس‌زمینه (migration `0019`) و در همه لاگ‌های آن کار. OpenTelemetry و ردیاب خطا اضافه نشدند؛ با همان شناسه در لاگ JSON و هشدار نرخ ۵xx جایگزین شدند. اگر مشتری سرویس ردیابی داشته باشد، افزودن exporter بعداً بدون تغییر قرارداد ممکن است.
- لاگ متن پیام، پاسخ، نمره، token یا ایمیل را ثبت نمی‌کند.

### استقرار
- `docker-compose.prod.yml` روی compose پایه: فقط Caddy (TLS، HSTS) پورت باز می‌کند؛ کانتینرها read-only، بدون capability و با `no-new-privileges`؛ secretها از فایل یا env.
- `scripts/deploy.sh`: ثبت imageهای در حال اجرا، پشتیبان پیش از استقرار، اجرای `migrate` پیش از API و worker، انتظار برای سلامت با `scripts/verify-stack.sh`. `scripts/rollback.sh` imageهای قبلی را بدون downgrade پایگاه داده بالا می‌آورد. این تنها به این دلیل امن است که هر migration در یک انتشار فقط اضافه کند ([DEPLOYMENT.md](../../operations/DEPLOYMENT.md)).
- بازگشت خودکار نیست؛ تصمیمش با اپراتور است، چون بازگشت پس از نوشتن داده تازه نیاز به قضاوت دارد.
- استقرار بدون وقفه پیاده نشد: روی یک میزبان، API در زمان جایگزینی چند ثانیه در دسترس نیست. برای آن دو نمونه پشت edge و migrationهای فقط-افزودنی لازم است؛ قاعده دوم از همین فاز رعایت می‌شود.
- `scripts/prod-smoke.sh` در job `production` در CI همه این‌ها را روی stack کامل اجرا می‌کند: سلامت، پورت‌ها، سرآیندها، ورود، metric و هشدار، Grafana، پشتیبان و بازگردانی، استقرار و بازگشت.
- worker هر ۶ ساعت ضبط‌های گذشته از مهلت را با قفل advisory (یک worker در هر لحظه) حذف می‌کند.

## پیامدها
- یک سرور با Docker کافی است و هیچ سرویس پولی لازم نیست.
- ظرفیت با تعداد هسته و اندازه pool بالا می‌رود؛ برای بیش از یک میزبان باید Valkey و PostgreSQL جدا شوند و edge بار را پخش کند (خارج از این نسخه).
- بدون ردیاب خطا، اپراتور باید لاگ‌ها را با شناسه پیگیری جست‌وجو کند ([INCIDENT_RUNBOOK.md](../../operations/INCIDENT_RUNBOOK.md)).
