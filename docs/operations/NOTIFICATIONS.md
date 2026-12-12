# اعلان‌ها، حضور و غیاب و پنل والدین — راه‌اندازی و بهره‌برداری (فاز 8، ADR-0020)

هر رویداد آموزشی (تکلیف، نمره، غیبت، آزمون، کلاس زنده، پیام، گفتگو، هشدار، گزارش هفتگی) با `notify()` یک اعلان درون‌برنامه‌ای می‌سازد و برای هر کانال بیرونی که **پیکربندی شده** و کاربر روشن نگه داشته، یک ارسال روی صف PostgreSQL. اگر هیچ کانالی پیکربندی نشود، سامانه کامل کار می‌کند و فقط صندوق اعلان درون‌برنامه نوشته می‌شود.

```
رویداد (داخل transaction) ──▶ notifications (صندوق) ──▶ notification_deliveries ──▶ job ──▶ SMTP / SMS / Web Push
worker (هر ۱۰ دقیقه) ──▶ sweep: مهلت نزدیک، نتیجه آزمون، هشدار، گزارش هفتگی (با کلید dedup)
```

## متغیرهای محیطی

همه از environment یا secret manager خوانده می‌شوند؛ هیچ مقداری در repository نیست. موارد **secret** را فقط در secret manager محیط اجرا بگذارید.

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `SCHOOL_PUBLIC_WEB_URL` | — | نشانی وب سامانه (`https://school.example`) برای پیوند در ایمیل و SMS و پیوند لغو اشتراک. بدون آن پیام‌ها پیوند ندارند. |
| `SCHOOL_SMTP_HOST`، `SCHOOL_SMTP_PORT` | —، `587` | سرور SMTP. ایمیل فقط با host و from فعال است. |
| `SCHOOL_SMTP_SECURITY` | `starttls` | `starttls` یا `ssl`. `none` فقط برای Mailpit در توسعه؛ production آن را رد می‌کند. |
| `SCHOOL_SMTP_USERNAME`، `SCHOOL_SMTP_PASSWORD` | — | **secret** (رمز). |
| `SCHOOL_SMTP_FROM` | — | فرستنده، مثلاً `School <no-reply@school.example>`؛ دامنه باید SPF و DKIM داشته باشد. |
| `SCHOOL_SMS_PROVIDER` | — | اکنون فقط `kavenegar`. provider دیگر یک adapter در `modules/notifications/channels.py` می‌خواهد. |
| `SCHOOL_SMS_API_KEY` | — | **secret**؛ کلید API پنل Kavenegar. |
| `SCHOOL_SMS_SENDER` | — | شماره خط ارسال تأییدشده. |
| `SCHOOL_WEBPUSH_VAPID_PRIVATE_KEY` | — | **secret**؛ کلید P-256 به PEM (با `school-api vapid-keygen`). |
| `SCHOOL_WEBPUSH_SUBJECT` | — | تماس VAPID: `mailto:ops@school.example` یا `https://…`. |
| `SCHOOL_DATA_ENCRYPTION_KEY` | — | (موجود از قبل) push بدون آن فعال نمی‌شود، چون کلیدهای اشتراک مرورگر رمزشده ذخیره می‌شوند. |
| `SCHOOL_WEBPUSH_ALLOWED_HOSTS` | سرویس‌های push گوگل، موزیلا، اپل و ویندوز | فقط به این میزبان‌ها (و زیردامنه‌ها) push فرستاده می‌شود؛ جلوی SSRF. |
| `SCHOOL_NOTIFY_MAX_ATTEMPTS` | `5` | تلاش برای خطای گذرا، با backoff نمایی. |
| `SCHOOL_NOTIFY_SMS_MAX_PER_USER_PER_DAY` | `10` | بیش از آن `skipped` با `rate_limited`؛ صندوق اعلان می‌ماند. |
| `SCHOOL_NOTIFY_EMAIL_MAX_PER_USER_PER_HOUR` | `30` | همان، برای ایمیل. |
| `SCHOOL_NOTIFY_BROADCASTS_MAX_PER_HOUR` | `20` | پیام گروهی هر فرستنده در ساعت (پاسخ 429). |
| `SCHOOL_NOTIFY_DUE_SOON_HOURS` | `24` | یادآوری مهلت تکلیف چند ساعت پیش از مهلت. |
| `SCHOOL_NOTIFY_SWEEP_INTERVAL_SECONDS` | `600` | فاصله sweep در worker (`0` یعنی خاموش؛ آنگاه `school-api notifications-sweep` را با cron اجرا کنید). |
| `SCHOOL_NOTIFY_WEEKLY_REPORT_WEEKDAY`، `…_HOUR` | `3`، `18` | روز (۰ = شنبه، به وقت تهران) و ساعت گزارش هفتگی اولیا. |

