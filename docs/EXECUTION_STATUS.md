# وضعیت اجرا (Execution Status)

آخرین به‌روزرسانی: 2026-12-10 (UTC)
Branch: `feat/foundation-health-auth-tenant`
فاز جاری: A (Repository audit) و B (Foundation) — اولین vertical slice

## 1. نتیجه Repository audit

| مورد | یافته |
|---|---|
| Default branch | `main`، بدون branch دیگر، بدون PR باز |
| تاریخچه | ۵ commit، همه مستندات (`126e059` تا `17d7dd7`) |
| فایل‌ها | `README.md` و چهار سند در `docs/` (حدود ۶۳ KB متن) |
| کد، package، lockfile، migration، CI، Dockerfile | **وجود نداشت** |
| فایل مخفی یا secret | وجود نداشت (`ls -la`، `git ls-files`) |
| LICENSE | **وجود ندارد**؛ repository عمومی (public) است ← تصمیم لازم (بخش ۵) |

نتیجه: repository در عمل خالی از کد بود؛ هیچ فرضی درباره کد آماده گرفته نشد.

### تعارض‌ها با اسناد مرجع
- `TECHNICAL_DECISIONS.md` «Redis» را نام برده است. Redis 8 تحت AGPLv3/RSALv2/SSPL منتشر می‌شود که برای توزیع On-Premise ریسک مجوز دارد. در Compose و CI از **Valkey** (BSD-3، سازگار با پروتکل Redis) استفاده شد؛ کد فقط کلاینت `redis-py` (MIT) را می‌شناسد. ← [ADR-0006](architecture/adr/0006-valkey-instead-of-redis-server.md)
- TanStack Query و Zod در سند مرجع آمده‌اند ولی در این slice لازم نبودند و اضافه نشدند (قاعده «بدون dependency غیرضروری»). در فاز C با اولین فرم‌ها/جداول پیچیده بازبینی می‌شوند.
- ساختار پیشنهادی `packages/ui|types|api-client|config` ایجاد نشد، چون فعلاً فقط یک frontend وجود دارد؛ ایجاد پوشه خالی خلاف قاعده «بدون placeholder» بود. ← [ADR-0001](architecture/adr/0001-monorepo-layout-and-tooling.md)

## 2. آنچه در این مرحله ساخته شد

Vertical slice: **Platform health + Tenant bootstrap + Login/Session**، از UI تا پایگاه داده.

| لایه | محتوا |
|---|---|
| API (`apps/api`) | FastAPI modular monolith؛ ماژول‌های `platform`، `identity`، `tenancy`، `audit` |
| داده | PostgreSQL؛ migration `0001`: `users`، `auth_sessions`، `organizations`، `tenants`، `memberships`، `audit_events` (append-only با trigger) |
| Auth | Argon2id، JWT دسترسی ۱۰ دقیقه‌ای در حافظه، refresh token مات با rotation و تشخیص reuse در cookie از نوع HttpOnly + SameSite=Strict، بررسی زنده session در هر درخواست، logout با revoke، محدودیت brute-force با Valkey/Redis |
| Tenancy | ایجاد سازمان + tenant + مالک در یک تراکنش (فقط platform super admin)؛ tenant context فقط از membership معتبر سمت سرور؛ پاسخ ۴۰۴ یکسان برای tenant ناموجود و tenant دیگران |
| Authorization | Permission + scope در `core/authz.py`؛ ماتریس در [AUTHORIZATION_MATRIX](security/AUTHORIZATION_MATRIX.md) و تست پارامتری برای همه نقش‌ها |
| Health | `/platform/health/live` و `/platform/health/ready` (DB + migration + Redis؛ 503 در صورت خرابی) |
| Observability | لاگ JSON روی stdout، `X-Correlation-Id` در همه پاسخ‌ها و خطاها و audit |
| Web (`apps/web`) | Next.js فارسی/RTL؛ صفحه ورود، پیشخوان (حساب، عضویت‌ها، سلامت سامانه)، فرم ایجاد tenant و فهرست tenantها برای مدیر پلتفرم؛ تاریخ شمسی متمرکز در `lib/date.ts` |
| Ops | `docker-compose.yml`، Dockerfileها (non-root)، `.env.example` بدون secret، CLI `school-api bootstrap-admin` و `school-api openapi` |
| CI | `.github/workflows/ci.yml`: lint، typecheck، تست روی PostgreSQL/Valkey واقعی، build، E2E مرورگر، license gate، pip-audit، pnpm audit، gitleaks |

