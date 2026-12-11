# ADR-0005: ارتباط هم‌مبدأ وب و API، و CSRF

- Date: 2026-12-10 — Status: Accepted

## Decision
مرورگر فقط با مبدأ وب صحبت می‌کند؛ Next.js مسیر `/api/v1/*` را به Core API rewrite می‌کند. API هیچ CORS ای سرو نمی‌کند. endpointهایی که با cookie کار می‌کنند (`/auth/refresh`) هدر `X-Requested-With: fetch` را الزامی می‌کنند: فرم cross-site نمی‌تواند آن را بفرستد و script cross-origin بدون CORS اجازه ندارد. بقیه endpointها با Bearer هستند و ذاتاً CSRF-safe.

## Consequences
مقصد rewrite در Next.js هنگام **build** تعیین می‌شود (`API_INTERNAL_URL` به‌عنوان build arg). API باید فقط به `FORWARDED_ALLOW_IPS` لایه وب/پراکسی اعتماد کند تا IP واقعی کاربر برای rate limit درست باشد.

## Security impact
cookie همیشه first-party است؛ `SameSite=Strict` + هدر سفارشی دو لایه دفاع CSRF‌اند.
