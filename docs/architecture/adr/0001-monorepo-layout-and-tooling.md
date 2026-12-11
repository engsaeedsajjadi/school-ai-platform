# ADR-0001: ساختار monorepo و ابزارها

- Date: 2026-12-10 — Status: Accepted

## Context
Repository خالی بود. سند مرجع ساختار `apps/{web,admin,api,worker,ai-service}` و `packages/{ui,types,api-client,config}` را پیشنهاد می‌کند، ولی قاعده پروژه ساخت placeholder را منع می‌کند.

## Options
1. همه پوشه‌های پیشنهادی از ابتدا. 2. فقط appهایی که کد واقعی دارند، با ابزار هر زبان. 3. ابزار build یکپارچه (Nx/Turborepo/Bazel).

## Decision
گزینه 2: `apps/api` (Python، uv + `uv.lock`) و `apps/web` (pnpm workspace + `pnpm-lock.yaml`). اسکریپت‌های ریشه (`pnpm lint|typecheck|test|build`) فقط appهای JS را اجرا می‌کنند؛ API با `uv run` در CI. `packages/*` وقتی ساخته می‌شود که مصرف‌کننده دوم وجود داشته باشد (مثلاً `packages/ui` هنگام ساخت admin desktop، یا `api-client` تولیدشده از `docs/api/openapi.json`). Turborepo فعلاً لازم نیست.

## Consequences
ساده و قابل‌فهم؛ دو lockfile. تایپ‌های API در `apps/web/lib/api.ts` دستی‌اند؛ قرارداد OpenAPI در `docs/api/openapi.json` commit شده و تست، هم‌خوانی آن با کد را تضمین می‌کند. ریسک drift بین تایپ‌های دستی و OpenAPI تا تولید خودکار client وجود دارد (فاز C).

## Security impact
lockfileها و `--frozen` در CI از تغییر بی‌صدای dependency جلوگیری می‌کنند.

## Migration plan
افزودن `packages/api-client` با generator (مثلاً openapi-typescript) و حذف تایپ‌های دستی.
