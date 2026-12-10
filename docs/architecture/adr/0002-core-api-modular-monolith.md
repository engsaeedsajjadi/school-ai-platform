# ADR-0002: Core API — FastAPI modular monolith با SQLAlchemy همگام

- Date: 2026-12-10 — Status: Accepted

## Context
سند مرجع FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL را تعیین کرده است. باید بین API همگام و ناهمگام انتخاب شود.

## Options
1. async SQLAlchemy + asyncpg. 2. sync SQLAlchemy + psycopg 3 در threadpool FastAPI.

## Decision
گزینه 2. endpointها `def` هستند و FastAPI آن‌ها را در threadpool اجرا می‌کند. دلایل: سادگی تراکنش و تست، خطای کمتر در lazy-loading، و نبود I/O طولانی در این لایه (کارهای طولانی به worker می‌روند). ماژول‌ها در `school_api/modules/<domain>/` با `models`، `service`، `schemas`، `router` و `deps` جدا هستند و جدول‌های یکدیگر را مستقیم تغییر نمی‌دهند (`tenancy` برای کاربر از `identity.service` استفاده می‌کند).

## Consequences
ظرفیت هم‌زمانی هر worker به اندازه threadpool و pool اتصال (۱۰+۱۰) محدود است؛ برای مقیاس، تعداد worker/replica افزایش می‌یابد. LiveKit webhook و AI streaming در فازهای بعد ممکن است endpointهای async بخواهند؛ ترکیب هر دو در FastAPI پشتیبانی می‌شود.

## Security impact
هر درخواست یک session و تراکنش دارد؛ در خطا rollback می‌شود. رویدادهای audit مربوط به شکست صریحاً commit می‌شوند تا با rollback از بین نروند.

## Migration plan
در صورت نیاز به async، ماژول‌به‌ماژول با `AsyncSession` جایگزین می‌شود؛ مدل‌ها تغییری نمی‌کنند.