`SCHOOL_WEBPUSH_ALLOW_INSECURE_ENDPOINTS` فقط برای تست است (گیرنده push محلی) و production آن را رد می‌کند.

## راه‌اندازی

1. **ایمیل**: SMTP را تنظیم کنید و یک پیام تست بفرستید (مثلاً یک پیام مدرسه به خودتان). در توسعه، `docker compose up mailpit` و `SCHOOL_SMTP_HOST=127.0.0.1`، `SCHOOL_SMTP_PORT=1025`، `SCHOOL_SMTP_SECURITY=none`؛ صندوق در `http://127.0.0.1:8025`.
2. **SMS**: در پنل Kavenegar خط ارسال بگیرید و کلید API بسازید؛ هر دو را در secret manager بگذارید و `SCHOOL_SMS_PROVIDER=kavenegar`. هزینه هر پیامک با حساب شماست؛ سقف روزانه را متناسب تنظیم کنید. کاربران بدون شماره تلفن SMS نمی‌گیرند (`no_address`).
3. **Web Push**: `uv run school-api vapid-keygen` یک کلید PEM چاپ می‌کند؛ آن را مستقیم در secret manager بگذارید (نه در فایل یا گفتگو)، `SCHOOL_WEBPUSH_SUBJECT` را تنظیم کنید. سایت باید روی HTTPS باشد. با چرخش کلید، اشتراک‌های قبلی مرورگرها باطل می‌شوند و کاربران باید دوباره در «تنظیمات اعلان» push را روشن کنند.
4. **worker**: `school-api worker` هم jobها را اجرا می‌کند و هم sweep را؛ چند worker هم‌زمان مشکلی ندارند (advisory lock، فقط یکی sweep می‌کند).

## کار روزانه

- **ارسال ناموفق**: در «مدیریت اعلان‌ها» فهرست ارسال‌های ناموفق با کد خطا (بدون نشانی گیرنده) است؛ پس از رفع علت (مثلاً اعتبار پنل SMS) «ارسال دوباره» بزنید.
- **کدهای خطا**: `smtp_auth` (نام کاربری یا رمز SMTP)، `smtp_rejected`، `smtp_unavailable` (گذرا)، `provider_unavailable` (گذرا)، `sms_<کد>` (کد وضعیت Kavenegar؛ ۵xx و ۴۲۹ گذرا، بقیه دائمی، مثلاً اعتبار تمام‌شده)، `push_gone` (مرورگر اشتراک را برداشته؛ اشتراک حذف می‌شود)، `push_<کد HTTP>`، `push_endpoint_not_allowed`، `rate_limited`، `no_address`، `no_subscription`، `not_configured`.
- **قالب پیام**: کادر سازمان می‌تواند متن هر دسته را برای فارسی و انگلیسی بازنویسی کند؛ فقط placeholderهای فهرست‌شده جایگزین می‌شوند. «بازگشت به پیش‌فرض» قالب سفارشی را حذف می‌کند.
- **لغو اشتراک**: پیوند پایین هر ایمیل همان دسته را برای همان کاربر خاموش می‌کند (توکن امضاشده، با تأیید POST).
- **حضور و غیاب**: معلم درس خودش را برای امروز و ۷ روز گذشته ثبت می‌کند؛ اصلاح روزهای قدیمی‌تر با کادر (`attendance.manage`). هر تغییر در audit است.
- **درخواست اتصال ولی**: در «درخواست‌های اتصال اولیا» درخواست‌هایی که با دانش‌آموز تطبیق دارند با روش تأیید (مدارک حضوری، سوابق مدرسه، نامه رسمی) تأیید یا با دلیل رد می‌شوند. درخواست بدون تطبیق قابل تأیید نیست؛ ولی باید شماره و تاریخ تولد درست را بفرستد.

## سلامت و عیب‌یابی

- اعلان درون‌برنامه هست ولی ایمیل نه: `SCHOOL_SMTP_HOST` و `SCHOOL_SMTP_FROM` را بررسی کنید و ترجیح کاربر را؛ ردیف `notification_deliveries` با `status` و `error_code` علت را می‌گوید.
- push روشن نمی‌شود: `GET /api/v1/tenants/{t}/push/config` باید `enabled: true` بدهد (هر سه: کلید VAPID، subject، کلید رمزنگاری داده). مرورگر باید اجازه اعلان داده باشد و سایت روی HTTPS باشد.
- پیام تکراری دیده نمی‌شود: عمدی است؛ یک رویداد برای هر نفر یک بار اعلان می‌شود (`dedup_key`). اصلاح یک نمره یا غیبت اعلان تازه می‌سازد.
- هیچ log ای نشانی، شماره، کلید یا متن پیام را ثبت نمی‌کند؛ برای پیگیری از شناسه ارسال استفاده کنید.
