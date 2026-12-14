# متغیرهای محیطی

منبع حقیقت `apps/api/src/school_api/core/config.py` است. تست `test_every_setting_is_documented` بررسی می‌کند که هر تنظیم API در این سند آمده باشد.

قواعد کلی:

- همه تنظیمات API با پیشوند `SCHOOL_` خوانده می‌شوند (از محیط یا فایل `.env` در توسعه). چند تنظیم LiveKit نام بی‌پیشوند هم می‌پذیرند (`LIVEKIT_URL`، `LIVEKIT_PUBLIC_URL`، `LIVEKIT_API_KEY`، `LIVEKIT_API_SECRET`، `LIVEKIT_TOKEN_TTL`).
- مقدارهای «secret» فقط از محیط یا Secret Manager خوانده می‌شوند، در هیچ لاگ یا پاسخ API چاپ نمی‌شوند و نباید در Git بنشینند. در compose تولیدی، تنظیمات اختیاری از فایلی خوانده می‌شود که `SCHOOL_APP_ENV_FILE` نام می‌برد (`deploy/env/app.env.example`، با مجوز 600).
- API در `SCHOOL_ENVIRONMENT=production` بدون تنظیمات امن بالا نمی‌آید (ستون «تولید» پایین). این بررسی در خود کد است و با هیچ متغیری خاموش نمی‌شود.

## ۱. Stack و استقرار (docker compose)

این‌ها را compose و اسکریپت‌ها می‌خوانند، نه API.

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `POSTGRES_USER`، `POSTGRES_PASSWORD`، `POSTGRES_DB` | — (الزامی) | مالک پایگاه داده (migrationها با این نقش). secret. هرگز به API داده نمی‌شود. |
| `SCHOOL_APP_DB_USER` | `school_app` | نقش اجرای API و worker: NOSUPERUSER و NOBYPASSRLS؛ `deploy/postgres/init` آن را هنگام ساخت volume می‌سازد. |
| `SCHOOL_APP_DB_PASSWORD` | — (الزامی) | رمز همان نقش. secret. |
| `VALKEY_PASSWORD` | — (الزامی) | رمز Valkey (SEC-14). secret. فقط حرف و رقم و دست‌کم ۳۲ نویسه، چون در `SCHOOL_REDIS_URL` می‌آید: `openssl rand -hex 32`. compose آن را به Valkey (از ورودی استاندارد، نه خط فرمان) و به `SCHOOL_REDIS_URL` همه سرویس‌ها می‌دهد. |
| `POSTGRES_MAX_CONNECTIONS` | `200` | فقط compose تولیدی. بیش از `(SCHOOL_API_WORKERS + 1) × (pool + overflow)` به‌علاوه جا برای migration و پشتیبان (PERFORMANCE.md). |
| `SITE_ADDRESS` | — | نام میزبان عمومی برای گواهی TLS لبه (Caddy). |
| `EDGE_BIND`، `EDGE_HTTP_PORT`، `EDGE_HTTPS_PORT` | `0.0.0.0`، `80`، `443` | جایی که لبه گوش می‌دهد (HTTPS روی TCP و UDP برای HTTP/3). |
| `APP_SUBNET`، `APP_IP_RANGE`، `WEB_IPV4` | `172.31.250.0/24`، `172.31.250.0/25`، `172.31.250.200` | فقط compose تولیدی (SEC-09). شبکه اصلی compose، بخشی از آن که Docker خودکار به کانتینرها می‌دهد، و نشانی ثابت کانتینر web. API فقط از `WEB_IPV4` به `X-Forwarded-For` اعتماد می‌کند. `WEB_IPV4` باید درون `APP_SUBNET` و بیرون `APP_IP_RANGE` باشد؛ اگر این بازه روی میزبان به کار رفته، هر سه را با هم عوض کنید. |
| `SCHOOL_API_IMAGE`، `SCHOOL_WEB_IMAGE` | `school-api:local`، `school-web:local` | imageها؛ rollback یعنی تغییر tag (DEPLOYMENT.md). |
| `SCHOOL_APP_ENV_FILE` | `./deploy/env/app.env` | فایل تنظیمات اختیاری برنامه (LiveKit، AI، SMS، push، درگاه پرداخت). فقط `SCHOOL_*`/`LIVEKIT_*`. |
| `PROMETHEUS_PORT`، `PROMETHEUS_RETENTION` | `9090` روی 127.0.0.1، `30d` | profile `monitoring`. |
| `ALERTMANAGER_PORT`، `ALERTMANAGER_CONFIG` | `9093` روی 127.0.0.1، `./deploy/monitoring/alertmanager.yml` | profile `monitoring`. فایل پیش‌فرض هشدارها را فقط نشان می‌دهد و جایی نمی‌فرستد؛ برای ارسال، یک کپی با گیرنده خودتان بسازید و مسیرش را اینجا بدهید (MONITORING.md). |
| `GRAFANA_PORT`، `GRAFANA_ADMIN_USER`، `GRAFANA_ADMIN_PASSWORD` | `3001` روی 127.0.0.1، `admin`، — | profile `monitoring`. رمز الزامی است (بدون آن Grafana اجرا نمی‌شود)؛ آن را مثل بقیه secretها در `.env.production` بگذارید. |
| `COMPOSE` | `docker compose -f docker-compose.yml -f docker-compose.prod.yml` | فرمان compose که `scripts/backup.sh` و `restore.sh` به کار می‌برند. |

