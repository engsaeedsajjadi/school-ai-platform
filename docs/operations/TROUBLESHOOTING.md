# عیب‌یابی

برای هشدارهای پایش به [INCIDENT_RUNBOOK.md](INCIDENT_RUNBOOK.md) بروید. این سند مشکلات رایج نصب و استفاده را پوشش می‌دهد.

```sh
export COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file .env.production"
```

## API بالا نمی‌آید

`$COMPOSE logs api | tail -30`. API با تنظیم ناامن عمداً شروع نمی‌شود و یکی از این پیام‌ها را می‌نویسد:

| پیام | رفع |
| --- | --- |
| `SCHOOL_COOKIE_SECURE must be true outside development/test` | `SCHOOL_COOKIE_SECURE=true`؛ سایت باید روی HTTPS باشد. |
| `SCHOOL_MFA_REQUIRED_FOR_ADMINS must be true in production` | آن را `true` کنید. |
| `SCHOOL_DATA_ENCRYPTION_KEY is required in production` | `openssl rand -base64 32` و نگهداری امن کلید ([BACKUP_RESTORE.md](BACKUP_RESTORE.md)). |
| `LIVEKIT_API_SECRET must be at least 32 characters in production` | secret بلندتر در LiveKit و API. |
| `Set both LIVEKIT_API_KEY and LIVEKIT_API_SECRET, or neither` | هر دو یا هیچ‌کدام. |
| `SCHOOL_SMTP_SECURITY=none is not allowed in production` | `starttls` یا `tls`. |
| `..._ALLOW_INSECURE_ENDPOINTS is for tests only` | این متغیرها را از production حذف کنید. |
| `SCHOOL_AI_<SLOT>_MODEL is required with its kind` و مشابه | تنظیمات ارائه‌دهنده AI را کامل کنید ([AI.md](AI.md)). |
| خطای اعتبارسنجی Pydantic (مثلاً `at least 32 characters`) | طول یا قالب متغیر را با [ENVIRONMENT.md](ENVIRONMENT.md) مقایسه کنید. |

اگر `migrate` با خطا تمام شده، API منتظر می‌ماند: `$COMPOSE logs migrate`. پیام `Object storage is not configured or not reachable` یعنی `storage-init` تا ۶۰ ثانیه (`--wait`) منتظر ذخیره‌ساز ماند و bucket ساخته نشد: `$COMPOSE logs objectstore` و متغیرهای `SCHOOL_STORAGE_*` را بررسی کنید. نام داخل پرانتز نوع خطاست؛ `EndpointConnectionError` یعنی آدرس ذخیره‌ساز از داخل container در دسترس نیست. Docker Compose متغیرهای shell را بر `--env-file` ترجیح می‌دهد، پس اگر در shell مقداری مثل `SCHOOL_STORAGE_ENDPOINT_URL=http://localhost:8333` export شده، پیش از اجرای compose آن را `unset` کنید (`env | grep ^SCHOOL_`).

## صفحه باز نمی‌شود یا گواهی HTTPS ندارد

- `$COMPOSE logs edge`. Caddy گواهی را خودش از Let's Encrypt می‌گیرد؛ DNS دامنه باید به سرور اشاره کند و پورت‌های ۸۰ و ۴۴۳ باز باشد.
- `SITE_ADDRESS` در `.env.production` باید همان دامنه باشد.

## ورود

| نشانه | علت و رفع |
| --- | --- |
| «تلاش‌های زیاد» | قفل ۱۵ دقیقه‌ای پس از ۵ شکست برای حساب یا ۳۰ برای IP. صبر کنید. |
| خروج ناگهانی و `auth.refresh` با `reuse_detected` در audit | دو تمدید نشست با توکن قدیمی بیرون از مهلت ۱۰ ثانیه، یا دو recovery پشت سر هم؛ عمداً کل نشست بسته می‌شود چون شبیه سرقت توکن است. اگر برای یک کاربر تکرار شد، دستگاه‌ها و افزونه‌های مرورگرش را بررسی کنید. |
| پس از ورود فوراً خارج می‌شود | کوکی Secure روی HTTP ذخیره نمی‌شود؛ از HTTPS استفاده کنید. ساعت سرور را بررسی کنید (`timedatectl`). |
| کد TOTP پذیرفته نمی‌شود | ساعت گوشی و سرور هر دو باید درست باشند. |
| کاربر رمز را فراموش کرده یا دستگاه TOTP را گم کرده | بازیابی خودکار با ایمیل در این نسخه نیست. پس از احراز هویت شخص از راه دیگر (تلفن یا حضوری)، اپراتور یک رمز یک‌بار مصرف می‌گذارد: `$COMPOSE exec -e SCHOOL_RESET_PASSWORD='<رمز موقت ۱۲+ نویسه>' api school-api reset-credentials --email <ایمیل> [--clear-mfa]`. همه نشست‌های کاربر بسته می‌شود، کاربر در ورود بعدی باید رمز را عوض کند و با `--clear-mfa` دوباره TOTP را فعال می‌کند. رویداد `platform.credentials_reset` در audit ثبت می‌شود (بدون رمز). |
| 429 در استفاده عادی | سقف درخواست کل API؛ اگر کاربران زیادی پشت یک IP (مثلاً NAT مدرسه) هستند، `SCHOOL_API_RATE_LIMIT_ANONYMOUS_PER_MINUTE` را بالا ببرید. کاربر واردشده با توکن خودش شمرده می‌شود، نه IP. |

