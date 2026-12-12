# ماتریس ردیابی الزامات (Requirements Traceability Matrix)

تاریخ: 2026-12-12. شاخه: `integration/release-audit-v2` (پایه: `main` در `c3383e6`، شامل فازهای ۰ تا ۱۳).

## منبع الزامات و روش

- **مرجع اصلی:** سند مشخصات نسخه ۲ («Enterprise AI-Native Digital Education Ecosystem»، ۲۷۳۷ خط، بندهای ۰ تا ۳۳) که مالک پروژه در 2026-12-10 در فایل‌های پروژه بارگذاری کرد. طبق تصمیم مالک، متن کامل این سند در مخزن عمومی commit نمی‌شود؛ ستون «الزام» خلاصه کوتاه هر بند است و شماره بند به سند ارجاع می‌دهد. `docs/CLAUDE_CODE_MASTER_PROMPT.md` (نسخه ۱) و `docs/DECISION_LOG.md` (D-01 تا D-100) مراجع دوم و سوم‌اند.
- **تطبیق تأییدشده است**، چون متن کامل پرامپت اصلی در دسترس بود و بند به بند خوانده شد (بندهای ۳ تا ۲۵ و ۲۸ تا ۲۹).
- **قاعده وضعیت:** VERIFIED فقط وقتی که پیاده‌سازی در کد هست **و** تستی که همان رفتار را می‌سنجد در این ممیزی یا آخرین CI سبز پاس شده است. وجود فایل، route یا کامپوننت به‌تنهایی کافی نیست. موردی که فقط بخشی از بند را دارد PARTIAL است، حتی اگر همان بخش تست داشته باشد.
- **شواهد تست:**
  - pytest محلی روی PostgreSQL 16 واقعی با نقش غیرمدیر و RLS، Valkey، SeaweedFS و Mailpit: نتیجه در [test-results.md](test-results.md).
  - CI روی commit `d7229a3` (همان کدی که در `main` ادغام شد): همه ۱۱ job سبز. API ۴۸۰ پاس، E2E ۳۴ پاس (Playwright روی stack واقعی)، LiveKit و Egress واقعی، Ollama واقعی.
  - CI روی PR #17 برای تغییرات همین شاخه.
- ستون «نتیجه» می‌گوید کدام اجرا: L یعنی pytest یا vitest محلی در این ممیزی، CI یعنی CI سبز، E2E یعنی Playwright در CI. SKIP-L یعنی تست محلی رد شد (سرویس خارجی در این محیط نیست) ولی در CI اجرا و پاس شد.

## خلاصه شمارش

| وضعیت | تعداد |
|---|---:|
| VERIFIED | 106 |
| IMPLEMENTED (فقط در CI تأیید می‌شود) | 1 |
| IMPLEMENTED_UNTESTED | 2 |
| PARTIAL | 10 |
| MISSING | 0 |
| BROKEN | 0 |
| BLOCKED | 6 |
| **جمع** | **125** |

بند ۳.۲ (قابلیت‌های توسعه بعدی: تشخیص تقلب، آموزش تطبیقی کامل، اتصال به سامانه‌های بیرونی) طبق خود سند «در معماری پیش‌بینی شوند و بعداً توسعه یابند»؛ در شمارش الزامات این نسخه نیستند و در پایان جدا آمده‌اند.

## ۱. نقش‌ها و مجوزها (بند ۴، فاز ۲)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-001 | ۱۲ نقش با RBAC و scope سازمانی (۴) | 2 | `core/authz.py`، `tenancy/models.py` | `memberships` (role، school_id، region_id با check constraint) | TenantWorkspace (عضوها) | `test_authz_matrix.py` (هر نقش × هر endpoint)، `test_tenancy.py` | L، CI | VERIFIED | Super Admin و Support Agent نقش پلتفرم‌اند (`users.platform_role`)، بقیه نقش tenant. «vice_principal» با academic_deputy یکی است (D-02). |
| RTM-002 | Super Admin: سازمان‌ها، پلن‌ها، سلامت (۴.۱) | 12 | `billing/router.py`، `tenancy/router.py` | `/platform/*` | `/admin` (PlatformBilling، PlansAdmin، TenantsBillingAdmin) | `test_billing.py::only_platform_operators_reach_the_super_admin_panel`، E2E billing | L، E2E | VERIFIED | — |
| RTM-003 | Organization Admin: مدارس، کاربران، گزارش (۴.۱) | 2–3 | `tenancy/service.py` | `/tenants/{t}/schools`، `/members` | TenantWorkspace | `test_phase_c.py::owner_creates_and_lists_schools`، `org_admin_cannot_create_owner_or_admin` | L | VERIFIED | — |
| RTM-004 | Regional Admin فقط مدارس منطقه (۴.۱، ۴.۲) | 3 | `tenancy/deps.py` (region_subtree) | `regions` | RegionsSection | `test_phase_3.py::regional_admin_sees_only_schools_below_the_region`، `moving_a_school_out_of_the_region_removes_access` | L | VERIFIED | — |
| RTM-005 | School Admin و Principal فقط مدرسه خود (۴.۱) | 3 | `core/authz.py` | — | TenantWorkspace | `test_phase_3.py::school_admin_manages_only_own_school`، `test_phase_c.py::school_admin_is_limited_to_own_school` | L | VERIFIED | — |
| RTM-006 | Academic Deputy: برنامه درسی، تخصیص معلم (۴.۱) | 3 | `core/authz.py` | — | AcademicsSection | `test_phase_3.py::academic_deputy_runs_academics_but_not_membership` | L | VERIFIED | — |
| RTM-007 | Teacher فقط کلاس‌های تخصیص‌یافته (۴.۱، ۴.۲) | 3–8 | `academics/service.py::teaches` | `teacher_assignments` | همه بخش‌های معلم | `teacher_sees_roster_of_own_class_only`، `teacher_sets_work_only_for_own_classes…`، `teacher_schedules_for_own_class_only`، `teachers_see_their_own_classes_and_subjects_only` | L | VERIFIED | — |
| RTM-008 | Counselor: دیدن اطلاعات مجاز و پیشرفت (۴.۱) | 10 | `core/authz.py` (learning.insights.read) | — | LearningInsightsSection | `test_authz_matrix.py` (LEARNING_INSIGHTS شامل counselor) | L | VERIFIED | — |
| RTM-009 | Counselor: ثبت گزارش مشاوره با دسترسی محدود (۴.۱) | ممیزی | `modules/safeguarding/*` (**جدید**) | `counseling_notes` (migration 0021، RLS، متن رمزشده) | CounselingSection (**جدید**) | `test_safeguarding.py::test_counseling_notes_are_for_the_schools_counselors_only`، `tests/safeguarding.test.tsx` | L | VERIFIED | پیش از این ممیزی MISSING بود؛ در همین PR ساخته شد. |
| RTM-010 | Support Agent: محدود، زمان‌دار، قابل لغو، audit (۴.۱، ۴.۲) | 2 | `tenancy/models.py::SupportAccessGrant`، `tenancy/deps.py` | `support_access_grants` | بخش دسترسی پشتیبانی | `support_access_is_granted_time_bound_and_audited`، `support_grant_requires_support_agent_and_limits` | L | VERIFIED | — |
| RTM-011 | Content Manager: مدیریت و انتشار محتوا (۴.۱) | 5 | `core/authz.py` (lms.content.manage) | — | ContentSection | `test_authz_matrix.py` (CONTENT_MANAGE) | L | VERIFIED | — |
| RTM-012 | عضویت یک کاربر در چند سازمان یا مدرسه (۴.۲) | 2 | `identity/service.py`، `tenancy/deps.py` | `memberships` | انتخاب فضای کاری | `role_in_one_tenant_does_not_carry_to_another`، `user_context_sees_only_own_memberships` | L | VERIFIED | — |
| RTM-013 | والد فقط با رابطه سرپرستی معتبر (۴.۲، ۱۰) | 3b، 8 | `tenancy/service.py::my_children`، `portal/service.py::child` | `guardian_student_relations` (verified_at) | ParentPortal | `guardian_sees_only_linked_children`، `one_parent_follows_several_children_and_nobody_else`، E2E parent-portal | L، E2E | VERIFIED | — |
| RTM-014 | هیچ دسترسی حساس فقط با مخفی‌کردن دکمه نیست (۴.۲) | همه | permission در هر route | — | — | `test_security_sweep.py` (همه routeها بدون توکن 401، توکن جعلی 401، مالک tenant دیگر رد) | L | VERIFIED | — |
| RTM-015 | Permission Matrix در `docs/security/AUTHORIZATION_MATRIX.md` (۴.۲) | 2 | سند | — | — | `test_authz_matrix.py` آن را اجرا می‌کند | L | VERIFIED | بخش safeguarding در این PR اضافه شد. |

