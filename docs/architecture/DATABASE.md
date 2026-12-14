# Database (PostgreSQL 16)

منبع حقیقت: مدل‌های SQLAlchemy در `apps/api/src/school_api/modules/*/models.py` و migrationهای `apps/api/migrations/versions/` (`0001` تا `0020`). تست `test_models_match_migrations` تضمین می‌کند این دو از هم جدا نشوند.

## اصول
- **مرز داده = tenant** (ADR-0003). هر جدول tenant-owned ستون `tenant_id` دارد و RLS (ENABLE + FORCE) با شرط `tenant_id = current_setting('app.tenant_id')` روی آن فعال است. API با نقشی اجرا می‌شود که NOSUPERUSER و NOBYPASSRLS است.
- **FK ترکیبی برای زنجیره مالکیت**: جدول‌های آموزشی به والد خود با `(tenant_id, school_id, parent_id)` اشاره می‌کنند، پس دیتابیس اجازه نمی‌دهد کلاسی از مدرسه B به پایه یا سالِ مدرسه A وصل شود، حتی اگر کد اشتباه کند.
- **تاریخچه حذف نمی‌شود**: ثبت‌نام با `status` و `ended_at` بسته می‌شود؛ `audit_events` فقط قابل افزودن است (trigger).
- زمان‌ها `timestamptz` در UTC؛ تاریخ‌های تقویمی (شروع/پایان سال و نیمسال) نوع `date` میلادی‌اند و فقط در UI شمسی نمایش داده می‌شوند.

