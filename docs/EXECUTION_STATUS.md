# وضعیت اجرا (Execution Status)

آخرین به‌روزرسانی: 2026-12-11 (UTC)
Branch فاز جاری: `feat/phase-6b-exams` (PR #8، روی `main`). PRهای #1 تا #7 (فازهای 0 تا 6a) در `main` ادغام شده‌اند.
فاز جاری: **6b — بانک سؤال و آزمون** پیاده و تست شد؛ با آن فاز 6 کامل است. بعدی: **فاز 7** (کلاس آنلاین). نقشه راه در بخش ۶ و تصمیم‌ها در [DECISION_LOG](DECISION_LOG.md).

## فاز 6b — آنچه ساخته شد

| بخش (نسخه ۲، بند ۹) | محتوا |
|---|---|
| Question Bank | بانک در سطح مدرسه با دسته، برچسب موضوعی، سختی و جست‌وجو؛ بایگانی بانک و سؤال؛ ویرایش فقط برای سازنده یا کادر (D-46). |
| ۸ نوع سؤال | چهارگزینه‌ای، چندپاسخی (همه یا هیچ یا نمره جزئی)، تشریحی (سقف کلمه)، جای خالی (`___`، چند پاسخ پذیرفتنی)، درست/نادرست، جورکردنی، پاسخ کوتاه (یکسان‌سازی ی/ک و ارقام فارسی)، تصویری (تصویر در object storage با لینک کوتاه‌عمر) (D-48). |
| Exams | آزمون روی تخصیص معلم؛ افزودن رونوشت سؤال از بانک یا **انتخاب تصادفی** با فیلتر؛ بارم و ترتیب؛ شروع و پایان، مدت، دفعات (بهترین یا آخرین)، **به‌هم‌ریختن سؤال‌ها و گزینه‌ها** برای هر دانش‌آموز، سیاست نمایش نتیجه، آزمون مهم؛ پس از انتشار سؤال‌ها و زمان‌بندی قفل (ADR-0018). |
| Attempts | شروع idempotent (قفل advisory و index یکتای جزئی)؛ مهلت سروری = کمترِ «شروع + مدت» و «پایان آزمون» با مهلت اضافه شبکه؛ ذخیره پاسخ با **revision** (ذخیره قدیمی‌تر بی‌اثر)؛ پایان خودکار در مهلت؛ قفل پاسخ پس از پایان؛ کلید هرگز در برگه در حال پاسخ نیست. |
| Grading | تصحیح خودکار ۷ نوع؛ تشریحی دستی با بازخورد؛ آزمون مهم تا تأیید معلم نهایی نمی‌شود؛ تغییر نمره **دلیل** می‌خواهد و در `exam_score_events` (append-only) و audit می‌ماند. |
| Analytics | میانگین، میانه، کمینه، بیشینه، توزیع پنج‌بازه‌ای (بهترین یا آخرین attempt هر دانش‌آموز)، و برای هر سؤال پاسخ‌ها، میانگین نمره، درصد درست و شمار هر گزینه. |
| داده | migration 0011: ۹ جدول با RLS اجباری، trigger `exam_score_events_append_only`. |
| وب | «بانک سؤال و آزمون» برای معلم و کادر (بانک، دسته، ویرایشگر ۸ نوع با بارگذاری تصویر، فیلتر و صفحه‌بندی، ساخت آزمون، افزودن دستی و تصادفی، انتشار، بستن، اعلام نتیجه، تصحیح با دلیل تغییر، تاریخچه نمره، تحلیل)؛ «آزمون‌های من» برای دانش‌آموز (شروع یا ادامه، تایمر با ساعت سرور، ذخیره خودکار، پایان با تأیید، نتیجه و کلید وقتی مجاز است). |
| مجوز | همان `assessment.manage` و `assessment.author` (D-43) ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md). |

## فاز 6b — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| بررسی | نتیجه |
|---|---|
| pytest (PostgreSQL واقعی با نقش غیرمدیر و RLS، SeaweedFS واقعی) | ۲۵۹ تست پاس (۱۵ تست جدید: ۶ تست واحد انواع سؤال و یکسان‌سازی فارسی؛ ۹ تست یکپارچه: اعتبارسنجی و اشتراک بانک، رونوشت و انتخاب تصادفی، چرخه کامل با کلید پنهان و ذخیره با revision، مهلت و سقف دفعات و بازه، **شروع هم‌زمان با چند رشته فقط یک attempt**، آزمون مهم و دلیل تغییر نمره، تحلیل، دسترسی تصویر، cross-tenant و نقش‌ها) |
| ruff، ruff format، mypy | تمیز |
| alembic upgrade / check / downgrade 0010 / upgrade | موفق؛ `alembic check` بدون تفاوت |
| Vitest | ۸۷ تست در ۱۶ فایل پاس (جدید: متن پاسخ و کلید جورکردنی با token؛ اعتبارسنجی ویرایشگر سؤال و قالب داده ارسالی؛ ذخیره خودکار با revision و پایان با تأیید؛ با axe) |
| tsc، ESLint، `next build` | تمیز |
| Playwright E2E (دسکتاپ و موبایل) | ۲۲ از ۲۲ پاس. سناریوی جدید: معلم بانک و چهار نوع سؤال (تصویری با بارگذاری، درست/نادرست، پاسخ کوتاه، تشریحی) می‌سازد؛ انتشار بدون سؤال رد می‌شود؛ سؤال‌ها را اضافه و منتشر می‌کند؛ دانش‌آموز شروع می‌کند، تصویر را می‌بیند، پاسخ می‌دهد، ذخیره خودکار انجام می‌شود، صفحه را بارگذاری دوباره می‌کند و پاسخ‌ها می‌مانند، و آزمون را پایان می‌دهد؛ معلم تشریحی را تصحیح می‌کند، تغییر نمره بدون دلیل رد و با دلیل ثبت و در تاریخچه دیده می‌شود؛ دانش‌آموز نمره را می‌بیند. |
| gitleaks | بدون نشتی |
| وابستگی جدید | ندارد |

## فاز 6b — Done / Not Done

- Done: چرخه کامل آزمون (بانک، ساخت، انتشار، شروع، ذخیره، پایان، تصحیح خودکار و دستی، تغییر نمره با دلیل، نمایش نتیجه، تحلیل)؛ پاسخ فقط در بازه مجاز؛ ارسال تکراری کنترل می‌شود؛ پایان در مهلت؛ سقف دفعات؛ قفل پاسخ؛ هیچ‌کس پاسخ دیگری را نمی‌بیند؛ آزمون مهم بدون معلم نهایی نمی‌شود. با 6a، پذیرش فاز 6 («چرخه کامل تکلیف و آزمون، امنیت پاسخ و نمره، تأیید معلم در ارزیابی AI») برآورده است.
- Not Done (آگاهانه، D-52): آزمون برای دانش‌آموزان انتخابی و زمان اضافه فردی؛ تصحیح تشریحی با AI (فاز 9)؛ آزمون آفلاین (فاز 11)؛ ضدتقلب و نظارت؛ ورود و خروج سؤال (QTI/اکسل)؛ نمای ولی (فاز 8).

## فاز 6b — ریسک‌ها و پیش‌فرض‌ها

- همه انتخاب‌هایی که مالک محصول باید می‌کرد با پیش‌فرض قابل تغییر بسته شدند (D-46 تا D-51): بانک مشترک مدرسه، انتخاب تصادفی هنگام ساخت آزمون، یک بار شرکت با «بهترین نمره»، نتیجه پس از بسته شدن آزمون، مهلت اضافه ۳۰ ثانیه (`SCHOOL_EXAM_GRACE_SECONDS`).
- ذخیره پاسخ به شبکه نیاز دارد؛ قطع طولانی در آخر وقت ممکن است پاسخ‌های آخر را ذخیره نکند (وب دوباره تلاش می‌کند و وضعیت ذخیره را نشان می‌دهد).
- پایان خودکار lazy است: attempt دیرشده تا اولین دسترسی بعدی در پایگاه داده «در حال پاسخ» می‌ماند، ولی هیچ پاسخی پس از مهلت پذیرفته نمی‌شود و همه گزارش‌ها پیش از خواندن آن را نهایی می‌کنند.