## ۲. سازمان و مدارس (بند ۵، فاز ۳)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-016 | ساختار جغرافیایی استان، منطقه، ناحیه، مدرسه (۵.۱) | 3a | `tenancy/models.py::Region` (REGION_KINDS) | `regions` | RegionsSection | `region_hierarchy_rules`، `region_parent_from_another_tenant_is_not_found` | L | VERIFIED | — |
| RTM-017 | ثبت سازمان، مدارس زیرمجموعه، فعال/غیرفعال (۵.۲) | 2–3 | `tenancy/service.py` | `tenants`، `schools` | `/admin`، TenantWorkspace | `platform_admin_bootstraps_tenant_end_to_end`، `suspended_tenant_blocks_access` | L | VERIFIED | — |
| RTM-018 | لوگو و برندینگ سازمان (۵.۲) | REM-010 | `branding/` (models، service، router) | `GET/PATCH /tenants/{t}/branding`، `…/schools/{s}/branding`، `…/branding/logo`، `GET /branding/{t}/{id}/logo/{v}`؛ `brandings` (migration 0024) | TenantWorkspace (سربرگ برنددار)، BrandingSection «برند و ظاهر» | `test_branding.py` (۶ تست)، `branding.test.tsx` (۶)، `e2e/branding.spec.ts` | L، E2E | VERIFIED | D-105. رنگ‌های کم‌کنتراست و SVG رد می‌شوند. |
| RTM-019 | تنظیمات اختصاصی هر مدرسه (۵.۲) | 3 | `tenancy/models.py::School` (منطقه زمانی و …) | `schools` | TenantWorkspace | `school_validation_and_permissions` | L | PARTIAL | فقط چند فیلد پایه (نام، کد، منطقه زمانی، منطقه)؛ تنظیمات گسترده نیست. |
| RTM-020 | سال تحصیلی، ترم، فعال‌سازی، بایگانی (۵.۳) | 3a | `academics/service.py` | `academic_years`، `terms` | AcademicsSection | `one_active_year_and_term_rules`، `database_allows_one_active_year_per_school` | L، E2E | VERIFIED | — |
| RTM-021 | تعطیلات و تقویم آموزشی (۵.۳) | 4 | `planning/service.py` | `holidays`، `/calendar` | PlanningSection | `school_and_tenant_holidays`، `calendar_marks_weekends_holidays_and_terms` | L، E2E | VERIFIED | — |
| RTM-022 | پایه، رشته، کلاس، درس، سرفصل (۵.۴) | 3a، 4 | `academics/*`، `planning/*` | `grade_levels`، `fields`، `classrooms`، `subjects`، `courses`، `curriculum_units` | AcademicsSection، PlanningSection | `grade_specific_subject_only_for_classes_of_that_grade`، `course_with_ordered_curriculum_units` | L، E2E | VERIFIED | — |
| RTM-023 | تخصیص دبیر به درس و کلاس، ظرفیت کلاس (۵.۴) | 3a | `academics/service.py` | `teacher_assignments`، `classrooms.capacity` | AcademicsSection | `enrollment_rules`، `entry_must_match_the_assignment…` | L | VERIFIED | — |
| RTM-024 | پروفایل دانش‌آموز، ثبت‌نام، سوابق، تاریخچه (۵.۵) | 3 | `profiles/*`، `academics/service.py` | `student_profiles`، `enrollments` (transferred/withdrawn) | ProfilePanel | `staff_edit_and_read_profiles`، `concurrent_transfer_and_withdraw_end_one_enrollment` | L | VERIFIED | — |
| RTM-025 | انتقال بین کلاس‌ها (۵.۵) | 3a | `academics/service.py::transfer` | `/enrollments/{id}/transfer` | AcademicsSection | `enrollment_rules`، `transfer_across_years_is_refused` | L | VERIFIED | — |
| RTM-026 | انتقال بین مدارس با مجوز مناسب (۵.۵) | REM-011 | `transfers/` (models، service، router) | `POST /schools/{s}/transfers`، `GET /transfers`، `/transfers/{id}/accept`، `reject`، `cancel`؛ `school_transfers` (migration 0025) | TransfersSection «جابه‌جایی‌های تحصیلی» | `test_transfers.py` (۴)، `transfers.test.tsx` (۳)، `e2e/transfers.spec.ts` | L، E2E | VERIFIED | D-106. فقط درون یک Tenant. |
| RTM-027 | پروفایل معلم، تخصص، دروس، برنامه، وضعیت (۵.۶) | 3b | `profiles/*` | `teacher_profiles` | ProfilePanel | `profile_scope_and_roles`، `suspended_teacher_loses_roster_access` | L | VERIFIED | — |
| RTM-028 | ثبت والد، نوع رابطه، تأیید، چند فرزند، رضایت (۵.۷) | 3b | `tenancy/service.py` | `guardian_student_relations`، `consent_records` (append-only) | GuardiansSection | `verification_records_who_when_how_and_only_once`، `guardian_grants_and_withdraws_consent`، `consent_records_are_append_only_for_the_app_role` | L، E2E | VERIFIED | — |
| RTM-029 | Import اکسل: mapping، preview، validation، تکراری، گزارش، پس‌زمینه، audit (۵.۸) | 3b | `imports/*`، `jobs/*` | `import_batches`، `import_rows`، `jobs` | ImportsSection | `upload_validate_commit_and_first_login`، `duplicates_are_conflicts`، `parse_rows_rejects_a_zip_bomb_before_opening_it`، E2E imports | L، E2E | VERIFIED | — |
| RTM-030 | گزارش مدیریتی چندسطحی: پلتفرم، سازمان، منطقه، مدرسه، پایه، کلاس (۵.۹) | 3b | `reports/*` | `/reports/*` | ReportsSection | `regions_roll_up_their_subtree`، `school_admin_sees_only_own_school` | L | PARTIAL | سطح پایه و کلاس در گزارش‌های تحلیلی فاز 10 هست، ولی گزارش شمارشی مدیریتی فقط تا سطح مدرسه است. |

