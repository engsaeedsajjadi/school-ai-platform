# تصمیمات معماری و طراحی فنی

تاریخ: 2026-12-10  
وضعیت: تصمیم اولیه؛ پس از audit و prototype قابل بازنگری

## 1. چشم‌انداز محصول

School AI Platform یک پلتفرم AI-native و چندمستاجری برای آموزش مدارس و سازمان‌هاست که آموزش زنده و آفلاین را در محیطی یکپارچه ارائه می‌کند. محصول باید به‌صورت SaaS و On-Premise قابل ارائه باشد و تجربه وب، موبایل و کنسول مدیریتی دسکتاپ را پشتیبانی کند.

بازار شروع: مدارس ایران، با طراحی قابل توسعه برای سازمان‌ها و بازارهای دیگر. زبان اصلی UI فارسی و RTL است؛ معماری باید امکان افزودن زبان و منطقه زمانی دیگر را حفظ کند.

## 2. اصول معماری
- Domain-first: منطق مدرسه و آموزش به framework یا vendor وابسته نباشد.
- Modular Monolith برای Core در شروع؛ استخراج سرویس فقط با دلیل مقیاس یا استقلال deployment.
- AI و Live Media از نظر deployment مستقل باشند.
- API-first و قراردادهای OpenAPI.
- Tenant isolation در application، query، storage، cache، background jobs و AI retrieval.
- Secure by default، least privilege و auditability.
- قابلیت اجرا در محیط کم‌اتصال و On-Premise.
- observability و تست از ابتدا.
- زمان‌ها در backend با UTC ذخیره شوند؛ تبدیل شمسی در لایه presentation/domain utility باشد.

## 3. پشته فناوری پیشنهادی

### Frontend
- Next.js + TypeScript.
- React، Tailwind CSS و design system مشترک.
- RTL-first، فونت فارسی مجاز، responsive و accessibility.
- TanStack Query برای server state و Zod برای اعتبارسنجی سمت client.
- PWA در فاز اول؛ React Native/Expo پس از تثبیت API و UX.
- Tauri برای پنل دسکتاپ فقط در صورت اثبات نیاز.

### Core Backend
- Python + FastAPI.
- SQLAlchemy 2.x و Alembic.
- Pydantic.
- REST API نسخه‌بندی‌شده با OpenAPI.
- Modular Monolith با ماژول‌های دامنه مستقل.
- Background worker مستقل برای کارهای زمان‌بر.

### Data / Infrastructure
- PostgreSQL منبع حقیقت.
- pgvector برای embeddings و retrieval در AI.
- Redis برای cache، rate limiting و queue.
- S3-compatible storage؛ MinIO برای On-Premise.
- Docker و Docker Compose برای توسعه و نصب اولیه.
- OpenTelemetry برای traces/metrics/log correlation.

### Live classroom
- LiveKit server و SDK رسمی.
- ماژول اختصاصی live_classroom برای room، token کوتاه‌عمر، اتصال جلسه به timetable و roster، کنترل دسترسی و attendance events.
- کلیدهای LiveKit فقط سمت سرور.
- ضبط و egress اختیاری و مبتنی بر consent/policy.
- fallback شبکه ضعیف: audio-first، کاهش کیفیت، reconnect و محتوای آفلاین.

### AI
- AI service مبتنی بر FastAPI یا ماژول مستقل؛ تصمیم نهایی پس از prototype.
- Provider abstraction برای مدل‌های hosted و self-hosted.
- RAG با PostgreSQL/pgvector و فیلتر اجباری tenant، school، course و permission.
- Prompt/version registry، structured outputs، evaluation dataset و audit log.
- Human-in-the-loop برای نمره‌دهی/محتوای حساس.

