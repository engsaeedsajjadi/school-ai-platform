# ADR-0019: کلاس زنده با LiveKit و جداسازی کنترل‌پلین از مدیا

- وضعیت: Accepted
- تاریخ: 2026-12-12
- فاز: 7 — Live Classroom

## زمینه
سامانه باید کلاس زنده چندمستاجری را با صدا، تصویر و اشتراک صفحه، چت، نظرسنجی، تخته، اتاق گروهی، دست بالا، حضور و غیاب رویدادمحور، ضبط با رضایت، اتصال مجدد و سنجش کیفیت شبکه پشتیبانی کند. اطلاعات هویتی و مجوز کاربران باید در School AI Platform بماند و LiveKit فقط مسئول رسانه و انتقال رویدادهای رسانه‌ای باشد.

## گزینه‌ها
1. ساخت WebRTC/SFU اختصاصی: هزینه و ریسک عملیاتی بالا و خارج از دامنه محصول.
2. LiveKit Cloud یا self-hosted با adapter واحد: امکان انتخاب محل میزبانی بدون تغییر domain/API.
3. سرویس ویدئویی اختصاصی دیگر: نیازمند adapter جدید و ارزیابی جداگانه.

## تصمیم
- LiveKit به‌عنوان SFU و media plane انتخاب می‌شود. استقرار Cloud و self-hosted از طریق یک adapter و تنظیمات محیطی پشتیبانی می‌شود؛ انتخاب deployment به معنی تأیید آمادگی تولید نیست.
- API سامانه control plane است: مجوز مدرسه/کلاس، مالک جلسه، زمان‌بندی، شرکت‌کنندگان مجاز، رضایت ضبط، صدور token، audit و attendance را کنترل می‌کند.
- نام room و identity در LiveKit فقط شناسه opaque و غیرقابل‌شناسایی (UUID/شناسه تصادفی) هستند. نام، ایمیل، شماره تلفن، شناسه دانش‌آموز و سایر PII در room، identity، metadata یا attributes ارسال نمی‌شوند.
- access token فقط سمت سرور صادر می‌شود؛ room محدود، roomJoin=true، TTL کوتاه و grant حداقلی دارد. دانش‌آموز حق مدیریت اتاق، ضبط یا حذف شرکت‌کننده ندارد. مجوز publish/subscribe با نقش و نوع جلسه تعیین می‌شود.
- رویدادهای LiveKit با WebhookReceiver رسمی SDK و بررسی JWT امضاشده و SHA-256 بدنه اعتبارسنجی می‌شوند. endpoint فقط application/webhook+json را می‌پذیرد، بدنه محدود دارد، رویداد تکراری را idempotent پردازش می‌کند و payload نامعتبر را رد می‌کند.
- attendance از رویدادهای join/leave معتبر ساخته می‌شود؛ داده webhook منبع حقیقت حضور رسانه‌ای است، نه eventهای مرورگر. رویدادها append-only و deduplicated هستند؛ زمان‌های ورود/خروج به‌صورت UTC ذخیره می‌شوند.
- چت، نظرسنجی، تخته، hand raise و breakout-room state در domain خود سامانه نگهداری می‌شوند؛ LiveKit data channel فقط مسیر realtime انتقال است. پیام/رأی/وضعیت باید از مجوز و اعتبارسنجی API عبور کند و در reconnect از API قابل بازیابی باشد.
- ضبط خاموش است مگر آنکه مدرسه policy و رضایت لازم را ثبت کند. شروع Egress فقط پس از بررسی رضایت تمام شرکت‌کنندگان موردنیاز و مجوز مدرسه ممکن است؛ eventهای ضبط و دسترسی به خروجی audit می‌شوند.
- SDK مرورگر با endpoint صدور token متصل می‌شود. reconnect، کیفیت اتصال و وضعیت device در UI نمایش داده می‌شود؛ رویدادهای client به‌تنهایی attendance قطعی محسوب نمی‌شوند.
- credentialهای LiveKit فقط در secret manager / environment سرور قرار می‌گیرند و هرگز به مرورگر، log یا response API برنمی‌گردند.

## مدل دامنه پیشنهادی
- live_sessions: tenant/school/classroom/teacher assignment، عنوان، وضعیت، زمان برنامه‌ریزی‌شده، room opaque، تنظیمات و نسخه ردیف.
- live_session_participants: کاربر مجاز، نقش جلسه، مجوز publish، وضعیت حضور و زمان‌های اولین/آخرین اتصال.
- live_session_events: شناسه رویداد provider، نوع، زمان provider/دریافت، payload پاک‌سازی‌شده و کلید deduplication؛ append-only.
- live_session_consents: رضایت ضبط/پردازش رسانه با actor، زمان، متن policy و نسخه.
- live_session_messages, live_session_polls, live_session_poll_options, live_session_votes, live_session_rooms: قابلیت‌های تعاملی با tenant/school FK و RLS.

## امنیت و حریم خصوصی
- RLS اجباری روی تمام جدول‌های tenant-owned و FKهای ترکیبی tenant/school.
- هر endpoint علاوه بر tenant context، رابطه کاربر با کلاس و جلسه را بررسی می‌کند؛ داشتن شناسه جلسه مجوز نیست.
- webhook تنها ورودی مجاز provider است؛ secret، token و payload حساس در log ثبت نمی‌شود.
- محدودیت اندازه body، rate limit، timestamp/expiry validation، deduplication و idempotency اجباری‌اند.
- ضبط پیش‌فرض خاموش، رضایت قابل ممیزی، retention و حذف مطابق سیاست حفاظت داده کودک.
- room و participant identifiers فاقد PII هستند؛ مستندات LiveKit نیز توصیه می‌کند identity و room name شامل PII نباشند.

