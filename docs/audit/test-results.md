# نتایج آزمون‌ها (دستور تکمیلی، بند ۶)

تاریخ: 2026-12-12. شاخه: `integration/release-audit-v2`. هر عدد زیر از یک اجرای واقعی است. تستی که اجرا نشده با NOT_RUN یا BLOCKED آمده و Passed اعلام نشده است.

## محیط‌ها

- **L (محلی):**
  - کانتینر ممیزی با Ubuntu، Python 3.13.x با uv، Node 22 و pnpm.
  - سرویس‌ها: PostgreSQL 16 با pgvector، Valkey/Redis 7، SeaweedFS 4.57 (S3، `-volume.max=300`) و Mailpit 1.27.
  - بدون Docker، بدون LiveKit و بدون Ollama.
  - تست‌ها با نقش غیرمالک `school_app_test` (NOBYPASSRLS) اجرا می‌شوند.
- **CI:** GitHub Actions با Docker واقعی.
  - سرویس‌ها: PostgreSQL 18 با pgvector، Valkey، SeaweedFS، LiveKit و Egress واقعی، و Ollama (qwen2.5:0.5b، nomic-embed-text).
  - workflowها: `ci.yml` (۵ job) و `native.yml` (۶ job).

## خلاصه

| دسته | دستور | محیط | پاس | ناموفق | رد | نتیجه |
|---|---|---|---:|---:|---:|---|
| Backend unit و integration (کل) | `uv run pytest -q` | L | 482 | 1* | 5 | PASS با یک استثنای محیطی |
| همان، تست ناموفق با رفع مسیر venv | `PYTHONPATH=src:.venv/…/site-packages pytest tests/test_observability.py::test_serve_with_several_processes_adds_up_their_metrics` | L | 1 | 0 | 0 | PASS |
| Backend (کل، با LiveKit و Ollama) | job `API` | CI | ← جدول CI (همه سبز) | | | |
| Lint و format API | `ruff check src tests` و `ruff format --check` | L | — | 0 | — | PASS (۲۰۴ فایل) |
| Type check API | `mypy src tests` | L | — | 0 | — | PASS (۲۰۴ فایل) |
| Migration | `alembic upgrade head`، `alembic check`، `downgrade 0020`، `upgrade head`، و `test_downgrade_and_upgrade_roundtrip` (base تا head) | L | همه | 0 | — | PASS |
| Frontend unit | `pnpm exec vitest run` (apps/web) | L | 139 (۲۲ فایل) | 0 | 0 | PASS |
| TypeScript و lint وب | `pnpm exec tsc --noEmit`، `pnpm lint` | L | — | 0 | — | PASS |
| API Contract | `test_committed_openapi_contract_is_current` و تولید `packages/api-client` | L | 1 | 0 | 0 | PASS |
| Multi-tenant isolation | `test_rls.py`، `test_security_sweep.py`، و تست‌های cross-tenant هر ماژول | L | همه | 0 | 0 | PASS |
| Authentication و Authorization | `test_auth.py` (۲۳)، `test_authz_matrix.py`، `test_phase_c.py` (۳۱)، `test_safeguarding.py` (۴) | L | همه | 0 | 0 | PASS |
| Live classroom (منطق و webhook) | `test_live.py` (۲۷)، `test_live_unit.py` (۱۴) | L | 41 | 0 | 0 | PASS |
| Live classroom (LiveKit و Egress واقعی) | `test_live_livekit.py` | L | 0 | 0 | 3 | SKIP-L؛ در CI ← جدول CI |
| AI Engine (منطق، ایمنی، RAG، providerها) | `test_ai.py` | L | 25 | 0 | 2 | PASS؛ ۲ تست مدل واقعی در CI |
| Billing | `test_billing.py` (۱۷) | L | 17 | 0 | 0 | PASS |
| Backup و Restore (منطق ذخیره‌ساز) | `test_storage_backup.py` (۱۰) | L | 10 | 0 | 0 | PASS |
| Backup و Restore رمزشده (اسکریپت‌ها، داده واقعی) | `scripts/backup.sh` و `scripts/restore.sh` با shim به‌جای compose | L | ۷ گام | 0 | — | PASS ([deployment-readiness.md](deployment-readiness.md)) |
| نصب تمیز (لایه برنامه) | migration، grant، storage-init، bootstrap-admin، serve | L | ۸ گام | 0 | — | PASS |
| Docker Compose startup، Backup و Restore روی stack کامل | `scripts/prod-smoke.sh` | CI | ← جدول CI (همه سبز) | | | |
| E2E | Playwright (`apps/web/e2e`، ۱۶ فایل) | CI | ← جدول CI (همه سبز) | | | |
| Mobile | jest، typecheck، lint، bundle | CI | ← جدول CI (همه سبز) | | | |
| Shell scripts | `shellcheck -S warning scripts/*.sh` | L | — | 0 | — | PASS |
| ظرفیت کلاس آنلاین (بند ۲۳.۱) | — | — | — | — | — | NOT_RUN، BLOCKED (REM-009) |
| Load test API | k6 (دور اول ممیزی) | L | — | — | — | PASS: p95 = ۱۱۲٫۶ms، خطای ۰٪ ([PERFORMANCE_RELIABILITY_AUDIT.md](PERFORMANCE_RELIABILITY_AUDIT.md)) |