## 4. معماری منطقی

    Web / PWA / Mobile / Admin Desktop
                     |
              API Gateway / BFF
                     |
          Core Platform (FastAPI)
                     |
       +-------------+----------------+
       |             |                |
    Identity     School Domain    Learning Domain
       |             |                |
       +-------------+----------------+
                     |
           Integration / Event Layer
              |          |          |
           LiveKit    AI Service  Notifications
              |          |          |
              +----------+----------+
                         |
       PostgreSQL | Redis | Object Storage | Observability

این نمودار مرزبندی منطقی است؛ به معنی الزام به deploy هر ماژول به‌صورت microservice نیست.

## 5. ماژول‌های دامنه Core
1. identity_access: کاربران، ورود، MFA در صورت نیاز، session، RBAC/ABAC.
2. tenancy: سازمان، مدرسه، tenant context، subscription و entitlements.
3. school_structure: سال تحصیلی، پایه، رشته، درس، کلاس، گروه آموزشی.
4. people: پروفایل دانش‌آموز، معلم، کارکنان، والد/سرپرست.
5. enrollment: ثبت‌نام، عضویت و انتقال.
6. timetable: تقویم، برنامه هفتگی، زمان‌بندی کلاس.
7. live_classroom: جلسه زنده، room mapping، token، roster و attendance events.
8. lms: دوره، محتوای درس، منابع، انتشار و progress.
9. assignments: تکلیف، تحویل، rubric و feedback.
10. assessment: آزمون، بانک سؤال، attempt، نمره و کارنامه.
11. attendance: حضور و غیاب با منشأ رویداد و اصلاح مجاز.
12. parent_portal: مشاهده اطلاعات مجاز فرزند و ارتباطات.
13. communication: اعلان، پیام و اطلاعیه.
14. content_storage: metadata و دسترسی فایل‌ها.
15. reporting: گزارش عملیاتی و آموزشی.
16. billing_entitlements: پلن، اشتراک، قرارداد، محدودیت مصرف و مجوز.
17. audit_compliance: رویدادهای حساس، export و retention.
18. ai_orchestration: درخواست AI، policy، usage، evaluation و feedback.

هر ماژول مالک مدل و سرویس دامنه خود باشد. ماژول‌ها نباید مستقیماً جداول یکدیگر را تغییر دهند.

## 6. مدل چندمستاجری

مدل پیشنهادی:
- Organization: شخصیت حقوقی/مجموعه مشتری.
- Tenant: مرز منطقی داده و امنیت.
- School: یک مدرسه یا واحد آموزشی زیرمجموعه tenant.
- User: هویت سراسری با عضویت‌های متعدد.
- Membership: رابطه user با tenant/school و نقش.
- AcademicYear: سال تحصیلی.
- SchoolClass: کلاس پایه/گروه آموزشی در سال مشخص.

قواعد:
- tenant_id روی تمام رکوردهای tenant-owned و ایندکس‌های مربوط وجود داشته باشد.
- tenant_id از token یا server-side membership معتبر استخراج شود؛ از body ورودی بدون تطبیق مجوز پذیرفته نشود.
- queryهای حساس با tenant context اجباری اجرا شوند.
- PostgreSQL RLS به‌عنوان defense-in-depth در نظر گرفته شود؛ با توجه به connection pooling و transaction-scoped context.
- cache key، object path، search index، vector metadata، job payload و event envelope باید tenant-scoped باشند.
- تست‌های منفی cross-tenant برای هر ماژول الزامی است.

## 7. نقش‌ها و مجوزها

نقش‌های پایه:
- platform_super_admin
- organization_owner
- organization_admin
- school_admin
- principal
- regional_admin (همه مدارس زیرشاخه یک منطقه؛ فاز 3a)
- academic_deputy (جایگزین vice_principal؛ فاز 3a، D-02)
- teacher
- student
- parent_guardian
- counselor
- content_manager
- support_agent
- auditor

