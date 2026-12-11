# API Contract

- قرارداد ماشینی: [`openapi.json`](openapi.json) (تولید با `uv run school-api openapi`؛ تست `test_committed_openapi_contract_is_current` از drift جلوگیری می‌کند).
- پیشوند: `/api/v1`. نسخه جدید ناسازگار ← `/api/v2`؛ مسیر قدیمی حداقل یک release با هدر `Deprecation` باقی می‌ماند.
- احراز هویت: `Authorization: Bearer <access_token>`؛ refresh با cookie `sap_refresh` و هدر `X-Requested-With: fetch`.
- زمان‌ها: ISO-8601 در UTC. تبدیل شمسی فقط در UI.
- صفحه‌بندی: `limit` و `offset`؛ پاسخ `{items, total, limit, offset}`.
- خطا (همه کدها):

```json
{"error": {"code": "not_found", "message": "tenant not found", "details": null, "correlation_id": "4f1c..."}}
```

| code | HTTP | معنی |
|---|---|---|
| `validation_error` | 422 | ورودی نامعتبر؛ `details` مسیر فیلدها را دارد، نه مقدارشان |
| `unauthorized` | 401 | بدون/با token یا session نامعتبر |
| `forbidden` | 403 | عضو است ولی permission ندارد |
| `csrf_check_failed` | 403 | هدر `X-Requested-With` نیست |
| `not_found` | 404 | وجود ندارد **یا** در scope شما نیست |
| `conflict` | 409 | مثلاً slug تکراری |
| `schedule_conflict` | 409 | زنگ برنامه هفتگی با زنگ دیگری از همان برنامه تداخل دارد؛ `details.conflicts` نوع تداخل (`classroom`، `teacher`، `room`) و زنگ موجود را می‌دهد |
| `content_in_use` | 409 | محتوا پیشرفت دانش‌آموز دارد (باید بایگانی شود)، یا دوره/سرفصل محتوا دارد |
| `content_too_large` | 413 | فایل از `SCHOOL_CONTENT_MAX_UPLOAD_MB` بزرگ‌تر است |
| `unsupported_file_type` | 422 | نوع واقعی فایل (از بایت‌های آن) برای این نوع محتوا مجاز نیست |
| `download_not_allowed` | 403 | ذخیره آفلاین برای محتوایی که `downloadable` نیست |
| `range_not_satisfiable` | 416 | بازه `Range` خارج از فایل |
| `storage_unavailable` | 503 | object storage تنظیم نشده یا در دسترس نیست (ADR-0015) |
| `too_many_attempts` | 429 | با هدر `Retry-After` |
| `service_unavailable` | 503 | وابستگی (مثلاً Redis) در دسترس نیست |
| `internal_error` | 500 | با correlation id گزارش شود |

## Endpointهای فعلی

| Method | Path | توضیح |
|---|---|---|
| GET | `/platform/health/live` | زنده بودن فرایند |
| GET | `/platform/health/ready` | DB + migration + Redis؛ 503 اگر آماده نیست |
| POST | `/auth/login` | `{email, password}` ← access token + cookie |
| POST | `/auth/refresh` | rotation |
| POST | `/auth/logout` | revoke session |
| GET | `/auth/me` | کاربر، permissionهای پلتفرم، عضویت‌ها |
| GET | `/platform/tenants` | فهرست tenantها (مدیر پلتفرم) |
| POST | `/platform/tenants` | سازمان + tenant + مالک (مدیر پلتفرم) |
| GET | `/tenants/{tenant_id}` | اطلاعات tenant (اعضا) |
| GET | `/tenants/{tenant_id}/members` | اعضا (نقش‌های مدیریتی و auditor) |

Idempotency: ایجاد tenant با `tenant_slug` یکتا طبیعتاً idempotent است (تکرار ← 409). هدر عمومی `Idempotency-Key` برای عملیات مالی/نمره در فازهای بعد اضافه می‌شود.
