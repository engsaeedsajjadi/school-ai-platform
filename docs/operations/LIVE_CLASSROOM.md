# کلاس زنده — راه‌اندازی و بهره‌برداری (فاز 7، ADR-0019)

API این سامانه **control plane** است (مجوز، زمان‌بندی، شرکت‌کنندگان، token، حضور، رضایت، ضبط، audit) و LiveKit فقط **media plane** است (صدا، تصویر، اشتراک صفحه و انتقال رویداد). مرورگر هیچ‌وقت token نمی‌سازد و کلید LiveKit را نمی‌بیند.

```
مرورگر ──(HTTPS، کوکی نشست)──▶ API ──(Server API، امضا با API secret)──▶ LiveKit
   │                             ▲                                          │
   └──(WebRTC با token کوتاه‌عمر)─┼──────────────────────────────────────────┘
                                 └──(webhook امضاشده: join، leave، egress)───┘
LiveKit Egress ──(MP4)──▶ object storage (SeaweedFS / S3)
```

## متغیرهای محیطی

همه از environment یا secret manager خوانده می‌شوند؛ هیچ مقداری در repository نیست. هر کدام با پیشوند `SCHOOL_` هم خوانده می‌شود (مثلاً `SCHOOL_LIVEKIT_URL`).

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `LIVEKIT_URL` | — | آدرس Server API: `https://…` یا `wss://…` (LiveKit Cloud یا self-hosted). |
| `LIVEKIT_PUBLIC_URL` | همان `LIVEKIT_URL` | آدرسی که مرورگر و اپ به آن وصل می‌شوند، وقتی API از شبکه خصوصی به LiveKit می‌رسد. |
| `LIVEKIT_API_KEY` | — | **secret**. هر دو کلید با هم یا هیچ‌کدام (در غیر این صورت API بالا نمی‌آید). |
| `LIVEKIT_API_SECRET` | — | **secret**؛ در production حداقل ۳۲ نویسه (بررسی در شروع API). |
| `LIVEKIT_TOKEN_TTL` | `600` | عمر token ورود به ثانیه (۶۰ تا ۳۶۰۰). token فقط برای ورود است؛ اتصال دوباره token تازه از API می‌گیرد. |
| `SCHOOL_LIVEKIT_REQUEST_TIMEOUT_SECONDS` | `5` | سقف زمان هر فراخوانی Server API. |
| `SCHOOL_LIVEKIT_MAX_RETRIES` | `2` | تلاش دوباره فقط برای خطاهای گذرا (شبکه، 5xx)؛ خطای 4xx دوباره تلاش نمی‌شود. |
| `SCHOOL_LIVEKIT_WEBHOOK_MAX_BODY_BYTES` | `65536` | سقف بدنه webhook. |
| `SCHOOL_LIVE_JOIN_EARLY_MINUTES` | `15` | معلم و کادر تا این مدت پیش از شروع می‌توانند وارد شوند؛ دانش‌آموز تا شروع کلاس منتظر می‌ماند. |
| `SCHOOL_LIVE_CHAT_MAX_PER_MINUTE` | `20` | سقف پیام هر نفر در دقیقه. |
| `SCHOOL_LIVE_FILE_MAX_MB` | `25` | سقف اندازه هر فایل کلاس (REM-008). |
| `SCHOOL_LIVE_MAX_FILES` | `50` | سقف تعداد فایل هر جلسه. |
| `SCHOOL_LIVE_GUEST_REQUESTS_PER_HOUR` | `20` | سقف درخواست ورود مهمان از هر IP در ساعت. |
| `SCHOOL_LIVE_RECORDING_ENABLED` | `false` | ضبط در کل سامانه. بدون آن هیچ ضبطی شروع نمی‌شود. |
| `SCHOOL_LIVE_RECORDING_RETENTION_DAYS` | `90` | مدت نگهداری هر فایل ضبط (۱ تا ۳۶۵۰ روز). |

بدون `LIVEKIT_URL` و کلیدها، برنامه‌ریزی کلاس کار می‌کند ولی ورود به کلاس `503 live_unavailable` می‌دهد و صفحه کلاس همین را به کاربر می‌گوید.