## فاز 6a — آنچه ساخته شد

| بخش (نسخه ۲، بند ۸) | محتوا |
|---|---|
| Assignments | تکلیف فردی یا گروهی روی یکی از تخصیص‌های معلم؛ برای کل کلاس یا دانش‌آموزان انتخابی با **یادداشت ویژه** هر کدام؛ مهلت (باید در آینده باشد)، پذیرش با تأخیر تا زمان مشخص یا تا بسته شدن؛ پیش‌نویس، انتشار، بستن؛ حذف فقط پیش از اولین ارسال. |
| Attachments | پیوست معلم و فایل‌های ارسال در object storage فاز 5 با تشخیص نوع واقعی (PDF، DOCX، PPTX، تصویر؛ در ارسال صدا هم)، سقف حجم و تعداد قابل تنظیم؛ دانلود فقط با لینک کوتاه‌عمر که هر بار مجوز را می‌سنجد. |
| Submissions | هر ارسال یک **نسخه تغییرناپذیر** (متن، عکس دست‌نوشته، فایل، صدا)؛ ویرایش تا مهلت = نسخه جدید؛ **idempotent** با `client_op_id` (تکرار هم‌زمان نسخه دوم نمی‌سازد)؛ وضعیت ارسال شده، برگشت برای اصلاح (با یادداشت و مهلت دوباره) و نمره‌خورده؛ علامت تأخیر. |
| Rubrics | روبریک با معیارهای مرتب و امتیاز؛ پس از استفاده منجمد (فقط بایگانی). |
| Grades | نمره عددی یا جمع امتیاز معیارها با بازخورد؛ همیشه ثبت انسانی (ADR-0017)؛ تغییر نمره **دلیل** می‌خواهد، در audit و تاریخچه append-only (trigger) می‌ماند؛ کار گروهی یک نمره برای همه اعضا (D-42). |
| گزارش | وضعیت ارسال هر دانش‌آموز یا گروه، تعداد ارسال، تأخیر، ارسال‌نشده و نمره‌خورده در هر تکلیف و در گزارش مدرسه. |
| داده | migration 0010: ۱۳ جدول با RLS اجباری، trigger `grade_events_append_only`. |
| وب | «تکالیف و نمره‌ها» برای معلم و کادر (ساخت، گروه‌ها، پیوست، انتشار، بررسی نسخه‌ها، برگرداندن، نمره با روبریک، تاریخچه نمره، روبریک‌ها، گزارش)؛ «تکالیف من» برای دانش‌آموز (یادداشت ویژه، پیوست‌ها، معیارها، ارسال متن و فایل از گوشی، نسخه‌ها، بازخورد و نمره). |
| مجوز (D-43) | `assessment.manage` و `assessment.author` ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md). |

## فاز 6a — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| بررسی | نتیجه |
|---|---|
| pytest (PostgreSQL واقعی با نقش غیرمدیر و RLS، SeaweedFS واقعی) | ۲۴۴ تست پاس (۱۳ تست جدید تکلیف: cross-tenant، معلم کلاس دیگر، دانش‌آموز خارج از مخاطب، مهلت و تأخیر، ارسال هم‌زمان idempotent با ۴ رشته، فایل جعلی، نمره با روبریک، تغییر نمره بدون دلیل، trigger append-only، روبریک منجمد، گروه) |
| ruff، ruff format، mypy | تمیز |
| alembic upgrade / check / downgrade 0009 / upgrade | موفق؛ `alembic check` بدون تفاوت |
| Vitest | ۸۴ تست در ۱۵ فایل پاس (جدید: اعتبارسنجی تکلیف و نمره روبریک، ارسال دوباره با همان `client_op_id` پس از قطع شبکه؛ با axe) |
| tsc، ESLint، `next build` | تمیز |
| Playwright E2E (دسکتاپ و موبایل) | ۲۰ از ۲۰ پاس. سناریوی جدید: معلم روبریک و تکلیف با پیوست و یادداشت ویژه می‌سازد و منتشر می‌کند؛ دانش‌آموز متن و عکس می‌فرستد و فایل را با لینک کوتاه‌عمر باز می‌کند؛ معلم برمی‌گرداند؛ دانش‌آموز نسخه ۲ را می‌فرستد؛ معلم با روبریک نمره می‌دهد، تغییر بدون دلیل رد می‌شود و با دلیل ثبت و در تاریخچه دیده می‌شود؛ دانش‌آموز نمره و بازخورد را می‌بیند و ارسال بسته است. |
| gitleaks | بدون نشتی |
| وابستگی جدید | ندارد |

## فاز 6a — Done / Not Done

- Done: چرخه کامل تکلیف (ساخت، انتشار، ارسال، برگشت، ارسال دوباره، نمره، تغییر نمره با دلیل)؛ نسخه‌ها نگه داشته می‌شوند؛ نوع و حجم فایل کنترل می‌شود؛ دسترسی فایل با لینک امضاشده؛ تغییر نمره audit می‌شود؛ معلم فقط کلاس‌های خود را می‌بیند؛ نمره فقط انسانی (پایه تأیید معلم برای AI).
- Not Done (آگاهانه، D-45): بانک سؤال و آزمون (6b)؛ پیشنهاد نمره با AI (فاز 9)؛ نمای ولی (فاز 8)؛ ارسال آفلاین تکلیف (فاز 11)؛ اعلان مهلت و نمره (فاز 8)؛ HEIC.

## فاز 6a — ریسک‌ها و پیش‌فرض‌ها

- طبق دستور مالک (D-39)، موارد باز با پیش‌فرض قابل تغییر بسته شدند: LICENSE «همه حقوق محفوظ» (D-20)، نظارت منطقه‌ای فقط داخل tenant، آستانه قفل حساب از env، آخر هفته جمعه و تعطیلات از UI (D-40).
- نسخه‌ها و فایل‌های ارسال حذف نمی‌شوند؛ مدت نگهداری در فاز 12 (Data Retention) تعیین می‌شود.
- فایل‌ها برای ویروس اسکن نمی‌شوند (مثل فاز 5)؛ فقط نوع واقعی بررسی و فایل اجرایی/HTML رد می‌شود.

## فاز 5 — آنچه ساخته شد