## پیامدها
- dependency رسمی Python به نام livekit-api برای صدور token، اعتبارسنجی webhook و Egress/Room API ارزیابی و با نسخه قفل‌شده اضافه می‌شود.
- تست‌های واحد token claims و webhook، تست integration با LiveKit واقعی، تست تکرار webhook، cross-tenant و نقش‌ها، و E2E مرورگر ضروری‌اند.
- اجرای تولیدی نیازمند URL، API key/secret، TLS، webhook URL و تصمیم Cloud یا self-hosted است.
- قابلیت‌های رسانه‌ای بدون endpoint واقعی LiveKit صرفاً با تست قراردادی قابل تأییدند و تا اجرای integration واقعی VERIFIED نمی‌شوند.

## Migration plan
- migration جدید پس از 0011، ایجاد جدول‌ها و indexهای deduplication و attendance.
- downgrade فقط در محیط توسعه/آزمایش؛ در production داده‌های attendance و consent بدون backup حذف نمی‌شوند.
- تغییر provider فقط در adapter انجام می‌شود و شناسه‌های domain باقی می‌مانند.

## یادداشت‌های پیاده‌سازی (فاز 7، PR #9)
- **حضور برای هر اتصال**: هر join با `sid` شرکت‌کننده LiveKit یک بازه است؛ جمع حضور اجتماع بازه‌هاست، پس دو زبانه یا قطع و وصل زمان را دو بار نمی‌شمارد. رویداد `participant_left` گم‌شده با `room_finished` یا پایان جلسه بسته می‌شود.
- **اتاق‌ها**: `auto_create` در LiveKit خاموش فرض شده؛ اتاق اصلی هنگام شروع و اتاق‌های گروهی هنگام باز شدن ساخته و هنگام بستن یا پایان جلسه حذف می‌شوند.
- **نفوذی**: هر شرکت‌کننده‌ای که در roster نیست یا اخراج شده، با دریافت webhook از اتاق برداشته می‌شود (`live.intruder_removed`). استثنا فقط ضبط‌کننده همین جلسه است: `kind = EGRESS` (فقط با secret سرور امضا می‌شود) **و** identity برابر `egress_id` ضبطی در حال اجرای همین جلسه. بدون این استثنا ضبط هرگز شروع نمی‌شد (با Egress واقعی پیدا شد).
- **data channel**: مرورگر دانش‌آموز اجازه انتشار data ندارد؛ چت، نظرسنجی، تخته و دست بالا از API و PostgreSQL می‌گذرند و سرور فقط اعلان «تغییر کرد» در اتاق می‌فرستد.
- **Permissions-Policy**: سرتیتر سند است، پس فقط مسیر `/t/*/live/*` دوربین، میکروفون و اشتراک صفحه را برای `self` باز می‌کند و پیوندهای ورود به کلاس بارگذاری کامل صفحه انجام می‌دهند (جابه‌جایی سمت کاربر policy بسته صفحه قبلی را نگه می‌دارد).
- **ضبط**: Egress از نوع room composite مستقیم به bucket خصوصی می‌نویسد (`live/{tenant}/{school}/{session}/{recording}.mp4`)؛ وضعیت از webhookهای `egress_*` به‌روز می‌شود؛ برداشتن رضایت معلم ضبط در حال اجرا را متوقف می‌کند؛ ضبط تازه بدون رضایت همه شروع نمی‌شود.
- **سلامت**: `GET /platform/health/media` جدا از `/ready` است تا قطع LiveKit بقیه سامانه را از سرویس خارج نکند.
- **تست**: CI سرور LiveKit v1.14.0 و Egress v1.12.0 واقعی را با کلیدهای تصادفی همان اجرا بالا می‌آورد؛ تست‌های `test_live_livekit.py` و E2E `live.spec.ts` روی آن‌ها اجرا می‌شوند.

## پیام خصوصی، فایل و مهمان (REM-008، migration 0022، D-101 تا D-103)
- **پیام خصوصی** نوع `private` در `live_messages` با `recipient_participant_id` است. CHECKها در پایگاه داده: گیرنده فقط برای پیام خصوصی و نه خود فرستنده. قاعده «یک طرف کادر» در سرویس است. غیرکادر در `state` فقط پیام‌هایی را می‌بیند که خودش فرستاده یا گرفته است. صف بازبینی `GET /schools/{sid}/live-sessions/{id}/private-messages` فقط برای `safeguarding.manage`.
- **فایل** در `live_files` (کلید ذخیره‌ساز یکتا، sha256) با همان مسیر امضاشده محتوا (`register_file_kind("lf")`). حذف شیء در صف کار است.
- **مهمان** هویت جدا از کاربران دارد: `live_guest_invites` (hash لینک) و `live_guests` (hash اعتبار مهمان، وضعیت waiting/admitted/denied/removed). اعتبار مهمان با سرتیتر `X-Live-Guest-Token` و بدون کوکی فرستاده می‌شود. identity در LiveKit `guest-<id>` است؛ webhook هر `guest-*` پذیرفته‌نشده یا در اتاق دیگر را مثل نفوذی بیرون می‌اندازد. صفحه `/live-guest` فقط دوربین و میکروفون را در Permissions-Policy باز می‌کند.