## ۳. کلاس مجازی (بند ۶، فاز ۷)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-031 | اتاق، زمان شروع و پایان، ورود با حساب (۶.۱) | 7 | `live/service.py` | `live_sessions`، `live_rooms` | LiveSection، MyLiveSection | `teacher_schedules_for_own_class_only`، `schedule_validation` | L، E2E | VERIFIED | — |
| RTM-032 | تصویر و صدای زنده، اشتراک صفحه از طریق LiveKit SFU (۶.۱، ۶.۴) | 7 | `live/provider.py` | توکن LiveKit | LiveRoom | `test_live_livekit.py::teacher_and_student_meet_in_a_real_livekit_room` | SKIP-L، CI | VERIFIED | روی LiveKit واقعی در CI. |
| RTM-033 | تخته هوشمند (۶.۱) | 7 | `live/service.py` | `live_whiteboard_ops` | LivePanels | `whiteboard_ops_are_validated`، `hands_and_whiteboard` | L | VERIFIED | در موبایل نمایش داده نمی‌شود (D-87). |
| RTM-034 | چت گروهی، پرسش و پاسخ، بالا بردن دست، نظرسنجی (۶.۱) | 7 | `live/service.py` | `live_messages`، `live_polls`، `live_hand_raises` | LivePanels | `chat_questions_and_moderation`، `polls_vote_once_and_respect_visibility`، `chat_is_rate_limited` | L، E2E | VERIFIED | — |
| RTM-035 | چت خصوصی کنترل‌شده (۶.۱) | 7 (REM-008) | `live/service.py` | `live_messages.kind = private`، `recipient_participant_id` (migration 0022) | LiveExtras `PrivateChatPanel` | `private_messages_always_have_staff_at_one_end`، `teacher_can_turn_private_messages_off_for_students`، `safeguarding_staff_review_private_messages_and_it_is_audited`، `live-rem008.test.tsx` | L، E2E (CI) | VERIFIED | همیشه یک طرف کادر کلاس است؛ دانش‌آموز به دانش‌آموز ممنوع (D-101). |
| RTM-036 | ارسال فایل در کلاس (۶.۱، ۶.۲) | 7 (REM-008) | `live/files.py` | `live_files` (RLS)، مسیر امضاشده `/files/{token}` | LiveExtras `FilesPanel` | `test_files_in_class`، `live-rem008.test.tsx` | L، E2E (CI) | VERIFIED | نوع فایل با sniff، سقف اندازه و تعداد، سهمیه ذخیره‌ساز؛ دانش‌آموز فقط با اجازه معلم. اسکن ویروس نیست (مثل بقیه بارگذاری‌ها، REM-020). |
| RTM-037 | گروه‌های کوچک (breakout) (۶.۱) | 7 | `live/service.py` | `live_rooms.kind = breakout` | LivePanels | `breakout_rooms_move_students` | L | VERIFIED | — |
| RTM-038 | حضور و غیاب از رویدادهای معتبر، اتصال مجدد (۶.۱، ۶.۴) | 7 | `live/attendance.py` | `live_participants`، `live_session_events` | — | `reconnect_overlap_counts_once`، `gap_while_disconnected_is_not_counted` و ۸ تست دیگر | L | VERIFIED | — |
| RTM-039 | گزارش کیفیت ارتباط (۶.۱) | 7 | `live/models.py` (last_quality) | `live_participants.last_quality` | LiveRoom | `test_live.py` (webhook) | L | IMPLEMENTED_UNTESTED | تست مستقلی که کیفیت ارسالی را بسنجد پیدا نشد. |
| RTM-040 | کنترل‌های معلم: میکروفون، اشتراک صفحه، چت، اخراج (۶.۲) | 7 | `live/service.py` | moderation API | LivePanels | `moderation_reaches_the_media_server`، `student_cannot_moderate`، `removed_student_loses_access_and_is_kicked` | L | VERIFIED | — |
| RTM-041 | توکن کوتاه‌عمر محدود به Room و Identity؛ لینک مجوز نیست (۶.۳) | 7 | `live/provider.py` | — | — | `token_ttl_is_bounded`، `join_tokens_carry_role_limited_grants`، `a_forged_token_cannot_join` | L، CI | VERIFIED | — |
| RTM-042 | ورود مهمان محدود و ثبت‌شده (۶.۳) | 7 (REM-008) | `live/guests.py` | `live_guest_invites`، `live_guests` (RLS) | `/live-guest`، LiveExtras `GuestsPanel`، `GuestBanner` | `guest_link_admits_nobody_until_a_moderator_does`، `guest_presence_and_removal`، `turning_guests_off_or_ending_the_class_closes_the_doors`، `guest_requests_are_rate_limited` | L، E2E (CI) | VERIFIED | لینک منقضی‌شونده و قابل ابطال، تأیید معلم، فقط صدا و تصویر، اعلام حضور به همه، audit (D-102). |
| RTM-043 | مدیر مدرسه وضعیت کلاس‌ها را می‌بیند (۶.۳) | 7 | `live/service.py` (live.manage) | — | LiveSection | `test_authz_matrix.py` | L | VERIFIED | — |
| RTM-044 | ضبط با Egress در Object Storage (۶.۵، ۶.۶) | 7 | `live/service.py` | `live_recordings` | LiveSection | `a_consented_class_is_recorded_to_object_storage_by_real_egress` | SKIP-L، CI | VERIFIED | — |
| RTM-045 | ضبط با Policy، رضایت، نگهداری، حذف، تاریخچه دسترسی (۶.۶) | 7، 13 | `live/service.py`، worker | `live_session_consents` | LiveSection | `recording_needs_consent_from_everyone`، `the_worker_purges_recordings_past_their_retention_date`، audit `live.recording_link_issued` | L | VERIFIED | — |
| RTM-046 | رویدادهای کلاس (۶.۷) | 7 | `live/service.py` | `live_session_events` (append-only) | — | `events_are_append_only`، `webhook_is_idempotent_and_tracks_attendance` | L | VERIFIED | نام رویدادها با فهرست بند ۶.۷ یکی‌اند به‌جز `class.whiteboard.updated` که در جدول whiteboard_ops ثبت می‌شود. |
| RTM-047 | Webhook: امضا، replay، idempotency، بدون داده حساس در log (۶.۷) | 7 | `live/router.py` | — | — | `webhook_signature_and_body_hash`، `event_without_id_is_rejected`، `access_log_names_the_route_not_the_path` | L | VERIFIED | — |
| RTM-048 | TURN (۶.۵) | 7 | `docs/operations/LIVE_CLASSROOM.md` | — | — | — | — | BLOCKED | TURN و TLS برای LiveKit تولیدی به دامنه و سرور مالک نیاز دارد. |

