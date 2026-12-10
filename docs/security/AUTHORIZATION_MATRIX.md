# Authorization Matrix

منبع حقیقت در کد: `apps/api/src/school_api/core/authz.py` (نقش ← permission، نقش‌های قابل اعطا) و `apps/api/src/school_api/modules/tenancy/deps.py` (scope، support grant، MFA). اجرای این جدول: `tests/test_authz_matrix.py`، `tests/test_tenancy.py`، `tests/test_phase_c.py` و `tests/test_rls.py`.

قاعده کلی: مجوز = نقش دارای permission **و** scope معتبر (membership فعال در tenant فعال، و برای نقش‌های مدرسه‌ای فقط همان مدرسه) **و** در صورت فعال بودن سیاست، ورود دومرحله‌ای برای کارهای مدیریتی. frontend هیچ تصمیم دسترسی نمی‌گیرد؛ فقط بر اساس `GET /tenants/{id}/access` چیزی را نشان می‌دهد یا پنهان می‌کند. لایه دوم: PostgreSQL RLS روی جدول‌های tenant-owned (ADR-0003).

## Endpointها

| Endpoint | Permission | ناشناس | بدون membership | عضو بدون permission |
|---|---|---|---|---|
| `GET /platform/health/live`، `/ready` | عمومی (بدون داده حساس) | 200 | — | — |
| `POST /auth/login` | عمومی، rate-limited؛ اگر MFA فعال باشد challenge برمی‌گرداند (بدون cookie) | 200/401/429 | — | — |
| `POST /auth/mfa/verify` | challenge کوتاه‌عمر + کد TOTP؛ rate-limited | 401/429 | — | — |
| `POST /auth/mfa/totp/setup`، `/enable`، `/disable` | احراز هویت؛ disable و enable کد معتبر می‌خواهند | 401 | — | — |
| `POST /auth/refresh` | cookie + `X-Requested-With: fetch` | 401 / 403 بدون هدر | — | — |
| `POST /auth/logout`، `GET /auth/me` | احراز هویت | 401 | — | — |
| `GET /platform/tenants` | `platform.tenants.read` | 401 | — | 403 |
| `POST /platform/tenants` | `platform.tenants.create` (+ MFA در صورت سیاست) | 401 | — | 403 |
| `GET /tenants/{id}`، `/access`، `GET /schools` | `tenant.read` | 401 | **404** | 403 |
| `POST /tenants/{id}/schools` | `tenant.schools.manage` | 401 | **404** | 403 + audit |
| `GET /tenants/{id}/members` | `tenant.members.read` (محدود به scope) | 401 | **404** | 403 + audit |
| `POST /members`، `PATCH /members/{mid}` | `tenant.members.manage` + نقش قابل اعطا + scope | 401 | **404** | 403 + audit |
| `GET/POST /guardian-relations`، `POST …/{rid}/revoke` | `tenant.guardians.manage` + scope دانش‌آموز | 401 | **404** | 403 + audit |
| `GET /tenants/{id}/my-children` | `guardian.children.read` (فقط رابطه‌های فعال خود ولی) | 401 | **404** | 403 |
| `GET/POST /support-grants`، `POST …/{gid}/revoke` | `tenant.support.grant` | 401 | **404** | 403 + audit |

## نقش ← permission

ستون‌ها: R = `tenant.read`، MR = `tenant.members.read`، MM = `tenant.members.manage`، SM = `tenant.schools.manage`، GM = `tenant.guardians.manage`، SG = `tenant.support.grant`، CH = `guardian.children.read`.

| نقش | scope | R | MR | MM | SM | GM | SG | CH | نقش‌های قابل اعطا |
|---|---|---|---|---|---|---|---|---|---|
| organization_owner | کل tenant | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | همه |
| organization_admin | کل tenant | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | همه به‌جز owner و org admin |
| school_admin | یک مدرسه | ✓ | ✓ | ✓ | ✗ | ✓ | ✗ | ✗ | معاون، معلم، دانش‌آموز، ولی، مشاور، مدیر محتوا — فقط در مدرسه خود |
| principal | یک مدرسه | ✓ | ✓ | ✓ | ✗ | ✓ | ✗ | ✗ | مثل school_admin |
| auditor | tenant یا مدرسه | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | — |
| vice_principal، teacher، student، counselor | یک مدرسه | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | — |
| content_manager | tenant یا مدرسه | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | — |
| parent_guardian | tenant | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | — |
| platform_super_admin | پلتفرم | فقط `platform.tenants.*`؛ **بدون** دسترسی ضمنی به داده tenant (ADR-0009) |
| support_agent | پلتفرم | هیچ؛ فقط با grant زمان‌دار tenant: R و MR، فقط‌خواندنی، هر استفاده audit `support.access` (ADR-0011) |

## قواعد اضافی
- مدیر نمی‌تواند membership خودش را تعلیق کند (جلوگیری از قفل شدن tenant).
- نقش مدرسه‌ای بدون `school_id` و نقش سازمانی با `school_id` رد می‌شوند (هم در API، هم با CHECK در دیتابیس).
- رابطه ولی–دانش‌آموز فقط بین عضو فعال با نقش `parent_guardian` و عضو فعال با نقش `student` در همان tenant ساخته می‌شود؛ school admin فقط برای دانش‌آموزان مدرسه خود.
- `mfa_required_for_admins=true` (در production اجباری): permissionهای مدیریتی (`ADMIN_PERMISSIONS`) فقط با session‌ای که `amr=pwd+totp` دارد؛ در غیر این صورت 403 `mfa_required`.

## مواردی که با تست منفی پوشش داده شده‌اند
- مالک tenant A ← tenant B: 404 (خود tenant، اعضا، مدارس، روابط، grantها)؛ پیام با tenant ناموجود یکسان.
- نقش در یک tenant به tenant دیگر منتقل نمی‌شود؛ مالک tenant نمی‌تواند endpoint پلتفرم را صدا بزند.
- org admin نمی‌تواند owner یا org admin بسازد؛ school admin نمی‌تواند در مدرسه دیگر عضو اضافه کند یا اعضای آن را ببیند.
- معلم نمی‌تواند اعضا را ببیند یا مدیریت کند؛ نقش‌های غیر ولی `my-children` ندارند؛ ولی فقط فرزندان مرتبط خود را می‌بیند و با لغو رابطه دسترسی قطع می‌شود.
- support agent بدون grant: 404؛ با grant منقضی یا لغوشده: 404؛ با grant فعال: فقط خواندن، نوشتن 403.
- فیلد اضافی در body رد می‌شود (422، `extra=forbid`)؛ tenant یا membership معلق: دسترسی فوراً قطع می‌شود.
- RLS: بدون tenant context هیچ ردیفی دیده نمی‌شود؛ نوشتن یا جابه‌جایی ردیف به tenant دیگر توسط دیتابیس رد می‌شود.
- MFA: token مرحله اول به‌جای access token پذیرفته نمی‌شود؛ کد تکراری (replay) رد می‌شود؛ تلاش‌های اشتباه محدود می‌شوند.
