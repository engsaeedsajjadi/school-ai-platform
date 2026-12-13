# ممیزی جامع امنیت (دستور تکمیلی)

تاریخ: 2026-12-12. شاخه: `integration/release-audit-v2` (پایه `main` در `c3383e6`).

این سند چک‌لیست بند ۴ دستور تکمیلی را مورد به مورد با شواهد پوشش می‌دهد. یافته‌های دور اول ممیزی (SEC-01 تا SEC-13) در [SECURITY_AUDIT.md](SECURITY_AUDIT.md) با جزئیات آمده‌اند و وضعیت تازه‌شان در جدول پایین است. مدل تهدید در [THREAT_MODEL.md](THREAT_MODEL.md) است.

## روش و محدوده

- **بررسی کد:** همه ۳۴۵ عملیات API در `docs/api/openapi.json` (پس از این PR) و نحوه گرفتن مجوزشان.
- **تحلیل ایستا:**
  - bandit: ۰ High، ۶ Medium و ۳۰ Low، همه مثبت کاذب.
  - semgrep با قواعد محلی `semgrep-rules`: ۴۸ نتیجه، همه بررسی شدند.
  - gitleaks روی کل تاریخچه: بدون نشت.
  - pip-audit: ۰. cargo-audit: ۰ آسیب‌پذیری.
  - pnpm audit: ۵ مورد moderate در ابزار توسعه موبایل.
- **آزمون پویا روی API در حال اجرا با داده نمونه:**
  - توکن جعلی، IDOR والد، بدنه ۱۰ مگابایتی و سرآیندهای امنیتی.
  - ۴۲ مسیر × ۴ نقش.
- **تست‌های خودکار امنیتی که هر route تازه را خودکار پوشش می‌دهند:** `test_security_sweep.py`، `test_authz_matrix.py`، `test_rls.py`.
- **محدوده آزمون:** هیچ آزمون مخربی روی داده واقعی، سرویس بیرونی یا محیط تولیدی انجام نشد. همه آزمون‌ها روی پایگاه داده و ذخیره‌ساز محلی همین محیط بودند.

## شمارش یافته‌ها به تفکیک شدت

| شدت | کل | رفع‌شده | پذیرفته‌شده و مستند | باز |
|---|---:|---:|---:|---:|
| Critical | 0 | 0 | 0 | 0 |
| High | 0 | 0 | 0 | 0 |
| Medium | 5 | 3 (SEC-01، SEC-02، SEC-06) | 1 (SEC-05) | 1 (SEC-04، اقدام مالک) |
| Low | 7 | 5 (SEC-03، SEC-07، SEC-09، SEC-14، SEC-16) | 1 (SEC-10) | 1 (SEC-08) |
| Informational | 4 | 1 (SEC-12) | 0 | 3 (SEC-11، SEC-13، SEC-15) |

هیچ یافته Critical یا High باز نیست.

## جدول یافته‌ها