## 3. نتایج واقعی اجرا (در محیط توسعه Claude، 2026-12-10)

| فرمان | نتیجه |
|---|---|
| `uv run ruff check .` / `ruff format --check .` | پاس |
| `uv run mypy` (strict) و `uv run mypy tests` | پاس، بدون خطا |
| `uv run pytest` روی PostgreSQL 16.15 و Redis 7.0.15 محلی | **56 passed** |
| `uv run alembic upgrade head` → `alembic check` → `downgrade base` | پاس، بدون drift |
| `pnpm lint` / `pnpm typecheck` | پاس |
| `pnpm test` (Vitest + Testing Library + axe-core) | **18 passed** |
| `pnpm build` (Next.js 16.5.1) | موفق |
| `pnpm test:e2e` (Playwright با Google Chrome محلی، دسکتاپ و موبایل) روی stack واقعی | **4 passed** |
| `scripts/check_licenses.py` روی dependencyهای production | ok |
| `pip-audit` و `pnpm audit --audit-level high` | بدون آسیب‌پذیری شناخته‌شده |
| `docker compose config` | معتبر |

### آنچه این محیط نتوانست اجرا کند (جعل نشده)
- **Docker daemon در دسترس نبود** (`failed to connect to the docker API at unix:///var/run/docker.sock`). بنابراین `docker compose up` و build ایمیج‌ها اینجا اجرا نشد؛ فقط اعتبار فایل Compose بررسی شد. اولین اجرای واقعی ایمیج‌ها باید روی ماشین توسعه یا CI انجام شود.
- **دانلود مرورگر Playwright** از `cdn.playwright.dev` با 403 مسدود بود؛ E2E محلی با Chrome نصب‌شده سیستم اجرا شد. CI مرورگر رسمی را نصب می‌کند.
- تست‌های محلی روی PostgreSQL 16 و Redis 7 اجرا شدند؛ CI روی PostgreSQL 18 (pgvector) و Valkey 9.2 اجرا می‌شود. نتیجه CI در PR ثبت می‌شود.

## 4. Done / Not Done این slice

Done (با شواهد بالا): health، login، refresh rotation، logout، `/auth/me`، tenant bootstrap و فهرست tenantها، خواندن tenant و اعضا با مجوز، audit append-only، تست‌های cross-tenant و role escalation، UI متصل به API واقعی با حالت‌های loading/empty/error/success.

Not Done (صریح):
- **فراموشی رمز عبور**: صفحه وجود ندارد، چون provider ایمیل/پیامک انتخاب نشده؛ UI به‌جای لینک مرده این را اعلام می‌کند.
- **MFA** برای مدیران: طراحی در threat model، پیاده‌سازی در فاز C.
- **PostgreSQL RLS**: هنوز فعال نیست؛ isolation فعلاً در لایه application و تست‌شده است. ← ADR-0003
- مدیریت اعضا (افزودن/حذف/تغییر نقش)، schools زیر tenant، guardian relation، support access زمان‌دار: فاز C.
- Worker، MinIO، LiveKit، AI service: عمداً در این مرحله ساخته نشدند (بدون placeholder).
- Light/dark: از `prefers-color-scheme` پیروی می‌کند؛ کلید دستی هنوز نیست.
- OpenTelemetry: فقط correlation id و لاگ ساخت‌یافته؛ exporter هنوز نیست.
- SBOM: license gate هست ولی فایل SBOM (CycloneDX/SPDX) در release pipeline هنوز تولید نمی‌شود.