## ۲. وب (Next.js)

| متغیر | زمان | توضیح |
|---|---|---|
| `API_INTERNAL_URL` | build و اجرا | آدرس API از دید سرور وب (`http://api:8000` در compose). |
| `API_PROXY_TIMEOUT_MS` | build | سقف زمان proxy درخواست‌ها به API (پیش‌فرض 150000، برای درخواست‌های AI). |
| `CSP_MEDIA_ORIGINS` | build | originهای LiveKit که Content-Security-Policy اجازه می‌دهد، مثلاً `wss://live.school.example`. |

## ۳. API: هسته

| متغیر | پیش‌فرض | تولید | توضیح |
|---|---|---|---|
| `SCHOOL_ENVIRONMENT` | `development` | `production` | `development`، `test`، `staging` یا `production`. |
| `SCHOOL_APP_VERSION` | `0.1.0` | | در health و متریک‌ها گزارش می‌شود. |
| `SCHOOL_DATABASE_URL` | — (الزامی) | | `postgresql+psycopg://school_app:…@postgres:5432/school`. secret (رمز در آن است). |
| `SCHOOL_REDIS_URL` | — (الزامی) | | Valkey/Redis برای سقف‌های نرخ، cache و قفل‌ها. در production باید رمز داشته باشد (`redis://:<رمز>@valkey:6379/0`) وگرنه برنامه اجرا نمی‌شود. secret. |
| `SCHOOL_DB_POOL_SIZE` | `10` | | اتصال‌های ثابت pool هر پردازه. |
| `SCHOOL_DB_MAX_OVERFLOW` | `10` | | اتصال اضافه در اوج. |
| `SCHOOL_DB_POOL_RECYCLE_SECONDS` | `1800` | | پس از این مدت اتصال تازه می‌شود. |
| `SCHOOL_DB_STATEMENT_TIMEOUT_MS` | `60000` | | سقف زمان هر دستور SQL؛ `0` خاموش. |
| `SCHOOL_API_WORKERS` | `1` (`2` در compose تولیدی) | | تعداد پردازه‌های `school-api serve`؛ یکی برای هر هسته آزاد. |
| `SCHOOL_METRICS_MULTIPROC_DIR` | `/app/run/prometheus` | | جای متریک‌های مشترک وقتی بیش از یک پردازه است؛ در هر شروع خالی می‌شود. |
| `SCHOOL_METRICS_TOKEN` | — | الزامی در compose تولیدی | Bearer token برای `GET /metrics`، حداقل ۳۲ نویسه. در production بدون آن `/metrics` پاسخ 404 می‌دهد. secret. |
| `SCHOOL_WORKER_HEARTBEAT_FILE` | — | | فایلی که worker هر دور لمس می‌کند؛ `school-api worker-health` آن را می‌خواند (healthcheck کانتینر). |
| `SCHOOL_LOG_LEVEL` | `INFO` | | سطح لاگ JSON. |
| `SCHOOL_PUBLIC_WEB_URL` | — | الزامی | نشانی عمومی وب برای پیوندهای ایمیل و اعلان. |

## ۴. احراز هویت و امنیت