### تنظیم secret
- **Kubernetes**: یک Secret با `LIVEKIT_API_KEY` و `LIVEKIT_API_SECRET` بسازید و با `envFrom.secretRef` به Deployment API و worker بدهید.
- **Docker Compose**: یک فایل env بیرون از repository (مثلاً `/etc/school/livekit.env` با `chmod 600`) و `env_file:` در سرویس `api`.
- **LiveKit Cloud**: کلید را در Settings → Keys پروژه بسازید؛ secret فقط یک بار نمایش داده می‌شود.
- **self-hosted**: کلید را خودتان بسازید (`livekit-server generate-keys`) و همان را در `keys:` پیکربندی سرور و در secret سامانه بگذارید.
- هرگز secret را در log، issue، گفتگو یا `.env` داخل repository نگذارید. gitleaks در CI کل تاریخچه را بررسی می‌کند.

### چرخش کلید (rotation)
1. کلید جدید را در LiveKit اضافه کنید (هر دو کلید هم‌زمان معتبرند).
2. secret سامانه را به کلید جدید عوض و API را restart کنید. tokenهای صادرشده حداکثر تا `LIVEKIT_TOKEN_TTL` اعتبار دارند و اتصال‌های جاری قطع نمی‌شوند.
3. webhook را با کلید جدید امضا کنید (`webhook.api_key` در self-hosted؛ در Cloud خودکار).
4. پس از گذشت TTL، کلید قدیمی را حذف کنید.

## پیام خصوصی، فایل و مهمان (REM-008)

- **تنظیمات هر کلاس** (پنل «تنظیمات کلاس» برای معلم): گفتگوی عمومی، پیام خصوصی دانش‌آموز به معلم (پیش‌فرض روشن)، اشتراک فایل توسط دانش‌آموز (پیش‌فرض خاموش)، ورود مهمان (پیش‌فرض خاموش).
- **پیام خصوصی** همیشه با کادر کلاس است؛ معلمان کلاس و مسئول حفاظت مدرسه آن را می‌بینند و این در پنل نوشته شده است. هر پیام را می‌توان به مسئول حفاظت گزارش داد (ماژول safeguarding).
- **مهمان**: معلم ورود مهمان را روشن می‌کند، در پنل «مهمان‌ها» لینک دعوت با برچسب، تعداد استفاده و مدت اعتبار می‌سازد و لینک را (که فقط یک بار نمایش داده می‌شود) می‌فرستد. مهمان در `/live-guest` نام می‌نویسد و منتظر می‌ماند؛ معلم می‌پذیرد (با یا بدون دوربین)، رد یا خارج می‌کند. بستن ورود مهمان یا پایان کلاس همه مهمان‌ها را بیرون و لینک‌ها را باطل می‌کند.
- لینک دعوت را مثل رمز نگه دارید: هر کس آن را داشته باشد می‌تواند درخواست ورود بدهد، ولی بدون پذیرش معلم وارد نمی‌شود.

## webhook
- آدرس: `POST https://<دامنه>/api/v1/live/webhooks/livekit`. در self-hosted در `webhook.urls` و در Cloud در Settings → Webhooks.
- `webhook.api_key` باید همان `LIVEKIT_API_KEY` باشد. API امضای JWT را با SDK رسمی، SHA-256 بدنه، نوع `application/webhook+json` و سقف بدنه را بررسی می‌کند؛ رویداد تکراری (همان `id`) یک بار پردازش می‌شود.
- webhook رد شده در audit با `live.webhook_rejected` ثبت می‌شود (بدون بدنه و بدون token).
- **حضور و غیاب فقط از webhook ساخته می‌شود**؛ اگر webhook به API نرسد، حضور ثبت نمی‌شود. در مانیتورینگ، نرخ `live.webhook_rejected` و نبود `live.participant_joined` در کلاس‌های در حال برگزاری را هشدار کنید.

## self-hosted
نمونه حداقلی پیکربندی سرور (همان چیزی که `scripts/ci-start-livekit.sh` برای CI می‌سازد، به‌علاوه TLS):

```yaml
port: 7880
rtc:
  tcp_port: 7881
  port_range_start: 50000
  port_range_end: 60000
  use_external_ip: true
keys:
  <LIVEKIT_API_KEY>: <LIVEKIT_API_SECRET>
room:
  auto_create: false      # فقط API اتاق می‌سازد
webhook:
  api_key: <LIVEKIT_API_KEY>
  urls: ["https://<دامنه>/api/v1/live/webhooks/livekit"]
redis:                    # برای چند سرور و برای Egress لازم است
  address: <valkey>:6379
```