نقش به‌تنهایی کافی نیست. مجوز باید به scope و رابطه نیز وابسته باشد؛ والد فقط فرزندان دارای رابطه سرپرستی معتبر را ببیند و معلم فقط کلاس‌های تخصیص‌یافته را مدیریت کند.

## 8. مدل داده مفهومی

### Tenant / Identity
- organizations, tenants, schools
- users, user_credentials, memberships
- roles, permissions, role_permissions, membership_roles
- guardian_student_relations, sessions, audit_events

### Academic
- academic_years, terms, grade_levels, education_tracks, subjects
- school_classes, class_enrollments, teacher_assignments
- timetable_entries, holidays

### Learning
- courses, course_modules, lessons, learning_resources, lesson_progress
- assignments, assignment_submissions, rubrics, rubric_criteria
- question_banks, questions, exams, exam_questions
- exam_attempts, exam_answers, grades, report_cards

### Live / Communication
- live_sessions, live_session_participants, live_session_events, recordings
- attendance_records, announcements, notifications, notification_deliveries
- conversations, messages

### AI
- ai_providers, ai_models, ai_policies, ai_prompt_versions
- ai_requests, ai_usage_records, knowledge_sources, knowledge_chunks
- embeddings, ai_feedback, ai_evaluations

### Commercial / Platform
- plans, subscriptions, entitlements, usage_counters
- invoices, payment_transactions, storage_objects, integration_configs

تمام جدول‌های tenant-owned باید tenant_id و در صورت نیاز school_id داشته باشند. حذف و retention بر اساس نوع داده و الزامات قراردادی/قانونی طراحی شود. فایل‌ها نباید صرفاً با URL عمومی قابل دسترس باشند.

## 9. قراردادهای API اولیه

پیشوند: /api/v1

- /auth/login, /auth/refresh, /auth/logout, /auth/me
- /organizations, /tenants, /schools, /memberships
- /academic-years, /grade-levels, /subjects, /classes
- /students, /teachers, /guardians
- /enrollments, /timetable
- /courses, /lessons, /resources, /progress
- /assignments, /submissions
- /question-banks, /exams, /attempts, /grades
- /live-sessions, /live-sessions/{id}/join-token, /live-sessions/{id}/events
- /attendance, /announcements, /notifications
- /parent/children, /parent/children/{id}/summary
- /ai/tutor/sessions, /ai/tutor/messages
- /ai/teacher/lesson-plans, /ai/assessment/generate
- /reports/academic-progress, /reports/attendance
- /billing/plans, /billing/subscription, /platform/health

APIها باید pagination، filtering، sorting، idempotency برای عملیات حساس، error schema ثابت، correlation ID و authorization policy روشن داشته باشند.

## 10. کلاس زنده و حضور و غیاب

چرخه جلسه:
1. مدرس/مدیر مجاز جلسه را از timetable یا به‌صورت ad-hoc ایجاد می‌کند.
2. Core مجوزها، roster و ظرفیت را بررسی می‌کند.
3. Core یک LiveKit room با شناسه opaque ایجاد/resolve می‌کند.
4. Core برای هر شرکت‌کننده token کوتاه‌عمر و محدود به room/identity/permissions صادر می‌کند.
5. client با SDK رسمی وصل می‌شود.
6. webhookهای LiveKit با امضای معتبر دریافت، deduplicate و ثبت می‌شوند.
7. attendance engine از ترکیب رویدادها، بازه اتصال، سیاست مدرسه و اصلاح مجاز استفاده می‌کند.
8. حضور نهایی باید قابل توضیح و audit باشد؛ یک webhook معادل حضور قطعی نیست.

## 11. AI Education Engine

### نقش‌ها
- Teacher Assistant: طرح درس، rubric، پیشنهاد تمرین و تولید draft سؤال.
- Student Tutor: توضیح مرحله‌ای، تمرین متناسب سطح و راهنمایی.
- Learning Analyst: شناسایی شکاف یادگیری و روندها با بیان عدم قطعیت.
- Content Assistant: خلاصه‌سازی و ساخت محتوای آموزشی از منابع مجاز.

