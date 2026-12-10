# ADR-0003: جداسازی tenant و tenant context

- Date: 2026-12-10 — Status: Accepted (RLS پیاده‌شده در فاز C)

## Context
محصول SaaS چندمستاجری است و داده کودک را نگه می‌دارد. نشت بین tenantها بدترین شکست ممکن است.

## Options
1. دیتابیس جدا برای هر tenant. 2. schema جدا. 3. جدول مشترک با `tenant_id`، enforcement در application، و RLS به‌عنوان لایه دوم.

## Decision
گزینه 3 برای SaaS (On-Premise در عمل یک یا چند tenant روی نصب جدا دارد).
- `tenant_id` هرگز از body/query پذیرفته نمی‌شود. tenant از path خوانده می‌شود و **فقط** وقتی معتبر است که کاربر membership فعال در tenant فعال داشته باشد (`tenancy/deps.py::require_tenant_permission`).
- بدون membership: پاسخ 404 یکسان با tenant ناموجود (بدون oracle وجود). با membership ولی بدون permission: 403 و audit `authz.denied`.
- queryهای سرویس همیشه `tenant_id` را از `TenantAccess` می‌گیرند.
- **RLS (فاز C، migration `0002`)**: روی `schools`، `memberships`، `guardian_student_relations` و `support_access_grants` با `ENABLE` و `FORCE`. policy خواندن: `tenant_id = current_setting('app.tenant_id', true)::uuid` یا ردیف متعلق به خود کاربر (`app.user_id`) تا کاربر عضویت‌ها و grantهای خود را پیش از انتخاب tenant ببیند. policy نوشتن: فقط همان tenant (`USING` و `WITH CHECK`).
- context با `set_config(name, value, true)` (معادل `SET LOCAL`) در همان تراکنش تنظیم می‌شود (`db/context.py`)؛ بنابراین با connection pool به درخواست بعدی نشت نمی‌کند.
- API با نقش `school_app` (NOSUPERUSER، NOBYPASSRLS) وصل می‌شود؛ migration با مالک schema اجرا می‌شود و سپس `school-api grant-app-role` دسترسی جدول‌ها را می‌دهد. نقش superuser یا BYPASSRLS رد می‌شود.
- جدول‌های `tenants`، `organizations`، `users`، `auth_sessions` و `audit_events` هنوز RLS ندارند (یا سراسری‌اند یا مالک آن‌ها کاربر است)؛ در فازهای بعد بازبینی می‌شوند.

## Consequences
تست‌های منفی cross-tenant اجباری‌اند (`tests/test_tenancy.py`، `tests/test_authz_matrix.py`، `tests/test_phase_c.py`). `tests/test_rls.py` با نقش واقعی غیر superuser ثابت می‌کند بدون context هیچ ردیفی دیده نمی‌شود و نوشتن یا جابه‌جایی ردیف به tenant دیگر رد می‌شود. هر جدول tenant-owned جدید در فازهای بعد باید در همان migration policy بگیرد.

## Security impact
نقش در یک tenant به tenant دیگر منتقل نمی‌شود (تست شده). suspend شدن tenant یا membership فوراً دسترسی را قطع می‌کند (تست شده).

## Migration plan
فاز C: نقش `school_app` بدون `BYPASSRLS`، policyهای `USING (tenant_id = current_setting('app.tenant_id')::uuid)`، و تست اینکه query بدون context هیچ ردیفی برنمی‌گرداند.
