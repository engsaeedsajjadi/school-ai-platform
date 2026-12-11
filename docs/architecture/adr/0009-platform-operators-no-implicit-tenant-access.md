# ADR-0009: اپراتور پلتفرم بدون دسترسی ضمنی به داده tenant

- Date: 2026-12-10 — Status: Accepted

## Decision
`platform_super_admin` فقط چرخه عمر tenant را مدیریت می‌کند (`platform.tenants.read|create`). او به داده درون tenant (مثلاً فهرست اعضا) دسترسی ندارد مگر membership داشته باشد؛ تست `test_platform_admin_has_no_implicit_tenant_data_access` این را تضمین می‌کند. دسترسی پشتیبانی صریح، محدود به tenant، زمان‌دار و audit‌شده است ← [ADR-0011](0011-time-bound-support-access.md). اولین super admin فقط با CLI (`school-api bootstrap-admin`) ساخته می‌شود و CLI از ساخت دومی امتناع می‌کند.

## Security impact
حساب مدیر پلتفرم که به سرقت برود، به‌تنهایی داده دانش‌آموزان را لو نمی‌دهد.