| شناسه | شدت | خلاصه | مسیر | وضعیت |
|---|---|---|---|---|
| SEC-01 | Medium | سقف حجم بدنه درخواست نبود | `core/body_limit.py` | FIXED (`2ccffc1`) |
| SEC-02 | Medium | راه بازیابی رمز یا TOTP گم‌شده نبود | `cli.py reset-credentials` | FIXED برای اپراتور (`3ff757c`) |
| SEC-03 | Low | قطع پایگاه داده پاسخ 500 می‌داد | `core/errors.py` | FIXED (`1a01054`) |
| SEC-04 | Medium | شاخه `main` محافظت نمی‌شود و مخزن عمومی است | تنظیمات GitHub | OPEN، اقدام مالک |
| SEC-05 | Medium | CSP وب `'unsafe-inline'` برای script دارد | `apps/web/proxy.ts`، `lib/csp.ts` | **FIXED** برای script با nonce (شاخه `feat/sec-csp-nonce`)؛ style همچنان `unsafe-inline` (مستند) |
| SEC-06 | Medium | پشتیبان رمز نمی‌شد | `scripts/backup.sh` | **FIXED در این PR** (`514d8c5`) |
| SEC-07 | Low | سقف حافظه و پردازه کانتینرها نبود | `docker-compose.prod.yml` | **FIXED در این PR** |
| SEC-08 | Low | image پایه با tag سنجاق شده، نه digest | Dockerfileها | OPEN |
| SEC-09 | Low | `FORWARDED_ALLOW_IPS` به کل بازه شبکه Docker اعتماد می‌کرد | compose | **رفع شد** در شاخه `feat/sec-trusted-proxy-network`: API فقط به نشانی ثابت web اعتماد می‌کند؛ پایگاه داده، Valkey و ذخیره‌ساز در شبکه داخلی `backend` |
| SEC-10 | Low | ۵ آسیب‌پذیری moderate در ابزار توسعه موبایل | `apps/mobile` | ACCEPTED (در runtime نیست) |
| SEC-11 | Info | `prometheus-client` تنها وابستگی بازه‌دار است (lock دقیق است) | `pyproject.toml` | OPEN |
| SEC-12 | Info | بازیابی رمز با ایمیل و حذف خودکار داده (حق حذف) نیست | — | **رفع شد**: بازیابی رمز در شاخه `feat/password-reset-email` (D-108)؛ پاک‌سازی داده فردی و قواعد نگهداری در شاخه `feat/data-erasure-retention` (D-109). حذف کل یک سازمان عمداً ابزار ندارد. |
| SEC-13 | Info | آزمون نفوذ انسانی، WAF و محافظت DDoS بیرون از مخزن است | — | OPEN |
| SEC-14 | Low | **جدید:** Valkey در production رمز ندارد | `docker-compose.yml` | **FIXED** (شاخه `feat/sec-valkey-auth`) |
| SEC-15 | Info | **جدید:** ترافیک داخلی کانتینرها (PostgreSQL، Valkey، S3) روی شبکه bridge خصوصی رمز نمی‌شود | compose | OPEN، پذیرفته برای میزبان واحد |
| SEC-16 | Low | **جدید:** پیش از این PR راهی برای گزارش رفتار نامناسب نبود (بند ۲۱.۴) | `modules/safeguarding` | **FIXED در این PR** (`bd8f0ed`) |

### SEC-14 — Valkey بدون رمز (Low، FIXED)

- **شواهد:** در `docker-compose.yml` فرمان `valkey-server --save 60 1 --appendonly yes` است و `--requirepass` ندارد. در `docker-compose.prod.yml` هم `ports: !reset []` آمده، یعنی پورتی منتشر نمی‌شود.
- **سناریوی سوءاستفاده:** مهاجم باید اول در یکی از کانتینرهای همان شبکه Docker اجرای کد بگیرد. بعد می‌تواند کلیدهای محدودیت نرخ را پاک کند، یعنی محدودیت ورود را دور بزند، یا cache پاسخ tutor را بخواند.
- **اثر:** کم. Valkey نشست یا رمز نگه نمی‌دارد و توکن خام هرگز به آن نمی‌رسد (تست `the_token_itself_never_reaches_valkey`).
- **راهکار:** `--requirepass` از secret و `SCHOOL_REDIS_URL` با رمز. چون ارتقای سرورهای موجود نیاز به تغییر env دارد، برای نسخه بعد برنامه‌ریزی شد (REM-016).
- **اصلاح:** Valkey با `requirepass` از `VALKEY_PASSWORD` اجرا می‌شود. رمز از ورودی استاندارد به Valkey می‌رسد و روی خط فرمان نیست. healthcheck با رمز است. `SCHOOL_REDIS_URL` همه سرویس‌ها رمز دارد. تنظیمات production بدون رمز اجرا نمی‌شود (`tests/test_valkey_auth.py`). `scripts/prod-smoke.sh` بررسی می‌کند که کلاینت بدون رمز `NOAUTH` بگیرد و رمز روی خط فرمان هیچ پردازه‌ای نباشد.

### SEC-15 — ترافیک داخلی بدون TLS (Info)

- **وضع فعلی:** سرویس‌ها روی یک میزبان و یک شبکه bridge خصوصی‌اند و فقط `edge` پورت باز دارد.
- **شرط بازبینی:** اگر پایگاه داده یا ذخیره‌ساز روی میزبان دیگری برود، TLS داخلی لازم می‌شود (`sslmode=verify-full` و S3 روی HTTPS). این شرط در [deployment-readiness.md](deployment-readiness.md) ثبت شد.

### SEC-16 — گزارش رفتار نامناسب (FIXED)