- TLS برای signal (`wss://`) با reverse proxy یا load balancer؛ مرورگرها بدون HTTPS به دوربین و میکروفون دسترسی نمی‌دهند.
- پورت‌های UDP رسانه و TCP 7881 باید از اینترنت باز باشند؛ برای شبکه‌هایی که UDP را می‌بندند TURN (درون LiveKit) را فعال کنید.
- `room.auto_create: false` مهم است: هیچ کاربری با token دست‌ساز نمی‌تواند اتاقی بسازد.

## ضبط (Egress)
ضبط فقط وقتی شروع می‌شود که همه این‌ها برقرار باشند (`GET …/recording-readiness` دلیل‌ها را نشان می‌دهد):
`SCHOOL_LIVE_RECORDING_ENABLED=true`، object storage تنظیم شده، LiveKit تنظیم شده، ضبط در خود کلاس مجاز، کلاس در حال برگزاری، رضایت معلم با نسخه جاری متن سیاست، و رضایت `class_recording` یکی از اولیای تأییدشده **هر** دانش‌آموز مدعو.

- LiveKit Egress را کنار سرور (با همان Redis) اجرا کنید. نمونه: `scripts/ci-start-livekit-egress.sh`. هر ضبط اتاق حدود ۳ هسته CPU و ۲ گیگابایت حافظه می‌خواهد (`cpu_cost.room_composite_cpu_cost`).
- Egress فایل MP4 را مستقیم در bucket خصوصی با کلید `live/<tenant>/<school>/<session>/<recording>.mp4` می‌نویسد (بدون نام یا شناسه دانش‌آموز). کلید دسترسی storage همراه هر درخواست ضبط به Egress فرستاده می‌شود، پس در production یک کلید جدا با دسترسی فقط نوشتن روی پیشوند `live/` بدهید.
- **استقرار**: `docker-compose.prod.yml` سرویس LiveKit و Egress ندارد و Valkey و object storage آن فقط در شبکه داخلی `backend` هستند. Egress باید هم به Redis سرور LiveKit و هم به `SCHOOL_STORAGE_ENDPOINT_URL` برسد: یا آن را روی همان میزبان به شبکه `backend` (و یک شبکه با دسترسی به LiveKit) وصل کنید، یا از S3 بیرونی استفاده کنید. پیش از روشن کردن ضبط، یک ضبط آزمایشی کامل بگیرید و پخش کنید.
- پخش فقط با لینک کوتاه‌عمر و فقط برای کادر مجاز (`live.recording_link_issued` در audit).
- برداشتن رضایت معلم، یا ورود دانش‌آموزی که ولی او رضایت نداده یا پس گرفته، ضبط را فوراً متوقف می‌کند. اگر ولی در میانه کلاس رضایت را پس بگیرد، ضبط حداکثر تا نوبت بعدی همگام‌سازی worker متوقف می‌شود.
- **شروع ناموفق**: اگر Egress پیش از شروع ضبط خطا بدهد (معمولاً نخستین ضبط پس از راه‌اندازی سرور، وقتی Chrome درون Egress دیر بالا می‌آید)، ضبط تا دو بار خودکار دوباره شروع می‌شود. شکست سوم نهایی است و معلم می‌تواند دوباره «شروع ضبط» را بزند.
- **همگام‌سازی**: وضعیت ضبط با webhook می‌رسد. worker هر `SCHOOL_LIVE_RECORDING_SYNC_INTERVAL_SECONDS` ثانیه (پیش‌فرض ۶۰) وضعیت ضبط‌های باز را از LiveKit می‌پرسد تا webhook گمشده یا فرمان توقفی که نرسیده، ضبط را باز نگذارد. بدون worker این پشتیبان کار نمی‌کند.
- **قطع اتصال**: قطع و وصل معلم ضبط را تمام نمی‌کند. ولی اگر همه بیش از حدود یک دقیقه از اتاق بیرون باشند، LiveKit اتاق را می‌بندد و فایل ضبط در همان نقطه کامل می‌شود؛ برای ادامه باید ضبط تازه‌ای شروع شود. پایان کلاس هم ضبط را می‌بندد و فایل را ذخیره می‌کند.
- **مهمان‌ها**: رضایت مهمان گرفته نمی‌شود؛ پیش از پذیرش مهمان در کلاسی که ضبط می‌شود، خودتان به او اطلاع دهید.
- **نگهداری**: worker خودش هر `SCHOOL_LIVE_RECORDING_PURGE_INTERVAL_SECONDS` ثانیه (پیش‌فرض ۶ ساعت، اولین بار یک دقیقه پس از شروع) ضبط‌های گذشته از `retain_until` را از storage حذف و رکورد آن‌ها را «deleted» می‌کند (`live.recording_purged` در audit). با چند worker، قفل advisory فقط یکی را در هر لحظه اجرا می‌کند. برای اجرای فوری:

  ```sh
  school-api purge-recordings
  ```

  حذف دستی هم از رابط کادر ممکن است.