## ERD (فاز 3a، 4، 5، 6a، 6b، 7، 8، 9، 10 و 12)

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
    users ||--o{ password_reset_tokens : resets
    tenants ||--o{ data_erasure_requests : erases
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
    academic_years ||--o{ schedules : has
    terms ||--o{ schedules : "optional"
    schedules ||--o{ schedule_entries : has
    teacher_assignments ||--o{ schedule_entries : "class + subject + teacher"
    tenants ||--o{ holidays : "tenant-wide"
    schools ||--o{ holidays : "school"
    academic_years ||--o{ courses : has
    subjects ||--o{ courses : has
    grade_levels ||--o{ courses : has
    courses ||--o{ curriculum_units : "ordered"
    schools ||--o{ contents : has
    courses ||--o{ contents : "optional"
    curriculum_units ||--o{ contents : "optional"
    contents ||--o{ content_versions : "files"
    contents ||--o{ content_audiences : "classes"
    classrooms ||--o{ content_audiences : ""
    content_versions ||--o{ content_downloads : "tokens issued"
    schools ||--o{ learning_paths : has
    learning_paths ||--o{ learning_path_items : "ordered"
    contents ||--o{ learning_path_items : ""
    users ||--o{ content_progress : "learner"
    contents ||--o{ content_progress : ""
    users ||--o{ content_notes : "learner"
    users ||--o{ sync_operations : "device ops"
    teacher_assignments ||--o{ assignments : "set by"
    rubrics ||--o{ rubric_criteria : "ordered"
    rubrics ||--o{ assignments : "graded with"
    assignments ||--o{ assignment_students : "chosen + note"
    assignments ||--o{ assignment_groups : has
    assignment_groups ||--o{ assignment_group_members : ""
    assignments ||--o{ assignment_attachments : files
    assignments ||--o{ submissions : "per student or group"
    submissions ||--o{ submission_versions : "immutable"
    submission_versions ||--o{ submission_files : ""
    assignments ||--o{ grades : "per student"
    grades ||--o{ grade_criterion_scores : ""
    grades ||--o{ grade_events : "append-only"
    question_banks ||--o{ question_categories : has
    question_banks ||--o{ questions : has
    question_banks ||--o{ question_images : has
    question_categories |o--o{ questions : groups
    teacher_assignments ||--o{ exams : "set by"
    exams ||--o{ exam_questions : "snapshot copies"
    questions |o--o{ exam_questions : "copied from"
    exams ||--o{ exam_attempts : "per student"
    exam_attempts ||--o{ exam_answers : "one per question"
    exam_attempts ||--o{ exam_score_events : "append-only"
    teacher_assignments ||--o{ live_sessions : "taught by"
    live_sessions ||--o{ live_rooms : "main + breakouts"
    live_sessions ||--o{ live_participants : "roster + attendance"
    live_sessions ||--o{ live_session_events : "provider events, append-only"
    live_sessions ||--o{ live_session_consents : "recording consent, append-only"
    live_sessions ||--o{ live_recordings : "egress"
    live_sessions ||--o{ live_messages : "chat / questions"
    live_sessions ||--o{ live_polls : ""
    live_polls ||--o{ live_poll_options : ""
    live_poll_options ||--o{ live_poll_votes : ""
    live_sessions ||--o{ live_hand_raises : ""
    live_sessions ||--o{ live_whiteboard_ops : "versioned"
    users ||--o{ notifications : "inbox"
    notifications ||--o{ notification_deliveries : "one per outside channel"
    users ||--o{ notification_preferences : "category x channel"
    users ||--o{ push_subscriptions : "browser endpoints"
    users ||--o{ push_devices : "mobile FCM tokens"
    schools ||--o{ notification_broadcasts : "school messages"
    tenants ||--o{ notification_templates : "custom texts"
    teacher_assignments ||--o{ attendance_records : "lesson x day x student"
    users ||--o{ guardian_link_requests : "guardian asks"
    guardian_link_requests |o--o| guardian_student_relations : "approval creates"
    schools ||--o{ conversations : "guardian <-> staff"
    conversations ||--o{ conversation_messages : ""
    tenants ||--o| ai_policies : "AI policy"
    users ||--o{ ai_requests : "ledger, no text"
    tenants ||--o{ ai_cache : "answers by hash"
    users ||--o{ ai_conversations : "tutor, owner only"
    ai_conversations ||--o{ ai_messages : ""
    ai_requests |o--o{ ai_messages : "answered by"
    schools ||--o{ ai_drafts : "teacher drafts"
    ai_requests |o--o{ ai_drafts : "answered by"
    contents ||--o| knowledge_sources : "index state"
    contents ||--o{ knowledge_chunks : "text + vector(pgvector)"
    curriculum_units ||--o{ unit_prerequisites : "needs"
    curriculum_units |o--o{ questions : "unit_id"
    curriculum_units |o--o{ exam_questions : "unit_id (copied)"
    curriculum_units |o--o{ assignments : "unit_id"
    users ||--o{ learner_mastery : "per unit"
    users ||--o{ learner_profiles : "per school"
    users ||--o{ review_items : "SM-2 per unit"
    review_items ||--o{ review_logs : "append-only"
    users ||--o{ learning_recommendations : "per unit x kind"
    plans ||--o{ subscriptions : "current / pending"
    tenants ||--o| subscriptions : "one per tenant"
    subscriptions ||--o{ invoices : "period x kind"
    invoices ||--o{ payments : "gateway or bank transfer"
    tenants ||--o{ billing_events : "webhook dedupe"
    lead_requests |o--o| tenants : "approved sign-up"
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
| `schedules` | index یکتای جزئی «یک برنامه فعال در هر سال و نیمسال» (`COALESCE(term_id, nil)`) | D-27 |
| `schedule_entries` | FK ترکیبی `(tenant, school, teacher_assignment_id, classroom_id, teacher_user_id)` به تخصیص؛ سه **exclusion constraint** با `btree_gist`: هم‌پوشانی `int4range(start_minute, end_minute)` در یک روز برای همان کلاس، همان معلم یا همان مکان رد می‌شود | ADR-0014؛ بازه‌ها نیم‌باز‌اند، پس زنگ‌های پشت‌سرهم تداخل ندارند |
| `holidays` | `ends_on >= starts_on`، حداکثر ۶۲ روز؛ `school_id` خالی یعنی همه مدارس tenant | D-29 |
| `courses` | یکتا `(academic_year, subject, grade_level)` | D-30 |
| `curriculum_units` | یکتا `(course_id, position)` **DEFERRABLE INITIALLY DEFERRED** تا جابه‌جایی ترتیب در یک تراکنش ممکن باشد | |
| `contents` | `kind` و `status` در فهرست مجاز؛ `available_until > available_from`؛ FK ترکیبی به دوره و سرفصل؛ `row_version` و `change_xid xid8` (trigger `stamp_change_xid`) | D-33، ADR-0016 |
| `content_versions` | یکتا `(content_id, version)` و `storage_key`؛ sha256 و حجم ثبت می‌شود | D-36، ADR-0015 |
| `content_audiences` | کلید `(content_id, classroom_id)` با FK ترکیبی به کلاس همان مدرسه | D-35 |
| `content_progress`، `content_notes` | یکتا `(content_id, user_id)`؛ درصد ۰ تا ۱۰۰؛ یادداشت با `row_version` برای تشخیص تعارض | ADR-0016 |
| `sync_operations` | کلید اصلی `(tenant_id, user_id, op_id)`؛ نتیجه هر عملیات ذخیره می‌شود | idempotency، ADR-0016 |
| `learning_path_items` | کلید `(path_id, content_id)` و یکتا `(path_id, position)` DEFERRABLE | |
| `assignments` | FK ترکیبی `(tenant, school, teacher_assignment_id, classroom_id, teacher_user_id)`؛ `kind`، `audience` و `status` در فهرست مجاز؛ `late_until > due_at`؛ `max_score > 0` | ADR-0017 |
| `assignment_group_members` | یکتا `(assignment_id, student_user_id)`: هر دانش‌آموز حداکثر یک گروه در هر تکلیف | D-42 |
| `submissions` | دقیقاً یکی از `student_user_id` و `group_id` (`one_owner`)؛ یکتا برای هر دانش‌آموز یا گروه در هر تکلیف | |
| `submission_versions` | یکتا `(submission_id, version)`؛ یکتا `(submitted_by_user_id, client_op_id)` | ارسال idempotent، ADR-0017 |
| `rubric_criteria` | یکتا `(rubric_id, position)`؛ `max_points > 0` | |
| `grades` | یکتا `(assignment_id, student_user_id)`؛ `graded_by_user_id NOT NULL`؛ `0 <= score <= max_score`؛ `source IN ('assignment')` | نمره انسانی، D-44 |
| `grade_events` | trigger `grade_events_append_only` هر UPDATE/DELETE را رد می‌کند | تاریخچه نمره |
| `question_banks` | یکتا `(school_id, title)` | D-46 |
| `questions` | `kind` و `difficulty` در فهرست مجاز؛ `points > 0`؛ سؤال تصویری بدون `image_id` رد می‌شود؛ index GIN روی `tags` | ADR-0018 |
| `exams` | FK ترکیبی به تخصیص مثل `assignments`؛ `closes_at > opens_at`؛ مدت ۱ تا ۶۰۰ دقیقه؛ دفعات ۱ تا ۱۰ | ADR-0018 |
| `exam_questions` | یکتا `(exam_id, position)` با DEFERRABLE (جابه‌جایی ترتیب در یک تراکنش) و `(exam_id, question_id)` | رونوشت سؤال |
| `exam_attempts` | یکتا `(exam_id, student_user_id, number)`؛ index یکتای جزئی `uq_exam_attempts_one_open`: حداکثر یک attempt `in_progress` برای هر دانش‌آموز | شروع هم‌زمان |
| `exam_answers` | یکتا `(attempt_id, exam_question_id)`؛ `revision` برای ذخیره نسخه‌دار؛ `manual_points` فقط با `graded_by_user_id` | ADR-0018 |
| `exam_score_events` | trigger `exam_score_events_append_only` هر UPDATE/DELETE/TRUNCATE را رد می‌کند | تاریخچه نمره آزمون |
| `live_sessions` | FK ترکیبی به تخصیص مثل `exams`؛ `status IN (scheduled, live, ended, cancelled)`؛ `scheduled_end_at > scheduled_start_at`؛ ظرفیت ۲ تا ۱۰۰۰؛ `row_version` | ADR-0019 |
| `live_rooms` | `room_name` یکتا و opaque؛ index یکتای جزئی «یک اتاق اصلی برای هر جلسه» | اتاق‌های گروهی هنگام باز شدن ساخته می‌شوند |
| `live_participants` | یکتا `(session_id, user_id)`؛ `role IN (host, moderator, student)`؛ `status IN (allowed, removed)`؛ `attended_seconds >= 0` | roster و جمع حضور |
| `live_session_events` | یکتا `(tenant_id, provider, provider_event_id)`؛ trigger append-only | dedup webhook |
| `live_session_consents` | `decision IN (granted, withdrawn)`؛ trigger append-only | رضایت ضبط قابل ممیزی |
| `live_recordings` | `egress_id` یکتا؛ index یکتای جزئی «حداکثر یک ضبط در حال اجرا برای هر جلسه»؛ `status` شامل `deleted` | نگهداری و حذف |
| `live_messages` | `kind IN (chat, announcement, question)`؛ متن ۱ تا ۱۰۰۰ نویسه؛ یکتا `(session, sender, client_msg_id)` | ارسال idempotent |
| `live_poll_options`، `live_poll_votes` | یکتا `(poll_id, position)`؛ یکتا `(poll_id, participant_id, option_id)` | |
| `live_hand_raises` | index یکتای جزئی «یک دست بالای باز برای هر شرکت‌کننده» | |
| `live_whiteboard_ops` | یکتا `(session_id, seq)` | ترتیب و نسخه تخته |
| `notifications` | index یکتای جزئی `(tenant_id, user_id, dedup_key)` وقتی کلید هست؛ `link` فقط مسیر نسبی (`^/[^/]`)؛ دسته در فهرست مجاز؛ index جزئی خوانده‌نشده‌ها | dedup رویداد، ADR-0020 |
| `notification_deliveries` | یکتا `(notification_id, channel)`؛ `status` و `channel` در فهرست مجاز؛ `attempts >= 0`؛ `error_code` کوتاه و بدون PII | هر کانال یک بار |
| `notification_preferences` | کلید `(tenant, user, category, channel)`؛ کانال شامل `in_app` | ترجیح کاربر |
| `push_subscriptions` | index یکتای جزئی روی hash endpoint (اشتراک فعال)؛ endpoint فقط HTTPS (یا loopback برای گیرنده تست، که production رد می‌کند)؛ کلیدها با کلید رمزنگاری داده و وابسته به id ردیف رمز می‌شوند | Web Push |
| `push_devices` | index یکتای جزئی `(tenant_id, token_hash)` وقتی `revoked_at IS NULL`؛ `platform IN (android, ios)`؛ توکن FCM رمزشده نگه داشته می‌شود و فقط hash آن برای یکتایی است | اپ موبایل، ADR-0023 |
| `auth_sessions.client` | `client IN (web, native)`، پیش‌فرض `web`؛ نشست بومی refresh token را در بدنه می‌گیرد، نه کوکی | ADR-0023 |
| `notification_broadcasts` | `audience IN (school, grade_level, classroom, teacher_assignment)`؛ مخاطب غیرمدرسه بدون `target_id` رد می‌شود | پیام مدرسه |
| `notification_templates` | کلید `(tenant, category, locale)` | قالب سفارشی |
| `attendance_records` | یکتا `(teacher_assignment_id, on_date, student_user_id)`؛ `status IN (present, absent, late, excused)`؛ دقیقه تأخیر فقط برای `late`؛ `row_version` | D-65 |
| `guardian_link_requests` | index یکتای جزئی «یک درخواست باز برای هر ولی و شماره دانش‌آموزی»؛ `(status = 'pending') = (decided_at IS NULL)` | D-63 |
| `unit_prerequisites` | کلید `(unit_id, prerequisite_unit_id)`؛ CHECK خودارجاع؛ FK ترکیبی tenant/school به هر دو واحد؛ دور در سرویس رد می‌شود (۴۰۹) | ADR-0022 |
| `questions`، `exam_questions`، `assignments` | `unit_id` اختیاری با FK ترکیبی `(tenant_id, school_id, unit_id)` به `curriculum_units` (unique تازه `uq_curriculum_units_scope_id`) | واحد از همان مدرسه |
| `learner_mastery` | یکتا `(student_user_id, unit_id)`؛ `mastery` و `confidence` بین ۰ و ۱؛ `status` در فهرست مجاز | ADR-0022 |
| `learner_profiles` | یکتا `(school_id, student_user_id)`؛ سطح ماشین و سطح معلم (`override_level`) در فهرست مجاز؛ سطح معلم فقط با نام ثبت‌کننده (`(override_level IS NULL) = (override_by_user_id IS NULL)`)؛ دلیل در API اجباری است | D-77، D-79 |
| `review_items` | یکتا `(student_user_id, unit_id)`؛ ease بین ۱٫۳ و ۳٫۰؛ فاصله ۰ تا ۳۶۵۰ روز | SM-2 |
| `review_logs` | rating در فهرست مجاز (به‌اضافه `evidence_lapse`)؛ trigger `review_logs_no_update` هر UPDATE را رد می‌کند | فقط افزودنی |
| `learning_recommendations` | index یکتای جزئی `uq_learning_recommendations_open`: یک پیشنهاد باز برای هر `(student, unit, kind)`؛ `kind` و `status` در فهرست مجاز؛ پیشنهاد بسته‌شده (جز `expired`) `decided_at` دارد | ADR-0022 |
| `conversations`، `conversation_messages` | موضوع ۱ تا ۲۰۰ و پیام ۱ تا ۴۰۰۰ نویسه؛ FK ترکیبی tenant/school | گفتگوی ولی و مدرسه |
| `plans` | `code` یکتا؛ ارز سه حرف بزرگ؛ `interval IN (month, year)`؛ قیمت ≥ ۰؛ دوره آزمایشی ۰ تا ۳۶۵ روز؛ `limits` شیء JSON | ADR-0024 |
| `subscriptions` | یکتا `tenant_id` (یک اشتراک برای هر Tenant) | ADR-0024 |
| `invoices` | `number` یکتا (از `invoice_counters`)؛ یکتا `(subscription_id, kind, period_start)` تا تمدید دو بار فاکتور نسازد؛ `total = subtotal + tax`؛ `refunded ≤ paid`؛ `kind` و `status` در فهرست مجاز | D-91 |
| `payments` | یکتا `(provider, provider_ref)` (هر شماره پیگیری یا Session یک بار)؛ index یکتای جزئی `uq_payments_one_pending`: یک پرداخت در جریان برای هر فاکتور؛ مبلغ > ۰ | پرداخت تکراری |
| `billing_events` | یکتا `(provider, event_id)` | webhook تکراری |

## RLS
جدول‌های دارای RLS (ENABLE + FORCE): `memberships`، `schools`، `guardian_student_relations`، `support_access_grants` (0002)؛ `regions`، `academic_years`، `terms`، `grade_levels`، `fields`، `subjects`، `classrooms`، `enrollments`، `teacher_assignments` (0003)؛ `consent_records` (0004)؛ `import_batches`، `import_rows`، `background_jobs` (0005)؛ `student_profiles`، `teacher_profiles` (0006)؛ `schedules`، `schedule_entries`، `holidays`، `courses`، `curriculum_units` (0008)؛ `contents`، `content_versions`، `content_audiences`، `content_downloads`، `learning_paths`، `learning_path_items`، `content_progress`، `content_notes`، `sync_operations` (0009). تست `test_every_tenant_table_has_forced_row_level_security` هر جدول دارای `tenant_id` را بررسی می‌کند. بدون RLS: `tenants`، `organizations`، `users`، `auth_sessions`، `password_reset_tokens` (0026، D-108، فقط hash)، `audit_events` (ADR-0003). پاک‌سازی داده (migration 0027، D-109): `data_erasure_requests` با RLS اجباری؛ `user_id` عمداً کلید خارجی ندارد تا ردیف پس از ناشناس‌سازی حساب بماند؛ یکتایی جزئی یک درخواست `scheduled` برای هر شخص در هر Tenant. راه‌اندازی مدرسه از Excel (migration 0028، D-112): `import_batches` ستون‌های `options` و `summary` (JSONB) و `import_rows` ستون‌های `sheet` و `data` می‌گیرند؛ یکتایی ردیف `(batch_id, sheet, row_number)` با NULLS NOT DISTINCT. فاز 6a (migration 0010): `rubrics`، `rubric_criteria`، `assignments`، `assignment_students`، `assignment_groups`، `assignment_group_members`، `assignment_attachments`، `submissions`، `submission_versions`، `submission_files`، `grades`، `grade_criterion_scores`، `grade_events`. فاز 6b (migration 0011): `question_banks`، `question_categories`، `question_images`، `questions`، `exams`، `exam_questions`، `exam_attempts`، `exam_answers`، `exam_score_events`. فاز 7 (migration 0012): `live_sessions`، `live_rooms`، `live_participants`، `live_session_events`، `live_session_consents`، `live_recordings`، `live_messages`، `live_polls`، `live_poll_options`، `live_poll_votes`، `live_hand_raises`، `live_whiteboard_ops`. فاز 8 (migration 0013): `notifications`، `notification_deliveries`، `notification_preferences`، `push_subscriptions`، `notification_broadcasts`، `notification_templates`، `attendance_records`، `guardian_link_requests`، `conversations`، `conversation_messages`. فاز 9 (migration 0014، افزونه `vector`): `ai_policies`، `ai_requests`، `ai_cache`، `ai_conversations`، `ai_messages`، `ai_drafts`، `knowledge_sources`، `knowledge_chunks`. فاز 10 (migration 0015): `unit_prerequisites`، `learner_mastery`، `learner_profiles`، `review_items`، `review_logs`، `learning_recommendations`. فاز 11 (migration 0016): `push_devices`. فاز 12 (migration 0017): `subscriptions`، `invoices`، `payments`، `billing_events`. جدول‌های سطح سکو بدون `tenant_id` و بدون RLS: `plans`، `platform_settings`، `invoice_counters`، `cost_entries`، `lead_requests`، `feedback_entries` (فقط مجوزهای `platform.billing.*` به آن‌ها می‌رسند).

## Migration
- `0018` (فاز 13) برای هر foreign key که index نداشت index می‌سازد، روی جدول‌های بزرگ با `CREATE INDEX CONCURRENTLY`؛ اجرای دوباره پس از قطع ناگهانی index ناقص را پاک می‌کند و از نو می‌سازد. تست `test_every_foreign_key_has_an_index_in_the_database` جلوی FK بدون index را می‌گیرد.
- `0019` (فاز 13) ستون `correlation_id` را به `background_jobs` اضافه می‌کند تا هر کار پس‌زمینه به درخواستی که آن را ساخته برسد ([MONITORING.md](../operations/MONITORING.md)).
- `0020` (فاز 13) ستون `last_rotation_recovered` را به `auth_sessions` اضافه می‌کند تا دومین recovery تمدید پشت سر هم reuse حساب شود (D-100).
- قاعده انتشار (فقط افزودن در هر نسخه، حذف در دو انتشار) در [DEPLOYMENT.md](../operations/DEPLOYMENT.md#۴-قاعده-migration) آمده است.
- `0003` شامل migration داده است: `vice_principal` ← `academic_deputy`. downgrade آن را برمی‌گرداند و membershipهای `regional_admin` را حذف می‌کند (چون در طرح قبلی معنا ندارند).
- round-trip `base → head` در تست‌ها اجرا می‌شود.

## اتصال‌ها و سقف زمان (فاز 13)
- هر پردازه API یا worker یک pool با `SCHOOL_DB_POOL_SIZE` اتصال (پیش‌فرض ۱۰) و تا `SCHOOL_DB_MAX_OVERFLOW` اتصال اضافه (پیش‌فرض ۱۰) نگه می‌دارد. مجموع «تعداد پردازه × (pool + overflow)» باید زیر `max_connections` در PostgreSQL بماند.
- اتصال قدیمی‌تر از `SCHOOL_DB_POOL_RECYCLE_SECONDS` (پیش‌فرض ۱۸۰۰) عوض می‌شود تا proxy یا فایروال وسط کار قطعش نکند.
- هر دستور SQL که بیش از `SCHOOL_DB_STATEMENT_TIMEOUT_MS` (پیش‌فرض ۶۰۰۰۰) اجرا شود لغو می‌شود. زمان انتظار برای مدل AI جزو آن نیست.
- پشتیبان‌گیری، بازگردانی و نگهداری داده در [BACKUP_RESTORE.md](../operations/BACKUP_RESTORE.md) و اندازه‌گیری queryها در [PERFORMANCE.md](../operations/PERFORMANCE.md).
