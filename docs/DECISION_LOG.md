# Decision Log

ثبت ابهام‌ها، تعارض‌ها و فرض‌هایی که پروژه با آن‌ها پیش می‌رود (دستورالعمل ۲۴ سند مرجع نسخه ۲). تصمیم‌های بزرگ‌تر ADR جدا دارند ([architecture/adr](architecture/adr/README.md)). هر فرض قابل بازگشت است؛ اگر مالک محصول نظر دیگری دارد، همین‌جا اصلاح و در فاز مربوط اعمال می‌شود.

وضعیت‌ها: **Assumed** (فرض روشن، در حال اجرا)، **Decided** (ADR یا تأیید مالک)، **Open** (نیاز به تصمیم مالک محصول).

## منابع
- **سند مرجع نسخه ۱**: `docs/CLAUDE_CODE_MASTER_PROMPT.md` (فازهای A تا I).
- **سند مرجع نسخه ۲** (Enterprise AI-Native Digital Education Ecosystem، ۳۳ بخش، فازهای 0 تا 13): در 2026-12-10 توسط مالک محصول ارسال شد با این دستور: «برنامه باید تمام این خصوصیات رو داشته باشه». از این تاریخ **سند الزام‌آور** نسخه ۲ است؛ جایی که با نسخه ۱ تعارض دارد، نسخه ۲ مقدم است مگر اینکه در زیر خلافش ثبت شده باشد. متن کامل این سند هنوز در repository عمومی commit نشده است (تصمیم انتشار با مالک).

## تعارض‌ها و تصمیم‌ها