| متغیر | پیش‌فرض | تولید | توضیح |
|---|---|---|---|
| `SCHOOL_JWT_SECRET` | — (الزامی) | | کلید امضای access token، حداقل ۳۲ نویسه. secret. |
| `SCHOOL_JWT_ISSUER`، `SCHOOL_JWT_AUDIENCE` | `school-ai-platform`، `school-ai-platform-api` | | |
| `SCHOOL_ACCESS_TOKEN_TTL_SECONDS` | `600` | | عمر access token. |
| `SCHOOL_REFRESH_TOKEN_TTL_SECONDS` | `1209600` | | عمر refresh token (۱۴ روز، چرخشی). |
| `SCHOOL_REFRESH_RACE_GRACE_SECONDS` | `10` | | فرصت دو tab که هم‌زمان refresh می‌کنند. |
| `SCHOOL_REFRESH_COOKIE_NAME` | `sap_refresh` | | کوکی httpOnly refresh. |
| `SCHOOL_COOKIE_SECURE` | `true` | باید `true` | بیرون از development/test اجباری. |
| `SCHOOL_LOGIN_MAX_FAILURES_PER_ACCOUNT`، `SCHOOL_LOGIN_MAX_FAILURES_PER_IP`، `SCHOOL_LOGIN_FAILURE_WINDOW_SECONDS` | `5`، `30`، `900` | | قفل ورود پس از تلاش ناموفق. |
| `SCHOOL_PASSWORD_RESET_ENABLED` | `true` | | بازیابی رمز با پیوند یک‌بارمصرف ایمیل (REM-014). فقط وقتی کار می‌کند که SMTP و `SCHOOL_PUBLIC_WEB_URL` تنظیم باشند؛ وگرنه ۵۰۳ `password_reset_unavailable`. |
| `SCHOOL_PASSWORD_RESET_TTL_MINUTES` | `30` | | عمر پیوند (۵ تا ۱۴۴۰ دقیقه). |
| `SCHOOL_PASSWORD_RESET_PER_ACCOUNT_PER_HOUR`، `SCHOOL_PASSWORD_RESET_PER_IP_PER_HOUR` | `3`، `20` | | سقف درخواست پیوند برای هر نشانی ایمیل و هر IP در ساعت (Valkey). |
| `SCHOOL_DATA_ERASURE_GRACE_DAYS` | `7` | | فاصله درخواست حذف داده یک عضو تا اجرای آن (۰ تا ۹۰ روز؛ D-109). در این فاصله ادمین سازمان می‌تواند آن را لغو کند. |
| `SCHOOL_RETENTION_AI_CONVERSATION_DAYS` | `365` | | گفتگوهای معلم هوشمند پس از این تعداد روز بی‌فعالیت پاک می‌شوند؛ `0` یعنی نگه‌داشتن. |
| `SCHOOL_RETENTION_NOTIFICATION_DAYS` | `180` | | اعلان‌ها و گزارش ارسالشان پس از این تعداد روز پاک می‌شوند؛ `0` نگه‌داشتن. |
| `SCHOOL_RETENTION_AUTH_SESSION_DAYS` | `30` | | نشست‌های بسته یا منقضی پس از این تعداد روز پاک می‌شوند؛ `0` نگه‌داشتن. |
| `SCHOOL_RETENTION_PASSWORD_RESET_DAYS` | `7` | | پیوندهای بازیابی رمزِ استفاده‌شده یا منقضی پس از این تعداد روز پاک می‌شوند؛ `0` نگه‌داشتن. |
| `SCHOOL_RETENTION_PURGE_INTERVAL_SECONDS` | `86400` | | فاصله اجرای خودکار پاک‌سازی در worker؛ `0` خاموش (دستی: `school-api purge-retention`). |
| `SCHOOL_API_RATE_LIMIT_PER_MINUTE` | `1200` | | سقف درخواست هر access token در دقیقه برای کل API؛ `0` خاموش. |
| `SCHOOL_API_RATE_LIMIT_ANONYMOUS_PER_MINUTE` | `300` | | همان برای درخواست بدون token، به ازای هر آدرس. |
| `SCHOOL_API_MAX_BODY_KB` | `2048` | | بیشترین حجم بدنه درخواستی که بارگذاری فایل نیست (JSON و فرم)، به KiB. بزرگ‌تر از آن 413 می‌گیرد. سقف بارگذاری فایل از تنظیم‌های بارگذاری می‌آید. |
| `SCHOOL_API_MAX_IN_FLIGHT` | `0` | | درخواست هم‌زمان هر پردازه؛ `0` یعنی pool + overflow (PERFORMANCE.md). |
| `SCHOOL_API_ADMISSION_WAIT_SECONDS` | `3` | | انتظار برای جا پیش از 503 `service_busy`. |
| `SCHOOL_DATA_ENCRYPTION_KEY` | — | الزامی | کلید AES-256-GCM (۳۲ بایت به base64) برای اسرار ذخیره‌شده: کلید TOTP دومرحله‌ای، رمزهای موقت ورود گروهی، کلید اشتراک push و token دستگاه. secret؛ گم شدنش یعنی از دست رفتن این داده‌ها (BACKUP_RESTORE.md). |
| `SCHOOL_MFA_REQUIRED_FOR_ADMINS` | `false` | باید `true` | ورود دومرحله‌ای برای نقش‌های مدیریتی. |
| `SCHOOL_MFA_CHALLENGE_TTL_SECONDS`، `SCHOOL_MFA_MAX_FAILURES` | `300`، `5` | | |
| `SCHOOL_SUPPORT_GRANT_MAX_HOURS` | `72` | | بیشترین مدت دسترسی پشتیبانی که مدرسه می‌دهد. |
| `SCHOOL_CLIENT_REPORT_MAX_PER_HOUR` | `30` | | سقف گزارش خطای برنامه‌های موبایل و دسکتاپ. |
| `SCHOOL_PUBLIC_FORM_MAX_PER_HOUR` | `10` | | سقف فرم‌های عمومی (درخواست دمو، ثبت‌نام مدرسه) به ازای هر آدرس. |