- **مشکل:** پیش از این PR، دانش‌آموز یا ولی راهی برای گزارش آزار، قلدری یا تماس فرد ناشناس نداشت. بند ۲۱.۴ سند و بند «حفاظت از کودکان» این را می‌خواهند.
- **اصلاح:** جدول `safety_reports` با RLS، ثبت گزارش برای هر عضو مدرسه یا ولیِ تأییدشده، و صف کادر حفاظت.
- **کنترل‌ها:**
  - متن گزارش فقط برای کادر همان مدرسه و خود گزارش‌دهنده است.
  - audit متن را ندارد.
  - حداکثر ۱۰ گزارش باز برای هر نفر در هر مدرسه، برای جلوگیری از سوءاستفاده.
- **تست‌ها:** `test_safeguarding.py`، و تست‌های sweep که خودکار هر مسیر تازه را با توکن جعلی و مالک tenant دیگر می‌آزمایند.

## چک‌لیست بند ۴

### الف) هویت و دسترسی

| مورد | وضعیت | شواهد |
|---|---|---|
| Authentication | امن | JWT کوتاه‌عمر با audience؛ کلید جعلی رد می‌شود (`forged_token_with_wrong_secret_is_rejected`، sweep: `a_forged_or_expired_token_is_refused_everywhere`). |
| Authorization و RBAC سمت سرور | امن | هر route یک `require_tenant_permission` یا بررسی رابطه دارد. `every_route_is_either_listed_public_or_needs_a_login` هر مسیر عمومی را در یک فهرست بازبینی‌شده نگه می‌دارد. `test_authz_matrix.py` هر نقش را روی هر endpoint می‌آزماید. |
| Tenant Isolation | امن | RLS اجباری (FORCE) روی همه جدول‌های tenant، از جمله دو جدول تازه 0021 (`every_tenant_table_has_forced_row_level_security`). اپ با نقش NOBYPASSRLS اجرا می‌شود. `no_tenant_route_lets_another_tenants_owner_in` مالک tenant دیگر را روی هر مسیر می‌آزماید. |
| IDOR و دسترسی به مدارس دیگر | امن | ۴۲ مسیر × ۴ نقش در آزمون پویا. ولی برای فرزند دیگران 404 می‌گیرد. شناسه نامعتبر و شناسه tenant دیگر پاسخ یکسان دارند (`missing_and_foreign_tenant_are_indistinguishable`). گزارش و یادداشت مشاوره مدرسه دیگر 404 یا 403 می‌گیرد (`test_safeguarding.py`). |
| مدیریت نشست، توکن و انقضا | امن | چرخش refresh با تشخیص استفاده دوباره، grace برای پاسخ گم‌شده، revoke در خروج و غیرفعال‌سازی (`refresh_rotates_and_reuse_revokes_session`، `deactivated_user_loses_access_immediately`، ۹ تست دیگر). |
| بازیابی رمز و فرایندهای حساس | قابل قبول | `school-api reset-credentials` برای اپراتور (SEC-02). بازیابی با پیوند یک‌بارمصرف ایمیل (D-108): پاسخ یکسان برای هر نشانی، فقط hash در پایگاه داده، سقف درخواست، بستن همه نشست‌ها، و TOTP دست‌نخورده. MFA برای کارهای مدیریتی (`mfa_policy_blocks_admin_actions_without_second_factor`). |

### ب) امنیت API و وب