## کلاس زنده

- `/api/v1/platform/health/media` را ببینید. LiveKit تنظیم نشده یا در دسترس نیست؟
- مرورگر به `LIVEKIT_URL` (wss) وصل می‌شود؛ پورت‌های UDP رسانه LiveKit باید از اینترنت باز باشند. پشت فایروال سخت، TURN را در LiveKit فعال کنید.
- خطای CSP در کنسول مرورگر: image وب باید با `CSP_MEDIA_ORIGINS` برابر آدرس LiveKit ساخته شده باشد ([DEPLOYMENT.md](DEPLOYMENT.md)).
- ضبط شروع نمی‌شود: «آمادگی ضبط» دلیل را می‌گوید (خاموش در تنظیمات، رضایت ناقص، storage یا Egress در دسترس نیست). [LIVE_CLASSROOM.md](LIVE_CLASSROOM.md).

## اعلان‌ها نمی‌رسند

- ایمیل: لاگ worker را برای `delivery` ببینید؛ SMTP، SPF و DKIM دامنه فرستنده.
- Push: کاربر باید اجازه مرورگر را داده باشد؛ کلیدهای VAPID باید ثابت بمانند (با تعویض، اشتراک‌های قبلی باطل می‌شوند).
- تنظیمات اعلان خود کاربر ممکن است آن کانال را خاموش کرده باشد.
- [NOTIFICATIONS.md](NOTIFICATIONS.md).

## ورود گروهی از Excel

- پس از بارگذاری، خطاهای هر ردیف در مرحله بازبینی نشان داده می‌شود؛ با تأیید، فقط ردیف‌های سالم وارد می‌شوند.
- worker باید بالا باشد؛ import یک کار پس‌زمینه است.
- رمزهای موقت فقط یک بار و برای مدت کوتاه قابل دریافت‌اند؛ اگر دریافت نشدند، import را دوباره اجرا کنید.

## دستیار هوشمند پاسخ نمی‌دهد

- وضعیت ارائه‌دهنده در پنل AI؛ سقف مصرف سازمان یا کاربر ممکن است پر شده باشد.
- لاگ API برای `ai_` و correlation id درخواست ([AI.md](AI.md)).

## کندی

[PERFORMANCE.md](PERFORMANCE.md) و بخش [slow](INCIDENT_RUNBOOK.md#slow) در runbook.

## Backup یا restore شکست می‌خورد

- `scripts/backup.sh` نسخه schema را در `schema-version` می‌نویسد. restore یک backup قدیمی‌تر با image جدید، مایگریشن‌ها را جلو می‌برد؛ ولی backup جدیدتر از image فعلی در مرحله `migrate` با خطای revision ناشناخته متوقف می‌شود. با همان image یا جدیدتر restore کنید.
- `SHA256SUMS` نامعتبر: فایل‌ها در انتقال خراب شده‌اند؛ از نسخه دیگر استفاده کنید.
- [BACKUP_RESTORE.md](BACKUP_RESTORE.md).

## جمع‌آوری اطلاعات برای گزارش مشکل

```sh
$COMPOSE ps
$COMPOSE logs --since 1h api worker > /tmp/school-logs.txt
```

قبل از فرستادن، لاگ را برای ایمیل یا نام کاربران بازبینی کنید. correlation id پاسخ (`X-Correlation-Id`) برای پیدا کردن همان درخواست کافی است.