## ۵. فایل‌ها و محتوا

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `SCHOOL_STORAGE_ENDPOINT_URL` | — | هر API سازگار با S3 (SeaweedFS در compose). |
| `SCHOOL_STORAGE_REGION` | `us-east-1` | |
| `SCHOOL_STORAGE_BUCKET` | — | |
| `SCHOOL_STORAGE_ACCESS_KEY`، `SCHOOL_STORAGE_SECRET_KEY` | — | secret. |
| `SCHOOL_CONTENT_MAX_UPLOAD_MB` | `500` | سقف فایل محتوای درسی. |
| `SCHOOL_FILE_URL_TTL_SECONDS` | `3600` | عمر پیوند امضاشده فایل. |
| `SCHOOL_OFFLINE_TTL_DAYS` | `14` | عمر نسخه آفلاین محتوا در برنامه‌ها. |
| `SCHOOL_ASSIGNMENT_MAX_UPLOAD_MB`، `SCHOOL_ASSIGNMENT_MAX_FILES` | `25`، `10` | فایل‌های ارسال تکلیف. |
| `SCHOOL_EXAM_GRACE_SECONDS` | `30` | فرصت پس از پایان زمان آزمون برای رسیدن آخرین پاسخ. |

## ۶. کلاس زنده (LIVE_CLASSROOM.md)

| متغیر | پیش‌فرض | تولید | توضیح |
|---|---|---|---|
| `SCHOOL_LIVEKIT_URL` | — | | آدرس Server API از دید API. بدون آن کلاس زنده 503 می‌دهد. |
| `SCHOOL_LIVEKIT_PUBLIC_URL` | همان | | آدرس `wss://` که مرورگر وصل می‌شود. |
| `SCHOOL_LIVEKIT_API_KEY`، `SCHOOL_LIVEKIT_API_SECRET` | — | secret حداقل ۳۲ نویسه | هر دو یا هیچ‌کدام. |
| `SCHOOL_LIVEKIT_TOKEN_TTL` | `600` | | عمر token ورود به ثانیه (۶۰ تا ۳۶۰۰). |
| `SCHOOL_LIVEKIT_REQUEST_TIMEOUT_SECONDS`، `SCHOOL_LIVEKIT_MAX_RETRIES` | `5`، `2` | | |
| `SCHOOL_LIVEKIT_WEBHOOK_MAX_BODY_BYTES` | `65536` | | |
| `SCHOOL_LIVE_JOIN_EARLY_MINUTES` | `15` | | چند دقیقه پیش از شروع می‌توان وارد شد. |
| `SCHOOL_LIVE_CHAT_MAX_PER_MINUTE` | `20` | | |
| `SCHOOL_LIVE_FILE_MAX_MB` | `25` | | سقف اندازه هر فایل کلاس زنده (REM-008). |
| `SCHOOL_LIVE_MAX_FILES` | `50` | | سقف تعداد فایل هر جلسه. |
| `SCHOOL_LIVE_GUEST_REQUESTS_PER_HOUR` | `20` | | سقف درخواست ورود مهمان از هر IP در ساعت. |
| `SCHOOL_LIVE_RECORDING_ENABLED` | `false` | | ضبط پیش‌فرض خاموش است و رضایت می‌خواهد. |
| `SCHOOL_LIVE_RECORDING_RETENTION_DAYS` | `90` | | |
| `SCHOOL_LIVE_RECORDING_SYNC_INTERVAL_SECONDS` | `60` | | worker هر این‌قدر ثانیه وضعیت ضبط‌های باز را از LiveKit می‌پرسد تا webhook گمشده ضبطی را باز نگذارد؛ `0` خاموش. |
| `SCHOOL_LIVE_RECORDING_PURGE_INTERVAL_SECONDS` | `21600` | | worker هر این‌قدر ثانیه ضبط‌های گذشته از مهلت نگهداری را حذف می‌کند (اولین بار یک دقیقه پس از شروع)؛ `0` خاموش. |

