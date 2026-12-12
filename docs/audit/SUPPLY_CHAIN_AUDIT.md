# ممیزی زنجیره تأمین (Supply Chain Audit)

تاریخ: 2026-12-12 (UTC). کد: `integration/complete-platform-release`.

## خلاصه
| بخش | lockfile | شمار بسته | آسیب‌پذیری شناخته‌شده | نتیجه |
|---|---|---|---|---|
| API (Python 3.13) | `apps/api/uv.lock` (96 بسته) | 70 بسته runtime، همه با `==` در export | pip-audit: **۰** | PASS |
| Web، موبایل، packages (Node 22، pnpm 10.28.0) | `pnpm-lock.yaml` | ~870 مدخل | pnpm audit: **۵ moderate، ۰ high، ۰ critical** (همه در ابزار توسعه موبایل) | PASS با ریسک پذیرفته‌شده (SEC-10) |
| دسکتاپ (Rust، Tauri 2) | `apps/desktop/src-tauri/Cargo.lock` (505 crate) | 505 | cargo-audit: **۰** آسیب‌پذیری؛ ۴ هشدار «unmaintained» | PASS با هشدار (SC-06) |
| image API (`python:3.13-slim-trixie`) و وب (`node:22-trixie-slim`) | — | — | Trivy 0.77.0 در CI روی PR #16: **۰** HIGH/CRITICAL قابل رفع، ۰ کل (Debian 13.8) | PASS |
| اسرار در تاریخچه | — | همه commitها | Gitleaks: **۰** | PASS |
| مجوزها (license) | — | وابستگی‌های production | `scripts/check_licenses.py` در CI | PASS |

## اجراها و دستورها
| بررسی | دستور | خروجی |
|---|---|---|
| pip-audit (این ممیزی) | `uv export --frozen --no-dev --no-hashes` سپس `uv tool run pip-audit -r req.txt --no-deps --disable-pip` | `No known vulnerabilities found` |
| pip-audit (CI) | همه گروه‌ها با `--require-hashes`، `pip-audit==2.10.1` | سبز در job Supply chain روی PR #16 |
| pnpm audit (این ممیزی) | `pnpm audit --prod --json` | moderate: `minimatch` (2 advisory)، `glob` (3 advisory)؛ مسیر همه از `apps/mobile` (زنجیره `expo-router` و jest) |
| pnpm audit (CI) | `pnpm audit --audit-level high` | سبز |
| Gitleaks | `gitleaks git --redact` روی کل تاریخچه (8.30.0 این ممیزی؛ 8.30.1 با checksum در CI) | `no leaks found` |
| Trivy | `aquasec/trivy:0.77.0 image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1` | جدول Report Summary: API 0، وب 0 |
| SBOM | **جدید در این ممیزی:** Trivy CycloneDX برای هر دو image، artifact `sbom` با نگهداری ۹۰ روز (`.github/workflows/ci.yml`) | در اولین اجرای CI پس از commit `1f2808d` |
| Bandit و Semgrep | [SECURITY_AUDIT.md](SECURITY_AUDIT.md) | — |

`semgrep.dev` در این محیط مسدود بود؛ قواعد از مخزن رسمی `semgrep/semgrep-rules` روی GitHub خوانده شد.

## یافته‌ها
| شناسه | شدت | شرح | اقدام |
|---|---|---|---|
| SC-01 | LOW | ۵ advisory moderate در `glob` و `minimatch` (ReDoS و دور زدن الگوی ignore). فقط در ابزار build و test موبایل؛ در bundle اپ و سرور نیست. | پذیرفته؛ با به‌روزرسانی بعدی Expo SDK دوباره بسنجید. ارتقای دستی transitive با `pnpm.overrides` می‌تواند Expo را بشکند و انجام نشد. |
| SC-02 | INFO | `prometheus-client>=0.21` در `pyproject.toml` تنها وابستگی بازه‌دار است. | نسخه دقیق در `uv.lock` و نصب با `--frozen`، پس build بازتولیدپذیر است؛ در به‌روزرسانی بعدی `==` شود. |
| SC-03 | LOW | image پایه با tag، نه digest (SEC-08). | در صورت نیاز به بازتولید بیت‌به‌بیت، digest سنجاق شود و Renovate/Dependabot آن را به‌روز کند. |
| SC-04 | LOW | CI بررسی آسیب‌پذیری crateهای Rust دسکتاپ را ندارد. | پیشنهاد: `cargo audit` در `native.yml`. نتیجه اجرای محلی پایین. |
| SC-05 | INFO | Dependabot یا Renovate پیکربندی نشده است. | پیشنهاد به مالک. |
| SC-06 | INFO | ۴ crate بی‌نگهدار در زنجیره Tauri (بالا). | با به‌روزرسانی Tauri دنبال شود؛ آسیب‌پذیری شناخته‌شده ندارند. |

## مجوزها
`check_licenses.py` فهرست مجوزهای production را از `pip-licenses` و `pnpm licenses list --prod` می‌خواند و با سیاست [LICENSE_POLICY.md](../security/LICENSE_POLICY.md) می‌سنجد؛ استثناهای پذیرفته LGPL (`psycopg`، `sharp-libvips`) و جایگزینی Redis با Valkey و MinIO با SeaweedFS (مجوز AGPL) در ADRها ثبت است.

## وابستگی‌های تکراری یا بی‌استفاده
در `pyproject.toml` هر کتابخانه یک بار و با نسخه دقیق آمده است. `livekit` (SDK بلادرنگ) و `http-ece` فقط در گروه توسعه برای آزمون‌اند؛ `livekit-api` در runtime. بسته بی‌استفاده آشکاری در runtime Python دیده نشد (همه import می‌شوند). برای Node، بررسی بسته بی‌استفاده با ابزاری مثل `knip` انجام نشد (NOT RUN).

<a id="rust"></a>
## Rust (دسکتاپ)
`cargo-audit audit --db advisory-db` (پایگاه RustSec، clone 2026-12-11) روی `Cargo.lock`: **۰ آسیب‌پذیری** در ۵۰۵ crate. هشدار unmaintained: `chrono 0.4.46` (RUSTSEC-2026-0543)، `zbus_names 4.3.5` (RUSTSEC-2026-0371)، `zvariant 5.15.1` (RUSTSEC-2026-0370)، `zvariant_derive 5.15.1` (RUSTSEC-2026-0372)؛ همه وابستگی غیرمستقیم Tauri هستند (zbus برای D-Bus در Linux).