| بخش (نسخه ۲) | محتوا |
|---|---|
| Content Management و Lessons (D-33، D-34) | محتوا از نوع ویدئو، صوت، PDF، اسلاید، جزوه، تصویر و درسنامه متنی؛ پیش‌نویس، انتشار، بایگانی، حذف (با پیشرفت: 409)؛ بازه زمانی دسترسی، «الزامی» و «قابل ذخیره آفلاین»؛ مخاطب = کلاس‌ها. مدیر محتوا و کادر مدرسه همه محتوا را مدیریت می‌کنند، معلم فقط برای کلاس‌های خود و موارد خود. |
| Content Categories | دسته‌بندی ساخت‌یافته با درس، پایه، دوره و سرفصل فاز 4؛ دوره یا سرفصلی که محتوا دارد حذف نمی‌شود. |
| File Storage (ADR-0015، D-37) | S3 با SeaweedFS در Compose و CI؛ bucket خصوصی؛ بارگذاری از API با تشخیص نوع واقعی فایل (HTML/SVG هرگز) و sha256؛ هر بارگذاری یک نسخه؛ دانلود با token یک‌ساعته از `/api/v1/files/{token}` با Range، nosniff و CSP sandbox؛ پاک‌کردن فایل‌ها با کار پس‌زمینه. |
| Learning Paths | مسیر یادگیری مرتب از محتواها برای یک مدرسه (اختیاری: یک دوره)؛ دانش‌آموز فقط موارد قابل مشاهده خود را در مسیر می‌بیند. |
| Learning Progress | درصد، موقعیت پخش، زمان صرف‌شده و «تمام‌شده»، با ادغام بدون از دست رفتن داده؛ یادداشت شخصی؛ گزارش پیشرفت هر محتوا برای کادر. |
| Offline Queue، Sync Engine، Conflict Resolution (ADR-0016) | `POST /sync` با `op_id` و نتیجه ذخیره‌شده (تکرار = همان نتیجه با `duplicate`)؛ `GET /sync/changes` با cursor تراکنشی `xid8`؛ یادداشت هم‌زمان = تعارضی که دانش‌آموز حل می‌کند. |
| PWA، Service Worker، IndexedDB، Cache (D-38) | صفحه «یادگیری من» (`/learn`) بدون اتصال باز می‌شود؛ داده دستگاه با AES-GCM و کلید غیرقابل استخراج رمز می‌شود و ۱۴ روز اعتبار دارد؛ فایل‌های ذخیره‌شده در Cache Storage با پخش Range؛ Background Sync؛ پاک‌شدن با خروج یا ورود حساب دیگر؛ manifest نصب. |
| داده | migration 0009: نه جدول با RLS اجباری، trigger `stamp_change_xid`، قید یکتای جدید روی سرفصل‌ها. |
| وب (کادر) | بخش «محتوای آموزشی» در فضای سازمان: ساخت، بارگذاری نسخه، مخاطب، انتشار/بایگانی/حذف، نسخه‌ها، گزارش پیشرفت، ویرایشگر مسیر یادگیری. |

## فاز 5 — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| بررسی | نتیجه |
|---|---|
| pytest (PostgreSQL واقعی با نقش غیرمدیر و RLS، SeaweedFS واقعی) | ۲۳۱ تست پاس (۲۴ تست جدید LMS: مجوز و cross-tenant، نوع فایل جعلی، Range، token منقضی، جعلی، با audience ورود یا tenant دیگر، idempotency هم‌زمان، ادغام پیشرفت، تعارض یادداشت، cursor تغییرات) |
| ruff، ruff format، mypy | تمیز |
| alembic upgrade / check / downgrade 0008 / upgrade | موفق؛ `alembic check` بدون تفاوت |
| Vitest | ۸۲ تست در ۱۴ فایل پاس (۱۲ تست جدید: رمزنگاری at-rest، انقضا، پاک‌شدن با حساب دیگر، صف و تکرار، تعارض، همگام‌سازی هم‌زمان، رابط یادگیری با axe) |
| tsc، ESLint، `next build` | تمیز |
| Playwright E2E (پایگاه داده تازه، دسکتاپ و موبایل) | ۱۸ از ۱۸ پاس. سناریوی جدید: ساخت و انتشار درسنامه و PDF، رد PDF جعلی، ذخیره آفلاین، **قطع شبکه و بارگذاری دوباره صفحه**، تمام‌کردن درس و یادداشت بدون اتصال، سرو فایل آفلاین با 206، ویرایش هم‌زمان یادداشت از دستگاه دوم، اتصال دوباره و همگام‌سازی، حل تعارض، پاک‌شدن IndexedDB با خروج |
| CI روی PR #6 (پیش از کار وب) | سبز در هر چهار job |
| gitleaks | بدون نشتی |
| وابستگی جدید | `boto3` 1.44.23 (Apache-2.0)؛ dev: `types-boto3[s3]` (MIT)، `fake-indexeddb` 6.2.9 (Apache-2.0)؛ image `chrislusf/seaweedfs:4.57` (Apache-2.0) |

دو باگ که فقط E2E واقعی پیدا کرد و رفع شد: یادداشتی که در میانه یک همگام‌سازی ذخیره می‌شد تا دور بعد (یک دقیقه) ارسال نمی‌شد، و حل تعارض همگام‌سازی را شروع نمی‌کرد. هر دو اکنون تست واحد و E2E دارند.

## فاز 5 — Done / Not Done

- Done: محتوای مجاز بدون اتصال باز و استفاده می‌شود؛ فعالیت‌ها پس از اتصال خودکار همگام می‌شوند؛ ارسال تکراری داده تکراری نمی‌سازد (تست هم‌زمان در پایگاه داده)؛ تعارض یادداشت حل‌شدنی است؛ فایل‌ها خصوصی و tenant-جدا هستند.
- Not Done (آگاهانه): تمرین تعاملی و آزمون (فاز 6، D-33)؛ نمای ولی از پیشرفت (فاز 8، D-35)؛ برچسب آزاد برای محتوا؛ تبدیل و فشرده‌سازی ویدئو (transcode) و پخش تطبیقی HLS؛ اسکن ویروس فایل‌های بارگذاری‌شده (نیاز به سرویس جدا، مثلاً ClamAV، در فاز 13)؛ اپ موبایل آفلاین (فاز 11).

## فاز 5 — ریسک‌ها و تصمیم‌های باز

- ترافیک فایل از API عبور می‌کند؛ ظرفیت با ویدئوی سنگین در فاز 13 اندازه‌گیری می‌شود (ADR-0015).
- فایل‌های ذخیره‌شده آفلاین رمز نمی‌شوند (محتوای آموزشی است، D-38). اگر محتوای محرمانه مدرسه هم آفلاین شود، این تصمیم باید بازبینی شود.
- Background Sync فقط در مرورگرهای Chromium هست؛ در Safari و Firefox همگام‌سازی با باز بودن صفحه انجام می‌شود.
- تصمیم‌های D-32 تا D-36 «Assumed» هستند و با تأیید مالک محصول «Decided» می‌شوند.

## فاز 4 — آنچه ساخته شد

| بخش | محتوا |
|---|---|
| برنامه هفتگی (D-27، ADR-0014) | `schedules` برای یک سال یا نیمسال، چند پیش‌نویس و فقط یک برنامه فعال (فعال‌کردن، قبلی را بایگانی می‌کند؛ بایگانی فقط‌خواندنی). `schedule_entries` روی تخصیص معلم (کلاس + درس + معلم)، روز هفته شمسی و ساعت شروع/پایان و مکان. |
| تشخیص تداخل | سه exclusion constraint با `btree_gist` تداخل همان کلاس، همان معلم و همان مکان را در پایگاه داده رد می‌کنند؛ API پیش از درج، زنگ‌های متداخل را با `409 schedule_conflict` و نوع تداخل برمی‌گرداند. زنگ‌های پشت‌سرهم مجازند. تخصیصی که زنگ دارد حذف نمی‌شود. |
| تعطیلات (D-29) | سطح مدرسه و سراسری tenant؛ تعطیلی سراسری فقط با مجوز برنامه‌ریزی در کل tenant. |
| تقویم (D-28) | `GET …/calendar` روز به روز: روز هفته (شنبه = ۰)، جمعه تعطیل، تعطیلات، نیمسال، روز آموزشی؛ برای همه اعضای مدرسه (دانش‌آموز و ولی هم). UI ماه شمسی را با ارقام فارسی نشان می‌دهد. |
| برنامه شخصی | `GET /my-timetable` برای معلم و دانش‌آموز از برنامه‌های **فعال**؛ برنامه نیمسالی فقط در بازه نیمسال (منطقه زمانی مدرسه). |
| دوره و سرفصل (D-30) | `courses` (درس × پایه × سال) و `curriculum_units` با ترتیب پیوسته (افزودن به انتها، جابه‌جایی، حذف با شماره‌گذاری دوباره). |
| مجوز | `academics.planning.manage` برای مدیر سازمان، مدیر مدرسه، مدیر آموزشگاه و معاون آموزشی؛ خواندن با `academics.read`. همه نوشتن‌ها audit می‌شوند. |
| داده | migration 0008 (پنج جدول، RLS اجباری، قیدهای یکتای ترکیبی جدید روی `terms` و `teacher_assignments`)؛ تست عمومی RLS برای همه جدول‌های دارای `tenant_id`. |
| وب | بخش «برنامه‌ریزی آموزشی»: برنامه‌ها و زنگ‌ها با نمای روزهای هفته و فیلتر کلاس، نمایش زنگ متداخل، تعطیلات با تاریخ شمسی، تقویم ماهانه شمسی، دوره‌ها و سرفصل‌ها با جابه‌جایی؛ بخش «برنامه هفتگی من» برای معلم و دانش‌آموز. ورود ساعت با ارقام فارسی هم پذیرفته می‌شود. |

