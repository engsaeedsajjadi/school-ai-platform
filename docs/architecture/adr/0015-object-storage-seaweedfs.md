# ADR-0015: ذخیره فایل محتوا در object storage سازگار با S3 (SeaweedFS در Compose)

- وضعیت: Accepted
- تاریخ: 2026-12-11
- فاز: 5 (LMS & Offline)

## زمینه
فاز 5 فایل‌های ویدئو، صوت، PDF، اسلاید، جزوه و تصویر را نگه می‌دارد. سند مرجع نسخه ۲ «MinIO + signed URL» را نام می‌برد. فایل‌ها باید در هر دو حالت SaaS و On-Prem کار کنند، tenant به tenant جدا بمانند و هیچ کاربری بدون مجوز به فایل نرسد.

در زمان این تصمیم MinIO Community Edition بایگانی شده و فقط به‌صورت کد منبع (AGPL-3.0) منتشر می‌شود؛ image رسمی به‌روز برای نسخه رایگان در دسترس نیست. اجرای سرویس AGPL در On-Prem مشتری بار حقوقی و نگهداری دارد (همان دلیل ADR-0006).

## تصمیم
- API فقط با **پروتکل S3** کار می‌کند (کتابخانه `boto3`، Apache-2.0). هر سرویس سازگار با S3 (SeaweedFS، Ceph RGW، Garage، MinIO تجاری، سرویس ابری) با تنظیم `SCHOOL_STORAGE_*` قابل استفاده است.
- در Compose و CI از **SeaweedFS 4.57** (Apache-2.0، image `chrislusf/seaweedfs:4.57`) استفاده می‌شود. کلیدهای دسترسی از متغیر محیطی خوانده می‌شوند و در repo نیستند (کلیدهای CI فقط برای CI و با `# gitleaks:allow`).
- bucket **خصوصی** است. کلید هر فایل: `{tenant}/{school}/contents/{content}/{version}`؛ کلید از شناسه‌های سرور ساخته می‌شود و نام فایل کاربر در آن نیست.
- **بارگذاری از راه API** انجام می‌شود (نه presigned upload): API نوع واقعی فایل را از بایت‌های ابتدایی تشخیص می‌دهد، فقط فهرست مجاز هر نوع محتوا را می‌پذیرد (HTML، SVG و فایل اجرایی هرگز)، حجم را محدود می‌کند (`SCHOOL_CONTENT_MAX_UPLOAD_MB`، پیش‌فرض ۵۰۰) و sha256 را ثبت می‌کند.
- **دانلود** نیز از راه API است: `POST …/learning/contents/{id}/download` پس از بررسی مجوز، یک token کوتاه‌عمر (JWT HS256 با audience جدا `school-ai-platform-files`، پیش‌فرض یک ساعت) می‌دهد و `GET /api/v1/files/{token}` فایل را stream می‌کند. پاسخ `Range` (برای پخش ویدئو)، `X-Content-Type-Options: nosniff`، `Content-Disposition` و برای نوع‌های غیر قابل نمایش امن، `Content-Security-Policy: sandbox` دارد. هر صدور token در `content_downloads` ثبت می‌شود.
- حذف محتوا ردیف‌ها را در تراکنش حذف می‌کند و پاک‌کردن فایل‌ها را به کار پس‌زمینه `lms.delete_objects` (ADR-0012) می‌سپارد تا خطای storage تراکنش را نشکند.

## چرا presigned URL مستقیم نه
URL امضاشده مستقیم S3 مرورگر را به آدرس داخلی storage می‌فرستد (در On-Prem معمولاً در دسترس کاربر نیست)، به هدرهای امنیتی ما پایبند نیست و ثبت دسترسی را دور می‌زند. token ما همان کار signed URL را می‌کند (کوتاه‌عمر، قابل اشتراک نه چندان طولانی) ولی از مسیر هم‌مبدأ (ADR-0005) عبور می‌کند.

## پیامدها
- ترافیک فایل از API عبور می‌کند. نسخه‌های فایل تغییرناپذیرند و مرورگر آن‌ها را با `Cache-Control: private, immutable` نگه می‌دارد. بار واقعی در فاز 13 اندازه‌گیری می‌شود و در صورت نیاز می‌توان stream را به یک سرویس فایل جدا منتقل کرد بی‌آنکه قرارداد API تغییر کند.
- اگر storage تنظیم نشده یا در دسترس نباشد، endpointهای فایل `503 storage_unavailable` می‌دهند و بقیه محصول کار می‌کند.
- `school-api storage-init` bucket را می‌سازد (در Compose در سرویس migrate اجرا می‌شود).
