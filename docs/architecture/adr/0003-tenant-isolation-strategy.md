# ADR-0003: جداسازی tenant و tenant context

- Date: 2026-12-10 — Status: Accepted (RLS: Proposed برای فاز C)

## Context
محصول SaaS چندمستاجری است و داده کودک را نگه می‌دارد. نشت بین tenantها بدترین شکست ممکن است.

## Options
1. دیتابیس جدا برای هر tenant. 2. schema جدا. 3. جدول مشترک با `tenant_id`، enforcement در application، و RLS به‌عنوان لایه دوم.

## Decision
گزینه 3 برای SaaS (On-Premise در عمل یک یا چند tenant روی نصب جدا دارد).
- `tenant_id` هرگز از body/query پذیرفته نمی‌شود. tenant از path خوانده می‌شود و **فقط** وقتی معتبر است که کاربر membership فعال در tenant فعال داشته باشد (`tenancy/deps.py::require_tenant_permission`).
- بدون membership: پاسخ 404 یکسان با tenant ناموجود (بدون oracle وجود). با membership ولی بدون permission: 403 و audit `authz.denied`.
- queryهای سرویس همیشه `tenant_id` را از `TenantAccess` می‌گیرند.
- RLS هنوز فعال نشده است: نیاز به نقش دیتابیس غیرمالک برای application، `SET LOCAL app.tenant_id` در هر تراکنش و سازگاری با pooling دارد. در فاز C، همراه با اولین جدول‌های tenant-owned پرحجم (schools، classes) اضافه می‌شود.

## Consequences
تست‌های منفی cross-tenant اجباری‌اند (`tests/test_tenancy.py`، `tests/test_authz_matrix.py`). تا فعال شدن RLS، یک باگ query در application می‌تواند نشت ایجاد کند؛ این ریسک در threat model ثبت است.

## Security impact
نقش در یک tenant به tenant دیگر منتقل نمی‌شود (تست شده). suspend شدن tenant یا membership فوراً دسترسی را قطع می‌کند (تست شده).

## Migration plan
فاز C: نقش `school_app` بدون `BYPASSRLS`، policyهای `USING (tenant_id = current_setting('app.tenant_id')::uuid)`، و تست اینکه query بدون context هیچ ردیفی برنمی‌گرداند.