## ۴. محتوا و آفلاین (بند ۷، فاز ۵)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-049 | انواع محتوا: ویدئو، PDF، صوت، اسلاید، تصویر، تمرین (۷.۱) | 5 | `lms/files.py` (تشخیص نوع واقعی فایل) | `contents.kind` | ContentSection | `upload_checks_the_real_file_type`، `file_kind_cannot_be_published_without_a_file` | L | VERIFIED | — |
| RTM-050 | محتوای تعاملی (۷.۱) | 5 | — | — | — | — | — | PARTIAL | آزمون و تمرین هست، ولی بسته محتوای تعاملی (مثل H5P) نیست. |
| RTM-051 | دسته‌بندی پایه، درس، فصل؛ الزامی و اختیاری (۷.۲) | 5 | `lms/models.py` | `contents` (placement) | ContentSection | `placement_is_validated` | L | VERIFIED | — |
| RTM-052 | مسیر یادگیری (۷.۲) | 5 | `lms/service.py` | `learning_paths` | LearnerApp | `learning_path_shows_learners_only_what_they_can_see` | L، E2E | VERIFIED | — |
| RTM-053 | محدودیت دسترسی و زمانی (۷.۲) | 5 | `lms/service.py` | `content_audiences`، availability | ContentSection | `availability_window_hides_items`، `lesson_is_filed_published_and_seen_only_by_its_audience` | L | VERIFIED | — |
| RTM-054 | دانلود کنترل‌شده، Signed URL (۷.۲، ۸.۳) | 5 | `lms/files.py` | `content_downloads` | LearnerApp | `file_tokens_expire_and_cannot_be_forged_or_reused_elsewhere`، `offline_copy_respects_the_downloadable_flag` | L | VERIFIED | — |
| RTM-055 | میزان مشاهده، ادامه از آخرین نقطه، پیشرفت (۷.۲) | 5 | `lms/models.py::ContentProgress` | `content_progress` (resume position) | LearnerApp | `progress_is_idempotent_and_merged` | L | VERIFIED | — |
| RTM-056 | نسخه‌بندی محتوا (۷.۲) | 5 | `lms/service.py` | `content_versions` | ContentSection | `upload_versions_and_signed_download` | L | VERIFIED | — |
| RTM-057 | PWA: Service Worker، Cache، IndexedDB، صف آفلاین، Sync (۷.۳، ۱۷.۲) | 5 | `apps/web/public/sw.js`، `lib/offline/*` | `/sync`، `/sync/changes` | LearnerApp | `tests/offline.test.ts`، E2E learning | L، E2E | VERIFIED | — |
| RTM-058 | Background Sync در مرورگرهای پشتیبان (۷.۳) | 5 | `sw.js` | — | — | `offline.test.ts` (صف) | L | IMPLEMENTED_UNTESTED | رفتار Background Sync خود مرورگر در E2E شبیه‌سازی نشده است. |
| RTM-059 | داده محلی با انقضا، پاک‌سازی هنگام خروج، token امن (۷.۴) | 5، 11 | `lib/offline/store.ts`، موبایل SecureStore | — | — | `offline.test.ts`، `test_native.py` | L | VERIFIED | — |
| RTM-060 | Conflict: Operation ID، نسخه رکورد، Idempotency، بدون LWW برای نمره و حضور (۷.۵) | 5 | `lms/service.py` | `sync_operations` | LearnerApp | `note_edits_conflict_instead_of_overwriting`، `concurrent_copies_of_one_operation_apply_once`، `changes_cursor_does_not_skip_a_transaction_that_commits_late` | L | VERIFIED | — |
| RTM-061 | API آفلاین (۷.۶) | 5 | `lms/router.py` | ۱۰ مسیر بند ۷.۶ | — | `test_lms.py` (۲۱ تست) | L | VERIFIED | — |