| مورد | وضعیت | شواهد |
|---|---|---|
| SQL Injection | امن | همه پرس‌وجوها با SQLAlchemy و پارامتر. `text()` فقط در CLI با نام نقش اعتبارسنجی‌شده (`grant_app_role_refuses_unsafe_roles`). |
| XSS و HTML Injection | امن | React همه متن‌ها را escape می‌کند. تنها `dangerouslySetInnerHTML` اسکریپت ثابت تم در `app/layout.tsx` است، بدون ورودی کاربر. متن گزارش و یادداشت با `whitespace-pre-wrap` و به‌صورت متن نمایش داده می‌شود. |
| CSRF | امن | API با Bearer کار می‌کند. تنها کوکی (refresh) `httpOnly` و `SameSite` است و سرآیند CSRF می‌خواهد (`refresh_requires_csrf_header`). |
| SSRF | امن | نشانی provider هوش مصنوعی، SMTP، FCM و LiveKit فقط از env مدیر سرور می‌آید. endpoint push مرورگر به سرویس‌های push محدود است (`push_endpoints_are_limited_to_push_services`) و production نشانی محلی FCM را رد می‌کند (`production_refuses_local_fcm_endpoints`). |
| Command Injection | امن | `school-api serve` با argv ثابت اجرا می‌شود (semgrep مثبت کاذب). ورودی کاربر به shell نمی‌رسد. |
| Path Traversal | امن | کلید ذخیره‌ساز سمت سرور ساخته می‌شود. backup و restore کلید خارج از پوشه را رد می‌کنند (`keys_that_could_leave_the_directory_are_refused`، `a_manifest_naming_a_path_outside_the_copy_is_refused`). |
| Broken Access Control | امن | مانند بخش الف. |
| Rate Limiting | امن | محدودیت کلی API در Valkey برای هر توکن و IP (`test_api_rate_limit.py`، ۷ تست)، قفل ورود، محدودیت MFA، چت کلاس، پیام همگانی و فرم‌های عمومی. |
| اعتبارسنجی ورودی و خروجی | امن | Pydantic با `extra="forbid"` و سقف طول. خطای اعتبارسنجی رمز را بازتاب نمی‌دهد (`validation_error_does_not_echo_password`). سقف بدنه (SEC-01). |
| CORS و Security Headers | امن، یک استثنای مستند | API هیچ سرآیند CORS نمی‌فرستد (فقط same-origin از طریق وب). HSTS، `nosniff`، `frame-ancestors` و Referrer-Policy هست (`correlation_id_and_security_headers`، prod-smoke). CSP با nonce برای script؛ `unsafe-inline` فقط برای style (SEC-05). |
| مدیریت خطا و نشت اطلاعات | امن | پاسخ خطا یک envelope ثابت با correlation id دارد. خطای ناشناخته پیام عمومی می‌گیرد. قطع پایگاه داده 503 می‌دهد (SEC-03). لاگ دسترسی فقط الگوی route را دارد، نه مسیر خام (`a_real_uvicorn_server_never_logs_the_raw_path`). |

### ج) داده و زیرساخت

| مورد | وضعیت | شواهد |
|---|---|---|
| رمزهای عبور | امن | Argon2id (`argon2id_hash_and_verify`). |
| Secretها و کلیدهای API | امن | فقط از env یا فایل env بیرون از مخزن. gitleaks روی کل تاریخچه پاک است. compose بدون secret اجباری بالا نمی‌آید (`:?` در compose). |
| رمزنگاری داده حساس | امن | AES-GCM با `SCHOOL_DATA_ENCRYPTION_KEY` برای TOTP، رمزهای موقت، کلیدهای push و FCM، و **یادداشت‌های مشاوره (تازه)** با associated data به نام tenant و دانش‌آموز. |
| فایل‌های آپلودی | امن | تشخیص نوع واقعی فایل، سقف اندازه، رد zip bomb، دانلود فقط با توکن امضاشده کوتاه‌عمر (`upload_checks_the_real_file_type`، `file_tokens_expire_and_cannot_be_forged_or_reused_elsewhere`). |
| Object Storage | امن | bucket خصوصی. کلید S3 فقط در سرور است و کاربر هرگز نشانی مستقیم S3 نمی‌گیرد. |
| ارتباطات داخلی و خارجی | قابل قبول | TLS در edge با Caddy. ترافیک داخلی روی شبکه خصوصی (SEC-15). |
| PostgreSQL | امن | نقش برنامه غیرمالک، NOBYPASSRLS، `statement_timeout` (`app_connections_cancel_runaway_statements_and_use_utc`)، پورت منتشر نمی‌شود. |
| Redis و Valkey | قابل قبول | پورت منتشر نمی‌شود و رمز ندارد (SEC-14). داده حساس در آن نیست. |
| پشتیبان | **امن پس از این PR** | رمزنگاری age؛ کلید خصوصی بیرون از سرور. بازیابی بدون کلید پیش از هر تغییری رد می‌شود. checksum پیش از رمزگشایی بررسی می‌شود و فایل دست‌کاری‌شده رد می‌شود (آزمون محلی: کد خروج ۱). |

### د) امنیت هوش مصنوعی

