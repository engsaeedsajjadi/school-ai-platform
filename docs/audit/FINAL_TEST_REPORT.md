# گزارش نهایی آزمون‌ها (Final Test Report)

تاریخ: 2026-12-12 (UTC). کد: `integration/complete-platform-release`. هر سطر با دستور دقیق و خروجی واقعی آمده است. «این محیط» = VM توسعه Claude (۴ vCPU، ۱۵ GB، Ubuntu 24.04، PostgreSQL 16.15 + pgvector، redis-server 7.0.15، SeaweedFS 4.57 و Mailpit 1.27 ساخته‌شده از سورس؛ Docker daemon، LiveKit و Ollama نداشت). «CI» = GitHub Actions روی همین شاخه در PR #16 (PostgreSQL 18، Valkey، SeaweedFS، Mailpit، LiveKit + Egress، Ollama، Docker).

وضعیت‌ها: PASS، FAIL، SKIPPED، BLOCKED، NOT_APPLICABLE، NOT_RUN.

## Backend (apps/api)
| بررسی | دستور | محل | نتیجه |
|---|---|---|---|
| Format | `uv run ruff format --check .` | این محیط و CI | PASS (۲۱۶+ فایل) |
| Lint | `uv run ruff check .` | این محیط و CI | PASS |
| Type (کد) | `uv run mypy` | این محیط و CI | PASS (`no issues found in 156 source files`) |
| Type (تست) | `uv run mypy tests` | این محیط و CI | PASS (`43 source files`) |
| Migration و تطابق مدل | `uv run alembic upgrade head && uv run alembic check` | CI | PASS |
| pytest کامل، کد نهایی | `SCHOOL_TEST_REQUIRE_STORAGE=1 uv run pytest` | این محیط | **PASS: 479 passed، 5 skipped، 0 failed** (۱۴ دقیقه) |
| pytest کامل با LiveKit، Egress و Ollama | `uv run pytest` با `SCHOOL_TEST_REQUIRE_LIVEKIT=1`، `..._EGRESS=1` | CI روی `8f96f14` | **PASS: 480 passed، 0 skipped** (۱۳:۴۵) |
| skipهای این محیط | `test_live_livekit.py` ×3 (LiveKit نبود)، `test_ai.py` ×2 (مدل محلی نبود) | این محیط | SKIPPED؛ در CI اجرا و PASS |
| اولین اجرای کامل این محیط | همان | این محیط | 461 passed، 1 failed، 7 errors: همه از نبود Mailpit (۷) و سقف volume در SeaweedFS محلی (۱)؛ پس از راه‌اندازی Mailpit و `weed -volume.max=300`، همان ۴۱ تست PASS. خطای محیط، نه کد. |
| تست‌های تازه این ممیزی | `tests/test_body_limit.py` (5)، `tests/test_db_unavailable.py` (2)، دو تست در `tests/test_cli.py` | این محیط | PASS؛ و بدون رفع: body_limit ۳ شکست، db_unavailable ۱ شکست (اثبات regression) |
| RLS و Tenant | `test_rls.py`، `test_security_sweep.py`، `test_authz_matrix.py` | هر دو | PASS |
| Migration روی پایگاه داده نسخه قبلی | `main` (`0011`) + `seed-dev`، سپس `alembic upgrade head` → `check` → `downgrade 0011` → `upgrade head` | این محیط | PASS (شمار ردیف‌ها بدون تغییر) |

## Frontend (apps/web)
| بررسی | دستور | محل | نتیجه |
|---|---|---|---|
| ESLint | `pnpm --filter @school/web lint` | این محیط و CI | PASS |
| TypeScript | `tsc --noEmit` | این محیط و CI | PASS |
| Unit و component (Vitest) | `vitest run` | این محیط و CI | PASS: **136 passed** (21 فایل) |
| Build | `next build` | CI | PASS (۱۶ صفحه) |
| دسترس‌پذیری (axe) | — | — | NOT_RUN: ابزار خودکار a11y در مخزن نیست |

## E2E (Playwright، Chromium دسکتاپ و موبایل)
| بررسی | محل | نتیجه |
|---|---|---|
| ۱۶ spec: ورود و راه‌اندازی، فضای کار Tenant، ساختار آموزشی، اولیا، Excel، برنامه‌ریزی، یادگیری و آفلاین، تکالیف، آزمون، کلاس زنده (LiveKit واقعی)، پنل والد، AI (Ollama)، تطبیقی، billing، ترجیحات؛ شکست روی هر نقض CSP | CI روی `1f2808d` | **PASS: 34 passed، 0 skipped** (۳٫۸ دقیقه)؛ قرارداد API client مشترک با API واقعی: 4 passed |
| نقش‌ها: Super Admin، مدیر مدرسه، معلم، دانش‌آموز، والد | CI (در همین specها) | PASS |
| اجرای محلی E2E | این محیط | NOT_RUN (نیازمند stack کامل و مرورگر؛ CI همان را اجرا می‌کند) |

