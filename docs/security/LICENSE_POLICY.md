# سیاست مجوز dependencyها

اجرا: `scripts/check_licenses.py` در job `supply-chain` روی dependencyهای **production** Python و همه workspace pnpm (وب، موبایل، دسکتاپ و `packages/*`).

- مجاز: MIT، MIT-0، Apache-2.0، BSD-2/3-Clause، ISC، PSF-2.0، Python-2.0، Unlicense، 0BSD، CC0-1.0، BlueOak-1.0.0؛ OFL-1.1 برای فونت؛ CC-BY-4.0 فقط برای داده (caniuse-lite).
- ممنوع در production: GPL، AGPL، SSPL، هر مجوز نامعلوم.
- استثناهای بررسی‌شده (LGPL، استفاده بدون تغییر و پیوند پویا، متن مجوز همراه توزیع):
  - `psycopg`، `psycopg-binary` (LGPL-3.0-only): درایور PostgreSQL. جایگزین در صورت نیاز: asyncpg.
  - `@img/sharp-libvips-*` (LGPL-3.0-or-later): کتابخانه تصویر Next.js.
  - `lightningcss` و باینری‌های هر سیستم‌عامل آن (MPL-2.0، copyleft در سطح فایل): کامپایلر CSS داخل bundler اکسپو (`@expo/metro-config`). فقط روی ماشین ساخت اجرا می‌شود و چیزی از آن در اپ Android یا iOS نیست؛ بدون تغییر استفاده می‌شود (D-89).
- موارد مجاز که برچسب‌شان با فهرست جور نیست و دستی ثبت شده‌اند: `python-dateutil` (دوگانه Apache-2.0 / BSD-3-Clause، وابستگی boto3).
- سرویس‌های جانبی که فقط به‌صورت image جداگانه اجرا می‌شوند و در کد ما پیوند نمی‌خورند: SeaweedFS (Apache-2.0) برای object storage. MinIO به‌دلیل AGPL و توقف انتشار نسخه community انتخاب نشد (ADR-0015).
- موتورهای OCR و گفتار (REM-007) برنامه‌های جدایی‌اند که API فقط به‌صورت پردازه جدا یا از راه HTTP صدا می‌زند و به آن‌ها پیوند نمی‌خورد: Tesseract (Apache-2.0)، eSpeak NG (GPL-3.0-or-later، فقط اگر اپراتور `MEDIA_ENGINES=1` بسازد، بسته Debian بدون تغییر)، whisper.cpp (MIT، فقط در CI و سرور جدای اپراتور). Pillow (HPND) فقط وابستگی تست است.
- ابزارهای development (مثلاً axe-core با MPL-2.0) در محصول توزیع نمی‌شوند و در gate نیستند، ولی در VERSION_MATRIX ثبت می‌شوند.
- کد خارجی (lms-front، Mentingo و ...) فقط پس از ثبت upstream، commit SHA و مجوز در `THIRD_PARTY_NOTICES.md` وارد می‌شود. **در این مرحله هیچ کد خارجی وارد نشده است.**
- crateهای Rust دسکتاپ (Tauri، MIT/Apache-2.0) هنوز در gate خودکار نیستند؛ افزودن `cargo deny` در فاز 13.
- تولید SBOM (CycloneDX) در release pipeline: هنوز انجام نشده (فاز I).