## ۵. تکالیف و آزمون (بندهای ۸ و ۹، فاز ۶)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-062 | تکلیف فردی و گروهی، پیوست، مهلت، دانش‌آموز انتخابی، توضیح اختصاصی (۸.۱) | 6a | `assignments/*` | `assignments`، `assignment_groups`، `assignment_students` | AssignmentsSection | `group_work_is_sent_once_and_graded_for_every_member`، `chosen_students_and_private_notes` | L، E2E | VERIFIED | — |
| RTM-063 | ارسال مجدد برای اصلاح، نمره، بازخورد، گزارش تأخیر (۸.۱) | 6a | `grading/*` | `grades`، `grade_events` | AssignmentsSection | `returned_work_can_be_corrected_after_the_due_time`، `grades_are_checked_visible_to_the_learner_and_every_change_is_kept` | L، E2E | VERIFIED | — |
| RTM-064 | پاسخ متنی، فایل، تصویر دست‌نویس، ویرایش پیش از مهلت (۸.۲) | 6a، 11 | `assignments/service.py` | `submission_versions`، `submission_files` | MyAssignmentsSection، موبایل assignment | `versions_are_kept_and_a_repeated_send_is_answered_once`، `files_are_checked_and_reach_only_who_may_see_them` | L | VERIFIED | HEIC پذیرفته نمی‌شود (D-45). |
| RTM-065 | Deadline، نسخه‌ها، نوع و اندازه فایل، audit نمره، معلم فقط کلاس خود (۸.۳) | 6a | — | — | — | `due_time_late_window_and_closing`، `only_the_teacher_of_the_class_or_staff_grade` | L | VERIFIED | — |
| RTM-066 | ۸ نوع سؤال (۹.۱) | 6b | `exams/questions.py` | `questions.kind` | QuestionEditor | `test_question_kinds.py` (۶ تست) | L | VERIFIED | سؤال تصویری به شکل گزینه‌ای با تصویر. |
| RTM-067 | بانک، دسته، برچسب مبحث، دشواری، ساخت از بانک، تصادفی (۹.۲) | 6b | `exams/bank.py` | `question_banks`، `question_categories` | ExamsSection | `bank_questions_are_validated_shared_in_the_school…`، `exam_copies_questions_and_picks_at_random` | L، E2E | VERIFIED | — |
| RTM-068 | زمان‌بندی، تلاش محدود، ذخیره پاسخ، نمره‌دهی خودکار و دستی، تحلیل نتایج (۹.۲، ۹.۳) | 6b | `exams/service.py` | `exam_attempts`، `exam_answers` | ExamsSection، MyExamsSection | `full_cycle_key_hidden_answers_saved_by_revision_auto_and_manual_grading`، `deadline_ends_the_attempt…`، `concurrent_starts_make_one_attempt`، `analytics_count_the_best_attempt…` | L، E2E | VERIFIED | — |
| RTM-069 | نمره AI بدون تأیید معلم در آزمون مهم نهایی نمی‌شود (۹.۳، ۹.۴، ۱۲.۱۱) | 6b، 9 | `exams/service.py`، `ai/service.py` | `exam_score_events` | ExamDetail | `high_stakes_scores_wait_for_a_teacher_and_changes_need_a_reason`، `essay_feedback_is_a_suggestion_within_the_points` | L | VERIFIED | — |

## ۶. پنل والدین و اعلان‌ها (بندهای ۱۰ و ۱۱، فاز ۸)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-070 | حضور، نمره، تکلیف، برنامه، آزمون، کلاس، عقب‌افتاده (۱۰) | 8 | `portal/*` | `/my-children/{s}/*` | ParentPortal، موبایل children | `a_parent_sees_work_grades_and_absences_as_the_child_does`، E2E parent-portal | L، E2E | VERIFIED | — |
| RTM-071 | گزارش پیشرفت و ماهانه، ارتباط با مدرسه (۱۰) | 8 | `portal/service.py` | `conversations` | ParentPortal | `parents_write_to_their_childs_teacher_or_the_office`، `the_sweep_sends_alerts_and_the_weekly_report_to_guardians` | L | PARTIAL | گزارش هفتگی هست؛ کارنامه رسمی ماهانه چاپی نیست (D-67). |
| RTM-072 | چند فرزند و تغییر بین فرزندان (۱۰.۱) | 8 | `portal/service.py` | — | ParentPortal | `one_parent_follows_several_children_and_nobody_else` | L، E2E | VERIFIED | — |
| RTM-073 | کانال‌ها: داخلی، ایمیل، SMS، Push (۱۱) | 8، 11 | `notifications/channels.py` | `notification_deliveries` | NotificationsSection | `an_absence_reaches_the_student_and_guardian_in_app_by_email_push_and_sms` (ایمیل واقعی روی Mailpit) | L | VERIFIED | ارسال واقعی SMS و Push به سرویس بیرونی BLOCKED (RTM-120). |
| RTM-074 | رویدادهای مهم: کلاس، تکلیف، نمره، غیبت، اطلاعیه (۱۱) | 8 | `notifications/events.py` | — | — | `work_and_grades_are_told_when_learners_can_see_them`، `the_sweep_reminds_who_has_not_handed_in_once` | L | VERIFIED | — |
| RTM-075 | قالب، ترجیحات، صف، retry، وضعیت، idempotency، Provider Adapter (۱۱.۱) | 8 | `notifications/*` | `notification_templates`، `notification_preferences` | NotificationAdminSection | `a_failing_provider_is_retried_with_backoff…`، `the_same_fact_is_told_once…`، `tenant_admins_reword_texts_with_known_placeholders_only` | L | VERIFIED | — |
| RTM-076 | Tenant Branding در اعلان (۱۱.۱) | REM-010 | `notifications/service.py::_branded_html`، `channels.py` (بخش HTML) | `brandings` | — | `test_a_branded_email_carries_the_name_color_and_logo_safely` | L | VERIFIED | ایمیل با برند: سربرگ نام، رنگ و لوگو؛ متن ساده بخش اول می‌ماند. پیامک و Push فقط متن‌اند. |