\* `test_serve_with_several_processes_adds_up_their_metrics`:
- در این محیط، پردازه‌های فرزند `uvicorn --workers 2` (روش spawn) بسته‌های venv محلی را پیدا نمی‌کنند (`ModuleNotFoundError: No module named 'fastapi'`).
- مشکل در کد نیست و با همان کد بدون تغییرات این PR هم تکرار شد.
- با `PYTHONPATH` به venv پاس شد. در CI پاس است. image Docker هم با دو پردازه در prod-smoke سالم است.

۵ تست ردشده محلی:
- `test_ai.py:920` و `test_ai.py:975`: بدون Ollama.
- `test_live_livekit.py` (۳ تست): بدون LiveKit.

هر ۵ در CI با `SCHOOL_TEST_REQUIRE_*` اجباری‌اند و رد نمی‌شوند.

## تست‌های تازه این PR

| تست | آنچه می‌سنجد | نتیجه |
|---|---|---|
| `test_safeguarding.py::test_a_report_reaches_the_schools_safeguarding_staff_only` | ثبت گزارش؛ صف فقط برای کادر؛ بستن بدون اقدام 422؛ گزارش بسته 409؛ audit بدون متن | PASS |
| `test_safeguarding.py::test_reports_are_validated_scoped_and_limited` | مدرسه دیگر یا tenant دیگر 404، فرد غیرعضو 422، سقف ۱۰ گزارش باز 429، صف از tenant دیگر رد | PASS |
| `test_safeguarding.py::test_a_verified_guardian_reports_to_the_childs_school` | ولیِ تأییدشده برای مدرسه فرزند | PASS |
| `test_safeguarding.py::test_counseling_notes_are_for_the_schools_counselors_only` | فقط مشاور همان مدرسه؛ متن رمزشده در DB؛ مدیر، معلم، دانش‌آموز، مالک و مشاور مدرسه دیگر رد؛ audit | PASS |
| `tests/safeguarding.test.tsx` (۳ تست) | فرم گزارش با اعتبارسنجی و axe، صف کادر، یادداشت مشاوره با تاریخ شمسی | PASS |
| `test_rls.py`، `test_security_sweep.py`، `test_migrations_and_audit.py` | خودکار روی دو جدول و ۶ مسیر تازه | PASS |
| `prod-smoke.sh`: پشتیبان رمزشده، رد بدون کلید، سقف منابع | CI | ← جدول CI |

## CI

### commit `d7229a3` (کد ادغام‌شده در `main` با PR #16)

۱۱ از ۱۱ job سبز. API ۴۸۰ پاس و ۰ رد (LiveKit، Egress و Ollama واقعی)، E2E ۳۴ پاس، API-client contract ۴ پاس، Production: Trivy ۰ و prod-smoke PASS.

### PR #17 (همین شاخه)، commit `9825e74`

۱۱ از ۱۱ job سبز (run های 48983979655 و 48983979658). commit بعدی فقط همین جدول را پر می‌کند و کدی را تغییر نمی‌دهد.

| job | نتیجه | توضیح |
|---|---|---|
| API | success | pytest: ۴۸۸ پاس، ۰ رد، ۰ skip (با LiveKit، Egress و Ollama واقعی)؛ ۱۳ دقیقه و ۵۳ ثانیه |
| Web | success | vitest: ۱۳۹ پاس در ۲۲ فایل؛ lint، tsc و build |
| E2E | success | Playwright: ۳۴ پاس؛ API-client contract: ۴ پاس |
| Supply chain | success | مجوزها، آسیب‌پذیری‌ها، gitleaks |
| Production | success | لاگ CI: `backup: encrypting`، `restore: decrypting`، `restore: done … (schema at backup time 0021)`، بررسی سقف منابع، `prod-smoke: PASS` |
| Mobile | success | |
| Android | success | روی `3dfb884` با خطای گذرای دانلود Gradle (`foojay-resolver-convention`) رد شده بود؛ روی `9825e74` بدون تغییر در کد Android سبز شد |
| iOS | success | |
| Desktop × 3 | success | macOS، Windows، Ubuntu |

## مسیر لاگ‌ها

| لاگ | جا |
|---|---|
| pytest کامل محلی | `/tmp/pytest_v2.log` در محیط ممیزی (موقت) |
| نصب تمیز محلی | `/tmp/clean_install.log` (موقت) |
| CI | صفحه Checks در [PR #17](https://github.com/engsaeedsajjadi/school-ai-platform/pull/17) و artifact `sbom` |