## ۷. اعلان‌ها (NOTIFICATIONS.md)

| متغیر | پیش‌فرض | تولید | توضیح |
|---|---|---|---|
| `SCHOOL_SMTP_HOST`، `SCHOOL_SMTP_PORT` | —، `587` | الزامی در compose تولیدی | relay ایمیل. |
| `SCHOOL_SMTP_SECURITY` | `starttls` | `none` ممنوع | `starttls`، `ssl` یا `none`. |
| `SCHOOL_SMTP_USERNAME`، `SCHOOL_SMTP_PASSWORD` | — | | رمز secret است. |
| `SCHOOL_SMTP_FROM` | — | الزامی در compose تولیدی | |
| `SCHOOL_SMTP_TIMEOUT_SECONDS` | `10` | | |
| `SCHOOL_SMS_PROVIDER` | — | | `kavenegar` یا خالی. |
| `SCHOOL_SMS_API_KEY`، `SCHOOL_SMS_SENDER` | — | | کلید secret است. |
| `SCHOOL_SMS_TIMEOUT_SECONDS`، `SCHOOL_SMS_API_BASE_URL` | `10`، `https://api.kavenegar.com` | | |
| `SCHOOL_WEBPUSH_VAPID_PRIVATE_KEY`، `SCHOOL_WEBPUSH_SUBJECT` | — | | Web Push؛ کلید secret است. |
| `SCHOOL_WEBPUSH_TIMEOUT_SECONDS`، `SCHOOL_WEBPUSH_TTL_SECONDS` | `10`، `86400` | | |
| `SCHOOL_WEBPUSH_ALLOWED_HOSTS` | سرویس‌های push شناخته‌شده | | فهرست JSON میزبان‌های مجاز endpoint (جلوگیری از SSRF). |
| `SCHOOL_WEBPUSH_ALLOW_INSECURE_ENDPOINTS` | `false` | ممنوع | فقط برای تست. |
| `SCHOOL_FCM_PROJECT_ID`، `SCHOOL_FCM_SERVICE_ACCOUNT_JSON` | — | | push موبایل؛ هر دو یا هیچ‌کدام؛ JSON secret است. |
| `SCHOOL_FCM_ENDPOINT`، `SCHOOL_FCM_TIMEOUT_SECONDS` | `https://fcm.googleapis.com`، `10` | | |
| `SCHOOL_FCM_ALLOW_INSECURE_ENDPOINTS` | `false` | ممنوع | فقط برای تست. |
| `SCHOOL_NOTIFY_MAX_ATTEMPTS` | `5` | | تلاش‌های ارسال پیش از failed. |
| `SCHOOL_NOTIFY_SMS_MAX_PER_USER_PER_DAY`، `SCHOOL_NOTIFY_EMAIL_MAX_PER_USER_PER_HOUR` | `10`، `30` | | |
| `SCHOOL_NOTIFY_BROADCASTS_MAX_PER_HOUR` | `20` | | |
| `SCHOOL_NOTIFY_DUE_SOON_HOURS` | `24` | | یادآوری نزدیک شدن مهلت. |
| `SCHOOL_NOTIFY_SWEEP_INTERVAL_SECONDS` | `600` | | دوره بررسی رویدادهای زمانی. |
| `SCHOOL_NOTIFY_WEEKLY_REPORT_WEEKDAY`، `SCHOOL_NOTIFY_WEEKLY_REPORT_HOUR` | `3`، `18` | | روز و ساعت گزارش هفتگی به وقت مدرسه؛ هفته ایرانی: ۰ شنبه تا ۶ جمعه (۳ یعنی سه‌شنبه). |

