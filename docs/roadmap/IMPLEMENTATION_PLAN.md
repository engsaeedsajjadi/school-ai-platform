# نقشه راه توسعه و معیارهای پذیرش

## اصل اجرا

این نقشه راه بر اساس مخزن خالی نوشته شده است. اعداد زمانی تخمینی‌اند و پس از audit و prototype باید بازتنظیم شوند. اولویت، تحویل عمودی و قابل اجراست؛ نه ایجاد تعداد زیادی پوشه و فایل بدون قابلیت واقعی.

## فاز 0 — ممیزی و پایه‌گذاری
خروجی‌ها:
- بررسی واقعی مخزن و ثبت branch/commit baseline.
- ADRها، threat model اولیه، architecture diagram و domain glossary.
- monorepo و tooling.
- lint، format، typecheck، test و CI.
- Docker Compose توسعه با PostgreSQL و Redis.
- secret policy، .env.example و README setup.

معیار پذیرش:
- clone تازه و اجرای پروژه با دستورهای مستند.
- CI روی pull request اجرا شود.
- هیچ secret واقعی در repository نباشد.
- migration اولیه از صفر اجرا شود.

## فاز 1 — هویت و چندمستاجری
خروجی‌ها:
- organizations، tenants، schools، users، memberships.
- ورود، خروج، refresh rotation و session management.
- role/permission و tenant context.
- audit events.
- پنل اولیه platform admin و school admin.

معیار پذیرش:
- کاربر tenant A نتواند با تغییر شناسه به داده tenant B دسترسی یابد.
- والد تنها فرزندان مجاز را مشاهده کند.
- مدیر مدرسه فقط محدوده مجاز خود را مدیریت کند.
- تست‌های منفی cross-tenant در CI سبز باشند.

## فاز 2 — هسته مدرسه و تقویم آموزشی
خروجی‌ها:
- سال تحصیلی، ترم، پایه، رشته، درس و کلاس.
- پروفایل دانش‌آموز/معلم/سرپرست.
- enrollment و teacher assignment.
- برنامه هفتگی و تعطیلات.
- تقویم شمسی در UI و ذخیره زمان استاندارد UTC در backend.

معیار پذیرش:
- ساخت مدرسه و کلاس و تخصیص معلم/دانش‌آموز از UI و API ممکن باشد.
- تاریخ‌ها در مرز روز/منطقه زمانی تست شده باشند.
- عملیات حساس audit شوند.

## فاز 3 — LMS و محتوای آفلاین
خروجی‌ها:
- دوره، فصل، درس، فایل ویدئو/سند/لینک.
- انتشار زمان‌بندی‌شده.
- progress و bookmark.
- تکلیف و تحویل.
- دسترسی امن به فایل‌ها با signed URL.

معیار پذیرش:
- دانش‌آموز فقط محتوای کلاس‌های خود را ببیند.
- پیشرفت در refresh و دستگاه دیگر حفظ شود.
- فایل خصوصی بدون مجوز قابل دریافت نباشد.

## فاز 4 — کلاس زنده
خروجی‌ها:
- LiveKit deployment/config.
- live classroom adapter.
- ایجاد جلسه، roster، token کوتاه‌عمر.
- join/leave، reconnect و مدیریت participant.
- webhook verification و deduplication.
- attendance event pipeline.
- تست بار و کیفیت شبکه.

معیار پذیرش:
- نقش‌های مجاز فقط به جلسه مربوط دسترسی داشته باشند.
- token منقضی یا خارج از room قابل استفاده نباشد.
- webhook جعلی رد شود.
- رویدادهای تکراری attendance را خراب نکنند.
- جلسه در مرورگرهای پشتیبانی‌شده تست شود.

## فاز 5 — آزمون، نمره و پنل والدین
خروجی‌ها:
- بانک سؤال، آزمون، attempt و answer.
- محدودیت زمان و وضعیت آزمون.
- rubric و feedback.
- نمره و کارنامه.
- پنل والدین با دسترسی مبتنی بر guardian relation.

معیار پذیرش:
- تغییر پاسخ/نمره بدون مجوز غیرممکن باشد.
- آزمون پس از پایان زمان طبق policy بسته شود.
- هر تغییر نمره audit شود.
- والد فقط اطلاعات فرزند مجاز را ببیند.

## فاز 6 — AI Education Engine
خروجی‌ها:
- AI gateway و provider adapter.
- prompt registry و policy engine.
- RAG tenant-aware.
- دستیار معلم و tutor دانش‌آموز.
- تولید draft محتوا/سؤال با human review.
- usage، cost، latency و safety logs.
- evaluation dataset فارسی.

معیار پذیرش:
- تست‌های retrieval cross-tenant هیچ سندی را نشت ندهند.
- provider خاموش یا تعویض‌پذیر باشد.
- پاسخ‌های پرخطر و آزمون فعال مطابق policy محدود شوند.
- نمره نهایی بدون تأیید انسان ثبت نشود.
- quality benchmark قابل تکرار وجود داشته باشد.

## فاز 7 — گزارش، اعلان و تجاری‌سازی
خروجی‌ها:
- اعلان درون‌سامانه‌ای و provider adapters.
- گزارش حضور، پیشرفت و عملکرد.
- plans، subscriptions، entitlements و usage.
- branding و تنظیمات tenant.
- billing integration بر اساس provider منتخب.

معیار پذیرش:
- اعلان تکراری کنترل شود.
- گزارش‌ها از scope دسترسی خارج نشوند.
- محدودیت پلن در API enforce شود، نه فقط UI.

## فاز 8 — On-Premise و آماده‌سازی تولید
خروجی‌ها:
- Docker deployment package.
- backup/restore و upgrade procedure.
- observability stack و health/readiness probes.
- security review، load test و disaster recovery.
- مستندات نصب، عملیات و پشتیبانی.

معیار پذیرش:
- نصب از روی مستندات در محیط تمیز ممکن باشد.
- restore backup آزمایش شود.
- load test با سناریوی کلاس هم‌زمان اجرا شود.
- secrets، permissions، CORS، TLS، rate limits و logs بازبینی شوند.
- release checklist تکمیل شود.

## اولویت MVP
1. tenant/school + identity + roles
2. دانش‌آموز/معلم/والد و کلاس
3. برنامه هفتگی و تقویم
4. محتوای آفلاین + تکلیف
5. کلاس زنده با LiveKit
6. حضور و غیاب و اعلان پایه
7. AI teacher assistant محدود و کنترل‌شده
8. گزارش مدیریتی پایه

Marketplace محتوا، تحلیل پیش‌بینی‌کننده پیشرفته، native mobile کامل و چند provider پیچیده را به بعد از پایلوت موکول کن.

## Definition of Done

هر قابلیت فقط وقتی Done است که:
- مسیر UI و API واقعی کار کند.
- permission و tenant isolation تست شده باشد.
- migration و seed توسعه در صورت نیاز وجود داشته باشد.
- تست unit/integration/E2E متناسب اضافه شده باشد.
- error handling، logging و observability مناسب داشته باشد.
- مستندات و مثال API به‌روز باشند.
- هیچ mock یا TODO جای قابلیت اصلی را نگرفته باشد.
- lint، typecheck، test و build موفق باشند.