### سیاست‌ها
- سن دانش‌آموز و سطح آموزشی در policy اعمال شود.
- AI در آزمون فعال/ارزیابی رسمی، بسته به policy مدرسه محدود یا غیرفعال باشد.
- نمره نهایی و تصمیم انضباطی صرفاً توسط AI اتخاذ نشود.
- خروجی تولیدی برای انتشار نیازمند بازبینی معلم باشد.
- RAG فقط از منابعی استفاده کند که user و tenant حق دسترسی دارند.
- PII کودک به provider خارجی ارسال نشود مگر با policy، قرارداد، مبنای مجاز و رضایت لازم.
- prompt injection در اسناد بازیابی‌شده به‌عنوان داده غیرقابل اعتماد مدیریت شود.
- پاسخ‌ها با منبع/شناسه محتوای مورد استفاده قابل ردیابی باشند.
- usage، هزینه، latency، safety refusal و feedback ثبت شوند.

## 12. امنیت و حفاظت از کودک
- TLS در همه ارتباطات.
- password hashing با Argon2id یا الگوریتم امن و به‌روز.
- access token کوتاه‌عمر و refresh rotation؛ session revocation.
- MFA برای مدیران و حساب‌های حساس.
- RBAC/ABAC و کنترل رابطه والد/فرزند.
- audit log append-only برای رویدادهای حساس.
- رمزنگاری داده حساس در حالت ذخیره و مدیریت کلید خارج از source code.
- signed URL کوتاه‌عمر برای فایل‌ها.
- rate limiting، brute-force protection، CSRF/CORS و secure headers.
- محدودیت آپلود، scan فایل و کنترل نوع محتوا.
- backup و restore drill.
- data minimization، retention schedule، export و deletion workflow.
- privacy-by-design و age-appropriate AI policies.
- هیچ secret یا credential در git، frontend bundle یا log ثبت نشود.

## 13. SaaS و On-Premise

SaaS:
- چند tenant روی deployment مشترک با جداسازی منطقی قوی.
- tenant-level configuration، entitlements، usage metering و billing.
- امکان سفارشی‌سازی branding.

On-Premise:
- deployment package با Docker Compose در نسخه اولیه.
- فایل‌های env نمونه و secret management راهنمایی‌شده.
- object storage و database محلی/سازمانی.
- license/entitlement آفلاین با امضای دیجیتال و دوره grace؛ بدون ایجاد دسترسی اضطراری به داده مشتری.
- backup/restore، upgrade و migration مستند.
- telemetry opt-in و قابل خاموش‌کردن.

## 14. کیفیت و تست
- Unit test برای domain services و policy.
- Integration test برای DB، Redis، object storage و LiveKit adapter.
- API contract tests.
- E2E برای مسیرهای اصلی هر نقش.
- tenant isolation negative tests.
- authorization matrix tests.
- AI evaluation set فارسی و سن‌متناسب.
- load tests برای ورود هم‌زمان به کلاس‌ها.
- dependency/license/security scans در CI.
- migrations باید upgrade و recovery plan داشته باشند.

## 15. تصمیمات باز
- providerهای پیامک/ایمیل/پرداخت.
- الزامات حقوقی و سیاست نگهداری داده کودک و داده آموزشی.
- میزبانی، دیتاسنتر و دسترسی شبکه مدارس.
- ظرفیت هم‌زمانی و کیفیت شبکه هدف.
- سیاست ضبط کلاس و نگهداری فایل.
- مدل دقیق موبایل native در برابر PWA.
- مدل قیمت‌گذاری و entitlement.
- provider مدل زبانی و امکان self-hosted در هر مشتری.

هر تصمیم بزرگ باید ADR جدا داشته باشد: context، options، decision، consequences، security impact، migration plan و date.