## سلامت
- `GET /api/v1/platform/health/media`: `{"status":"ok"}` وقتی Server API پاسخ می‌دهد، `{"status":"not_configured"}` بدون تنظیمات، و 503 وقتی پاسخ نمی‌دهد. عمداً جزو `/ready` نیست تا خرابی LiveKit بقیه سامانه را از دسترس خارج نکند؛ آن را جدا مانیتور کنید.
- Egress: `GET http://<egress>:<health_port>/`.

## مرورگر
- صفحه کلاس (`/t/<tenant>/live/<session>`) تنها صفحه‌ای است که `Permissions-Policy` آن دوربین، میکروفون و اشتراک صفحه را برای خود سایت مجاز می‌کند؛ بقیه صفحات همه را بسته نگه می‌دارند. چون این header مال سند است، پیوندهای ورود به کلاس بارگذاری کامل صفحه انجام می‌دهند (نه جابه‌جایی سمت کاربر).
- اتصال دوباره خودکار: SDK خودش قطع‌های کوتاه را وصل می‌کند؛ اگر اتصال کامل قطع شود، صفحه با فاصله فزاینده (۱ تا ۳۰ ثانیه، تا ۸ بار) token تازه می‌گیرد. اخراج، پایان کلاس و ورود از دستگاه دیگر دوباره تلاش نمی‌شوند.
- وضعیت چت، نظرسنجی، دست بالا، تخته و اتاق‌های گروهی در پایگاه داده است و پس از اتصال دوباره از API خوانده می‌شود؛ پیام‌های data channel فقط «چیزی عوض شد» می‌گویند و از مرورگر دیگر پذیرفته نمی‌شوند.

## اجرای محلی و تست
```sh
# سرور LiveKit با کلید تصادفی (فقط برای توسعه)
export LIVEKIT_API_KEY="dev$(openssl rand -hex 6)" LIVEKIT_API_SECRET="$(openssl rand -hex 32)"
export LIVEKIT_URL=ws://127.0.0.1:7880 LIVEKIT_REDIS_ADDRESS=127.0.0.1:6379
LIVEKIT_WEBHOOK_URL=http://127.0.0.1:8765/api/v1/live/webhooks/livekit sh scripts/ci-start-livekit.sh
sh scripts/ci-start-livekit-egress.sh          # اختیاری: برای تست ضبط
cd apps/api && SCHOOL_TEST_REQUIRE_LIVEKIT=1 uv run pytest tests/test_live_livekit.py
```
برای E2E مرورگر، webhook را به API روی پورت 8000 بدهید و `E2E_LIVEKIT=1` بگذارید (`apps/web/e2e/live.spec.ts`).

## عیب‌یابی
| نشانه | علت محتمل |
|---|---|
| «کلاس زنده فعلاً در دسترس نیست» (`live_unavailable`) | `LIVEKIT_*` تنظیم نشده یا `/health/media` خطا می‌دهد. |
| معلم وصل است ولی فهرست حاضران خالی است | webhook به API نمی‌رسد یا با کلید دیگری امضا شده (`live.webhook_rejected`). |
| «اجازه دسترسی به میکروفون، دوربین یا صفحه داده نشد» | کاربر اجازه نداده، صفحه روی HTTPS نیست، یا proxy جلویی `Permissions-Policy` را بازنویسی کرده است. |
| تصویر وصل نمی‌شود ولی signal وصل است | پورت‌های UDP یا 7881 بسته‌اند؛ TURN را فعال کنید. |
| ضبط «failed» می‌شود | Egress در دسترس نیست، CPU کافی ندارد، یا به storage نمی‌رسد؛ `error` در رکورد ضبط و log خود Egress. |