| مورد | وضعیت | شواهد |
|---|---|---|
| Prompt Injection | کنترل‌شده | سند بازیابی‌شده به‌عنوان داده در prompt می‌رود. تلاش injection علامت می‌خورد و prompt نشت‌کرده پس گرفته می‌شود (`injection_is_flagged_and_a_leaked_prompt_is_withheld`). |
| نشت بین مستأجران | امن | `knowledge_chunks` و همه جدول‌های AI زیر RLS (`rls_hides_ai_rows_of_other_tenants`). retrieval با فیلتر مدرسه و دسترسی محتوا (`tutor_answers_from_visible_school_material_with_citations`، `drafts_and_rows_are_kept_per_school`). |
| دسترسی Agent به ابزار | امن | مدل هیچ ابزاری برای نوشتن ندارد. خروجی پیش‌نویس است و انسان آن را منتشر می‌کند. نمره AI فقط پیشنهاد است. |
| نشت اطلاعات شخصی دانش‌آموز | کنترل‌شده | پیش از provider بیرونی redaction ایمیل، تلفن و نام انجام می‌شود (`redaction_removes_contact_details_and_names`). provider بیرونی فقط با Policy سازمان فعال می‌شود (`external_provider_needs_the_policy_and_gets_redacted_text`). |
| محدودیت دسترسی مدل به داده | امن | context فقط از محتوای قابل‌دیدن همان کاربر ساخته می‌شود. گزارش کلاس برای AI نام ندارد (`drafts_are_for_staff_and_class_reports_have_no_names`). |
| اعتبارسنجی خروجی مدل | امن | خروجی ساختاریافته با schema بررسی می‌شود و خروجی بد پیش‌نویس را ناموفق می‌کند (`a_bad_answer_fails_the_draft_and_retry_runs_it_again`). نمره پیشنهادی در بازه نمره می‌ماند. |
| محدودیت مصرف و سوءاستفاده | امن | سقف نرخ، سقف روزانه و بودجه توکن، و پلن بدون دستیار به مدل نمی‌رسد (`rate_daily_and_budget_limits`، `a_plan_without_the_ai_assistant_or_out_of_tokens_reaches_no_model`). |
| ثبت رویدادهای حساس | امن | ledger درخواست بدون متن پرسش (`policy_and_usage_are_for_organization_admins_and_show_no_text`). پیام نگرانی از سلامت به مدل نمی‌رسد و نگه داشته نمی‌شود (`wellbeing_messages_reach_no_model_and_are_not_kept`). tutor در زمان آزمون بسته است. |

### هـ) کلاس زنده

| مورد | وضعیت | شواهد |
|---|---|---|
| احراز هویت اتصال | امن | توکن LiveKit فقط پس از ورود و بررسی عضویت صادر می‌شود. توکن جعلی به اتاق واقعی وصل نمی‌شود (`a_forged_token_cannot_join`، LiveKit واقعی در CI). |
| مجوز ورود به اتاق | امن | roster کلاس، دانش‌آموز حذف‌شده بیرون می‌شود (`roster_limits_who_may_join`، `removed_student_loses_access_and_is_kicked`). لینک به‌تنهایی مجوز نیست. |
| امنیت توکن‌های LiveKit | امن | TTL محدود، grant بر پایه نقش، نام اتاق با tenant (`token_ttl_is_bounded`، `join_tokens_carry_role_limited_grants`، `room_names_carry_the_tenant_only`). |
| دسترسی به ضبط | امن | ضبط پیش‌فرض خاموش است و رضایت همه را می‌خواهد. لینک فقط برای کادر است و صدورش audit می‌شود. حذف پس از مهلت نگهداری خودکار است. فقط ضبط‌کننده همان کلاس وارد اتاق می‌شود (`the_class_recorder_is_let_in_and_other_recorders_are_not`). |
| فایل‌ها و محتوای جلسه | امن | پیام‌ها و رویدادها زیر RLS و append-only (`events_are_append_only`). ارسال فایل در اتاق وجود ندارد (RTM-036)، پس سطح حمله‌ای هم ندارد. |
| جلوگیری از ورود غیرمجاز | امن | webhook با امضا و hash بدنه، idempotent (`webhook_signature_and_body_hash`). ورود مهمان وجود ندارد (RTM-042). |

## نتیجه

هیچ آسیب‌پذیری Critical یا High یافت نشد. از ۵ مورد Medium، سه مورد رفع شد (دو در دور اول، SEC-06 در این PR). SEC-05 پذیرفته و مستند است و SEC-04 به تصمیم مالک مخزن نیاز دارد (روشن کردن branch protection و بازبینی پیش از ادغام). برای جبران آزمون نفوذ انسانی (SEC-13) تأییدی ادعا نمی‌شود.