## فاز 4 — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| بررسی | نتیجه |
|---|---|
| pytest (PostgreSQL واقعی، نقش غیرمدیر با RLS) | ۲۰۷ تست پاس (۲۰ تست جدید فاز 4، به‌علاوه ماتریس مجوز برای همه نقش‌ها) |
| ruff، ruff format، mypy (src و tests) | تمیز |
| alembic upgrade / check / downgrade 0007 / upgrade | موفق؛ `alembic check` بدون تفاوت |
| Vitest | ۷۰ تست در ۱۲ فایل پاس (۸ تست جدید، با axe) |
| tsc، ESLint | تمیز |
| Playwright E2E (پایگاه داده تازه، دسکتاپ و موبایل) | ۱۶ از ۱۶ پاس؛ سناریوی جدید: ساخت برنامه، رد زنگ متداخل با نمایش «همان معلم»، فعال‌سازی، تعطیلی با تاریخ شمسی، دوره و جابه‌جایی سرفصل، برنامه شخصی معلم (هر دو کلاس) و دانش‌آموز (فقط کلاس خود) |
| gitleaks | بدون نشتی |
| وابستگی جدید | هیچ بسته جدیدی؛ فقط افزونه `btree_gist` از contrib خود PostgreSQL (PostgreSQL License) |

## فاز 4 — Done / Not Done

- Done: برنامه هفتگی واقعی ثبت و مشاهده می‌شود (کادر، معلم، دانش‌آموز)؛ تداخل کلاس، معلم و مکان شناسایی و رد می‌شود (API و پایگاه داده)؛ تاریخ‌ها و تقویم شمسی درست نمایش داده می‌شوند؛ تعطیلات، تقویم، دوره‌ها و سرفصل‌ها.
- Not Done (آگاهانه، D-31): برنامه فرزند برای ولی (فاز 8)، تداخل معلم بین دو مدرسه، الگوی زنگ ثابت مدرسه، تنظیم آخر هفته برای هر مدرسه (D-28)، فهرست آماده تعطیلات رسمی (D-29).

## فاز 4 — ریسک‌ها و تصمیم‌های باز

- تست E2E «زبان و تم» زیر بار موازی دو بار خطای contrast گرفت و در اجرای جداگانه و اجرای کامل بعدی پاس شد؛ احتمالاً نمونه‌برداری axe در میانه transition رنگ است. زیر نظر است.
- همه تصمیم‌های این فاز «Assumed» هستند (D-27 تا D-31) و با تأیید مالک محصول «Decided» می‌شوند.

## فاز 3b — آنچه ساخته شد

| بخش | محتوا |
|---|---|
| تأیید ولی و رضایت‌ها (D-17، D-26) | رابطه ولی–دانش‌آموز `pending` → تأیید کادر با روش (مدارک حضوری، سوابق، نامه رسمی) → `active`؛ ولی تا تأیید هیچ داده‌ای نمی‌بیند. `consent_records` append-only (trigger) برای پردازش داده، ضبط کلاس، دستیار AI و انتشار تصویر، با نسخه متن سیاست؛ سابقه برای کادر (`tenant.consents.read`). |
| صف کار پس‌زمینه (ADR-0012) | `background_jobs` روی PostgreSQL با SKIP LOCKED، outbox در همان تراکنش، retry با backoff، بازپس‌گیری job مرده، job زمان‌دار (`run_after`)، `school-api worker` و سرویس Compose. |
| import اکسل | قالب نمونه، بارگذاری (۲MB، ضد zip-bomb، `defusedxml`)، اعتبارسنجی پس‌زمینه با شماره ردیف واقعی، تکراری‌ها، تأیید و ثبت، رمز موقت فقط یک‌بار برای بارگذارنده (CSV رمزنگاری‌شده، حذف خودکار پس از ۲۴ ساعت حتی بدون دریافت)، اجبار تغییر رمز در اولین ورود. |
| پروفایل‌ها | پروفایل دانش‌آموز (شماره دانش‌آموزی، تاریخ تولد شمسی) و معلم (کد پرسنلی، تخصص، مدرک)؛ نام و موبایل توسط خود کاربر؛ فقط نقش‌های داخل scope بیننده نمایش داده می‌شوند. |
| گزارش‌های چندسطحی | `GET /reports/overview` (`reports.read`): برای هر مدرسه، منطقه (جمع زیرشاخه) و کل سازمان: دانش‌آموز، معلم، کلاس فعال، ثبت‌نام، بدون کلاس، کلاس بدون معلم، ولی تأییدشده/در انتظار. فقط شمارش، بدون PII؛ منطقه فقط وقتی که همه زیرشاخه‌اش در scope باشد. |
| زبان و تم (ADR-0013) | همه صفحه‌ها فارسی (RTL) و انگلیسی (LTR)؛ تاریخ شمسی در فارسی و میلادی در انگلیسی؛ حالت سیستم/روشن/تیره؛ ترجیح روی حساب (`users.locale`، `users.theme`) و دستگاه، بدون چشمک. |
| رفع یافته‌های بازبینی | PR #1: پراکسی لبه Caddy برای IP واقعی کاربر (جعل `X-Forwarded-For` و سطل مشترک محدودیت ورود)، تداخل ایمیل مالک. PR #2: نقش برای حساب غیرفعال، ثبت رد MFA در audit، رقابت ساخت حساب، صفحه‌بندی مستأجرها. PR #3: MFA برای نوشتن آموزشی، درس پایه‌دار فقط برای همان پایه. PR #4: دامنه مدرسه در import، حذف رمزهای منقضی، دامنه پروفایل، شماره ردیف. |

Migrationها: `0004` (تأیید ولی و رضایت)، `0005` (jobها و import)، `0006` (پروفایل‌ها)، `0007` (ترجیح زبان و تم)، همه با RLS و downgrade.

## فاز 3b — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-11)

| فرمان | نتیجه |
|---|---|
| `ruff check` / `ruff format --check` / `mypy` strict | پاس |
| `pytest` روی PostgreSQL 16 + Redis 7، API با نقش غیر superuser | **187 passed** (3a: 131) |
| `alembic upgrade head` / `check` / `downgrade 0005` / `upgrade head` | پاس |
| `pnpm lint` / `typecheck` | پاس |
| `pnpm test` (Vitest + axe-core) | **62 passed** (3a: 49) |
| Playwright روی stack واقعی (API با `school_app`، worker، دیتابیس تازه)، دسکتاپ و موبایل | **14 passed**: ورود، ساخت مستأجر، فضای مدرسه، ساختار آموزشی، import اکسل تا اولین ورود و تغییر رمز، تأیید ولی و رضایت و گزارش، زبان و تم بین دو دستگاه با axe در حالت تیره |
| `pip-audit` / `pnpm audit` / gitleaks (تاریخچه کامل) / گیت مجوزها | بدون آسیب‌پذیری / بدون آسیب‌پذیری / بدون نشت / پاس |
| وابستگی‌های جدید | `openpyxl` 3.1.5 (MIT)، `defusedxml` 0.7.1 (PSF-2.0)، `python-multipart` 0.0.34 (Apache-2.0)؛ image `caddy:2.11.9-alpine` (Apache-2.0). |
| Caddy و Next.js (رفتار `X-Forwarded-For`) | با سرور echo آزموده شد: Next بدون پراکسی سرآیندی نمی‌سازد و مقدار کاربر را عبور می‌دهد؛ Caddy مقدار جعلی را با نشانی اتصال جایگزین می‌کند. `docker compose up` در این محیط اجرا نشد (Docker daemon نیست). |

