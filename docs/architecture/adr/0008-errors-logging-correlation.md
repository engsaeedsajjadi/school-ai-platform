# ADR-0008: error envelope، لاگ و correlation id

- Date: 2026-12-10 — Status: Accepted

## Decision
- همه خطاها: `{"error": {"code", "message", "details", "correlation_id"}}`، در OpenAPI به‌صورت `ErrorEnvelope` اعلام شده است. خطای validation مقدار ورودی را بازتاب نمی‌دهد (رمزها لو نمی‌روند).
- `X-Correlation-Id` ورودی (اگر الگوی امن داشته باشد) پذیرفته، وگرنه تولید می‌شود؛ در پاسخ، لاگ و audit ثبت می‌شود. UI آن را به‌عنوان «کد پیگیری» نمایش می‌دهد.
- لاگ‌ها JSON روی stdout. access log uvicorn در ایمیج خاموش است و لاگ درخواست خود برنامه (بدون IP و بدون body) جایگزین آن است.
- هدرهای امنیتی (nosniff، DENY، no-referrer، no-store، CSP سخت) روی همه پاسخ‌های API.

## Migration plan
OpenTelemetry SDK و exporter در فاز I؛ correlation id به trace id نگاشت می‌شود.