| # | موضوع | نسخه ۱ / وضعیت فعلی | نسخه ۲ | تصمیم | وضعیت |
|---|---|---|---|---|---|
| D-01 | شماره‌گذاری فازها | A تا I | 0 تا 13 | نقشه راه نسخه ۲ پذیرفته شد. A/B = فاز 0 و 1 (PR #1)، C = فاز 2 (PR #2). کار بعدی فاز 3. هر فاز همچنان یک branch و یک PR. | Decided (دستور مالک) |
| D-02 | نقش‌ها | owner، org admin، school admin، principal، vice_principal، teacher، student، parent، counselor، content_manager، auditor، support_agent | Super Admin، Organization Admin، **Regional Admin**، School Admin، Principal، **Academic Deputy**، Teacher، Student، Parent، Counselor، Support Agent، Content Manager | `regional_admin` و `academic_deputy` در فاز 3 اضافه می‌شوند. `vice_principal` با `academic_deputy` جایگزین می‌شود (migration داده). `organization_owner` (برای جلوگیری از قفل شدن سازمان) و `auditor` (فقط‌خواندنی، برای حسابرسی) به‌عنوان نقش‌های اضافی حفظ می‌شوند. | Assumed |
| D-03 | ساختار جغرافیایی و Regional Admin | ندارد | استان ← منطقه ← ناحیه ← مدرسه؛ Regional Admin فقط مدارس منطقه مجاز | سلسله‌مراتب جغرافیایی **داخل یک tenant** (سازمان) مدل می‌شود: `regions` با نوع province/region/district و والد، و `schools.region_id`. Regional Admin membership با `region_id` دارد و scope او همه مدارس زیرشاخه است. نظارت یک اداره منطقه بر مدارسِ tenantهای مستقل دیگر **پشتیبانی نمی‌شود** چون مرز tenant را می‌شکند؛ برای آن مدرسه‌ها باید زیر tenant همان اداره باشند. | Assumed — Open برای سناریوی بین‌سازمانی |
| D-04 | مدل tenant | organization ← tenant ← school | organizations با `organization_id` روی داده‌ها | tenant همان واحد جداسازی داده سازمان است (ADR-0003). در API و مستندات، «سازمان» = tenant. ستون‌ها `tenant_id` می‌مانند؛ تغییر نام سراسری فایده امنیتی ندارد و ریسک migration دارد. | Assumed |
| D-05 | آدرس‌دهی API | `/api/v1/tenants/{tenant_id}/...` | مسیرهای تخت مثل `/api/v1/schools` و `school_id` در body | tenant **از path** خوانده می‌شود و هرگز از body (ADR-0003)؛ مسیرهای نسخه ۲ زیر `/tenants/{tenant_id}/` پیاده می‌شوند (مثلاً `/tenants/{id}/classrooms`). `school_id` در body مجاز است ولی همیشه با scope کاربر سنجیده می‌شود. | Decided (امنیتی) |
| D-06 | ساختار خطا | `{"error": {code, message, details, correlation_id}}`، کدهای snake_case (ADR-0008) | `{code, message, details, correlation_id}` در سطح اول، کدهای UPPER_CASE | ساختار فعلی حفظ می‌شود (همه clientها و تست‌ها بر آن تکیه دارند و فیلدها یکسان‌اند). نمونه نسخه ۲ «قرارداد مفهومی» خوانده شده است. | Assumed |
| D-07 | ثبت‌نام عمومی | ندارد | `POST /auth/register` | ثبت‌نام آزاد برای کودکان ریسک حفاظت از کودک دارد. ثبت‌نام فقط **دعوت‌محور** (مدیر، import یا لینک دعوت یک‌بارمصرف و زمان‌دار) پیاده می‌شود؛ endpoint عمومی ساخته نمی‌شود مگر مالک برای مشتری خاصی بخواهد. | Assumed |
| D-08 | ورود با تلفن | فقط ایمیل | `users.phone` یکتا | `phone` (اختیاری، یکتا، قالب E.164) در فاز 3 اضافه می‌شود؛ ورود با OTP پیامکی پس از انتخاب provider پیامک (فاز 8). | Assumed |
| D-09 | Redis | Valkey به‌جای Redis server (ADR-0006) | Redis | پروتکل یکسان؛ تصمیم ADR-0006 حفظ می‌شود. | Decided |
| D-10 | پکیج‌منیجر و monorepo | pnpm workspace؛ بدون `packages/*` | Bun Workspaces + Turborepo «می‌توان»؛ `packages/ui`، `api-client`، `types`، ... | pnpm حفظ می‌شود (نسخه ۲ اختیاری گفته است). `packages/*` وقتی ساخته می‌شوند که مصرف‌کننده دوم وجود دارد: `packages/api-client` و `packages/ui` (tokens) همراه با موبایل/دسکتاپ در فاز 11، یا زودتر اگر لازم شود. پوشه خالی ساخته نمی‌شود. | Assumed |
| D-11 | محل اسناد | `docs/architecture/adr`، `docs/security/...` | `docs/ADR/`، `docs/SRS.md`، `ARCHITECTURE.md`، ... | مسیرهای فعلی حفظ می‌شوند؛ سندهای لازم نسخه ۲ (SRS، ARCHITECTURE، DATABASE، API، SECURITY، AI_DESIGN، DEPLOYMENT، UX_DESIGN، TEST_STRATEGY، ERD، Data Retention، Release Checklist، On-Prem Guide) به‌تدریج و هم‌زمان با فاز مرتبط ساخته می‌شوند. فهرست و وضعیت در EXECUTION_STATUS. | Assumed |
| D-12 | UI kit و data fetching | کامپوننت‌های داخلی کوچک؛ بدون React Query | shadcn/ui + Tailwind؛ React Query یا هم‌ارز | در فاز 3، پیش از رشد صفحات: بررسی مجوز و امنیت shadcn/ui (کد کپی‌شده، MIT، Radix MIT) و TanStack Query (MIT)، سپس ADR. | Open → فاز 3 |
| D-13 | زبان رابط | فقط فارسی RTL | فارسی و انگلیسی؛ تاریخ شمسی و میلادی | زیرساخت i18n (پیام‌ها، جهت، قالب عدد/تاریخ) در فاز 3 با ADR؛ ترجمه انگلیسی همه صفحات به‌تدریج. | Assumed |
| D-14 | Light/Dark | فقط تبعیت از سیستم | Light و Dark Mode | کلید دستی با ذخیره در ترجیحات کاربر، همراه با i18n در فاز 3. | Assumed |
| D-15 | Background jobs | ندارد | Celery؛ broker: Redis (یا RabbitMQ) | در فاز 3 برای import اکسل لازم می‌شود. پیش از انتخاب، Celery (BSD) در برابر گزینه‌های سبک‌تر بررسی و ADR ثبت می‌شود. | Open → فاز 3 |
| D-16 | جدول‌های هویت | `memberships` با `school_id` اختیاری | `organization_memberships`، `school_memberships`، `roles`، `permissions`، `role_permissions` | یک جدول `memberships` با scope (tenant/region/school) حفظ می‌شود. نقش→permission در کد (`core/authz.py`) است تا قابل بازبینی و تست باشد. نقش‌های سفارشی هر سازمان (role در دیتابیس) فقط در صورت نیاز مشتری. | Assumed |
| D-17 | تأیید رابطه ولی و رضایت‌ها | رابطه توسط مدیر ثبت می‌شود | تأیید رابطه، ثبت رضایت‌ها، `consent_records` | فاز 3: وضعیت `pending/active/revoked` برای رابطه، تأیید توسط مدیر مدرسه، و جدول `consent_records`. | Assumed |
| D-18 | موبایل و دسکتاپ | خارج از محدوده نسخه ۱ | React Native (Android/iOS) و Tauri | فاز 11 مطابق نسخه ۲. محدودیت محیط: build iOS به macOS و حساب Apple نیاز دارد؛ اگر در دسترس نباشد، طبق بند 30.4 مستند و گزارش می‌شود. | Assumed |
| D-19 | ضبط کلاس و رضایت | — | ضبط با Egress و رضایت | فاز 7؛ رضایت از `consent_records` (D-17). | Assumed |
| D-20 | LICENSE | ندارد | `LICENSE` در ساختار پیشنهادی | تصمیم مالک: repo تا پایان پروژه عمومی می‌ماند؛ نوع مجوز هنوز انتخاب نشده. | Open |
| D-21 | ظرفیت کلاس آنلاین (۱۵٬۰۰۰ اتصال) | — | سناریوهای Pilot تا Large Scale | فقط با load test واقعی روی زیرساخت LiveKit قابل ادعاست؛ در این محیط ابری اجرا شدنی نیست. نتایج با ذکر محیط گزارش می‌شوند. | Assumed |
