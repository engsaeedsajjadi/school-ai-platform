# اپ دسکتاپ (Windows، macOS، Linux)

کد: `apps/desktop` (Tauri 2.13، Rust). تصمیم معماری: [ADR-0023](../architecture/adr/0023-native-clients.md).

## چگونه کار می‌کند
اپ دسکتاپ پنجره‌ای امن دور همان وب‌اپ مدرسه است. پس هر چه وب دارد در دسکتاپ هم هست: داشبوردها، مدیریت کلاس و دانش‌آموز، بانک سؤال و آزمون، کلاس زنده با تخته سفید، گزارش‌ها، اعلان‌ها و دستیار هوشمند، بدون نسخه دوم کد. آنچه پوسته اضافه می‌کند:

| ویژگی | پیاده‌سازی |
|---|---|
| راه‌اندازی | صفحه محلی `ui/index.html` نشانی مدرسه را می‌گیرد (فقط https، یا http به همین رایانه برای توسعه؛ بدون `user:pass@`)، دسترسی را می‌آزماید و ذخیره می‌کند (`settings.json` در پوشه تنظیمات برنامه، بدون هیچ راز). |
| پنجره فقط مدرسه | `src/origin.rs`: هر مسیر هم‌مبدأ با مدرسه در پنجره باز می‌شود؛ هر لینک وب دیگر (حتی زیردامنه یا درگاه دیگر) در مرورگر سیستم؛ `file:`، `javascript:`، `data:` و طرح‌های دیگر رد می‌شوند. `target=_blank` و `window.open` پنجره دوم نمی‌سازند. |
| جداسازی مجوز | فرمان‌های برنامه (`get_server`، `set_server`، `app_info`) مجوز لازم دارند و فقط صفحه محلی آن مجوز را دارد (`capabilities/setup.json`). صفحه‌های مدرسه remote هستند و هیچ فرمان یا افزونه‌ای را نمی‌توانند صدا بزنند. CSP صفحه محلی سخت‌گیر است. |
| ورود امن | ورود همان ورود وب است (کوکی httpOnly و Secure سرور، MFA). کوکی در پروفایل webview در پوشه داده کاربر سیستم‌عامل می‌ماند، مثل پروفایل مرورگر. |
| منو | بارگذاری دوباره (Ctrl/⌘+R)، صفحه اصلی مدرسه، تغییر مدرسه، پاک کردن حافظه موقت و خروج از حساب (با تأیید)، بررسی به‌روزرسانی، درباره برنامه. |
| یک نسخه | اجرای دوباره پنجره باز را جلو می‌آورد. اندازه و جای پنجره ذخیره می‌شود. |
| ثبت خطا | فایل لاگ در پوشه لاگ برنامه (`school-desktop.log`، حداکثر ۱ مگابایت، ۳ فایل). نشانی‌ها فقط با مبدأ و مسیر ثبت می‌شوند، بدون query. |
| به‌روزرسانی | `tauri-plugin-updater` با امضای minisign و `requireSignedVersion`. فقط در نسخه‌ای که با کلید امضا ساخته شده روشن است؛ نسخه بدون کلید هنگام «بررسی به‌روزرسانی» همین را می‌گوید. |

## دستورها
```sh
pnpm install --filter @school/desktop
cd apps/desktop
pnpm test:ui                     # تست صفحه راه‌اندازی (node --test)
cargo test --manifest-path src-tauri/Cargo.toml --locked
cargo clippy --manifest-path src-tauri/Cargo.toml --locked --all-targets -- -D warnings
pnpm tauri dev                   # اجرای محلی
pnpm tauri build                 # نصب‌کننده‌ها در src-tauri/target/release/bundle
```
Linux به `libwebkit2gtk-4.1-dev`، `libayatana-appindicator3-dev`، `librsvg2-dev` و `patchelf` نیاز دارد. Windows از WebView2 استفاده می‌کند (نصب‌کننده اگر نباشد آن را می‌گیرد). macOS از ۱۱ به بعد.

خروجی: Linux `deb`، `rpm` و `AppImage`؛ Windows `nsis` (exe) و `msi`؛ macOS `app` و `dmg`. CI (`.github/workflows/native.yml`) هر سه سیستم‌عامل را می‌سازد و نصب‌کننده‌های **بدون امضا** را ۷ روز نگه می‌دارد.

## انتشار و امضا: آنچه فقط مالک می‌تواند فراهم کند
هیچ نسخه‌ای منتشر نشده است.
1. **کلید به‌روزرسانی**: `pnpm tauri signer generate -w school-updater.key`. کلید خصوصی و رمز آن در راز CI (`TAURI_SIGNING_PRIVATE_KEY`، `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`). کلید عمومی و نشانی manifest به‌روزرسانی در زمان ساخت با یک فایل config اضافه می‌شوند:
   ```sh
   cat > updater.json <<EOF
   { "bundle": { "createUpdaterArtifacts": true },
     "plugins": { "updater": { "pubkey": "$SCHOOL_UPDATER_PUBKEY",
       "endpoints": ["https://downloads.example/school-desktop/{{target}}/{{arch}}/{{current_version}}"] } } }
   EOF
   pnpm tauri build --config updater.json
   ```
   نشانی manifest باید https باشد.
2. **امضای کد Windows**: گواهی code signing (یا Azure Trusted Signing). بدون آن SmartScreen هشدار می‌دهد.
3. **امضا و notarization در macOS**: حساب Apple Developer، گواهی Developer ID Application و `APPLE_ID`، `APPLE_PASSWORD` (رمز مخصوص برنامه)، `APPLE_TEAM_ID` در راز CI. بدون آن Gatekeeper اجازه اجرا نمی‌دهد مگر با کلیک راست و Open.
4. **Linux**: بسته‌ها بدون امضا قابل نصب‌اند؛ مخزن apt یا امضای GPG در صورت نیاز.

## محدودیت‌ها
- رفتار بدون اینترنت همان رفتار وب‌اپ (service worker فاز ۵) است و در webview دسکتاپ جداگانه آزموده نشده است.
- اعلان سیستمی دسکتاپ جدا از اعلان داخل برنامه ساخته نشده است.