## فاز 3b — Done / Not Done

Done (با شواهد بالا): همه موارد بند «Not Done در 3a».

Not Done / محدودیت‌ها:
- **کد ملی** ذخیره نمی‌شود (حداقل‌سازی داده): شماره دانش‌آموزی و کد پرسنلی کافی است. اگر الزام قانونی باشد، با رمزنگاری فیلد و تصمیم مالک محصول اضافه می‌شود.
- فایل نمونه اکسل و CSV رمزهای موقت فقط سرتیتر فارسی دارند (ستون‌های انگلیسی در ورودی پذیرفته می‌شوند).
- گزارش‌ها فعلاً فقط شمارش جاری‌اند؛ روند زمانی، خروجی PDF/Excel و نمودار در فاز گزارش‌ها/تحلیل.
- ویرایش/بایگانی سال، کلاس، درس، پایه و منطقه هنوز نیست (از 3a).

## فاز 3b — ریسک‌ها و تصمیم‌های باز
1. **LICENSE** پروژه (D-20) و **انتشار متن کامل سند نسخه ۲** در repo عمومی: تصمیم مالک محصول.
2. **نظارت منطقه‌ای بین سازمان‌ها** (D-03) و **قفل هدفمند حساب** (S5).
3. استقرار: پراکسی لبه باید تنها ورودی باشد؛ web هرگز مستقیم منتشر نشود (LOCAL_SETUP).

## فاز 3a — آنچه ساخته شد

| لایه | محتوا |
|---|---|
| داده | migration `0003`: `regions` (استان/منطقه/ناحیه، درختی)، `schools.region_id`، `memberships.region_id` با CHECKهای scope، `users.phone` (E.164)، و ۸ جدول آموزشی: `academic_years`، `terms`، `grade_levels`، `fields`، `subjects`، `classrooms`، `enrollments`، `teacher_assignments` با FK ترکیبی `(tenant_id, school_id, …)`. migration داده `vice_principal → academic_deputy`. downgrade کامل ← [DATABASE](architecture/DATABASE.md) |
| RLS | روی هر ۹ جدول جدید (ENABLE + FORCE) |
| نقش‌ها و scope | `academic_deputy` (اجرای امور آموزشی یک مدرسه)، `regional_admin` (همه مدارس زیرشاخه یک منطقه، در هر درخواست محاسبه می‌شود)؛ ۶ permission جدید ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md) |
| API | مناطق (ثبت با قاعده نوع والد، فهرست، انتساب مدرسه)؛ سال تحصیلی (ثبت، فعال‌سازی با بایگانی سال قبلی)، نیمسال (داخل سال، بدون هم‌پوشانی)، پایه، رشته، درس، کلاس با ظرفیت؛ ثبت‌نام (قفل ردیف برای ظرفیت، یک کلاس فعال در هر سال، فقط دانش‌آموز فعال همان مدرسه)، انتقال داخل سال، خروج از کلاس؛ تخصیص معلم (فقط معلم فعال همان مدرسه)؛ فهرست کلاس برای کادر مجاز یا معلمِ همان کلاس؛ `my-classes` برای معلم و دانش‌آموز. همه تغییرها audit. |
| Web | ورود تاریخ شمسی (ارقام فارسی یا لاتین، اعتبارسنجی با تقویم شمسی مرورگر، بدون جابه‌جایی منطقه زمانی)؛ بخش «ساختار آموزشی» با انتخاب مدرسه؛ کلاس‌ها، فهرست دانش‌آموزان، ثبت‌نام، انتقال، خروج؛ تخصیص معلم؛ «مناطق» و انتساب مدرسه؛ «کلاس‌های من»؛ انتخاب منطقه برای مدیر منطقه در فرم عضو. |
| Seed | `seed-dev` اکنون منطقه، معاون آموزشی، مدیر منطقه، سال فعال با دو نیمسال، پایه دهم، دو درس، یک کلاس با دو دانش‌آموز و دو تخصیص معلم می‌سازد (همه ساختگی، `demo.example.com`). |

## فاز 3a — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-10)

| فرمان | نتیجه |
|---|---|
| `ruff check` / `ruff format --check` / `mypy` strict (src + tests) | پاس |
| `pytest` روی PostgreSQL 16 + Redis 7، API با نقش غیر superuser | **131 passed** (شاخه فاز C: 105). ۲۲ تست جدید فاز 3 + ماتریس نقش‌ها روی endpointهای آموزشی + تست قرارداد `get_db` |
| `alembic upgrade head` / `check` / `downgrade 0002` / `upgrade head` روی دیتابیس جدا | پاس؛ round-trip `base ↔ head` داخل تست‌ها |
| `pnpm lint` / `typecheck` | پاس |
| `pnpm test` (Vitest + axe-core) | **49 passed** (فاز C: 39)؛ شامل round-trip تبدیل تاریخ برای ۳۶۶ روز |
| `pnpm build` | موفق |
| Playwright روی stack واقعی (API با نقش `school_app`، RLS فعال، دیتابیس تازه)، دسکتاپ و موبایل | **8 passed**. E2E سه باگ واقعی پیدا کرد که رفع شد: (۱) فهرست دانش‌آموز/معلم پس از افزودن عضو کهنه می‌ماند (حالا PersonPicker با جست‌وجوی سمت سرور)؛ (۲) commit تراکنش بعد از ارسال پاسخ انجام می‌شد و بارگذاری بلافاصله عضو جدید را نمی‌دید (حالا `get_db` با `scope="function"`)؛ (۳) روی موبایل نام طولانی در فهرست انتخاب صفحه را ۶۰۶px عریض می‌کرد و دکمه «افزودن عضو» لمس‌پذیر نبود (کنترل‌ها `w-full min-w-0`؛ E2E حالا عرض صفحه را بررسی می‌کند). |
| `pip-audit` / `pnpm audit` / gitleaks (۳۲ commit) | بدون آسیب‌پذیری / بدون آسیب‌پذیری / بدون نشت |
| وابستگی جدید | **هیچ**. تبدیل تاریخ شمسی با `Intl` خود مرورگر انجام می‌شود. |

## فاز 3a — Done / Not Done

Done (با شواهد بالا): مناطق و مدیر منطقه، معاون آموزشی، ساختار آموزشی کامل یک مدرسه، ثبت‌نام با تاریخچه، تخصیص معلم و دسترسی رابطه‌محور معلم، «کلاس‌های من»، UI متصل به API واقعی، seed.

Not Done در 3a (برنامه‌ریزی‌شده برای **3b**، D-22):
- **import اکسل** (mapping، preview، اعتبارسنجی، تکراری‌ها، پردازش پس‌زمینه، گزارش خطا) و ADR کار پس‌زمینه (D-15).
- **تأیید رابطه ولی** (`pending/active`) و **`consent_records`** (D-17).
- **پروفایل معلم و دانش‌آموز** (کد ملی/شماره دانش‌آموزی با حداقل‌سازی داده و رمزنگاری فیلدهای حساس)، ویرایش تلفن (D-08).
- **گزارش‌های چندسطحی** (مدرسه/منطقه/سازمان).
- **i18n فارسی/انگلیسی و Light/Dark دستی** (D-13، D-14) و ADR رابط کاربری (D-12).

محدودیت‌های شناخته‌شده 3a:
- ویرایش/بایگانی سال، کلاس، درس، پایه و منطقه هنوز نیست (فقط ایجاد و فهرست؛ سال با فعال‌سازی سال بعد بایگانی می‌شود).
- انتقال بین مدرسه‌ها پشتیبانی نمی‌شود (فقط داخل همان سال و مدرسه).

