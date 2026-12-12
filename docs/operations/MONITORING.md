# پایش (Monitoring)

این سند می‌گوید سامانه چه چیزهایی از خودش گزارش می‌دهد، هشدارها کجا می‌روند و هر هشدار به چه معناست. برای کار عملی هنگام هر هشدار به [INCIDENT_RUNBOOK.md](INCIDENT_RUNBOOK.md) بروید.

## اجزا

| جزء | کجا | چه می‌کند |
| --- | --- | --- |
| `/metrics` در API | پشت توکن `SCHOOL_METRICS_TOKEN` (Bearer)؛ بدون توکن 404 | متریک‌های Prometheus. مسیرها با الگوی route ثبت می‌شوند، نه مسیر واقعی؛ پس شناسه‌ها و توکن‌های امضاشده فایل وارد متریک نمی‌شوند. |
| Prometheus | profile `monitoring`، فقط `127.0.0.1:${PROMETHEUS_PORT:-9090}` | هر ۱۵ ثانیه API را می‌خواند، قواعد `deploy/monitoring/alerts.yml` را ارزیابی می‌کند. |
| Alertmanager | profile `monitoring`، فقط `127.0.0.1:${ALERTMANAGER_PORT:-9093}` | هشدارها را گروه‌بندی و ارسال می‌کند (`deploy/monitoring/alertmanager.yml`). |
| Grafana | profile `monitoring`، فقط `127.0.0.1:${GRAFANA_PORT:-3001}` | داشبورد عملیاتی «School AI Platform: overview» به‌صورت خودکار provision می‌شود. |
| لاگ JSON | stdout هر کانتینر (driver `json-file`، حداکثر ۲۰MB×۵) | هر خط یک شیء JSON با `correlation_id`. |
| Health | `/api/v1/platform/health/live`، `/ready`، `/media` | جدول در [DEPLOYMENT.md](DEPLOYMENT.md). |

اجرا:

```sh
$COMPOSE --profile monitoring up -d --no-build
ssh -L 3001:127.0.0.1:3001 -L 9090:127.0.0.1:9090 server   # از رایانه خودتان
```

هیچ‌کدام از این سه سرویس نباید پورت عمومی داشته باشد؛ `scripts/prod-smoke.sh` این را بررسی می‌کند.

## متریک‌ها

| متریک | نوع | معنا |
| --- | --- | --- |
| `school_http_requests_total{method,route,status}` | Counter | تعداد درخواست‌ها |
| `school_http_request_duration_seconds{method,route}` | Histogram | زمان پاسخ |
| `school_queue_metrics_up` | Gauge | ۱ اگر API توانست صف را از دیتابیس بخواند |
| `school_jobs_queued`، `school_jobs_running` | Gauge | کارهای پس‌زمینه در صف و در حال اجرا |
| `school_jobs_failed_1h` | Gauge | کارهایی که در یک ساعت گذشته برای همیشه شکست خوردند |
| `school_jobs_oldest_due_seconds` | Gauge | انتظار قدیمی‌ترین کار سررسیده |
| `school_deliveries_pending`، `school_deliveries_failed_1h` | Gauge | ارسال‌های اعلان |

با چند پروسه API (`SCHOOL_API_WORKERS`)، متریک‌ها از همه پروسه‌ها جمع می‌شوند (حالت multiprocess در prometheus-client).

## هشدارها