## ۷. هوش مصنوعی و RAG (بندهای ۱۲ و ۱۳، فازهای ۹ و ۱۰)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-077 | AI Orchestrator: مجوز، سن، Policy، مصرف، خطا (۱۲.۱) | 9 | `ai/service.py`، `ai/safety.py` | `ai_requests`، `ai_policies` | AIAdminSection | `tutor_needs_a_guardians_consent_for_a_child`، `rate_daily_and_budget_limits`، `fallback_breaker_and_error_ledger` | L | VERIFIED | — |
| RTM-078 | Model Gateway مستقل از Provider: ابری، محلی، self-hosted (۱۲.۲) | 9 | `ai/gateway.py`، `ai/providers.py` | — | — | `openai_compatible_adapter_speaks_the_wire_format`، `anthropic_adapter_uses_the_server_side_fallback`، `live_local_model_answers` | L، CI (Ollama) | VERIFIED | — |
| RTM-079 | Structured Output، Embedding، Token Usage، Timeout، Retry (۱۲.۲) | 9 | `ai/gateway.py` | — | — | `a_bad_answer_fails_the_draft_and_retry_runs_it_again` | L | VERIFIED | — |
| RTM-080 | Streaming (۱۲.۲) | REM-012 | `ai/providers.py` (`stream`)، `ai/gateway.py` (`stream`)، `ai/service.py` (`ask_stream`) | `POST /ai/tutor/stream` (text/event-stream) | AITutorSection: نمایش تدریجی پاسخ، بازگشت به `POST /ai/tutor` | `test_ai_stream.py` (۶)، `ai-stream.test.tsx` (۵)، `e2e/ai.spec.ts` (پاسخ stream با status 200) | L، E2E | VERIFIED | D-107. خاموش‌شدنی با `SCHOOL_AI_STREAM_ENABLED`. |
| RTM-081 | دستیار معلم: طرح درس، سؤال، آزمون، تمرین تکمیلی، ساختاریافته، تأیید پیش از انتشار (۱۲.۳) | 9 | `ai/service.py` | `ai_drafts` | AIAssistantSection | `question_draft_runs_in_the_background_and_goes_into_a_bank`، `drafts_are_for_staff…`، E2E ai | L، E2E | VERIFIED | پیش‌نویس برای ۳ نوع سؤال ساخته نمی‌شود (D-75). |
| RTM-082 | Tutor: پایه، درس، کتاب درسی، گام‌به‌گام، اول آموزش، سیاست سنی (۱۲.۴) | 9 | `ai/service.py`، `ai/prompts.py` | `ai_conversations` | AITutorSection، موبایل tutor | `tutor_answers_from_visible_school_material_with_citations`، `tutor_is_closed_during_an_exam`، `wellbeing_messages_reach_no_model_and_are_not_kept` | L | VERIFIED | — |
| RTM-083 | تولید محتوا: خلاصه، فلش‌کارت، جزوه، آزمون از محتوا (۱۲.۵) | 9 | `ai/service.py` | `ai_drafts` | AIAssistantSection | `test_ai.py` (پیش‌نویس‌ها) | L | PARTIAL | تبدیل PDF و متن ساخته شده؛ تبدیل به صوت و محتوای چندرسانه‌ای نیست (وابسته به TTS). |
| RTM-084 | OCR فارسی و انگلیسی (۱۲.۶) | 9 (REM-007) | `ai/media.py` (`TesseractOcr`)، `ai/media_service.py` | `POST /ai/ocr`، ledger `ocr` (migration 0023) | AITutorSection «متن از تصویر» | `test_tesseract_reads_persian_and_english_from_a_page`، `test_a_real_round_trip_through_the_api`، `ai-media.test.tsx` | L، CI، E2E (CI) | VERIFIED | با Tesseract به‌جای PaddleOCR (D-104)؛ کیفیت روی عکس کج یا دست‌خط محدود است. |
| RTM-085 | Speech-to-Text با Adapter (۱۲.۷) | 9 (REM-007) | `ai/media.py` (`OpenAISpeechToText`) | `POST /ai/transcribe`، ledger `stt` | AITutorSection «پرسش با صدا» | `test_openai_speech_adapters_speak_the_wire_format`، `test_a_real_whisper_server_transcribes_spoken_audio` (whisper.cpp در CI)، `ai-media.test.tsx` | L (wire)، CI (واقعی) | IMPLEMENTED | تست موتور واقعی محلی اجرا نشد (NOT_RUN: مدل Whisper از این محیط قابل دانلود نیست)؛ در CI اجرا می‌شود. |
| RTM-086 | Text-to-Speech فارسی (۱۲.۸) | 9 (REM-007) | `ai/media.py` (`EspeakTts`، `OpenAITextToSpeech`) | `POST /ai/speech`، ledger `tts` | AITutorSection «شنیدن» | `test_espeak_speaks_persian_as_wav`، `test_a_real_round_trip_through_the_api`، `ai-media.test.tsx` | L، CI، E2E (CI) | VERIFIED | صدای eSpeak رباتیک است؛ برای صدای طبیعی Piper از راه `/audio/speech`. |
| RTM-087 | Learning Analytics با شواهد، بازه، عدم قطعیت، بدون برچسب قطعی (۱۲.۹) | 10 | `adaptive/engine.py` | `learner_mastery` | LearningSection | `no_evidence_says_nothing_and_little_evidence_is_not_a_judgement`، `a_guardian_reads_a_plain_summary_without_labels`، `intervention_says_insufficient_data_rather_than_fine` | L | VERIFIED | — |
| RTM-088 | Adaptive: ارزیابی، ضعف، پیشنهاد، تمرین، ارزیابی مجدد، اصلاح مسیر (۱۲.۱۰) | 10 | `adaptive/*` | `learner_profiles`، `learning_recommendations`، `review_items` | LearningSection | `mastery_reviews_and_suggestions_follow_the_graded_work`، `a_gap_in_a_prerequisite_comes_before_the_unit_itself`، E2E adaptive | L، E2E | VERIFIED | آزمون تعیین سطح جدا نیست (D-82). |
| RTM-089 | AI Assessment با Rubric و تأیید معلم (۱۲.۱۱) | 9 | `ai/service.py` | — | ExamDetail | `essay_feedback_is_a_suggestion_within_the_points` | L | VERIFIED | — |
| RTM-090 | School Intelligence بدون تصمیم انضباطی خودکار (۱۲.۱۲) | 10 | `adaptive/service.py` | — | LearningInsightsSection | `the_class_view_points_at_hard_units_and_groups`، `teachers_correct_the_engine_and_the_engine_listens` | L | PARTIAL | تحلیل کلاس و مدرسه هست؛ روند مقایسه‌ای چند مدرسه نیست. |
| RTM-091 | RAG: tenant_id، school_id، visibility؛ ACL پیش و پس از بازیابی (۱۳، ۱۳.۳) | 9 | `ai/rag.py` | `knowledge_chunks` (pgvector، RLS) | — | `rls_hides_ai_rows_of_other_tenants`، `drafts_and_rows_are_kept_per_school`، `knowledge_index_follows_content_changes` | L | VERIFIED | — |
| RTM-092 | Pipeline: استخراج، chunk، embedding، pgvector، retrieval، منبع (۱۳.۲) | 9 | `ai/rag.py` | — | AITutorSection (منبع‌ها) | `chunking_keeps_sentences_and_respects_the_size`، `retrieval_without_embeddings_uses_full_text` | L | VERIFIED | Reranking «در صورت نیاز» است و نیست. |
| RTM-093 | Prompt Injection از اسناد (۱۳.۳، ۲۱.۵) | 9 | `ai/safety.py` | — | — | `injection_is_flagged_and_a_leaked_prompt_is_withheld` | L | VERIFIED | — |
| RTM-094 | Prompt Registry: نسخه، rollback، محیط آزمایشی (۱۳.۴) | 9 | `ai/prompts.py` | `ai_requests.prompt_version` | — | `test_ai.py` | L | PARTIAL | نسخه در کد و ledger ثبت می‌شود؛ rollback با deploy انجام می‌شود و UI یا محیط آزمایشی ندارد. |
| RTM-095 | AI Evaluation با Dataset فارسی (۱۳.۵) | 9 | `tests/test_ai.py`، dataset | — | — | `persian_evaluation_set_on_a_real_model` | SKIP-L، CI | VERIFIED | روی مدل کوچک Ollama در CI؛ ارزیابی روی مدل تولیدی BLOCKED تا کلید مالک. |

