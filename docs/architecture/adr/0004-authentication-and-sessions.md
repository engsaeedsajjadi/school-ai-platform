# ADR-0004: احراز هویت و session

- Date: 2026-12-10 — Status: Accepted

## Context
وب PWA، بعداً موبایل و دسکتاپ. نیاز: revoke فوری، refresh rotation، مقاومت در برابر XSS و CSRF.

## Options
1. session cookie کلاسیک سمت سرور. 2. JWT بلندمدت در localStorage. 3. access JWT کوتاه‌عمر در حافظه + refresh token مات در cookie از نوع HttpOnly با rotation.

## Decision
گزینه 3:
- رمز: Argon2id (پیش‌فرض argon2-cffi، پروفایل RFC 9106)، rehash خودکار هنگام ورود، حداقل ۱۲ نویسه. برای ایمیل ناموجود هم hash ساختگی بررسی می‌شود تا زمان پاسخ اطلاعات نشت ندهد.
- Access token: JWT HS256، ۱۰ دقیقه، با `iss`، `aud`، `sid`، `typ`. **هر درخواست session را در DB بررسی می‌کند**، پس logout، غیرفعال‌سازی کاربر یا تشخیص سرقت فوراً اثر دارد.
- Refresh token: `<session_id>.<secret>`؛ فقط SHA-256 راز ذخیره می‌شود؛ cookie با `HttpOnly; SameSite=Strict; Path=/api/v1/auth; Secure` (Secure در staging/production اجباری است). هر refresh راز را عوض می‌کند. ارائه راز قدیمی = سرقت ← کل session revoke و audit.
- Brute-force: ۵ شکست برای هر حساب و ۳۰ برای هر IP در ۱۵ دقیقه، در Valkey/Redis با کلید hash‌شده؛ اگر Redis در دسترس نباشد ورود با 503 بسته می‌شود (fail closed).

## Consequences
دو تب هم‌زمان که هم‌زمان refresh کنند می‌توانند reuse تلقی شوند؛ client وب refresh را single-flight می‌کند. اپ موبایل در آینده refresh را در secure storage نگه می‌دارد (همان API).

## Security impact
XSS نمی‌تواند refresh token را بخواند؛ access token فقط در حافظه است. CSRF: ADR-0005. MFA و lockout هوشمندتر: فاز C.

## Migration plan
چرخش `SCHOOL_JWT_SECRET` همه را خارج می‌کند؛ پشتیبانی از چند کلید (kid) و EdDSA وقتی سرویس دوم باید token را verify کند.
