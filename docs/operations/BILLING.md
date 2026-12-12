# اشتراک، فاکتور و پرداخت (فاز ۱۲، ADR-0024)

این راهنما برای اپراتور سکو است: کسی که School AI Platform را به‌صورت SaaS به چند مدرسه یا سازمان می‌فروشد.
نصب تک‌مدرسه‌ای (on-prem) به هیچ‌کدام از این‌ها نیاز ندارد و با `SCHOOL_BILLING_MODE=off` (پیش‌فرض) بدون پلن و محدودیت کار می‌کند.

## روشن کردن حالت SaaS

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `SCHOOL_BILLING_MODE` | `off` | `saas` پلن، محدودیت، فاکتور و صفحه پرداخت را فعال می‌کند. |
| `SCHOOL_PUBLIC_WEB_URL` | — | نشانی عمومی وب‌اپ؛ برگشت از درگاه و پیوند ایمیل‌ها به آن ساخته می‌شود. در Production باید `https` باشد. |
| `SCHOOL_BILLING_SWEEP_INTERVAL_SECONDS` | `3600` | worker هر چند ثانیه اشتراک‌ها را جلو می‌برد (تمدید، صدور فاکتور، سررسید گذشته، تعلیق). `0` یعنی خاموش؛ آن‌وقت `POST /api/v1/platform/billing/sweep` را از cron صدا بزنید. |
| `SCHOOL_PUBLIC_FORM_MAX_PER_HOUR` | `10` | سقف درخواست دمو، ثبت‌نام و بازخورد برای هر نشانی IP در ساعت (روی Valkey/Redis). |
| `SCHOOL_BILLING_TIMEOUT_SECONDS` | `15` | مهلت هر درخواست به درگاه. |

پس از روشن کردن، Super Admin در `/admin` پلن‌ها (Free، Basic، Professional، Enterprise که migration `0017` می‌سازد) را می‌بیند و قیمت، دوره آزمایشی، محدودیت‌ها و امکانات هر پلن را تغییر می‌دهد. هیچ قیمتی در کد ثابت نیست. در زبانه «تنظیمات»:

- `default_plan_code`: پلنی که Tenant تازه روی آن شروع می‌کند (`free`). مقدار خالی یعنی Tenant بدون پلن و بدون محدودیت.
- `enabled_providers`: روش‌های پرداخت (`manual` حواله بانکی، `stripe`، `zarinpal`). روشی که کلیدش تنظیم نشده به مدرسه نشان داده نمی‌شود.
- `grace_days`، `tax_rate_permille`، `seller_name`، `support_email` و بقیه با توضیح کنار هر کدام.

## درگاه‌ها و کلیدها

کلیدها **فقط** از Secret Manager یا متغیر محیطی خوانده می‌شوند، در پاسخ API نمی‌آیند (فقط «تنظیم شده/نشده») و در لاگ چاپ نمی‌شوند. مقدار نمونه یا جعلی نگذارید: درگاهی که کلید ندارد خاموش می‌ماند.

### Stripe (کارت، ارزهای غیر ریال)

| متغیر | توضیح |
|---|---|
| `SCHOOL_STRIPE_SECRET_KEY` | کلید `sk_live_…` (یا `sk_test_…` برای محیط آزمایشی) از داشبورد Stripe. |
| `SCHOOL_STRIPE_WEBHOOK_SECRET` | `whsec_…` همان webhook که در زیر می‌سازید. |
| `SCHOOL_STRIPE_API_BASE` | فقط برای تست؛ در Production خالی بماند. |

در داشبورد Stripe یک webhook به نشانی `<SCHOOL_PUBLIC_WEB_URL>/api/v1/billing/stripe/webhook` (وب‌اپ درخواست را به API می‌رساند) برای رویدادهای `checkout.session.completed`، `checkout.session.async_payment_succeeded`، `checkout.session.async_payment_failed` و `checkout.session.expired` بسازید. API امضای `Stripe-Signature` را با HMAC-SHA256 و بازه زمانی ۳۰۰ ثانیه می‌سنجد، هر رویداد را یک بار ثبت می‌کند (`billing_events`) و پرداختی را که مبلغ یا ارزِ آن با فاکتور نمی‌خواند نمی‌پذیرد.