## ۸. وب، موبایل، دسکتاپ و UI (بندهای ۱۷ تا ۲۰، فاز ۱۱)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-096 | وب Next.js با همه صفحه‌های بند ۱۷.۱ | 1–12 | `apps/web` | — | ۳۳ بخش | vitest ۱۳۹ تست، E2E ۳۴ | L، E2E | VERIFIED | — |
| RTM-097 | PWA: نصب‌پذیری، Offline Shell، وضعیت اتصال، Retry و Conflict UI (۱۷.۲) | 5 | `app/manifest.ts`، `sw.js` | — | LearnerApp | `offline.test.ts`، E2E learning | L، E2E | VERIFIED | — |
| RTM-098 | موبایل React Native برای Android و iOS، نه WebView (۱۸) | 11 | `apps/mobile` (Expo) | `/auth/native/*` | ۲۴ صفحه بومی | jest ۲۵، CI APK و iOS simulator build | L، CI | VERIFIED | امضای فروشگاه BLOCKED (RTM-121). |
| RTM-099 | امکانات موبایل: برنامه، Push، کلاس، محتوا، تکلیف با دوربین، آزمون، نمره، AI Tutor، آفلاین (۱۸.۲، ۱۸.۳) | 11 | `apps/mobile/app/(app)/*` | — | — | jest، `test_native.py` (۹ تست) | L، CI | PARTIAL | بانک سؤال فقط خواندنی و تخته سفید نمایش داده نمی‌شود (D-87)؛ Push iOS پشتیبانی نمی‌شود (D-85)؛ آزمون روی گوشی واقعی انجام نشده. |
| RTM-100 | دسکتاپ Tauri با API و Design System مشترک، بدون Secret (۱۹) | 11 | `apps/desktop` | — | پوسته روی همان وب | CI desktop روی ۳ سیستم‌عامل | CI | VERIFIED | — |
| RTM-101 | Auto Update فقط با امضای معتبر (۱۹) | 11 | `tauri.conf.json` | — | — | — | — | BLOCKED | کلید به‌روزرسانی Tauri مال مالک است (D-88). |
| RTM-102 | Design Tokens مشترک (۲۰.۱) | 11 | `packages/design-tokens` | — | — | ۵ تست | L | VERIFIED | — |
| RTM-103 | RTL کامل، انگلیسی LTR، Vazirmatn، تاریخ شمسی (۲۰.۲) | 3b | `lib/i18n.ts`، `lib/date.ts` | — | همه صفحه‌ها | `date.test.ts`، `i18n.test.tsx`، E2E preferences | L، E2E | VERIFIED | — |
| RTM-104 | Light و Dark، prefers-reduced-motion (۲۰.۳) | 3b | `globals.css` | — | PreferencesMenu | E2E preferences | E2E | VERIFIED | — |
| RTM-105 | پنل‌های اصلی پنج نقش (۲۰.۴) | 1–12 | TenantWorkspace، `/admin` | — | — | E2E tenant-workspace، parent-portal | E2E | PARTIAL | «درآمد و مصرف زیرساخت» در پنل Super Admin هست؛ «کلاس‌های در حال برگزاری» و «عملکرد معلمان» به شکل نمای جدا نیست. |
| RTM-106 | Loading، Empty، Error، Offline، Permission Denied، Validation (۲۰.۵) | همه | `components/tenant/shared.tsx` (Loading) | — | — | vitest (هر بخش) | L | VERIFIED | — |
| RTM-107 | دسترس‌پذیری: صفحه‌کلید، screen reader، فرم‌ها، نمودار (۲۰.۶) | همه | — | — | — | axe-core در vitest (چند بخش) | L | PARTIAL | axe روی بخش‌های نمونه اجرا می‌شود، نه همه صفحه‌ها؛ آزمون screen reader واقعی انجام نشده. |

## ۹. امنیت و حفاظت از کودکان (بند ۲۱)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-108 | Argon2id، access کوتاه‌عمر، چرخش refresh، revocation، MFA، brute force، CSRF (۲۱.۱) | 2 | `identity/*`، `core/security.py` | `auth_sessions` | MfaCard | `argon2id_hash_and_verify`، `refresh_rotates_and_reuse_revokes_session`، `brute_force_lockout`، `refresh_requires_csrf_header`، `mfa_enrolment_and_two_step_login` | L | VERIFIED | — |
| RTM-109 | TLS، رمزنگاری داده حساس، Secret از env، Audit Log، کنترل فایل (۲۱.۲) | 2–13 | `core/crypto.py`، Caddy | `audit_events` (append-only) | — | `audit_events_are_append_only`، prod-smoke (TLS) | L، CI | VERIFIED | — |
| RTM-110 | Backup رمزنگاری‌شده (۲۱.۲) | ممیزی | `scripts/backup.sh`، `restore.sh`، `backup-cron.sh` (**تغییر**) | — | — | چرخه محلی رمز، پاک‌سازی، بازیابی؛ prod-smoke در CI PR #17 | L، CI | VERIFIED | پیش از این ممیزی PARTIAL بود (SEC-06)؛ در همین PR بسته شد. |
| RTM-111 | Tenant isolation: RLS، Query، Cache، Storage، Queue، WebSocket، AI، Report (۲۱.۳) | 2–10 | RLS در همه جدول‌ها | — | — | `every_tenant_table_has_forced_row_level_security`، `no_tenant_route_lets_another_tenants_owner_in`، `jobs_and_imports_are_tenant_isolated`، `notifications_stay_inside_their_tenant`، `room_names_carry_the_tenant_only` | L | VERIFIED | — |
| RTM-112 | رضایت والدین، حداقل‌سازی، محدودیت تماس با ناشناس (۲۱.۴) | 3b، 8، 9 | consent، `ai/safety.py` (redaction) | — | — | `tutor_needs_a_guardians_consent_for_a_child`، `redaction_removes_contact_details_and_names` | L | VERIFIED | پیام فقط بین ولی، معلم کلاس و مدرسه است؛ دانش‌آموز با غریبه گفتگوی خصوصی ندارد. |
| RTM-113 | امکان گزارش رفتار نامناسب و کنترل محتوای نامناسب (۲۱.۴) | ممیزی | `modules/safeguarding/*` (**جدید**) | `safety_reports` (migration 0021، RLS) | SafetyReportSection، SafeguardingQueueSection (**جدید**) | `test_safeguarding.py` (۳ تست گزارش)، `safeguarding.test.tsx` | L | VERIFIED | پیش از این ممیزی MISSING بود. |
| RTM-114 | سیاست نگهداری و حذف اطلاعات (۲۱.۴) | 13 | retention ضبط، رمزهای موقت، پشتیبان؛ پاک‌سازی داده فردی و قواعد نگهداری (D-109) | `/tenants/{t}/privacy/*` | PrivacySection | `the_worker_purges_recordings_past_their_retention_date`، `undownloaded_passwords_are_erased_at_expiry`، `tests/test_privacy.py` (۵)، `privacy.test.tsx`، `e2e/privacy.spec.ts` | L | VERIFIED | حذف کل یک سازمان عمداً ابزار ندارد (D-109). |
| RTM-115 | AI Safety: سن، محتوا، PII، injection، Provider Policy، redaction لاگ (۲۱.۵) | 9 | `ai/safety.py` | — | AIAdminSection | `external_provider_needs_the_policy_and_gets_redacted_text`، `safety_signals`، `policy_and_usage_are_for_organization_admins_and_show_no_text` | L | VERIFIED | — |

