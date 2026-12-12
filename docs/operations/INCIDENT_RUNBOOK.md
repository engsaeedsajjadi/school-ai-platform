# راهنمای پاسخ به حادثه (Incident Runbook)

هر بخش با یک هشدار از [MONITORING.md](MONITORING.md) جور است. در همه دستورها:

```sh
export COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file .env.production"
```

## اصول کلی

1. **اول اثر را کم کنید، بعد علت را پیدا کنید.** اگر استقرار تازه‌ای انجام شده و مشکل بعد از آن شروع شده، اول `scripts/rollback.sh --yes` ([DEPLOYMENT.md](DEPLOYMENT.md)).
2. قبل از هر کار مخرب (پاک‌کردن volume، restore) یک backup بگیرید: `scripts/backup.sh backups/incident-$(date -u +%Y%m%dT%H%M%SZ)`.
3. هر حادثه را با زمان شروع، اثر، کارهای انجام‌شده و correlation id نمونه‌ها یادداشت کنید.
4. داده دانش‌آموز را در کانال گفتگوی حادثه نگذارید؛ correlation id و route کافی است.
5. اگر نشت داده یا دسترسی غیرمجاز محتمل است، بخش [security](#security) را دنبال کنید، نه فقط بخش فنی.

وضعیت کلی در یک نگاه:

```sh
$COMPOSE ps
scripts/verify-stack.sh
$COMPOSE logs --since 15m api worker | grep '"level": "ERROR"' | tail -20
```

<a id="api-down"></a>
## API پاسخ نمی‌دهد (`SchoolApiDown`)

1. `$COMPOSE ps api` — کانتینر بالاست؟ health آن چیست؟
2. اگر در حال restart است: `$COMPOSE logs --tail 100 api`. علت‌های رایج:
   - خطای تنظیمات هنگام شروع (متغیر الزامی، secret کوتاه): پیام صریح در لاگ. [ENVIRONMENT.md](ENVIRONMENT.md) را ببینید.
   - مایگریشن ناموفق: `$COMPOSE logs migrate`. API بدون مایگریشن موفق بالا نمی‌آید.
   - دیتابیس در دسترس نیست: بخش [database](#database).
3. اگر کانتینر بالاست ولی Prometheus آن را نمی‌خواند: توکن متریک (`SCHOOL_METRICS_TOKEN`) در API و secret مربوط به Prometheus یکی است؟ `curl` از داخل شبکه:
   `$COMPOSE exec -T prometheus wget -qO- --header "Authorization: Bearer $(cat ...)" http://api:8000/metrics | head`
4. از بیرون: `curl -sk https://<دامنه>/api/v1/platform/health/live`. اگر این جواب می‌دهد ولی سایت باز نمی‌شود، edge (Caddy) را ببینید: `$COMPOSE logs edge`.
5. بعد از رفع، `scripts/verify-stack.sh`.

<a id="errors"></a>
## نرخ بالای خطای سرور (`SchoolApiHighErrorRate`)

1. کدام مسیر؟ در Grafana پنل «Slowest routes» یا در Prometheus:
   `topk(5, sum by (route) (rate(school_http_requests_total{status=~"5.."}[5m])))`
2. نمونه خطا با traceback: `$COMPOSE logs --since 10m api | grep '"level": "ERROR"' | tail -5`. هر خط correlation id دارد؛ همه لاگ‌های آن درخواست را با آن پیدا کنید.
3. 503 با کد `service_busy` یعنی کنترل پذیرش (admission control) درخواست‌ها را برگردانده، نه خرابی: بخش [slow](#slow).
4. اگر فقط یک سرویس خارجی (LiveKit، SMTP، ارائه‌دهنده AI، درگاه پرداخت) مشکل دارد، خطا باید محدود به همان مسیرها باشد. وضعیت: `/api/v1/platform/health/media` برای LiveKit، صفحه Providerها در پنل Super Admin.
5. اگر با استقرار شروع شده: rollback.

<a id="slow"></a>
## کندی (`SchoolApiSlow`)

1. همه مسیرها کندند یا یکی؟ پنل «Latency» و «Slowest routes».
2. همه مسیرها: فشار دیتابیس یا CPU.
   - `docker stats --no-stream`
   - کوئری‌های طولانی:
     ```sh
     $COMPOSE exec -T postgres psql -U school -d school -c \
       "SELECT pid, now()-query_start AS age, state, left(query,80) FROM pg_stat_activity WHERE state <> 'idle' ORDER BY age DESC LIMIT 10;"
     ```
   - هر کوئری برنامه با `SCHOOL_DB_STATEMENT_TIMEOUT_MS` قطع می‌شود؛ پس یک کوئری گیرکرده بیشتر از آن نمی‌ماند.
3. یک مسیر: کوئری‌های آن را با [PERFORMANCE.md](PERFORMANCE.md) مقایسه کنید (`EXPLAIN ANALYZE`).
4. اگر ظرفیت کم است: `SCHOOL_API_WORKERS` را بالا ببرید (و `max_connections` دیتابیس را متناسب با `workers × pool`)، سپس `scripts/deploy.sh` با همان imageها.

<a id="database"></a>
## دیتابیس در دسترس نیست (`SchoolQueueMetricsUnavailable`)

1. `$COMPOSE ps postgres` و `$COMPOSE logs --tail 100 postgres`.
2. دیسک پر؟ `df -h` و `docker system df`. اگر پر است، لاگ‌ها و backupهای قدیمی را جابه‌جا کنید (هرگز volume دیتابیس را پاک نکنید).
3. اتصال‌ها تمام شده؟
   ```sh
   $COMPOSE exec -T postgres psql -U school -d school -c "SELECT count(*), state FROM pg_stat_activity GROUP BY state;"
   ```
4. `/health/ready` در این حالت 503 می‌دهد و edge ترافیک را همچنان به API می‌فرستد؛ API درخواست‌ها را با 503 رد می‌کند تا دیتابیس برگردد.
5. اگر داده آسیب دیده: [BACKUP_RESTORE.md](BACKUP_RESTORE.md). Restore کل داده‌های بعد از آخرین backup را از بین می‌برد؛ این تصمیم را با مسئول سرویس بگیرید.

<a id="worker"></a>
## صف کارهای پس‌زمینه (`SchoolJobsBacklog`، `SchoolJobsFailing`)

1. worker بالاست؟ `$COMPOSE ps worker` (health آن با heartbeat کار می‌کند؛ unhealthy یعنی ۵ دقیقه به دیتابیس نرسیده).
2. `$COMPOSE logs --since 30m worker | grep -E '"level": "(ERROR|WARNING)"' | tail -20`
3. کدام نوع کار شکست می‌خورد؟
   ```sh
   $COMPOSE exec -T postgres psql -U school -d school -c \
     "SELECT kind, status, count(*), max(left(last_error,60)) FROM background_jobs WHERE created_at > now() - interval '1 hour' GROUP BY 1,2 ORDER BY 3 DESC;"
   ```
4. شکست‌های ارائه‌دهنده AI (سهمیه، کلید نامعتبر) فقط کارهای AI را می‌خوابانند؛ کلید را در Secret Manager درست کنید و worker را restart کنید: `$COMPOSE restart worker`.
5. worker چندگانه امن است: sweepها و حذف ضبط‌ها با قفل advisory فقط یک‌جا اجرا می‌شوند.

<a id="notifications"></a>
## ارسال اعلان‌ها شکست می‌خورد (`SchoolDeliveriesFailing`)

1. کدام کانال؟
   ```sh
   $COMPOSE exec -T postgres psql -U school -d school -c \
     "SELECT channel, provider, error_code, count(*) FROM notification_deliveries WHERE status='failed' AND updated_at > now() - interval '1 hour' GROUP BY 1,2,3 ORDER BY 4 DESC;"
   ```
2. ایمیل: تنظیمات SMTP ([NOTIFICATIONS.md](NOTIFICATIONS.md)). پیامک: اعتبار و کلید Provider. Push: کلیدهای VAPID یا حساب سرویس FCM.
3. ارسال‌ها با backoff دوباره تلاش می‌شوند؛ بعد از رفع، نیازی به ارسال دستی نیست تا وقتی سقف تلاش نرسیده.

<a id="security"></a>
## حادثه امنیتی

نشانه‌ها: ورودهای مشکوک، دسترسی میان Tenantها، نشت secret.

1. **secret نشت کرده:** فوراً آن را در منبع (Secret Manager، Provider) باطل و جایگزین کنید، سپس `scripts/deploy.sh` با همان imageها تا مقدار جدید خوانده شود. `SCHOOL_JWT_SECRET` جدید همه نشست‌ها را باطل می‌کند. کلید رمزنگاری داده (`SCHOOL_DATA_ENCRYPTION_KEY`) را بدون برنامه چرخش عوض نکنید: داده‌های رمزشده قبلی دیگر خوانده نمی‌شوند ([SECURITY.md](SECURITY.md)).
2. **حساب مشکوک:** عضویت او را در پنل مدیر مدرسه تعلیق کنید؛ دسترسی به آن مدرسه از درخواست بعدی قطع می‌شود. اگر کل حساب باید بسته شود (رابطی برای این کار نیست): `UPDATE users SET is_active = false WHERE email = '...';` روی دیتابیس؛ توکن‌های موجود او از همان درخواست بعدی رد می‌شوند.
3. **شواهد:** audit log را برای بازه حادثه صادر کنید (پنل مدیر یا `audit_events`)؛ قبل از هر تغییر بزرگ backup بگیرید تا شواهد بماند.
4. **اطلاع‌رسانی:** اگر داده شخصی دانش‌آموز یا والد افشا شده، طبق قانون و قرارداد با مدرسه، مدرسه و در صورت لزوم مرجع ناظر را مطلع کنید. این تصمیم با مسئول حقوقی است.

## پس از حادثه

- علت ریشه‌ای، زمان‌ها و کارهای پیشگیرانه را بنویسید.
- اگر هشدار دیر یا زود بود، آستانه را در `alerts.yml` و تست آن در `alerts.test.yml` تغییر دهید.
- اگر این راهنما کم بود، همین فایل را به‌روز کنید.