## ۸. هوش مصنوعی (AI.md)

برای هر جای `PRIMARY`، `FALLBACK` و `EMBEDDING`:

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `SCHOOL_AI_PRIMARY_KIND`، `SCHOOL_AI_FALLBACK_KIND` | — | `openai` (هر API سازگار)، `anthropic` یا `gemini`. خالی یعنی AI خاموش، مگر کلید Gemini داده شود. |
| `SCHOOL_AI_EMBEDDING_KIND` | — | `openai`، `gemini` یا خالی. |
| `SCHOOL_GEMINI_API_KEY` (یا `GEMINI_API_KEY`) | — | secret؛ کلید Google AI Studio. اگر داده شود و هیچ kind تنظیم نشده باشد، هر سه جایگاه Gemini می‌شوند (D-110). |
| `SCHOOL_GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` | endpoint سازگار با OpenAI. |
| `SCHOOL_GEMINI_CHAT_MODEL`، `SCHOOL_GEMINI_FALLBACK_MODEL`، `SCHOOL_GEMINI_EMBEDDING_MODEL` | `gemini-3.8-flash`، `gemini-3.5-flash-lite`، `gemini-embedding-001` | مدل پیش‌فرض جایگاه‌های Gemini وقتی `SCHOOL_AI_*_MODEL` خالی است. |
| `SCHOOL_AI_PRIMARY_BASE_URL`، `SCHOOL_AI_FALLBACK_BASE_URL`، `SCHOOL_AI_EMBEDDING_BASE_URL` | — | برای `openai` الزامی. |
| `SCHOOL_AI_PRIMARY_API_KEY`، `SCHOOL_AI_FALLBACK_API_KEY`، `SCHOOL_AI_EMBEDDING_API_KEY` | — | secret؛ برای `anthropic` الزامی. |
| `SCHOOL_AI_PRIMARY_MODEL`، `SCHOOL_AI_FALLBACK_MODEL`، `SCHOOL_AI_EMBEDDING_MODEL` | — | با kind الزامی. |
| `SCHOOL_AI_PRIMARY_EXTERNAL`، `SCHOOL_AI_FALLBACK_EXTERNAL`، `SCHOOL_AI_EMBEDDING_EXTERNAL` | `true` | provider بیرون از سازمان است؛ داده شخصی پیش از ارسال حذف می‌شود. |
| `SCHOOL_AI_PRIMARY_PRICE_INPUT_PER_MTOK`، `SCHOOL_AI_PRIMARY_PRICE_OUTPUT_PER_MTOK`، `SCHOOL_AI_FALLBACK_PRICE_INPUT_PER_MTOK`، `SCHOOL_AI_FALLBACK_PRICE_OUTPUT_PER_MTOK`، `SCHOOL_AI_EMBEDDING_PRICE_INPUT_PER_MTOK` | `0` | قیمت هر میلیون token برای حساب هزینه و بودجه. |
| `SCHOOL_AI_TIMEOUT_SECONDS`، `SCHOOL_AI_MAX_OUTPUT_TOKENS` | `60`، `4096` | |
| `SCHOOL_AI_ANTHROPIC_EFFORT`، `SCHOOL_AI_ANTHROPIC_SERVER_FALLBACK` | `medium`، `true` | فقط برای `anthropic`. |
| `SCHOOL_AI_REQUESTS_PER_MINUTE_PER_USER` | `10` | |
| `SCHOOL_AI_CACHE_TTL_SECONDS` | `604800` | |
| `SCHOOL_AI_STREAM_ENABLED` | `true` | پاسخ جریانی دستیار (`POST /ai/tutor/stream`، REM-012)؛ با `false` آن مسیر ۴۰۴ می‌دهد و وب از `POST /ai/tutor` استفاده می‌کند |
| `SCHOOL_AI_BREAKER_FAILURES`، `SCHOOL_AI_BREAKER_COOLDOWN_SECONDS` | `3`، `60` | قطع موقت provider ناسالم و رفتن به fallback. |
| `SCHOOL_AI_CHUNK_CHARS`، `SCHOOL_AI_RETRIEVAL_TOP_K`، `SCHOOL_AI_INDEX_MAX_FILE_MB` | `1200`، `4`، `20` | RAG. |
| `SCHOOL_AI_OCR_KIND` | — | `tesseract` برای خواندن متن تصویر روی همین سرور (REM-007). خالی یعنی خاموش. **آزمایشی**: متن چاپی را می‌خواند، نه دست‌خط؛ کاربر باید متن را پیش از فرستادن بازبینی کند. |
| `SCHOOL_AI_OCR_COMMAND`، `SCHOOL_AI_OCR_LANGUAGES` | `tesseract`، `fas+eng` | فرمان Tesseract و زبان‌ها (بسته‌های `tesseract-ocr-fas` و `tesseract-ocr-eng`). |
| `SCHOOL_AI_STT_KIND` | — | `openai`: سرور سازگار با `/audio/transcriptions` (Whisper محلی مثل Speaches یا whisper.cpp، یا API بیرونی). |
| `SCHOOL_AI_STT_BASE_URL`، `SCHOOL_AI_STT_MODEL`، `SCHOOL_AI_STT_EXTERNAL` | —، —، `true` | آدرس (با `/v1`)، مدل و بیرونی بودن. صدای دانش‌آموز هرگز به موتور بیرونی نمی‌رود. |
| `SCHOOL_AI_STT_API_KEY` | — | **secret**. کلید سرور گفتار به متن، اگر لازم باشد. |
| `SCHOOL_AI_TTS_KIND` | — | `espeak` (eSpeak NG روی همین سرور، صدای فارسی) یا `openai` (سرور سازگار با `/audio/speech`، مثلاً Piper پشت Speaches). |
| `SCHOOL_AI_TTS_COMMAND`، `SCHOOL_AI_TTS_VOICE` | `espeak-ng`، `fa` | فرمان eSpeak و صدا (برای `openai` نام صدای سرور). |
| `SCHOOL_AI_TTS_BASE_URL`، `SCHOOL_AI_TTS_MODEL`، `SCHOOL_AI_TTS_EXTERNAL` | —، —، `true` | برای `openai`. |
| `SCHOOL_AI_TTS_API_KEY` | — | **secret**. کلید سرور متن به گفتار، اگر لازم باشد. |
| `SCHOOL_AI_MEDIA_MAX_MB`، `SCHOOL_AI_TTS_MAX_CHARS` | `10`، `1500` | سقف اندازه تصویر و صدا، و سقف طول متن برای خواندن. |
| `SCHOOL_BRANDING_LOGO_MAX_KB` | `512` | سقف اندازه لوگوی سازمان یا مدرسه (PNG، JPEG یا WebP؛ SVG پذیرفته نمی‌شود). REM-010. |