## فاز 3a — ریسک‌ها و تصمیم‌های باز
1. **نظارت منطقه‌ای بین سازمان‌ها** (D-03): فعلاً فقط داخل یک tenant. اگر اداره منطقه باید بر مدارسِ tenantهای مستقل نظارت کند، تصمیم معماری جداگانه لازم است.
2. **قفل هدفمند حساب** (S5) و **LICENSE** (D-20) همچنان باز.
3. PRهای #1 و #2 هنوز merge نشده‌اند؛ این branch روی آن‌ها stack شده و پس از merge آن‌ها rebase می‌شود.

## فاز C — آنچه ساخته شد

| لایه | محتوا |
|---|---|
| داده | migration `0002`: `schools` (زیر tenant، کد یکتا در tenant، منطقه زمانی IANA)؛ `memberships.school_id` با FK ترکیبی `(tenant_id, school_id)` و CHECK نقش مدرسه‌ای/سازمانی؛ `guardian_student_relations`؛ `support_access_grants`؛ فیلدهای MFA در `users`؛ `amr` در `auth_sessions`. downgrade کامل. |
| RLS | ENABLE + FORCE روی ۴ جدول tenant-owned؛ context با `set_config(..., true)` در هر تراکنش؛ API با نقش NOSUPERUSER/NOBYPASSRLS ← [ADR-0003](architecture/adr/0003-tenant-isolation-strategy.md) |
| Authorization | permissionهای جدید (members.manage، schools.manage، guardians.manage، support.grant، guardian.children.read)؛ scope مدرسه؛ نقش‌های قابل اعطا؛ ← [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md) |
| API | `/tenants/{id}/access`، مدارس، اعضا (فهرست با scope، افزودن، تعلیق/فعال‌سازی)، روابط ولی–دانش‌آموز (ثبت، فهرست، لغو)، `my-children` برای ولی، support grants (ایجاد، فهرست، لغو)؛ همه تغییرها audit |
| MFA | TOTP (RFC 6238) با راز رمزشده AES-256-GCM، ورود دومرحله‌ای با challenge، جلوگیری از replay، محدودیت تلاش، سیاست اجباری برای مدیران ← [ADR-0010](architecture/adr/0010-mfa-totp.md) |
| Support access | grant زمان‌دار، فقط‌خواندنی، قابل لغو، audit هر استفاده ← [ADR-0011](architecture/adr/0011-time-bound-support-access.md) |
| Web | ورود دومرحله‌ای (ارقام فارسی پذیرفته می‌شود)، کارت فعال/غیرفعال‌سازی MFA، فضای tenant در `/t/[tenantId]`: مدارس، اعضا، اولیا، دسترسی پشتیبانی، «فرزندان من»؛ هر بخش بر اساس permission واقعی از API |
| Ops | `school-api grant-app-role` (نقش superuser/BYPASSRLS را رد می‌کند)، `school-api seed-dev` (فقط development/test، داده ساختگی، رمز از env)، `deploy/postgres/init/10-app-role.sh`، Compose و CI با نقش runtime جدا |

## فاز C — نتایج واقعی اجرا (محیط توسعه Claude، 2026-12-10)

| فرمان | نتیجه |
|---|---|
| `ruff check` / `ruff format --check` / `mypy` (strict، src و tests) | پاس |
| `pytest` روی PostgreSQL 16.15 + Redis 7.0.15، API با نقش غیر superuser | **87 passed** (فاز A/B: 59) |
| migration round-trip `0001 ↔ 0002` و `alembic check` | پاس (داخل تست‌ها) |
| `pnpm lint` / `typecheck` | پاس |
| `pnpm test` (Vitest + axe-core) | **30 passed** (فاز A/B: 18) |
| `pnpm build` | موفق؛ مسیر جدید `/t/[tenantId]` |
| `pnpm test:e2e` روی stack واقعی، API با نقش `school_app` (RLS فعال)، دسکتاپ و موبایل | **6 passed**؛ این E2E یک باگ واقعی (فهرست مدارس فرم عضو پس از ساخت مدرسه به‌روز نمی‌شد) را پیدا کرد که رفع شد |
| `10-app-role.sh` روی PostgreSQL محلی (با رمز دارای `'`) | نقش با rolsuper=f و rolbypassrls=f ساخته شد |
| license gate / `pip-audit` / `pnpm audit` | ok / بدون آسیب‌پذیری / بدون آسیب‌پذیری |
| gitleaks روی working tree | فقط دو مقدار تست عمومی (با `gitleaks:allow` و توضیح) و فایل‌های build نادیده‌گرفته‌شده `.next` |
| `docker compose config` | معتبر (Docker daemon در این محیط نیست؛ `up` اجرا نشد) |

## فاز C — Done / Not Done

Done (با شواهد بالا): مدارس، مدیریت اعضا با scope و قواعد اعطا، رابطه ولی–دانش‌آموز و دید ولی، MFA برای همه کاربران و اجبار برای مدیران، support access زمان‌دار، RLS، seed توسعه، UI متصل به API واقعی.

Not Done (صریح):
- **کدهای بازیابی MFA و reset MFA توسط مدیر**: نیست؛ کاربری که گوشی را گم کند فعلاً راه خودکار ندارد.
- **QR code** برای ثبت MFA: کتابخانه اضافه نشد؛ کلید متنی و لینک `otpauth://` نمایش داده می‌شود.
- **دعوت با ایمیل / تأیید ایمیل / فراموشی رمز**: provider ایمیل انتخاب نشده؛ مدیر رمز اولیه می‌دهد.
- **ویرایش نقش یا حذف عضو**: فقط افزودن نقش و تعلیق/فعال‌سازی؛ حذف عمداً نیست (audit و سوابق).
- **ویرایش/بایگانی مدرسه**: فقط ایجاد و فهرست.
- **RLS برای tenants، users، auth_sessions، audit_events**: هنوز نه (ADR-0003).
- **CSP سخت‌گیر برای وب**، چرخش کلید رمزنگاری، break-glass پشتیبانی.
- (رفع شد پس از بازبینی) فهرست اعضا اکنون صفحه‌بندی دارد و انتخاب ولی/دانش‌آموز با جست‌وجوی سمت سرور (`role`، `school_id`، `q`) انجام می‌شود.

## فاز C — ریسک‌ها و تصمیم‌های باز
1. **کلید `SCHOOL_DATA_ENCRYPTION_KEY`**: از دست رفتنش یعنی MFA همه کاربران باید دوباره ثبت شود؛ باید در secret manager با backup نگه داشته شود.
2. **Volume قدیمی Postgres** (از فاز A/B): init script فقط روی volume تازه اجرا می‌شود؛ دستور دستی در [LOCAL_SETUP](operations/LOCAL_SETUP.md).
3. **قفل هدفمند حساب** (ریسک S5) همچنان باز است؛ تصمیم بین backoff تدریجی یا CAPTCHA با مالک محصول.
4. مجوز repository (LICENSE) هنوز انتخاب نشده؛ طبق تصمیم مالک، repo تا پایان پروژه عمومی می‌ماند.

## 1. (فاز A) نتیجه Repository audit

| مورد | یافته |
|---|---|
| Default branch | `main`، بدون branch دیگر، بدون PR باز |
| تاریخچه | ۵ commit، همه مستندات (`126e059` تا `17d7dd7`) |
| فایل‌ها | `README.md` و چهار سند در `docs/` (حدود ۶۳ KB متن) |
| کد، package، lockfile، migration، CI، Dockerfile | **وجود نداشت** |
| فایل مخفی یا secret | وجود نداشت (`ls -la`، `git ls-files`) |
| LICENSE | **وجود ندارد**؛ repository عمومی (public) است ← تصمیم لازم (بخش ۵) |

نتیجه: repository در عمل خالی از کد بود؛ هیچ فرضی درباره کد آماده گرفته نشد.

