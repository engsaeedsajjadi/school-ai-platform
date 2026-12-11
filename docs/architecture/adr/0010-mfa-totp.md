# ADR-0010: ورود دومرحله‌ای TOTP و رمزنگاری راز

- Date: 2026-12-10 — Status: Accepted

## Context
حساب مدیر سازمان یا مدرسه به داده ده‌ها تا هزاران کودک دسترسی دارد. رمز عبور به‌تنهایی در برابر phishing و credential stuffing کافی نیست. پیامک (OTP) در ایران رایج است ولی provider آن انتخاب نشده و SIM swap ریسک دارد.

## Options
1. TOTP (RFC 6238) با برنامه‌های استاندارد (Google Authenticator، Aegis، FreeOTP). 2. OTP پیامکی. 3. WebAuthn/passkey.

## Decision
گزینه 1 اکنون؛ WebAuthn بعداً به‌عنوان factor دوم اضافه شود؛ پیامک فقط پس از انتخاب provider و به‌عنوان راه بازیابی.
- پیاده‌سازی TOTP در `core/totp.py` (حدود ۶۰ خط، HMAC-SHA1، ۶ رقم، گام ۳۰ ثانیه، پنجره ±۱) و تست با بردارهای رسمی RFC 6238؛ کتابخانه خارجی لازم نشد.
- راز با AES-256-GCM (`cryptography`، PyCA) رمز می‌شود؛ AAD = `user:{id}:totp` تا ردیف رمزشده به کاربر دیگر قابل انتقال نباشد؛ کلید `SCHOOL_DATA_ENCRYPTION_KEY` فقط از env/secret manager؛ نبود کلید ← 503 `not_configured`.
- جلوگیری از replay: آخرین گام زمانی پذیرفته‌شده (`mfa_last_timestep`) ذخیره می‌شود و کد هم‌گام یا قدیمی‌تر رد می‌شود.
- ورود دومرحله‌ای: `POST /auth/login` برای حساب دارای MFA فقط challenge JWT کوتاه‌عمر (`typ=mfa_challenge`، ۵ دقیقه) برمی‌گرداند، بدون session و cookie؛ `POST /auth/mfa/verify` با محدودیت تلاش (۵ در ۱۵ دقیقه، Redis، fail closed) session با `amr=pwd+totp` می‌سازد.
- سیاست `SCHOOL_MFA_REQUIRED_FOR_ADMINS`: permissionهای مدیریتی فقط با `amr=pwd+totp`؛ در production اجباری (اعتبارسنجی تنظیمات).
- غیرفعال‌سازی کد معتبر فعلی می‌خواهد و audit می‌شود.

## Consequences
- **کد بازیابی (recovery codes) هنوز نیست**: کاربری که گوشی را گم کند باید از مدیر/پشتیبانی کمک بگیرد؛ مسیر reset توسط مدیر هنوز پیاده نشده است.
- QR code در UI نیست (کتابخانه اضافه نشد)؛ کلید متنی گروه‌بندی‌شده و لینک `otpauth://` نمایش داده می‌شود.
- چرخش کلید رمزنگاری پشتیبانی نمی‌شود؛ پیشوند نسخه `v1:` برای مهاجرت آینده رزرو شده است.

## Security impact
سرقت رمز مدیر به‌تنهایی کافی نیست. سرقت backup دیتابیس بدون کلید، راز TOTP را لو نمی‌دهد.

## Migration plan
افزودن recovery codes (hash‌شده)، reset MFA توسط مدیر با audit، WebAuthn، و چرخش کلید (`v2:`) در فاز I.
