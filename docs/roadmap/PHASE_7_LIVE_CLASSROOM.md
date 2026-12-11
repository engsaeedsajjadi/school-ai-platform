# برنامه اجرایی فاز 7 — کلاس زنده

## هدف
تحویل کلاس زنده چندمستاجری با LiveKit به‌عنوان media plane و API سامانه به‌عنوان control plane. تمام قابلیت‌ها باید به داده واقعی، مجوزهای server-side و tenant isolation متصل باشند.

## ترتیب تحویل

### 7.0 — زیرساخت و قراردادها
- تنظیمات مستقل LiveKit URL، API key، API secret، TTL توکن، سقف body webhook و سیاست ضبط.
- adapter و interface قابل جایگزینی؛ عدم دسترسی مستقیم router/domain به SDK.
- migrationهای RLS و مدل‌های جلسه، شرکت‌کننده، رویداد و رضایت.
- ADR-0019 و قرارداد OpenAPI.

### 7.1 — چرخه جلسه
- ساخت، زمان‌بندی، انتشار، شروع، پایان و لغو جلسه توسط معلم تخصیص‌یافته یا کادر مجاز.
- roster فقط از ثبت‌نام فعال همان کلاس ساخته شود.
- صدور token کوتاه‌عمر، محدود به room و participant opaque؛ مجوزهای معلم/دانش‌آموز جدا.
- جلوگیری از join خارج از بازه یا پس از لغو/پایان طبق policy.

### 7.2 — رویداد و حضور
- webhook امضاشده با SDK رسمی و hash بدنه.
- deduplication بر اساس event ID و ثبت append-only.
- attendance با join/leave provider، محاسبه زمان حضور و قطع/وصل مجدد.
- عدم اعتماد به event مرورگر برای ثبت حضور قطعی.

### 7.3 — تعامل زنده
- چت با moderation، محدودیت نرخ و ذخیره قابل بازیابی.
- نظرسنجی: ساخت، باز/بسته، رأی یکتا، نتایج مجاز.
- دست بالا و صف نوبت.
- تخته مشترک با عملیات نسخه‌دار و snapshot.
- breakout rooms با انتساب و انتقال کنترل‌شده؛ جداسازی roomهای گروهی.

### 7.4 — رسانه و کیفیت
- SDK مرورگر: camera/mic/screen share، mute/unmute، device selection.
- reconnect و بازیابی state پس از قطع اتصال.
- نمایش connection quality و رویدادهای کیفیت.
- Egress recording با consent gate، ثبت audit و کنترل دسترسی فایل ضبط.

### 7.5 — تست و آماده‌سازی
- unit: policy، token grants، idempotency، attendance reducer، consent.
- integration: PostgreSQL/RLS، webhook signature، provider adapter، LiveKit واقعی.
- E2E: معلم ایجاد و شروع جلسه؛ دانش‌آموز مجاز join؛ دانش‌آموز غیرمجاز رد؛ reconnect؛ چت/نظرسنجی؛ پایان و attendance.
- load: کلاس‌های هم‌زمان و participant churn؛ baseline قبل از پایلوت.
- docs: API، عملیات LiveKit، secret rotation، backup/retention و runbook.

## معیار پذیرش نهایی
- توکن منقضی، room اشتباه، کاربر خارج از کلاس و نقش غیرمجاز رد شود.
- هیچ PII در room/identity/metadata LiveKit وجود نداشته باشد.
- webhook جعلی یا hash-mismatch رد شود؛ event تکراری attendance را دو بار ثبت نکند.
- join/leave و reconnect زمان حضور درست و قابل audit بسازند.
- ضبط بدون consent و مجوز لازم غیرممکن باشد.
- چت، رأی، تخته و breakout پس از reconnect state پایدار داشته باشند.
- lint، typecheck، unit، integration، migration round-trip و E2E سبز باشند.
- LiveKit واقعی در integration اجرا شود؛ mock به‌تنهایی برای VERIFIED کافی نیست.

## وابستگی‌های بیرونی
برای تأیید integration واقعی، مالک deployment باید LiveKit Cloud یا self-hosted endpoint، API key/secret و webhook configuration را در secret manager محیط اجرا تنظیم کند. هیچ credentialی در GitHub یا گفتگو قرار نگیرد.