| هشدار | شرط | شدت | Runbook |
| --- | --- | --- | --- |
| `SchoolApiDown` | API دو دقیقه پاسخ scrape نداده | critical | [api-down](INCIDENT_RUNBOOK.md#api-down) |
| `SchoolApiHighErrorRate` | بیش از ۵٪ پاسخ‌ها ۵xx، پنج دقیقه | critical | [errors](INCIDENT_RUNBOOK.md#errors) |
| `SchoolApiSlow` | p95 بیش از ۲ ثانیه، ده دقیقه (بدون مسیرهای AI) | warning | [slow](INCIDENT_RUNBOOK.md#slow) |
| `SchoolQueueMetricsUnavailable` | API صف را نمی‌خواند | critical | [database](INCIDENT_RUNBOOK.md#database) |
| `SchoolJobsBacklog` | کار سررسیده بیش از ۱۰ دقیقه منتظر | warning | [worker](INCIDENT_RUNBOOK.md#worker) |
| `SchoolJobsFailing` | بیش از ۱۰ کار شکست‌خورده در ساعت | warning | [worker](INCIDENT_RUNBOOK.md#worker) |
| `SchoolDeliveriesFailing` | بیش از ۲۰ ارسال ناموفق در ساعت | warning | [notifications](INCIDENT_RUNBOOK.md#notifications) |

آستانه‌ها از تست بار فاز ۱۳ روی یک سرور کوچک آمده‌اند ([PERFORMANCE.md](PERFORMANCE.md))؛ با ترافیک خودتان تنظیم کنید. `deploy/monitoring/alerts.test.yml` هر قاعده را با `promtool test rules` در CI آزمایش می‌کند.

`SchoolApiDown` دو هشدار خطا و کندی را مهار می‌کند (inhibit) تا در یک قطعی سه پیام نگیرید.

### گیرنده هشدار

فایل پیش‌فرض `alertmanager.yml` گیرنده‌ای ندارد: هشدارها در رابط Alertmanager دیده می‌شوند ولی جایی فرستاده نمی‌شوند. برای ارسال:

1. یک کپی بیرون از مخزن بسازید، مثلاً `/etc/school/alertmanager.yml`.
2. در گیرنده `operators` یکی از نمونه‌های توضیح‌داده‌شده (ایمیل یا webhook) را باز کنید. رمز SMTP یا آدرس webhook را در فایل جدا بگذارید و با گزینه‌های `*_file` بخوانید؛ هرگز در مخزن نگذارید.
3. در `.env.production` بنویسید `ALERTMANAGER_CONFIG=/etc/school/alertmanager.yml` و profile را دوباره بالا بیاورید.
4. بررسی: `docker run --rm -v /etc/school:/c prom/alertmanager:v0.35.1 amtool check-config /c/alertmanager.yml`.

## ردیابی یک درخواست (Tracing)

- هر درخواست یک `X-Correlation-Id` می‌گیرد (اگر کلاینت یا proxy بفرستد همان، وگرنه یک شناسه تازه) و در پاسخ برمی‌گردد.
- همه خط‌های لاگ آن درخواست همین شناسه را دارند.
- کار پس‌زمینه‌ای که درخواست در صف گذاشته (`background_jobs.correlation_id`) با همان شناسه اجرا می‌شود؛ پس یک import یا ارسال گروهی را از درخواست تا پایان کار در لاگ worker دنبال می‌کنید:

  ```sh
  $COMPOSE logs api worker | grep '"correlation_id": "<id>"'
  ```

- کارهای زمان‌بندی‌شده (sweepها، حذف ضبط‌ها) شناسه جدید می‌گیرند.

محدودیت صادقانه: span توزیع‌شده (OpenTelemetry) و ابزار جمع‌آوری خطا (مثل Sentry) اضافه نشده‌اند. خطاها با traceback کامل و correlation id در لاگ JSON ثبت می‌شوند و نرخ آن‌ها با `SchoolApiHighErrorRate` هشدار می‌دهد. اگر سازمان شما پشته لاگ (Loki، ELK) دارد، stdout کانتینرها را به آن بفرستید.

## چه چیزی در لاگ نیست

- مسیر واقعی درخواست (که توکن امضاشده فایل دارد) ثبت نمی‌شود؛ فقط الگوی route.
- بدنه درخواست و پاسخ، رمز، توکن، پاسخ آزمون، پیام چت و محتوای گفتگو با دستیار هوشمند ثبت نمی‌شوند.
- لاگ دسترسی uvicorn خاموش است و برنامه لاگ دسترسی خودش را می‌نویسد.

## داشبورد

داشبورد «School AI Platform: overview» (`deploy/monitoring/grafana/dashboards/school-overview.json`) این پنل‌ها را دارد: وضعیت API، خوانایی صف، قدیمی‌ترین کار، ارسال‌های ناموفق، درخواست بر ثانیه به تفکیک status، نسبت خطای سرور، p50/p95/p99، کندترین مسیرها، کارهای پس‌زمینه و ارسال‌های اعلان. داشبورد فقط‌خواندنی provision می‌شود؛ برای تغییر، فایل JSON را در مخزن ویرایش کنید.
