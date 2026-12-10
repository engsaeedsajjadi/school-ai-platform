# Authorization Matrix

منبع حقیقت در کد: `apps/api/src/school_api/core/authz.py`. اجرای این جدول: `apps/api/tests/test_authz_matrix.py` (همه ۱۱ نقش tenant) و `tests/test_tenancy.py`.

قاعده کلی: مجوز = نقش دارای permission **و** scope معتبر (membership فعال در tenant فعال). frontend هیچ تصمیم دسترسی نمی‌گیرد؛ فقط بر اساس `permissions` و `memberships` در `/auth/me` چیزی را نشان می‌دهد یا پنهان می‌کند.

## Endpointها

| Endpoint | Permission | ناشناس | بدون membership در آن tenant | عضو بدون permission |
|---|---|---|---|---|
| `GET /platform/health/live`، `/ready` | عمومی (بدون داده حساس) | 200 | — | — |
| `POST /auth/login` | عمومی، rate-limited | 200/401/429 | — | — |
| `POST /auth/refresh` | cookie + `X-Requested-With: fetch` | 401 / 403 بدون هدر | — | — |
| `POST /auth/logout`، `GET /auth/me` | احراز هویت | 401 | — | — |
| `GET /platform/tenants` | `platform.tenants.read` | 401 | — | 403 |
| `POST /platform/tenants` | `platform.tenants.create` | 401 | — | 403 |
| `GET /tenants/{id}` | `tenant.read` | 401 | **404** | 403 |
| `GET /tenants/{id}/members` | `tenant.members.read` | 401 | **404** | 403 + audit |

## نقش ← permission

| نقش | platform.tenants.* | tenant.read | tenant.members.read |
|---|---|---|---|
| platform_super_admin | ✓ | ✗ (بدون membership) | ✗ (بدون membership) |
| organization_owner | ✗ | ✓ | ✓ |
| organization_admin | ✗ | ✓ | ✓ |
| school_admin | ✗ | ✓ | ✓ |
| principal | ✗ | ✓ | ✓ |
| auditor | ✗ | ✓ | ✓ (فقط خواندن) |
| vice_principal | ✗ | ✓ | ✗ |
| teacher | ✗ | ✓ | ✗ |
| student | ✗ | ✓ | ✗ |
| parent_guardian | ✗ | ✓ | ✗ |
| counselor | ✗ | ✓ | ✗ |
| content_manager | ✗ | ✓ | ✗ |
| support_agent | هنوز پیاده نشده؛ دسترسی زمان‌دار در فاز C | | |

## مواردی که با تست منفی پوشش داده شده‌اند
- مالک tenant A ← tenant B: 404 (هم خود tenant هم اعضا)؛ پیام خطا با tenant ناموجود یکسان.
- نقش در یک tenant به tenant دیگر منتقل نمی‌شود.
- مالک tenant نمی‌تواند endpoint پلتفرم را صدا بزند (role escalation): 403.
- فیلد اضافی مثل `tenant_id` در body ایجاد tenant رد می‌شود (422، `extra=forbid`).
- tenant یا membership معلق: دسترسی فوراً قطع می‌شود.
- کاربر غیرفعال، session revoke‌شده، token با کلید جعلی، session ناموجود، audience دیگر: 401.
- نقش ناشناخته هیچ permission ای نمی‌دهد.