### تعارض‌ها با اسناد مرجع
- `TECHNICAL_DECISIONS.md` «Redis» را نام برده است. Redis 8 تحت AGPLv3/RSALv2/SSPL منتشر می‌شود که برای توزیع On-Premise ریسک مجوز دارد. در Compose و CI از **Valkey** (BSD-3، سازگار با پروتکل Redis) استفاده شد؛ کد فقط کلاینت `redis-py` (MIT) را می‌شناسد. ← [ADR-0006](architecture/adr/0006-valkey-instead-of-redis-server.md)
- TanStack Query و Zod در سند مرجع آمده‌اند ولی در این slice لازم نبودند و اضافه نشدند (قاعده «بدون dependency غیرضروری»). در فاز C با اولین فرم‌ها/جداول پیچیده بازبینی می‌شوند.
- ساختار پیشنهادی `packages/ui|types|api-client|config` ایجاد نشد، چون فعلاً فقط یک frontend وجود دارد؛ ایجاد پوشه خالی خلاف قاعده «بدون placeholder» بود. ← [ADR-0001](architecture/adr/0001-monorepo-layout-and-tooling.md)

## 2. (فاز B) آنچه ساخته شد

Vertical slice: **Platform health + Tenant bootstrap + Login/Session**، از UI تا پایگاه داده.

| لایه | محتوا |
|---|---|
| API (`apps/api`) | FastAPI modular monolith؛ ماژول‌های `platform`، `identity`، `tenancy`، `audit` |
| داده | PostgreSQL؛ migration `0001`: `users`، `auth_sessions`، `organizations`، `tenants`، `memberships`، `audit_events` (append-only با trigger) |
| Auth | Argon2id، JWT دسترسی ۱۰ دقیقه‌ای در حافظه، refresh token مات با rotation و تشخیص reuse در cookie از نوع HttpOnly + SameSite=Strict، بررسی زنده session در هر درخواست، logout با revoke، محدودیت brute-force با Valkey/Redis |
| Tenancy | ایجاد سازمان + tenant + مالک در یک تراکنش (فقط platform super admin)؛ tenant context فقط از membership معتبر سمت سرور؛ پاسخ ۴۰۴ یکسان برای tenant ناموجود و tenant دیگران |
| Authorization | Permission + scope در `core/authz.py`؛ ماتریس در [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md) و تست پارامتری برای همه نقش‌ها |
| Health | `/platform/health/live` و `/platform/health/ready` (DB + migration + Redis؛ 503 در صورت خرابی) |
| Observability | لاگ JSON روی stdout، `X-Correlation-Id` در همه پاسخ‌ها و خطاها و audit |
| Web (`apps/web`) | Next.js فارسی/RTL؛ صفحه ورود، پیشخوان (حساب، عضویت‌ها، سلامت سامانه)، فرم ایجاد tenant و فهرست tenantها برای مدیر پلتفرم؛ تاریخ شمسی متمرکز در `lib/date.ts` |
| Ops | `docker-compose.yml`، Dockerfileها (non-root)، `.env.example` بدون secret، CLI `school-api bootstrap-admin` و `school-api openapi` |
| CI | `.github/workflows/ci.yml`: lint، typecheck، تست روی PostgreSQL/Valkey واقعی، build، E2E مرورگر، license gate، pip-audit، pnpm audit، gitleaks |

## 3. (فاز B) نتایج واقعی اجرا

| فرمان | نتیجه |
|---|---|
| `uv run ruff check .` / `ruff format --check .` | پاس |
| `uv run mypy` (strict) و `uv run mypy tests` | پاس، بدون خطا |
| `uv run pytest` روی PostgreSQL 16.15 و Redis 7.0.15 محلی | **56 passed** |
| `uv run alembic upgrade head` → `alembic check` → `downgrade base` | پاس، بدون drift |
| `pnpm lint` / `pnpm typecheck` | پاس |
| `pnpm test` (Vitest + Testing Library + axe-core) | **18 passed** |
| `pnpm build` (Next.js 16.5.1) | موفق |
| `pnpm test:e2e` (Playwright با Google Chrome محلی، دسکتاپ و موبایل) روی stack واقعی | **4 passed** |
| `scripts/check_licenses.py` روی dependencyهای production | ok |
| `pip-audit` و `pnpm audit --audit-level high` | بدون آسیب‌پذیری شناخته‌شده |
| `docker compose config` | معتبر |

### آنچه این محیط نتوانست اجرا کند (جعل نشده)
- **Docker daemon در دسترس نبود** (`failed to connect to the docker API at unix:///var/run/docker.sock`). بنابراین `docker compose up` و build ایمیج‌ها اینجا اجرا نشد؛ فقط اعتبار فایل Compose بررسی شد. اولین اجرای واقعی ایمیج‌ها باید روی ماشین توسعه یا CI انجام شود.
- **دانلود مرورگر Playwright** از `cdn.playwright.dev` با 403 مسدود بود؛ E2E محلی با Chrome نصب‌شده سیستم اجرا شد. CI مرورگر رسمی را نصب می‌کند.
- تست‌های محلی روی PostgreSQL 16 و Redis 7 اجرا شدند؛ CI روی PostgreSQL 18 (pgvector) و Valkey 9.2 اجرا می‌شود. نتیجه CI در PR ثبت می‌شود.

## 4. (فاز B) Done / Not Done — موارد «فاز C» در بالا به‌روز شده‌اند

Done (با شواهد بالا): health، login، refresh rotation، logout، `/auth/me`، tenant bootstrap و فهرست tenantها، خواندن tenant و اعضا با مجوز، audit append-only، تست‌های cross-tenant و role escalation، UI متصل به API واقعی با حالت‌های loading/empty/error/success.

Not Done (صریح):
- **فراموشی رمز عبور**: صفحه وجود ندارد، چون provider ایمیل/پیامک انتخاب نشده؛ UI به‌جای لینک مرده این را اعلام می‌کند.
- **MFA** برای مدیران: طراحی در threat model، پیاده‌سازی در فاز C.
- **PostgreSQL RLS**: هنوز فعال نیست؛ isolation فعلاً در لایه application و تست‌شده است. ← ADR-0003
- مدیریت اعضا (افزودن/حذف/تغییر نقش)، schools زیر tenant، guardian relation، support access زمان‌دار: فاز C.
- Worker، MinIO، LiveKit، AI service: عمداً در این مرحله ساخته نشدند (بدون placeholder).
- Light/dark: از `prefers-color-scheme` پیروی می‌کند؛ کلید دستی هنوز نیست.
- OpenTelemetry: فقط correlation id و لاگ ساخت‌یافته؛ exporter هنوز نیست.
- SBOM: license gate هست ولی فایل SBOM (CycloneDX/SPDX) در release pipeline هنوز تولید نمی‌شود.

## 5. (فاز B) ریسک‌ها و تصمیم‌های لازم از مالک محصول

1. **مجوز repository**: repo عمومی است و LICENSE ندارد (یعنی «همه حقوق محفوظ» ولی کد برای همه قابل مشاهده). برای محصول تجاری SaaS/On-Premise باید تصمیم گرفته شود: private کردن repo یا انتخاب مجوز.
2. **ESLint 9.39.5** پشتیبانی رسمی‌اش تمام شده، ولی pluginهای `eslint-config-next` 16.5.1 هنوز ESLint 10 را پشتیبانی نمی‌کنند. فقط ابزار توسعه است؛ با انتشار نسخه سازگار ارتقا می‌یابد. ← ADR-0007
3. **Lockout هدفمند**: محدودیت ۵ تلاش ناموفق برای هر حساب در ۱۵ دقیقه، به مهاجم اجازه می‌دهد حساب یک مدیر را موقتاً قفل کند. کاهش ریسک (CAPTCHA/MFA/backoff تدریجی) در فاز C.
4. **IP واقعی کاربر** فقط وقتی درست است که `FORWARDED_ALLOW_IPS` دقیقاً به reverse proxy/وب محدود باشد (در Compose تنظیم شده؛ در استقرار واقعی باید بازبینی شود).
5. **وابستگی‌های LGPL** (`psycopg`، `sharp-libvips`) بررسی و به‌صورت استثنای مستند پذیرفته شدند ← [LICENSE_POLICY](security/LICENSE_POLICY.md). اگر مشاور حقوقی نظر دیگری دارد، `psycopg` با `asyncpg` (Apache-2.0) قابل جایگزینی است.
6. ایمیج‌های Docker با tag پین شده‌اند نه digest؛ pin با digest پیش از release.
7. سیاست نگهداری داده کودک، دیتاسنتر و providerهای پیامک/پرداخت/AI همچنان تصمیم باز هستند (بخش ۱۵ TECHNICAL_DECISIONS).

