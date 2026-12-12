# آمادگی انتشار (Release Readiness)

تاریخ: 2026-12-12 (UTC). شاخه: `integration/complete-platform-release`. PR: [#16](https://github.com/engsaeedsajjadi/school-ai-platform/pull/16). آخرین commit کد: `1f2808d`؛ head نهایی در PR.

## حکم
**کد آماده بازبینی و ادغام در `main` است؛ انتشار عمومی production هنوز تأیید نمی‌شود.**
- هیچ یافته Critical یا High باز نیست؛ همه آزمون‌های قابل اجرا پاس‌اند و stack production در CI ساخته، اسکن، backup، پاک، بازگردانی، مستقر و rollback شد.
- ولی production واقعی دیده نشده است: هیچ سرور، دامنه، گواهی عمومی، backup رمزشده بیرون از سرور یا حساب سرویس بیرونی (LiveKit، AI، SMS، push، پرداخت، فروشگاه‌ها) در این ممیزی در دسترس نبود. موارد «باقی‌مانده» پایین باید پیش از اعلام انتشار بسته شوند.

## شاخه‌ها و PRها
| مورد | مقدار |
|---|---|
| شاخه‌های بررسی‌شده | ۱۶ (همه شاخه‌های remote)؛ tag: ۰ — [GIT_BRANCH_INVENTORY.md](GIT_BRANCH_INVENTORY.md) |
| PRهای بررسی‌شده | ۱۵ پیشین + #16 — [PULL_REQUEST_AUDIT.md](PULL_REQUEST_AUDIT.md) |
| از پیش در main | فاز 0 تا 6b (PR #1 تا #8) |
| یکپارچه‌شده در این شاخه | `feat/phase-13-production-hardening` @ `32817da` و commit مستند `4446cff`، که همه فاز 7 تا 12 (PR #9 تا #14) را با همان SHAها دارد |
| کار یکتای حفظ‌شده | همه ۱۰۴+ commit فاز 7 تا 13؛ هیچ شاخه‌ای کار بیرون از `main ∪ phase-13` نداشت؛ هیچ فایلی حذف نشد |
| تعارض‌ها | ۰ (merge `--no-ff`؛ `main` پس از 6b فقط یک merge commit بی‌تغییر داشت) |
| migrationها | ۲۰، خطی، یک head (`0020`)؛ ارتقا از نسخه قبلی با داده، downgrade و upgrade دوباره PASS؛ نیازی به migration آشتی نبود |

## امنیت
| | شمار | جزئیات |
|---|---|---|
| Critical / High | ۰ / ۰ | — |
| Medium | ۵ | ۲ رفع‌شده (SEC-01 سقف بدنه، SEC-02 بازیابی حساب)؛ ۳ باز: SEC-04 محافظت شاخه، SEC-05 CSP inline (پذیرفته)، SEC-06 رمز backup |
| Low / Info | ۵ / ۳ | SEC-03 رفع‌شده؛ بقیه در [SECURITY_AUDIT.md](SECURITY_AUDIT.md) |

اصلاح‌های این ممیزی (هر کدام با تست regression):
| commit | اصلاح |
|---|---|
| `2ccffc1` | سقف حجم بدنه درخواست (`core/body_limit.py`، `SCHOOL_API_MAX_BODY_KB`) |
| `3ff757c` | `school-api reset-credentials` برای کاربر یا مدیر قفل‌شده، با audit |
| `1a01054` | قطع پایگاه داده: 503 با `Retry-After` به‌جای 500 |
| `1f2808d` | SBOM CycloneDX هر دو image در CI |

## آزمون‌ها و CI
خلاصه ([FINAL_TEST_REPORT.md](FINAL_TEST_REPORT.md)): pytest ۴۷۹ پاس و ۵ skip در این محیط، ۴۸۰ پاس و ۰ skip در CI با LiveKit و Ollama؛ Vitest ۱۳۶؛ Jest موبایل ۲۵؛ E2E ۳۴ پاس و ۰ skip در CI؛ build موبایل و دسکتاپ روی سه سیستم‌عامل؛ Trivy ۰؛ gitleaks ۰؛ pip-audit ۰؛ cargo-audit ۰.

CI روی آخرین commit کد (`1f2808d`): همه ۱۱ job سبز (API، Web، E2E، Supply chain، Production، Mobile، Android، iOS، Desktop روی سه سیستم‌عامل). Android یک بار به‌خاطر خطای شبکه Gradle شکست خورد و در اجرای دوم بی‌تغییر کد پاس شد. commitهای بعدی فقط مستندات‌اند.

## Docker و استقرار
- imageها چندمرحله‌ای، غیر root، read-only، `cap_drop: ALL`، بدون package manager؛ فقط edge عمومی — [PRODUCTION_DEPLOYMENT_AUDIT.md](PRODUCTION_DEPLOYMENT_AUDIT.md).
- **تأیید استقرار:** فقط روی stack production در runner مجزای CI (HTTPS با گواهی داخلی، سرآیندها، پورت‌ها، ورود، پایش، deploy و rollback). روی سرور واقعی مستقر نشد.
- **backup و restore:** آزمون واقعی در CI با پاک کردن همه volumeها و بررسی داده و فایل پس از بازگردانی: PASS.

## کارایی
یک VM چهارهسته‌ای (همه چیز روی آن): بار عادی ۱۰۰ کاربر ۱۹۸ rps، p95 ۱۱۳ ms، p99 ۱۶۰ ms، ۰٪ خطا؛ اشباع حدود ۲۴۵ rps بدون خطا — [PERFORMANCE_RELIABILITY_AUDIT.md](PERFORMANCE_RELIABILITY_AUDIT.md).

## وابستگی‌های بیرونی (BLOCKED تا مالک فراهم کند)
LiveKit تولیدی (Cloud یا سرور خود)، کلید provider AI (Anthropic یا سازگار)، Kavenegar، SMTP تولیدی، Firebase و APNs، Stripe یا زرین‌پال زنده، حساب‌های Google Play و App Store و گواهی امضای دسکتاپ، گیرنده هشدار، دامنه و سرور.

## مسدودکننده‌های باقی‌مانده پیش از انتشار production
1. بازبینی انسانی PR #16 و فعال کردن branch protection روی `main` (SEC-04).
2. استقرار روی سرور staging یا production واقعی با دامنه و TLS عمومی، و اجرای `verify-stack.sh`.
3. کپی رمزشده backup بیرون از سرور و یک آزمون restore از همان کپی (SEC-06).
4. آزمون هر سرویس بیرونی بالا با حساب واقعی.
5. تصمیم درباره ریسک‌های پذیرفته (CSP inline، نبود اسکن بدافزار فایل، نبود بازیابی خودکار رمز، سقف منابع).
6. آزمون نفوذ مستقل پیش از عرضه تجاری.

## پس از ادغام
- PRهای #9 تا #15 باز می‌مانند تا مالک ببندد (همه commitهایشان در `main` خواهد بود).
- هیچ شاخه‌ای حذف یا بایگانی نشد؛ پیشنهاد بایگانی پس از تأیید مالک در inventory آمده است.
