# ADR-0006: Valkey به‌جای Redis server

- Date: 2026-12-10 — Status: Accepted

## Context
سند مرجع Redis را برای cache/queue/rate-limit نام برده است. Redis 8 تحت AGPLv3 / RSALv2 / SSPLv1 منتشر می‌شود. توزیع On-Premise به مشتری، تعهدات AGPL را مطرح می‌کند.

## Decision
در Compose و CI از Valkey 9.2 (BSD-3-Clause، fork بنیاد Linux، سازگار با پروتکل Redis) استفاده می‌شود. کد فقط به پروتکل وابسته است (`redis-py`، MIT). مشتری می‌تواند Redis مدیریت‌شده خودش را هم وصل کند.

## Consequences
هیچ تغییر کدی لازم نیست؛ تست محلی این مرحله روی Redis 7.0 (BSD) و CI روی Valkey 9.2 اجرا می‌شود.