## Mobile و Desktop
| بررسی | محل | نتیجه |
|---|---|---|
| Mobile: lint، typecheck، Jest | این محیط | PASS: **25 passed** (3 suite) |
| Mobile: همان + JS bundle | CI | PASS |
| Android release APK (امضای debug) | CI | PASS در اجرای دوم؛ اجرای اول FAIL به‌خاطر دریافت نشدن افزونه Gradle `foojay-resolver-convention` از مخزن افزونه‌ها (خطای شبکه بیرونی، بدون تغییر کد میان دو اجرا) |
| iOS build شبیه‌ساز (بدون امضا) | CI | PASS |
| Desktop build روی ubuntu-24.04، macos-15، windows-2025 | CI | PASS |
| Desktop lint (clippy) | این محیط | BLOCKED: کتابخانه GTK (`gdk-sys`) در VM نیست؛ در CI PASS |
| packages/api-client، design-tokens | این محیط | PASS (1 + 3 skipped، 5)؛ ۳ skip تست قرارداد با API زنده است که در CI E2E اجرا می‌شود |
| انتشار فروشگاه، امضا، push روی دستگاه | — | BLOCKED (حساب مالک) |

## زیرساخت
| بررسی | محل | نتیجه |
|---|---|---|
| Build image API و وب | CI | PASS |
| Trivy (HIGH/CRITICAL قابل رفع) | CI | PASS: 0 و 0 |
| SBOM (CycloneDX) | CI روی `1f2808d` | PASS: artifact `sbom` (29.8 KB) |
| Compose validation | `docker compose -f docker-compose.yml -f docker-compose.prod.yml config` | این محیط | PASS |
| shellcheck اسکریپت‌های عملیات | CI | PASS |
| `promtool check rules` و `test rules`، `amtool check-config` | CI | PASS (`SUCCESS: 7 rules found`) |
| Production smoke: سلامت، HTTPS، سرآیندها، پورت‌ها، ورود، پایش | CI `prod-smoke.sh` | PASS |
| Backup → wipe همه volumeها → restore → بررسی داده و فایل | CI `prod-smoke.sh` | PASS |
| Deploy release تازه → rollback | CI `prod-smoke.sh` | PASS |
| استقرار روی سرور واقعی | — | NOT_RUN (عمداً؛ مجوز و سرور لازم است) |

## امنیت، کارایی، پایداری
| بررسی | نتیجه |
|---|---|
| gitleaks کل تاریخچه | PASS (۰) |
| pip-audit / pnpm audit / cargo-audit | PASS (۰) / PASS با ۵ moderate پذیرفته / PASS (۰ آسیب‌پذیری، ۴ unmaintained) |
| Bandit، Semgrep | بررسی شد؛ ۰ مورد قابل بهره‌برداری |
| آزمون پویای امنیت | PASS پس از رفع SEC-01 و SEC-03 ([SECURITY_AUDIT.md](SECURITY_AUDIT.md)) |
| k6 baseline / mix / stress | PASS / PASS (آستانه‌ها) / ۰٪ خطا، اشباع ~۲۴۵ rps ([PERFORMANCE_RELIABILITY_AUDIT.md](PERFORMANCE_RELIABILITY_AUDIT.md)) |
| قطع و برگشت PostgreSQL و Valkey | PASS پس از رفع SEC-03 |

## CI روی PR #16
| commit | API | Web | E2E | Supply chain | Production | Mobile | Android | iOS | Desktop ×3 |
|---|---|---|---|---|---|---|---|---|---|
| `8f96f14` (ادغام + SEC-01) | ✅ | ✅ | لغو (push بعدی) | ✅ | ✅ | ✅ | لغو | ✅ | ✅ |
| `1f2808d` (+ SEC-02، SEC-03، SBOM؛ آخرین commit کد) | ✅ | ✅ | ✅ (34) | ✅ | ✅ | ✅ | ✅ (اجرای دوم) | ✅ | ✅ |

commitهای پس از `1f2808d` فقط مستندات `docs/` هستند؛ نتیجه CI روی head نهایی در توضیح PR #16 آمده است.