## ۹. SaaS و پرداخت (BILLING.md)

| متغیر | پیش‌فرض | تولید | توضیح |
|---|---|---|---|
| `SCHOOL_BILLING_MODE` | `off` | | `saas` پلن، سهمیه و صورت‌حساب را روشن می‌کند. |
| `SCHOOL_STRIPE_SECRET_KEY`، `SCHOOL_STRIPE_WEBHOOK_SECRET` | — | | secret. |
| `SCHOOL_STRIPE_API_BASE`، `SCHOOL_STRIPE_WEBHOOK_TOLERANCE_SECONDS` | `https://api.stripe.com`، `300` | | |
| `SCHOOL_ZARINPAL_MERCHANT_ID` | — | | secret. |
| `SCHOOL_ZARINPAL_API_BASE` | `https://payment.zarinpal.com` | | |
| `SCHOOL_BILLING_ALLOW_INSECURE_ENDPOINTS` | `false` | ممنوع | فقط برای تست. |
| `SCHOOL_BILLING_TIMEOUT_SECONDS`، `SCHOOL_BILLING_SWEEP_INTERVAL_SECONDS` | `15`، `3600` | | |

## ساخت secretها

```
openssl rand -base64 48         # SCHOOL_JWT_SECRET, SCHOOL_METRICS_TOKEN, رمزهای پایگاه داده
openssl rand -base64 32         # SCHOOL_DATA_ENCRYPTION_KEY (دقیقاً ۳۲ بایت)
uv run school-api vapid-keygen  # SCHOOL_WEBPUSH_VAPID_PRIVATE_KEY (اختیاری)
```

هر secret را جداگانه بسازید، در Secret Manager یا فایل `.env.production` با مجوز 600 نگه دارید و هرگز commit نکنید.
