# Database (PostgreSQL 16)

منبع حقیقت: مدل‌های SQLAlchemy در `apps/api/src/school_api/modules/*/models.py` و migrationهای `apps/api/migrations/versions/` (`0001` تا `0003`). تست `test_models_match_migrations` تضمین می‌کند این دو از هم جدا نشوند.

## اصول
- **مرز داده = tenant** (ADR-0003). هر جدول tenant-owned ستون `tenant_id` دارد و RLS (ENABLE + FORCE) با شرط `tenant_id = current_setting('app.tenant_id')` روی آن فعال است. API با نقشی اجرا می‌شود که NOSUPERUSER و NOBYPASSRLS است.
- **FK ترکیبی برای زنجیره مالکیت**: جدول‌های آموزشی به والد خود با `(tenant_id, school_id, parent_id)` اشاره می‌کنند، پس دیتابیس اجازه نمی‌دهد کلاسی از مدرسه B به پایه یا سالِ مدرسه A وصل شود، حتی اگر کد اشتباه کند.
- **تاریخچه حذف نمی‌شود**: ثبت‌نام با `status` و `ended_at` بسته می‌شود؛ `audit_events` فقط قابل افزودن است (trigger).
- زمان‌ها `timestamptz` در UTC؛ تاریخ‌های تقویمی (شروع/پایان سال و نیمسال) نوع `date` میلادی‌اند و فقط در UI شمسی نمایش داده می‌شوند.

## ERD (فاز 3a)

```mermaid
erDiagram
    organizations ||--o{ tenants : owns
    tenants ||--o{ regions : contains
    regions ||--o{ regions : "parent (province > region > district)"
    tenants ||--o{ schools : contains
    regions ||--o{ schools : "groups"
    users ||--o{ memberships : has
    tenants ||--o{ memberships : scopes
    schools ||--o{ memberships : "school-scoped roles"
    regions ||--o{ memberships : "regional_admin"
    users ||--o{ guardian_student_relations : "guardian / student"
    tenants ||--o{ support_access_grants : grants
    users ||--o{ auth_sessions : has
    schools ||--o{ academic_years : has
    academic_years ||--o{ terms : has
    schools ||--o{ grade_levels : has
    schools ||--o{ fields : has
    schools ||--o{ subjects : has
    grade_levels ||--o{ subjects : "optional"
    academic_years ||--o{ classrooms : has
    grade_levels ||--o{ classrooms : has
    fields ||--o{ classrooms : "optional"
    classrooms ||--o{ enrollments : has
    users ||--o{ enrollments : "student"
    classrooms ||--o{ teacher_assignments : has
    subjects ||--o{ teacher_assignments : has
    users ||--o{ teacher_assignments : "teacher"
```

## قیدهای مهم

| جدول | قید | چرا |
|---|---|---|
| `regions` | `UNIQUE(tenant_id, code)`، FK ترکیبی والد، `kind IN (province, region, district)`، والد ≠ خود | قاعده «نوع والد» (استان ← منطقه ← ناحیه) در API بررسی می‌شود |
| `memberships` | `role_valid`، `school_role_has_school`، `tenant_role_has_no_school`، `region_role_has_region`، `region_only_for_region_roles`، یکتایی `(tenant, user, role, school, region)` با NULLS NOT DISTINCT | نقش و scope ناسازگار در دیتابیس هم رد می‌شود |
| `users` | `phone` یکتا و قالب E.164 (`^\+[1-9][0-9]{7,14}$`) | D-08 |
| `academic_years` | `ends_on > starts_on`، index یکتای جزئی «یک سال فعال در هر مدرسه» | D-24 |
| `terms` | داخل بازه سال و بدون هم‌پوشانی (API) | |
| `grade_levels` | `level BETWEEN 1 AND 12`، یکتا در مدرسه | جدول `grades` برای نمره (فاز 6) آزاد ماند |
| `classrooms` | ظرفیت ۱ تا ۲۰۰، نام یکتا در سال | |
| `enrollments` | `(status = 'active') = (ended_at IS NULL)`، index یکتای جزئی «یک ثبت‌نام فعال برای هر دانش‌آموز در هر سال» | D-25؛ ظرفیت با قفل ردیف کلاس (`SELECT … FOR UPDATE`) کنترل می‌شود |
| `teacher_assignments` | یکتا `(classroom, subject, teacher)` | |

## RLS
جدول‌های دارای RLS: `memberships`، `schools`، `guardian_student_relations`، `support_access_grants` (0002) و `regions`، `academic_years`، `terms`، `grade_levels`، `fields`، `subjects`، `classrooms`، `enrollments`، `teacher_assignments` (0003). هنوز بدون RLS: `tenants`، `organizations`، `users`، `auth_sessions`، `audit_events` (ADR-0003).

## Migration
- `0003` شامل migration داده است: `vice_principal` ← `academic_deputy`. downgrade آن را برمی‌گرداند و membershipهای `regional_admin` را حذف می‌کند (چون در طرح قبلی معنا ندارند).
- round-trip `base → head` در تست‌ها اجرا می‌شود.