### زرین‌پال (کارت بانکی ایران، فقط ریال)

| متغیر | توضیح |
|---|---|
| `SCHOOL_ZARINPAL_MERCHANT_ID` | مرچنت آیدی از پنل زرین‌پال. |
| `SCHOOL_ZARINPAL_API_BASE` | فقط برای تست یا sandbox؛ در Production خالی بماند. |

نشانی برگشت (`<SCHOOL_PUBLIC_WEB_URL>/api/v1/billing/zarinpal/callback`) را API خودش به درگاه می‌دهد. برگشت کاربر به‌تنهایی چیزی را پرداخت‌شده نمی‌کند: API خودش از زرین‌پال `verify` می‌پرسد و فقط با پاسخ موفق و مبلغ درست فاکتور را می‌بندد.

### حواله بانکی

بدون کلید. مدرسه شماره فاکتور را در شرح حواله می‌نویسد؛ Super Admin در `/admin` ← سازمان‌ها ← جزئیات ← «ثبت حواله» شماره پیگیری بانک، مبلغ و تاریخ را ثبت می‌کند. هر شماره پیگیری فقط یک بار پذیرفته می‌شود و تاریخ آینده رد می‌شود.

### فقط برای تست

`SCHOOL_BILLING_ALLOW_INSECURE_ENDPOINTS=true` اجازه می‌دهد `*_API_BASE` روی `http` (سرور محلی تست) باشد. در `SCHOOL_ENVIRONMENT=production` این گزینه رد می‌شود و API بالا نمی‌آید.

## چرخه اشتراک

آزمایشی ← فعال ← (فاکتور تمدید) ← سررسید گذشته ← پس از `grace_days` معلق. در حالت معلق نوشتن بسته است ولی خواندن و خروجی‌گرفتن باز می‌ماند تا داده مدرسه گروگان نباشد. پرداخت فاکتور معوق، اشتراک را دوباره فعال می‌کند. تنزل پلن تا پایان دوره پرداخت‌شده صبر می‌کند و اگر مصرف فعلی بیش از سقف پلن تازه باشد رد می‌شود (`usage_exceeds_plan`). ارتقا فوری است و فاکتور مابه‌التفاوت می‌سازد.

## پشتیبان‌گیری و حسابرسی

جدول‌های `subscriptions`، `invoices`، `payments` و `billing_events` RLS اجباری دارند و در پشتیبان معمول PostgreSQL هستند. هر تغییر پلن، پرداخت دستی، Refund، ابطال فاکتور و تعلیق Tenant در `audit_events` ثبت می‌شود. Refund از درگاه به Stripe فرستاده می‌شود؛ زرین‌پال API بازپرداخت عمومی ندارد، پس Refund زرین‌پال و حواله دستی ثبت می‌شوند و انتقال پول را اپراتور انجام می‌دهد.

## پیش از عرضه (کار مالک)

1. حساب پذیرنده Stripe یا زرین‌پال و کلیدهای زنده (BLOCKED تا فراهم شوند؛ تست‌ها با سرور محلی همان قرارداد اجرا شده‌اند).
2. هویت حقوقی فروشنده، قانون حاکم و تأیید مشاور حقوقی روی متن `/privacy` و `/terms` (اکنون پیش‌نویس فنی با یادداشت اپراتور).
3. تعیین قیمت‌ها، مالیات و `seller_name` و `support_email` در `/admin`.

## تست

- API: `apps/api/tests/test_billing.py` (۱۷ تست روی PostgreSQL، Valkey و سرور HTTP محلی که قرارداد Stripe و زرین‌پال را با امضای واقعی پیاده می‌کند).
- Web: `apps/web/tests/phase-12.test.tsx`.
- E2E: `apps/web/e2e/billing.spec.ts` با `SCHOOL_BILLING_MODE=saas` روی API و `E2E_BILLING=1` روی Playwright. `e2e/global-setup.ts` در این حالت پلن پیش‌فرض را خالی می‌کند تا specهای دیگر به سقف Free نخورند.