## 6. نقشه راه (سند مرجع نسخه ۲، فازهای 0 تا 13)

از 2026-12-10 سند مرجع نسخه ۲ الزام‌آور است. تعارض‌ها و فرض‌ها: [DECISION_LOG](DECISION_LOG.md). وضعیت‌ها طبق بند ۲۹: NOT STARTED، IN PROGRESS، BLOCKED، IMPLEMENTED، TESTED، VERIFIED، DONE (DONE فقط پس از review و merge).

| فاز | محدوده (نسخه ۲) | وضعیت | Branch / PR | آنچه از نسخه ۲ هنوز مانده |
|---|---|---|---|---|
| 0 — Audit & Planning | audit، dependency matrix، threat model، ADR، execution status | DONE (ادغام در main) | `feat/foundation-health-auth-tenant` / #1 | Repository Map و سندهای SRS/ARCHITECTURE (فاز 3 به بعد، D-11) |
| 1 — Foundation | monorepo، web، API، PostgreSQL، Redis/Valkey، Compose، Alembic، logging، health، CI | DONE (ادغام در main) | #1 | Monitoring در Compose (فاز 13)؛ Worker در فاز 3 و object storage در فاز 5 اضافه شدند؛ shared types در فاز 11 (D-10) |
| 2 — Identity & Multi-Tenancy | users، organizations، memberships، roles، permissions، session، tenant context، RLS، audit | DONE (ادغام در main) | `feat/phase-c-identity-tenancy` / #2 | نقش‌های `regional_admin` و `academic_deputy` (D-02)، فیلد تلفن (D-08) ← فاز 3 |
| 3 — School Management | **3a**: regions، نقش‌های regional_admin و academic_deputy، academic years و terms، grade levels، fields، subjects، classrooms، enrollments (انتقال/خروج)، teacher assignments، my-classes، ورود تاریخ شمسی | DONE (ادغام در main) | PR #3 (3a)، PR #4 (3b) | — |
| 4 — Academic Planning | schedules، entries، holidays، timetable با تشخیص تداخل، تقویم شمسی، courses، curriculum units | DONE (ادغام در main) | `feat/phase-4-academic-planning` / PR #5 | برنامه فرزند برای ولی (فاز 8)، موارد D-31 |
| 5 — LMS & Offline | محتوا (ویدئو، PDF، صوت، ...)، دسته‌بندی، lessons، learning paths، progress، object storage + لینک امضاشده، **PWA**: service worker، IndexedDB رمزنگاری‌شده، offline queue، sync engine، conflict resolution، `/sync` و `/sync/changes` | DONE (ادغام در main) | `feat/phase-5-lms-offline` / PR #6 | تمرین تعاملی و آزمون (فاز 6)، نمای ولی (فاز 8)، transcode/HLS و اسکن ویروس (فاز 13) |
| 6 — Assignments & Assessment | تکلیف فردی/گروهی، ارسال با نسخه، نمره و بازخورد با audit؛ بانک سؤال ۸ نوع، آزمون، attempt، نمره خودکار و دستی، rubric | TESTED (6a ادغام شد؛ 6b در PR #8) | `feat/phase-6a-assignments` / PR #7، `feat/phase-6b-exams` / PR #8 | D-41 تا D-52، ADR-0017 و ADR-0018 |
| 7 — Live Classroom | LiveKit (token کوتاه‌عمر، room lifecycle)، صدا/تصویر/اشتراک صفحه، چت، **نظرسنجی، تخته هوشمند، اتاق‌های گروهی**، دست بالا، حضور از رویدادها، ضبط با Egress و رضایت، reconnection، کیفیت شبکه، webhook امن و idempotent | NOT STARTED | | |
| 8 — Notifications & Parent Portal | مرکز اعلان، **Push، SMS و Email با provider adapter**، صف ارسال با retry و وضعیت، ترجیحات، پنل والد چندفرزندی، ارتباط با مدرسه، گزارش ماهانه | NOT STARTED | | |
| 9 — AI Education Engine | model gateway چند-provider (ابری/محلی)، orchestrator، prompt registry، دستیار معلم، tutor دانش‌آموز با سیاست سنی، تولید سؤال و محتوا، **OCR، STT، TTS** با adapter، RAG tenant-aware و permission-aware روی pgvector، تحلیل یادگیری، ارزیابی AI با تأیید معلم، dataset ارزیابی فارسی | NOT STARTED | | |
| 10 — Adaptive & School Intelligence | learning profiles، skill mastery، ارزیابی اولیه، تشخیص ضعف، محتوای شخصی، تحلیل مدیریتی با نمایش عدم قطعیت | NOT STARTED | | |
| 11 — Mobile & Desktop | **React Native (Android/iOS)** و **Tauri** با API client و design tokens مشترک، push، offline، ذخیره امن token | NOT STARTED | | build iOS نیاز به macOS/Apple account (D-18) |
| 12 — SaaS, On-Prem & Billing | plans، subscriptions، entitlements، usage counters، billing adapter، deployment profile، installer، backup/restore، upgrade | NOT STARTED | | |
| 13 — Production Hardening | load test (سناریوهای ۲۰ تا ۲۰۰۰ جلسه)، security review، observability (Prometheus/Grafana/Sentry)، DR، SBOM، release pipeline | NOT STARTED | | |

### سندهای الزامی نسخه ۲ (بند ۲۷)

| سند | وضعیت |
|---|---|
| README، EXECUTION_STATUS، ADRها، Threat Model، Authorization Matrix، Local Development Guide، OPEN_SOURCE_AUDIT | موجود (مسیرهای فعلی، D-11) |
| Backup/Restore Guide | حداقلی در LOCAL_SETUP؛ کامل در فاز 12 |
| DATABASE + ERD | IMPLEMENTED (فاز 3a): [architecture/DATABASE.md](architecture/DATABASE.md) |
| SRS، ARCHITECTURE، API + نمونه‌ها، SECURITY، UX_DESIGN، TEST_STRATEGY | NOT STARTED → از فاز 3b به بعد، هم‌زمان با کد |
| AI_DESIGN | فاز 9 |
| DEPLOYMENT، On-Premise Installation Guide، Release Checklist | فاز 12 و 13 |
| Data Retention Policy | فاز 3 (همراه رضایت‌ها و داده دانش‌آموز) |

### واقع‌بینی درباره حجم
نسخه ۲ محصولی در اندازه چند تیم و چند سال است. هر فاز تنها وقتی DONE اعلام می‌شود که تعریف بند ۲۹ با شواهد برقرار باشد. اجزایی که به credential یا زیرساخت بیرونی نیاز دارند (provider پیامک/ایمیل/push، مدل‌های AI، LiveKit واقعی، حساب Apple/Google) طبق بند 30.4 با adapter واقعی، پیکربندی و تست یکپارچه آماده می‌شوند و تا اتصال واقعی «Production Ready» اعلام نمی‌شوند.

## 7. دستورهای اجرا

راهنمای کامل: [operations/LOCAL_SETUP.md](operations/LOCAL_SETUP.md).
