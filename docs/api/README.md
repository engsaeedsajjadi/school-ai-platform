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
| `content_too_large` | 413 | فایل از `SCHOOL_CONTENT_MAX_UPLOAD_MB` (محتوا) یا `SCHOOL_ASSIGNMENT_MAX_UPLOAD_MB` (تکلیف) بزرگ‌تر است |
| `deadline_passed` | 409 | مهلت ارسال این تکلیف (یا ارسال دوباره) گذشته است |
| `already_graded` | 409 | کار نمره گرفته و دیگر تغییر نمی‌کند |
| `assignment_closed` | 409 | تکلیف بسته شده است |
| `assignment_in_progress` | 409 | کاری ارسال شده؛ تکلیف حذف یا گروه‌بندی آن عوض نمی‌شود (باید بسته شود) |
| `grades_exist` | 409 | نمره ثبت شده؛ نمره کل یا روبریک تکلیف عوض نمی‌شود |
| `rubric_in_use` | 409 | تکلیفی از روبریک استفاده می‌کند؛ فقط بایگانی می‌شود |
| `not_in_group` | 403 | دانش‌آموز در تکلیف گروهی هنوز گروهی ندارد |
| `unsupported_file_type` | 415 | نوع واقعی فایل (از بایت‌های آن) برای این نوع محتوا، پیوست یا ارسال مجاز نیست |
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

## تکلیف و نمره (فاز 6a)

همه زیر `/api/v1/tenants/{tenant_id}`. جزئیات و schemaها در [`openapi.json`](openapi.json)؛ تصمیم‌ها در ADR-0017.

| Method | Path | توضیح |
|---|---|---|
| GET/POST | `/schools/{sid}/rubrics` | فهرست و ساخت روبریک (معیارها با امتیاز) |
| PATCH/DELETE | `/schools/{sid}/rubrics/{id}` | ویرایش یا بایگانی؛ روبریک در استفاده: `409 rubric_in_use` |
| GET/POST | `/schools/{sid}/assignments` | فهرست و ساخت تکلیف (فردی/گروهی، همه کلاس یا دانش‌آموزان انتخابی با یادداشت ویژه) |
| GET/PATCH/DELETE | `/schools/{sid}/assignments/{id}` | با `row_version`؛ حذف فقط پیش از اولین ارسال |
| POST | `/schools/{sid}/assignments/{id}/publish`، `/close` | انتشار (مهلت باید در آینده باشد) و بستن |
| POST/DELETE | `/schools/{sid}/assignments/{id}/attachments[/{file_id}]` | پیوست معلم (multipart) |
| GET | `/schools/{sid}/assignments/{id}/work` | وضعیت هر دانش‌آموز یا گروه (ارسال نشده، ارسال شده، برگشت، نمره) |
| GET | `/schools/{sid}/assignments/{id}/submissions/{sub}` | همه نسخه‌ها، فایل‌ها و نمره |
| POST | `…/submissions/{sub}/return` | برگرداندن برای اصلاح با یادداشت و مهلت اختیاری |
| POST | `…/submissions/{sub}/grade` | نمره (عدد یا امتیاز معیارهای روبریک) و بازخورد؛ تغییر نمره `reason` می‌خواهد |
| GET | `…/submissions/{sub}/grade-history` | تاریخچه append-only نمره |
| GET | `/schools/{sid}/assignment-report` | گزارش ارسال، تأخیر و کار ارسال‌نشده |
| GET | `/my-assignments`، `/my-assignments/{id}` | دانش‌آموز: تکالیف خود، یادداشت ویژه، پیوست‌ها، معیارها، نسخه‌ها، بازخورد و نمره |
| POST | `/my-assignments/{id}/submissions` | multipart: `client_op_id` (UUID)، `body`، `files`؛ 201 نسخه جدید، 200 تکرار همان ارسال |
| POST | `/assignment-files/{file_id}/link` | `{kind: attachment\|submission}` ← لینک کوتاه‌عمر `/api/v1/files/{token}` |
