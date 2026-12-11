# ADR-0012: کارهای پس‌زمینه با صف PostgreSQL (به‌جای Celery در این مرحله)

- Date: 2026-12-10 — Status: Accepted (D-15)

## Context
import اکسل (و بعداً گزارش‌ها، اعلان‌ها و پردازش فایل) نباید در طول درخواست HTTP اجرا شود: ساخت چند هزار حساب با Argon2id چند دقیقه طول می‌کشد. سند نسخه ۲، Celery با broker Redis/RabbitMQ را پیشنهاد کرده است.

گزینه‌ها:
- **Celery 5** (BSD): بالغ، ولی broker جدا، worker با پیکربندی زیاد، و نوشتن job در همان تراکنشی که داده را ثبت می‌کند ممکن نیست (job ممکن است پیش از commit یا بدون آن اجرا شود).
- **RQ / arq** (BSD / MIT): سبک‌تر، ولی باز هم وابسته به Valkey و بدون تراکنش مشترک با داده.
- **Procrastinate** (MIT): صف روی PostgreSQL، ولی async-first و وابستگی جدید با API گسترده.
- **صف ساده روی PostgreSQL در خود کد** با `SELECT … FOR UPDATE SKIP LOCKED`.

## Decision
جدول `background_jobs` و یک worker داخلی (`school-api worker`):
- job در **همان تراکنش** داده‌ای که به آن نیاز دارد ثبت می‌شود (outbox): یا هر دو commit می‌شوند یا هیچ‌کدام.
- چند worker هم‌زمان با `FOR UPDATE SKIP LOCKED` کار برمی‌دارند؛ هر job را یک worker اجرا می‌کند.
- تلاش مجدد با backoff (حداکثر ۳ بار)؛ jobی که worker آن مرده (قفل قدیمی‌تر از ۱۵ دقیقه) دوباره برداشته می‌شود؛ handlerها idempotent نوشته می‌شوند.
- RLS: هر job یک `tenant_id` دارد. API فقط jobهای tenant جاری را می‌بیند؛ worker برای برداشتن کار `app.worker=on` می‌گذارد و پردازش را با `app.tenant_id` همان job (مثل یک درخواست) انجام می‌دهد.
- payload فقط شناسه‌ها را دارد، نه داده شخصی.

## Consequences
- زیرساخت جدیدی (broker) لازم نیست؛ On-Prem همان PostgreSQL را دارد.
- مقیاس مناسب: ده‌ها job در ثانیه. اگر بار (مثلاً اعلان انبوه در فاز 8) بیشتر شد، همین رابط (`enqueue(kind, payload)` و handlerها) روی Celery/Valkey منتقل می‌شود؛ این تصمیم در آن فاز بازبینی می‌شود.
- worker در Compose یک سرویس جدا با همان image API است.