## ۱۰. استقرار، کارایی، CI و مستندات (بندهای ۲۲ تا ۲۷، فازهای ۱، ۱۲، ۱۳)

| شناسه | الزام (بند) | فاز | ماژول و فایل | API / DB | UI | تست | نتیجه | وضعیت | نقص و اقدام |
|---|---|---|---|---|---|---|---|---|---|
| RTM-116 | یک Core برای SaaS و On-Premise با Deployment Profile (۲۲.۳) | 12 | `SCHOOL_BILLING_MODE=off/saas` | — | — | `billing_is_off_unless_the_server_sells_subscriptions` | L | VERIFIED | — |
| RTM-117 | Docker Compose با Healthcheck، Volume، Env، Graceful Shutdown (۲۲.۴) | 1، 13 | `docker-compose*.yml` | — | — | prod-smoke در CI (همه سرویس‌ها healthy) | CI | VERIFIED | MinIO با SeaweedFS جایگزین شده (ADR-0015). |
| RTM-118 | On-Premise: نصب، Backup/Restore، به‌روزرسانی، Migration، Health (۲۲.۲، فاز ۱۲) | 12، 13 | `scripts/*`، `docs/operations/INSTALLATION.md` | — | — | prod-smoke: نصب تمیز، پشتیبان، پاک‌سازی، بازیابی، deploy، rollback | CI | VERIFIED | روی سرور واقعی مشتری اجرا نشده (RTM-122). |
| RTM-119 | پلن، اشتراک، Entitlement، Usage، Billing Adapter (فاز ۱۲) | 12 | `billing/*` | `plans`، `subscriptions`، `invoices`، `payments` | BillingPanel | `test_billing.py` (۱۷ تست)، E2E billing | L، E2E | VERIFIED | — |
| RTM-120 | ارسال واقعی SMS، Push مرورگر و FCM، درگاه پرداخت زنده | 8، 11، 12 | adapterها | — | — | روی سرور قراردادی محلی پاس | — | BLOCKED | حساب Kavenegar، Firebase، Stripe و زرین‌پال مالک لازم است. |
| RTM-121 | انتشار فروشگاه و امضای اپ‌ها | 11 | CI native | — | — | — | — | BLOCKED | کلید upload Android، حساب Apple، گواهی‌های Windows و macOS (D-88). |
| RTM-122 | استقرار SaaS واقعی و Monitoring محیط واقعی (۲۲.۱) | 13 | `deploy/monitoring` | — | Grafana | prod-smoke (Prometheus، Alertmanager، Grafana) | CI | BLOCKED | هیچ استقرار واقعی روی سرور یا دامنه انجام نشده و ادعا نمی‌شود. |
| RTM-123 | API P95 < 500ms و Load Test (۲۳) | 13 | k6 | — | — | k6 mix: p95 = 112.6ms با ۱۹۸ rps | L | VERIFIED | در محیط مرجع ۴ vCPU؛ محیط تولیدی اندازه‌گیری نشده. |
| RTM-124 | ظرفیت کلاس آنلاین ۲۰ تا ۲۰۰۰ جلسه هم‌زمان (۲۳.۱) | — | — | — | — | — | NOT_RUN | BLOCKED | به خوشه LiveKit واقعی و تولیدکننده بار WebRTC نیاز دارد. |
| RTM-125 | CI: lint، type، test، build، امنیت، SBOM، License (۲۵، ۲۶) | 1، 13 | `.github/workflows/*` | — | — | ۱۱ job سبز روی `d7229a3` | CI | VERIFIED | branch protection روی `main` نیست (SEC-04). |

## پیوست: بند ۳.۲ (پیش‌بینی در معماری، توسعه بعدی)

| مورد | وضعیت در این نسخه |
|---|---|
| تشخیص خودکار تقلب | ساخته نشده (D-52)؛ طبق سند برای بعد. |
| تصحیح هوشمند تشریحی با تأیید معلم | ساخته شده (RTM-069، RTM-089). |
| آموزش تطبیقی کامل | هسته ساخته شده (RTM-088)؛ مدل برازش‌شده IRT/BKT نه (D-82). |
| اتصال به سامانه‌های سازمانی و آموزشی بیرونی | ساخته نشده. |

## نتیجه تطبیق

- همه ۲۰ قابلیت ضروری بند ۳.۱ پیاده‌سازی و با تست تأیید شده‌اند، به‌جز بخش‌هایی که در ردیف‌های PARTIAL و MISSING آمده است.
- **شکاف‌های باقی‌مانده:**
  - OCR، STT و TTS (بند ۱۲).
  - چت خصوصی، ارسال فایل و ورود مهمان در کلاس زنده.
  - برندینگ سازمان.
  - انتقال دانش‌آموز بین مدارس.
  - ابزار حذف داده به درخواست.
  - **ارزیابی:** هیچ‌کدام کار امن یا جداسازی داده را نمی‌شکنند. همه در [remediation-plan.md](remediation-plan.md) اولویت گرفته‌اند.
- **BROKEN:** هیچ ردیفی BROKEN نیست. هیچ قابلیتی پیدا نشد که در کد باشد و کار نکند.