## 5. ریسک‌ها و تصمیم‌های لازم از مالک محصول

1. **مجوز repository**: repo عمومی است و LICENSE ندارد (یعنی «همه حقوق محفوظ» ولی کد برای همه قابل مشاهده). برای محصول تجاری SaaS/On-Premise باید تصمیم گرفته شود: private کردن repo یا انتخاب مجوز.
2. **ESLint 9.39.5** پشتیبانی رسمی‌اش تمام شده، ولی pluginهای `eslint-config-next` 16.5.1 هنوز ESLint 10 را پشتیبانی نمی‌کنند. فقط ابزار توسعه است؛ با انتشار نسخه سازگار ارتقا می‌یابد. ← ADR-0007
3. **Lockout هدفمند**: محدودیت ۵ تلاش ناموفق برای هر حساب در ۱۵ دقیقه، به مهاجم اجازه می‌دهد حساب یک مدیر را موقتاً قفل کند. کاهش ریسک (CAPTCHA/MFA/backoff تدریجی) در فاز C.
4. **IP واقعی کاربر** فقط وقتی درست است که `FORWARDED_ALLOW_IPS` دقیقاً به reverse proxy/وب محدود باشد (در Compose تنظیم شده؛ در استقرار واقعی باید بازبینی شود).
5. **وابستگی‌های LGPL** (`psycopg`، `sharp-libvips`) بررسی و به‌صورت استثنای مستند پذیرفته شدند ← [LICENSE_POLICY](security/LICENSE_POLICY.md). اگر مشاور حقوقی نظر دیگری دارد، `psycopg` با `asyncpg` (Apache-2.0) قابل جایگزینی است.
6. ایمیج‌های Docker با tag پین شده‌اند نه digest؛ pin با digest پیش از release.
7. سیاست نگهداری داده کودک، دیتاسنتر و providerهای پیامک/پرداخت/AI همچنان تصمیم باز هستند (بخش ۱۵ TECHNICAL_DECISIONS).

## 6. برنامه مرحله‌ای بعدی

| فاز | محدوده | معیار پذیرش کلیدی |
|---|---|---|
| C — Identity & tenancy | schools زیر tenant، مدیریت اعضا و نقش‌ها با audit، guardian_student_relations، MFA (TOTP) برای مدیران، support access زمان‌دار، RLS به‌عنوان defense-in-depth، seed توسعه | تست منفی cross-tenant برای هر endpoint جدید؛ والد فقط فرزند مجاز؛ تغییر نقش audit شود |
| D — School core | سال تحصیلی، ترم، پایه، درس، کلاس، تخصیص معلم، برنامه هفتگی، تقویم شمسی و تعطیلات | تست مرز روز تهران/UTC؛ UI و API end-to-end |
| E — LMS | دوره/درس/منابع، MinIO و signed URL، progress، تکلیف | دانش‌آموز فقط محتوای کلاس خود؛ فایل خصوصی بدون مجوز قابل دریافت نیست |
| F — Live classroom | LiveKit adapter، token کوتاه‌عمر، webhook با امضا و dedup، attendance | webhook جعلی رد شود؛ رویداد تکراری حضور را خراب نکند |
| G — Assessment & parent portal | بانک سؤال، آزمون، نمره با audit، پورتال والد | تغییر نمره بدون مجوز ممکن نباشد |
| H — AI | gateway، policy، RAG tenant-aware، دستیار معلم | تست adversarial نشت cross-tenant در retrieval |
| I — SaaS/On-Prem hardening | entitlements، SBOM، backup/restore، observability | restore آزمایش شود؛ release checklist |

## 7. دستورهای اجرا

راهنمای کامل: [operations/LOCAL_SETUP.md](operations/LOCAL_SETUP.md).
