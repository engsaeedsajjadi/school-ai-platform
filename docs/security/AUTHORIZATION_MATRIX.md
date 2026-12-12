# Authorization Matrix

منبع حقیقت در کد: `apps/api/src/school_api/core/authz.py` (نقش ← permission، نقش‌های قابل اعطا) و `apps/api/src/school_api/modules/tenancy/deps.py` (scope، support grant، MFA). اجرای این جدول: `tests/test_authz_matrix.py`، `tests/test_tenancy.py`، `tests/test_phase_c.py` ، `tests/test_phase_3.py` و `tests/test_rls.py`.

قاعده کلی: مجوز = نقش دارای permission **و** scope معتبر (membership فعال در tenant فعال؛ برای نقش‌های مدرسه‌ای فقط همان مدرسه؛ برای `regional_admin` همه مدارسی که در زیرشاخه منطقه او هستند، که در هر درخواست از دیتابیس محاسبه می‌شود) **و** در صورت فعال بودن سیاست، ورود دومرحله‌ای برای کارهای مدیریتی. frontend هیچ تصمیم دسترسی نمی‌گیرد؛ فقط بر اساس `GET /tenants/{id}/access` چیزی را نشان می‌دهد یا پنهان می‌کند. لایه دوم: PostgreSQL RLS روی جدول‌های tenant-owned (ADR-0003).

## Endpointها

| Endpoint | Permission | ناشناس | بدون membership | عضو بدون permission |
|---|---|---|---|---|
| `GET /platform/health/live`، `/ready` | عمومی (بدون داده حساس) | 200 | — | — |
| `POST /auth/login` | عمومی، rate-limited؛ اگر MFA فعال باشد challenge برمی‌گرداند (بدون cookie) | 200/401/429 | — | — |
| `POST /auth/mfa/verify` | challenge کوتاه‌عمر + کد TOTP؛ rate-limited | 401/429 | — | — |
| `POST /auth/mfa/totp/setup`، `/enable`، `/disable` | احراز هویت؛ disable و enable کد معتبر می‌خواهند | 401 | — | — |
| `POST /auth/refresh` | cookie + `X-Requested-With: fetch` | 401 / 403 بدون هدر | — | — |
| `POST /auth/logout`، `GET /auth/me` | احراز هویت | 401 | — | — |
| `GET /platform/tenants` | `platform.tenants.read` | 401 | — | 403 |
| `POST /platform/tenants` | `platform.tenants.create` (+ MFA در صورت سیاست) | 401 | — | 403 |
| `GET /tenants/{id}`، `/access`، `GET /schools` | `tenant.read` | 401 | **404** | 403 |
| `POST /tenants/{id}/schools` | `tenant.schools.manage` | 401 | **404** | 403 + audit |
| `GET /tenants/{id}/members` | `tenant.members.read` (محدود به scope) | 401 | **404** | 403 + audit |
| `POST /members`، `PATCH /members/{mid}` | `tenant.members.manage` + نقش قابل اعطا + scope | 401 | **404** | 403 + audit |
| `GET/POST /guardian-relations`، `POST …/{rid}/verify`، `POST …/{rid}/revoke` | `tenant.guardians.manage` + scope دانش‌آموز (رابطه خارج از scope: 404) | 401 | **404** | 403 + audit |
| `GET /tenants/{id}/my-children` | `guardian.children.read` (فقط رابطه‌های **تأییدشده** و فعال خود ولی) | 401 | **404** | 403 |
| `GET/POST /my-children/{sid}/consents` | `guardian.children.read` + رابطه فعال با همان فرزند (وگرنه 404) | 401 | **404** | 403 |
| `GET /consents` | `tenant.consents.read` + scope دانش‌آموز (فقط‌خواندنی) | 401 | **404** | 403 |
| `GET/POST /support-grants`، `POST …/{gid}/revoke` | `tenant.support.grant` | 401 | **404** | 403 + audit |
| `GET /tenants/{id}/regions` | `tenant.read` | 401 | **404** | 403 |
| `POST /regions`، `PATCH /schools/{sid}/region` | `tenant.regions.manage` | 401 | **404** | 403 + audit |
| `GET /schools/{sid}/academic-years`، `…/terms`، `/grade-levels`، `/fields`، `/subjects`، `/classrooms`، `/teacher-assignments` | `academics.read` + مدرسه در scope (خارج از scope: 404) | 401 | **404** | 403 + audit |
| `POST` همان مسیرها و `POST …/academic-years/{yid}/activate` | `academics.manage` + scope | 401 | **404** | 403 + audit |
| `GET /schools/{sid}/classrooms/{cid}/enrollments` (فهرست کلاس) | `academics.read` و (`academics.roster.read` در آن مدرسه **یا** معلمِ تخصیص‌یافته به همان کلاس با membership فعال) | 401 | **404** | 403 |
| `POST …/classrooms/{cid}/enrollments`، `POST …/enrollments/{eid}/transfer`، `…/withdraw` | `academics.enrollments.manage` + scope | 401 | **404** | 403 + audit |
| `POST/DELETE …/teacher-assignments` | `academics.assignments.manage` + scope | 401 | **404** | 403 + audit |
| `GET /tenants/{id}/reports/overview` | `reports.read`؛ فقط شمارش‌های تجمیعی مدارس در scope (بدون نام یا شناسه افراد)؛ منطقه فقط وقتی گزارش می‌شود که همه مدارس زیرشاخه‌اش در scope باشند | 401 | **404** | 403 |
| `GET /schools/{sid}/schedules`، `…/schedules/{id}/entries`، `/holidays`، `/courses`، `…/courses/{cid}/units` | `academics.read` + مدرسه در scope | 401 | **404** | 403 |
| `POST/PATCH/DELETE` برنامه‌ها، زنگ‌ها، تعطیلات مدرسه، دوره‌ها و سرفصل‌ها؛ `PUT …/units/order` | `academics.planning.manage` + scope | 401 | **404** | 403 + audit |
| `GET /tenants/{id}/holidays` | `tenant.read` (تعطیلات سراسری) | 401 | **404** | 403 |
| `POST/DELETE /tenants/{id}/holidays` | `academics.planning.manage` با scope **کل tenant** (مدیر مدرسه: 403) | 401 | **404** | 403 + audit |
| `GET /schools/{sid}/calendar` | `tenant.read` + عضویت در همان مدرسه (یا `academics.read` در آن)؛ دانش‌آموز و ولی هم می‌بینند؛ حداکثر ۹۲ روز | 401 | **404** | 404 |
| `GET /tenants/{id}/my-timetable` | `tenant.read`؛ فقط زنگ‌های برنامه **فعال** که کاربر معلم آن است یا در کلاسش ثبت‌نام فعال دارد؛ برنامه نیمسالی فقط در بازه نیمسال | 401 | **404** | — |
| `GET /tenants/{id}/my-classes` | `tenant.read`؛ فقط کلاس‌هایی که کاربر درس می‌دهد یا در آن ثبت‌نام فعال دارد (سال غیر بایگانی) | 401 | **404** | — |
| `GET /schools/{sid}/contents`، `…/contents/{cid}`، `…/versions`، `…/progress-report`، `GET …/learning-paths` | `lms.content.manage` + مدرسه در scope، **یا** `lms.content.author` (معلم: فقط محتوا و مسیرهای خود) | 401 | **404** | 403 |
| `POST/PATCH/DELETE …/contents`، `POST …/contents/{cid}/versions` (بارگذاری)، `POST/PATCH/DELETE …/learning-paths` | `lms.content.manage` + scope، **یا** `lms.content.author` فقط برای کلاس‌های تخصیص‌یافته به همان معلم و فقط موارد خودش (موارد دیگران: 404) | 401 | **404** | 403 + audit |
| `GET /tenants/{id}/learning/contents`، `…/{cid}`، `/learning/paths`، `/learning-progress` | `tenant.read`؛ فقط محتوای **منتشرشده**، داخل بازه دسترسی، برای کلاسی که کاربر در آن ثبت‌نام فعال دارد یا معلم آن است | 401 | **404** | 404 |
| `POST /learning/contents/{cid}/download` | همان قاعده دیدن؛ `purpose=offline` فقط اگر محتوا `downloadable` باشد (وگرنه `403 download_not_allowed`)؛ هر token ثبت می‌شود | 401 | **404** | 404 / 403 |
| `POST /learning/contents/{cid}/progress`، `POST /sync`، `GET /sync/changes` | `tenant.read`؛ هر عملیات جداگانه با قاعده دیدن سنجیده می‌شود (خارج از دسترس: `rejected`)؛ فقط داده **خود** کاربر | 401 | **404** | — |
| `GET /api/v1/files/{token}` | token امضاشده (audience `school-ai-platform-files`، یک ساعت) برای همان نسخه فایل، tenant و کاربر؛ بدون token یا منقضی: 404 | 404 | 404 | — |

## نقش ← permission

ستون‌ها: R = `tenant.read`، MR = `tenant.members.read`، MM = `tenant.members.manage`، SM = `tenant.schools.manage`، GM = `tenant.guardians.manage`، SG = `tenant.support.grant`، CH = `guardian.children.read`.

| نقش | scope | R | MR | MM | SM | GM | SG | CH | نقش‌های قابل اعطا |
|---|---|---|---|---|---|---|---|---|---|
| organization_owner | کل tenant | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | همه |
| organization_admin | کل tenant | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | همه به‌جز owner و org admin |
| regional_admin | مدارس زیرشاخه یک منطقه | ✓ | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | مدیر مدرسه، مدیر آموزشگاه، معاون آموزشی، معلم، دانش‌آموز، ولی، مشاور، مدیر محتوا — فقط در مدارس منطقه؛ نه regional_admin دیگر |
| school_admin | یک مدرسه | ✓ | ✓ | ✓ | ✗ | ✓ | ✗ | ✗ | معاون آموزشی، معلم، دانش‌آموز، ولی، مشاور، مدیر محتوا — فقط در مدرسه خود |
| principal | یک مدرسه | ✓ | ✓ | ✓ | ✗ | ✓ | ✗ | ✗ | مثل school_admin |
| auditor | tenant یا مدرسه | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | — |
| academic_deputy | یک مدرسه | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | — |
| teacher، student، counselor | یک مدرسه | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | — |
| content_manager | tenant یا مدرسه | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | — |
| parent_guardian | tenant | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | — |
| platform_super_admin | پلتفرم | فقط `platform.tenants.*`؛ **بدون** دسترسی ضمنی به داده tenant (ADR-0009) |
| support_agent | پلتفرم | هیچ؛ فقط با grant زمان‌دار tenant: R و MR، فقط‌خواندنی، هر استفاده audit `support.access` (ADR-0011) |

## نقش ← permissionهای آموزشی (فاز 3a)

ستون‌ها: AR = `academics.read`، AM = `academics.manage`، EM = `academics.enrollments.manage`، TA = `academics.assignments.manage`، RR = `academics.roster.read`، PM = `academics.planning.manage` (فاز 4)، RG = `tenant.regions.manage`.

| نقش | AR | AM | EM | TA | RR | PM | RG |
|---|---|---|---|---|---|---|---|
| organization_owner، organization_admin | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ (تعطیلات سراسری هم) | ✓ |
| school_admin، principal، academic_deputy (مدرسه خود) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ (فقط مدرسه خود) | ✗ |
| regional_admin (مدارس منطقه) | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |
| auditor | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |
| counselor (مدرسه خود) | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |
| teacher (مدرسه خود) | ✓ | ✗ | ✗ | ✗ | فقط کلاس‌های تخصیص‌یافته (رابطه) | ✗ | ✗ |
| student، parent_guardian، content_manager | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

برنامه شخصی (`my-timetable`) و تقویم مدرسه برای معلم و دانش‌آموز از راه رابطه و عضویت باز است، نه از راه `academics.read`.

دانش‌آموز فقط از `my-classes` کلاس خود را می‌بیند و هرگز فهرست کلاس را نمی‌خواند. `tenant.regions.manage` و همه permissionهای نوشتنی آموزشی (AM، EM، TA) جزو permissionهای مدیریتی‌اند و در صورت فعال بودن سیاست، MFA می‌خواهند؛ خواندن (AR، RR) بدون MFA مجاز است.

## قواعد اضافی
- مدیر نمی‌تواند membership خودش را تعلیق کند (جلوگیری از قفل شدن tenant).
- نقش مدرسه‌ای بدون `school_id` و نقش سازمانی با `school_id` رد می‌شوند (هم در API، هم با CHECK در دیتابیس).
- رابطه ولی–دانش‌آموز فقط بین عضو فعال با نقش `parent_guardian` و عضو فعال با نقش `student` در همان tenant ساخته می‌شود؛ school admin فقط برای دانش‌آموزان مدرسه خود.
- (فاز 3b، D-17/D-26) رابطه جدید `pending` است و تا تأیید کادر مدرسه (`verify` با روش: مدارک حضوری، سوابق مدرسه، نامه رسمی) هیچ دسترسی‌ای به ولی نمی‌دهد. فقط رابطه `pending` تأییدشدنی است (وگرنه 409).
- رضایت‌ها (`consent_records`) فقط توسط ولیِ دارای رابطه فعال ثبت می‌شوند؛ کادر مدرسه و دانش‌آموز نمی‌توانند به‌جای ولی رضایت ثبت کنند. وضعیت جاری = آخرین تصمیم یکی از اولیای فعال؛ نسخه متن سیاست باید با نسخه جاری یکی باشد (وگرنه 409 `policy_outdated`). جدول در دیتابیس append-only است (trigger) و RLS دارد.
- `tenant.consents.read`: organization_owner، organization_admin، school_admin، principal (مدرسه خود)، auditor.
- `reports.read` (فاز 3b): organization_owner، organization_admin، regional_admin (زیرشاخه منطقه)، school_admin، principal، academic_deputy (مدرسه خود)، auditor. معلم، دانش‌آموز و ولی: 403.
- `mfa_required_for_admins=true` (در production اجباری): permissionهای مدیریتی (`ADMIN_PERMISSIONS`) فقط با session‌ای که `amr=pwd+totp` دارد؛ در غیر این صورت 403 `mfa_required`.

## مواردی که با تست منفی پوشش داده شده‌اند
- مالک tenant A ← tenant B: 404 (خود tenant، اعضا، مدارس، روابط، grantها)؛ پیام با tenant ناموجود یکسان.
- نقش در یک tenant به tenant دیگر منتقل نمی‌شود؛ مالک tenant نمی‌تواند endpoint پلتفرم را صدا بزند.
- org admin نمی‌تواند owner یا org admin بسازد؛ school admin نمی‌تواند در مدرسه دیگر عضو اضافه کند یا اعضای آن را ببیند.
- معلم نمی‌تواند اعضا را ببیند یا مدیریت کند؛ نقش‌های غیر ولی `my-children` ندارند؛ ولی فقط فرزندان مرتبط خود را می‌بیند و با لغو رابطه دسترسی قطع می‌شود.
- support agent بدون grant: 404؛ با grant منقضی یا لغوشده: 404؛ با grant فعال: فقط خواندن، نوشتن 403.
- فیلد اضافی در body رد می‌شود (422، `extra=forbid`)؛ tenant یا membership معلق: دسترسی فوراً قطع می‌شود.
- RLS: بدون tenant context هیچ ردیفی دیده نمی‌شود؛ نوشتن یا جابه‌جایی ردیف به tenant دیگر توسط دیتابیس رد می‌شود.
- فاز 3a: مدیر منطقه فقط مدارس زیرشاخه منطقه را می‌بیند و با خروج مدرسه از منطقه دسترسی فوراً قطع می‌شود؛ عضو خارج از منطقه نمی‌سازد؛ org admin یا مدیر منطقه دیگر نمی‌سازد؛ ساختار آموزشی را تغییر نمی‌دهد (403).
- فاز 3a: مدیر مدرسه B داده آموزشی مدرسه A را نمی‌بیند (404)؛ معاون آموزشی ثبت‌نام می‌کند ولی عضو نمی‌سازد؛ معلم فقط فهرست کلاس تخصیص‌یافته را می‌بیند و با حذف تخصیص یا تعلیق membership دسترسی قطع می‌شود؛ معلم نمی‌تواند خودش را تخصیص دهد؛ دانش‌آموز فهرست کلاس نمی‌بیند.
- فاز 3a: tenant دیگر با شناسه مدرسه/کلاس این tenant: 404 (هم از مسیر tenant دیگر، هم از مسیر خود)؛ والد (پایه، سال، رشته، کلاس) از مدرسه دیگر: 404 در API و رد توسط FK ترکیبی در دیتابیس؛ RLS روی هر ۹ جدول جدید.
- فاز 3b گزارش‌ها: مدیر مدرسه فقط مدرسه خود، مدیر منطقه فقط زیرشاخه منطقه (استان نیمه‌در-scope نمایش داده نمی‌شود)؛ معلم/دانش‌آموز/ولی 403؛ tenant دیگر 404؛ داده آموزشی tenant دیگر در شمارش‌ها وارد نمی‌شود؛ پاسخ هیچ شناسه یا ایمیل فردی ندارد.
- MFA: token مرحله اول به‌جای access token پذیرفته نمی‌شود؛ کد تکراری (replay) رد می‌شود؛ تلاش‌های اشتباه محدود می‌شوند.

---

## مدل هدف نسخه ۲: Resource × Action × Scope × Relationship

سند مرجع نسخه ۲ (بند 4.2) برای هر نقش Resource، Action، Scope و Relationship می‌خواهد. جدول بالا آنچه **پیاده و تست‌شده** است را نشان می‌دهد؛ جدول زیر **مدل هدف** است. هر ردیف فقط وقتی به جدول بالا منتقل می‌شود که endpoint آن با تست مثبت و منفی پیاده شده باشد. تصمیم‌های نقش: [DECISION_LOG](../DECISION_LOG.md) D-02، D-03، D-16.

### Scopeها
- **platform**: فقط داده پلتفرم (tenant lifecycle، پلن‌ها، سلامت). هرگز داده درون tenant.
- **tenant** (سازمان): همه مدارس سازمان.
- **region**: مدارس زیرشاخه یک استان/منطقه/ناحیه در همان tenant (فاز 3).
- **school**: یک مدرسه.
- **assignment**: کلاس‌ها/درس‌هایی که معلم به آن‌ها تخصیص یافته (فاز 3).
- **self**: داده خود کاربر.
- **relationship**: فرزندانی که رابطه سرپرستی **تأییدشده** دارند (والد) یا دانش‌آموزانی که به مشاور سپرده شده‌اند.
- **grant**: دسترسی زمان‌دار پشتیبانی.

### Actionها
`read`، `create`، `update`، `archive`، `import`، `export`، `grade`، `publish`، `moderate`، `join`، `record`، `approve`. حذف سخت داده آموزشی وجود ندارد؛ بایگانی یا soft delete با audit.

### نقش ← resource (هدف)

| نقش | Scope | Resourceها و Actionها | Relationship / شرط | فاز |
|---|---|---|---|---|
| platform_super_admin | platform | tenants (read/create/suspend)، plans و subscriptions، سلامت سرویس، گزارش‌های تجمیعی بدون PII | بدون دسترسی ضمنی به داده tenant (ADR-0009) | 1، 2 ✓؛ 12، 13 |
| organization_owner / organization_admin | tenant | schools، regions، members، settings و branding، academic structure، import، reports سازمانی، support grants | MFA در صورت سیاست؛ owner فقط توسط owner | 2 ✓؛ 3 |
| regional_admin | region | schools زیرشاخه (read/update محدود)، reports منطقه‌ای، نظارت بر کلاس‌ها (فقط وضعیت) | فقط مدارس با `region_id` زیرشاخه؛ بدون محتوای خصوصی جلسه | 3 |
| school_admin | school | members، students، teachers، guardians (تأیید رابطه)، classrooms، enrollments، schedules، announcements، import، reports مدرسه | فقط مدرسه خود | 2 ✓ (members، guardians)؛ 3، 4، 8 |
| principal | school | مانند school_admin + نظارت بر کلاس‌ها و گزارش‌ها | فقط مدرسه خود | 2 ✓؛ 3 |
| academic_deputy | school | subjects، curriculum، teacher assignments، schedules، نظارت بر آزمون و تکلیف (read) | فقط مدرسه خود | 3، 4، 6 |
| teacher | assignment | کلاس‌های خود: roster (read)، attendance (create/update)، assignments و exams (create/grade/publish)، content (create)، live sessions (start/moderate/record طبق policy)، تحلیل دانش‌آموزان کلاس، AI assistant | فقط کلاس/درس تخصیص‌یافته؛ نمره AI بدون تأیید او نهایی نمی‌شود | 3 تا 9 |
| student | self | برنامه، محتوای کلاس خود، submissions خود، attempts خود، join کلاس، AI tutor با سیاست سنی، پیشرفت خود | فقط enrollment فعال؛ هرگز داده دانش‌آموز دیگر | 4 تا 10 |
| parent_guardian | relationship | برای هر فرزند: حضور، نمره، تکالیف، برنامه، گزارش پیشرفت، اعلان‌ها، پیام به مدرسه | فقط رابطه **تأییدشده** و فعال | 2 ✓ (my-children)؛ 3، 8 |
| counselor | school + relationship | اطلاعات مجاز دانش‌آموزان سپرده‌شده، پیشرفت، گزارش مشاوره (create، دسترسی محدود) | فقط دانش‌آموزان سپرده‌شده؛ گزارش مشاوره برای معلم قابل مشاهده نیست | 3، 10 |
| content_manager | tenant یا school | content و categories (create/update/publish)، منابع RAG (approve) | بدون دسترسی به نمره و داده شخصی | 5، 9 |
| auditor | tenant یا school | read-only: members، audit log، reports | بدون تغییر | 2 ✓؛ 3 |
| support_agent | grant | read-only tenant و members؛ بدون محتوای خصوصی آموزشی | grant فعال، زمان‌دار، audit هر استفاده (ADR-0011) | 2 ✓ |

### قواعد مقطعی که برای همه فازها اجباری است
- tenant فقط از path و membership معتبر؛ RLS برای هر جدول tenant-owned در همان migration.
- Cache، object storage، صف jobها، WebSocket، گزارش‌ها و context هوش مصنوعی هم tenant context معتبر می‌گیرند (بند 15.16 و 21.3 نسخه ۲).
- برای هر endpoint جدید: تست cross-tenant، تست نقش بدون permission، و تست scope (مدرسه/منطقه/کلاس دیگر).

## نقش ← permissionهای محتوا (فاز 5)

CM = `lms.content.manage`، CA = `lms.content.author` (D-34). دیدن و یادگیری محتوا به permission جدا نیاز ندارد و با ثبت‌نام یا تخصیص سنجیده می‌شود (D-35).

| نقش | CM | CA |
|---|---|---|
| organization_owner، organization_admin | ✓ (کل tenant) | ✗ |
| school_admin، principal، academic_deputy | ✓ (مدرسه خود) | ✗ |
| content_manager | ✓ (scope خود؛ به‌علاوه `tenant.read` و `academics.read`) | ✗ |
| teacher | ✗ | ✓ (فقط کلاس‌های خود و موارد خود) |
| regional_admin، auditor، counselor، student، parent_guardian | ✗ | ✗ |

## نقش ← permissionهای ارزشیابی (فاز 6a)

AM = `assessment.manage`، AA = `assessment.author` (D-43). دانش‌آموز برای «تکالیف من» permission جدا نمی‌خواهد؛ دیده شدن با ثبت‌نام فعال در کلاس و مخاطب تکلیف سنجیده می‌شود.

| نقش | AM | AA |
|---|---|---|
| organization_owner، organization_admin | ✓ (کل tenant) | ✗ |
| school_admin، principal، academic_deputy | ✓ (مدرسه خود) | ✗ |
| teacher | ✗ | ✓ (فقط تخصیص‌های خود؛ روبریک‌های خود را ویرایش می‌کند) |
| content_manager، regional_admin، auditor، counselor، student، parent_guardian | ✗ | ✗ |

قواعد: معلم کلاس دیگر، tenant دیگر و نقش بدون مجوز ← 404/403 (تست شده)؛ دانش‌آموز کار دیگری را نمی‌بیند و لینک فایل دیگران صادر نمی‌شود؛ تغییر نمره دلیل می‌خواهد و در audit (`grade.set`، `grade.changed`) و `grade_events` می‌ماند.

## بانک سؤال و آزمون (فاز 6b)

همان permissionهای فاز 6a (D-43). دانش‌آموز برای «آزمون‌های من» permission جدا نمی‌خواهد؛ دیده شدن با ثبت‌نام فعال در کلاس آزمون منتشرشده سنجیده می‌شود.

| کار | AM | AA (معلم) | دانش‌آموز کلاس |
|---|---|---|---|
| دیدن بانک‌ها و سؤال‌های مدرسه، استفاده در آزمون | ✓ | ✓ | ✗ |
| ویرایش بانک | ✓ | فقط بانک خودش | ✗ |
| ویرایش یا حذف سؤال | ✓ | سؤال خودش یا سؤال‌های بانک خودش | ✗ |
| ساخت، انتشار، بستن و حذف آزمون؛ نتایج، تصحیح، تاریخچه نمره، تحلیل | ✓ (مدرسه/tenant خود) | فقط تخصیص‌های خودش | ✗ |
| شروع، ذخیره پاسخ، پایان؛ دیدن برگه و نتیجه خود | ✗ | ✗ | ✓ (فقط attemptهای خودش) |
| لینک تصویر سؤال | ✓ | ✓ | فقط اگر در آزمونی که آن تصویر را دارد attempt داشته باشد |

قواعد (تست شده): tenant دیگر، معلم کلاس دیگر، دانش‌آموز کلاس دیگر و نقش بدون مجوز ← 404/403؛ کلید پاسخ هرگز در برگه در حال پاسخ نیست؛ نمره هر سؤال و کلید فقط پس از پایان آزمون؛ تغییر نمره دلیل می‌خواهد و در audit (`exam.score.set`، `exam.score.changed`) و `exam_score_events` می‌ماند؛ انتشار و بستن آزمون هم audit می‌شوند.

## کلاس زنده (فاز 7)

دو permission جدید (D-53): `live.manage` برای مدیر و ادمین سازمان، مدیر مدرسه، مدیر آموزشگاه و معاون آموزشی (LM)؛ `live.host` برای معلم (LH، فقط تخصیص‌های خودش). دانش‌آموز permission جدا نمی‌خواهد؛ ورود با بودن در roster جلسه (که فقط از ثبت‌نام فعال ساخته می‌شود) سنجیده می‌شود.

| کار | LM | LH (معلم) | دانش‌آموز roster |
|---|---|---|---|
| برنامه‌ریزی، ویرایش، لغو، شروع و پایان جلسه | ✓ (مدرسه/tenant خود) | فقط تخصیص‌های خودش | ✗ |
| افزودن دانش‌آموز، تغییر مجوز (صدا، تصویر، صفحه، تخته)، mute، اخراج و بازگرداندن | ✓ | ✓ جلسه خودش | ✗ |
| گزارش حضور | ✓ | ✓ جلسه خودش | ✗ |
| ضبط (آماده بودن، شروع، توقف، لینک، حذف) | ✓ | ✓ جلسه خودش، با رضایت | ✗ |
| token ورود | ✓ با نقش moderator | ✓ با نقش host، ۱۵ دقیقه پیش از شروع | فقط پس از شروع و پیش از پایان، اگر اخراج نشده باشد |
| چت، پرسش، رأی، دست بالا، گزارش کیفیت اتصال | ✓ | ✓ | ✓ (با محدودیت نرخ چت) |
| پیام اعلان، پنهان کردن پیام، «پاسخ داده شد»، ساخت و باز و بسته کردن نظرسنجی، اتاق‌های گروهی | ✓ | ✓ | ✗ |
| تخته سفید | ✓ | ✓ | فقط با `can_draw` (پیش‌فرض خاموش) |
| اشتراک صفحه | ✓ | ✓ | فقط با `can_share_screen` (پیش‌فرض خاموش)؛ خود LiveKit هم آن را در token رد می‌کند |

مجوزهای LiveKit در token (سرور صادر می‌کند، مرورگر هرگز): میزبان و moderator `roomAdmin` و انتشار کامل دارند؛ دانش‌آموز `roomAdmin`، `roomRecord` و `canPublishData` ندارد و منابع انتشارش به میکروفون و دوربین (و صفحه فقط با اجازه) محدود است. identity و نام اتاق opaque و بدون PII‌اند.

قواعد (تست شده، بخشی روی LiveKit واقعی): tenant دیگر، معلم کلاس دیگر، دانش‌آموز خارج از roster ← 404؛ token پیش از شروع، پس از پایان یا لغو و پس از اخراج رد می‌شود؛ شرکت‌کننده‌ای که token ما را ندارد یا اخراج شده با webhook از اتاق بیرون انداخته می‌شود (به‌جز ضبط‌کننده Egress همین جلسه)؛ ضبط بدون رضایت معلم و ولی هر دانش‌آموز 409؛ لینک ضبط فقط برای کادر. همه کارها در audit با پیشوند `live.` ثبت می‌شوند.

### پیام خصوصی، فایل و مهمان (REM-008)

| کار | LM / LH (کادر کلاس) | دانش‌آموز roster | `safeguarding.manage` | مهمان پذیرفته‌شده |
|---|---|---|---|---|
| پیام خصوصی | به هر شرکت‌کننده | فقط به کادر، اگر `private_chat_enabled` | — | ✗ |
| دیدن پیام‌های خصوصی | همه پیام‌های همین جلسه | فقط فرستاده و گرفته خودش | مرور همه (audit `live.private_messages_reviewed`) | ✗ |
| گذاشتن فایل | هر وقت جلسه باز است | فقط حین کلاس و با `students_can_share_files` | — | ✗ |
| دانلود و حذف فایل | دانلود همه، حذف همه | دانلود همه، حذف فایل خودش | — | ✗ |
| ساخت و ابطال لینک دعوت، پذیرش، رد و خارج کردن مهمان | ✓ (اگر `guests_allowed`) | ✗ | — | ✗ |
| دیدن مهمان‌ها | همه، با برچسب لینک | فقط پذیرفته‌شده‌ها، بدون برچسب | — | — |
| ورود به LiveKit | ✓ | ✓ | — | فقط اتاق اصلی، فقط میکروفون و دوربین طبق اجازه معلم |

مسیرهای عمومی مهمان (`/api/v1/live-guest/requests`، `/me`، `/join`) بدون نشست کاربر کار می‌کنند: لینک نادرست، منقضی، باطل یا پرشده همه یک `404` می‌گیرند؛ `/me` و `/join` اعتبار مهمان می‌خواهند (`401`)؛ `/join` پیش از پذیرش `403 live_guest_not_admitted`.

## اعلان‌ها، حضور و غیاب و پنل والدین (فاز 8)

چهار permission جدید: `attendance.manage` و `notifications.manage` برای همان نقش‌های `live.manage` (مدیر و ادمین سازمان، مدیر مدرسه، مدیر آموزشگاه، معاون آموزشی)؛ `attendance.record` و `notifications.send` برای معلم (فقط تخصیص‌های خودش). ولی همان `guardian.children.read` را دارد؛ بررسی درخواست اتصال با `tenant.guardians.manage` (D-63).

| کار | کادر (AM/NM) | معلم | ولی | دانش‌آموز |
|---|---|---|---|---|
| صندوق اعلان، تعداد خوانده‌نشده، ترجیحات، اشتراک push | ✓ خودش | ✓ خودش | ✓ خودش | ✓ خودش |
| ثبت و اصلاح حضور و غیاب | ✓ هر روز گذشته در مدرسه خود | فقط درس خودش، امروز و ۷ روز گذشته | ✗ | ✗ |
| خلاصه حضور کلاس | ✓ | فقط درس خودش | ✗ | ✗ |
| حضور و غیاب من | — | — | از پنل فرزند | ✓ خودش |
| پیام گروهی به مدرسه، پایه، کلاس یا درس | ✓ مدرسه خود | فقط کلاس درس خودش، بدون گیرنده «معلمان» | ✗ | ✗ |
| قالب‌های پیام و ارسال‌های ناموفق (دوباره فرستادن) | ✓ | ✗ | ✗ | ✗ |
| نماهای فرزند (خلاصه، نمره، کارنامه، کار و آزمون، حضور، برنامه، کلاس زنده، پیشرفت، هشدار) | ✗ | ✗ | فقط فرزند با relation فعال و تأییدشده؛ فقط خواندنی؛ audit | ✗ |
| درخواست اتصال به فرزند و پس گرفتن آن | ✗ | ✗ | ✓ خودش | ✗ |
| بررسی درخواست (تأیید با روش، رد با دلیل) | با `tenant.guardians.manage` در مدرسه خود | ✗ | ✗ | ✗ |
| گفتگو | طرف گفتگو (کادر مدرسه) | فقط گفتگوهایی که طرف آن است | فقط گفتگوهای خودش، با کادر یا معلم همان فرزند | ✗ |

قواعد (تست شده روی PostgreSQL): شناسه دانش‌آموزی که فرزند متصل و تأییدشده نیست ← 404 (چه وجود داشته باشد چه نه)؛ ولی tenant دیگر ← 404؛ پیش از تأیید درخواست و پس از لغو رابطه ← 404؛ معلم برای کلاس دیگر حضور ثبت نمی‌کند و پیام نمی‌فرستد (403/404)؛ پاسخ درخواست اتصال نتیجه تطبیق را نمی‌گوید؛ اعلان‌ها از tenant خود بیرون نمی‌روند. هر endpoint شخصی (صندوق، گفتگو) فقط داده خود کاربر را برمی‌گرداند، پس دسترسی پشتیبانی چیزی از دیگران نمی‌بیند و UI این بخش‌ها را در حالت پشتیبانی پنهان می‌کند. کارها در audit ثبت می‌شوند: `attendance.marked|changed`، `notification.broadcast_*|template_*|delivery_retried|unsubscribed`، `guardian_link.requested|approved|rejected`، `guardian.child_viewed` و `conversation.read`.

## موتور هوش مصنوعی (فاز 9)

یک permission جدید: `ai.manage` فقط برای مدیر و ادمین سازمان (با ورود دومرحله‌ای وقتی سیاست MFA روشن است)، چون تصمیم می‌گیرد متن یادگیرندگان به provider بیرونی برود یا نه (D-69). بقیه قابلیت‌ها permission تازه ندارند و از نقش و رابطه کاربر با مدرسه، کلاس و محتوا تصمیم می‌گیرند.

| کار | مدیر/ادمین سازمان | کادر مدرسه (assessment.manage) | معلم | دانش‌آموز | ولی |
|---|---|---|---|---|---|
| وضعیت AI (روشن، tutor، providerهای قابل استفاده؛ بدون کلید) | ✓ | ✓ | ✓ | ✓ | ✓ |
| سیاست AI سازمان و گزارش مصرف (بدون متن) | ✓ | ✗ | ✗ | ✗ | ✗ |
| معلم هوشمند (tutor) | اگر تخصیص درس دارد | اگر تخصیص درس دارد | ✓ با تخصیص درس | ✓ با ثبت‌نام فعال؛ زیر سن یا سن نامعلوم با رضایت ولی؛ نه در آزمون در جریان | ✗ |
| گفتگوهای tutor (خواندن، حذف، بازخورد) | فقط خودش | فقط خودش | فقط خودش | فقط خودش | ✗ |
| منبع RAG در پاسخ | فقط محتوایی که همان کاربر اکنون می‌بیند | همان | همان | همان | — |
| پیش‌نویس‌ها (طرح درس، سؤال، خلاصه، ...) | — | ✓ مدرسه خود | ✓ درس‌های خودش | ✗ | ✗ |
| پذیرش سؤال‌های پیش‌نویس در بانک | — | ✓ | ✓ پیش‌نویس خودش | ✗ | ✗ |
| گزارش کلاس با AI | — | ✓ | ✓ آزمون درس خودش | ✗ | ✗ |
| پیشنهاد بازخورد تشریحی | — | ✓ | ✓ آزمون درس خودش | ✗ | ✗ |
| فهرست و نمایه دوباره دانش مدرسه | — | ✓ با مدیریت محتوای مدرسه | ✗ | ✗ | ✗ |
| خواندن متن تصویر، گفتار به متن، متن به گفتار (REM-007) | ✓ | ✓ | ✓ | ✓ با همان شرط‌های tutor (رضایت ولی، نه در آزمون، tutor روشن)؛ **هرگز با موتور بیرونی** | ✓ (مثل بقیه اعضا) |

قواعد (تست شده روی PostgreSQL): هر جدول AI RLS اجباری دارد و ردیف tenant دیگر دیده نمی‌شود؛ گفتگوی دیگری 404؛ پیش‌نویس مدرسه دیگر یا معلم دیگر 404؛ گزارش کلاس و ledger نام و متن ندارند؛ مدل هیچ ابزاری ندارد، پس هر نوشتن با کار صریح کاربر است. audit: `ai.policy_changed`، `ai.draft_requested|accepted|discarded`، `ai.essay_feedback`، `ai.reindex_requested`.

## یادگیری تطبیقی (فاز 10)

یک permission جدید: `learning.insights.read` برای کادر آموزشی مدرسه (مدیر و ادمین سازمان، مدیر مدرسه، مدیر آموزشگاه، معاون آموزشی) و مشاور. معلم بدون این permission، از رابطه تدریس تصمیم می‌گیرد. نوشتن پیش‌نیاز واحدها با `planning.manage` است (D-76).

| کار | کادر با `learning.insights.read` | معلم | دانش‌آموز | ولی |
|---|---|---|---|---|
| مسیر یادگیری من (واحدها، پیشنهادها، مرورها) و ثبت نتیجه مرور | — | — | ✓ خودش؛ بدون سطح نیاز به کمک | ✗ |
| کنار گذاشتن پیشنهاد | ✓ مدرسه خود | ✓ دانش‌آموز کلاس و درس خودش | ✗ | ✗ |
| جزئیات یک دانش‌آموز (تسلط، پروفایل، سطح نیاز به کمک با دلیل) | ✓ مدرسه خود | فقط دانش‌آموز کلاسی که درس می‌دهد، فقط درس‌های خودش | ✗ | ✗ |
| پیشنهاد معلم، جایگزینی پیشنهاد، تعیین سطح با دلیل | ✓ مدرسه خود | همان محدوده | ✗ | ✗ |
| نمای کلاس (واحدهای دشوار، پیشنهاد گروهی، فهرست دانش‌آموزان) و بازسازی | ✓ مدرسه خود | فقط کلاس و درس خودش | ✗ | ✗ |
| گزارش کیفیت | ✓ مدرسه خود | ✗ | ✗ | ✗ |
| خواندن پیش‌نیاز واحد | با `academics.read` | ✓ | ✗ | ✗ |
| نوشتن پیش‌نیاز واحد | با `planning.manage` | ✗ | ✗ | ✗ |
| خلاصه یادگیری فرزند (بدون عدد و برچسب) | ✗ | ✗ | ✗ | فقط فرزند با relation فعال و تأییدشده؛ audit |

قواعد (تست شده روی PostgreSQL): هر جدول یادگیری تطبیقی RLS اجباری دارد؛ دانش‌آموز کلاس دیگر یا درس دیگر برای معلم 404 است و معلم درس دیگر در همان کلاس فهرست خالی می‌بیند؛ گزارش کیفیت بدون permission 404؛ پاسخ دانش‌آموز `intervention` ندارد؛ نتیجه آزمونی که هنوز برای دانش‌آموز پنهان است در تسلط اثری ندارد.

## اپ‌های بومی (فاز 11)

| مسیر | نیاز | بدون ورود | tenant دیگر | نتیجه |
|---|---|---|---|---|
| `POST /auth/login`، `POST /auth/mfa/verify` با `client=native` | همان قاعده ورود وب (رمز، MFA، قفل حساب)؛ refresh token در بدنه پاسخ برمی‌گردد و کوکی گذاشته نمی‌شود؛ نشست با `client=native` ثبت می‌شود | — | — | audit ورود |
| `POST /auth/native/refresh` | refresh token معتبر یک نشست **بومی**؛ توکن نشست وب اینجا رد می‌شود (و برعکس)؛ هر بار چرخش می‌کند و استفاده دوباره از توکن قبلی کل نشست را باطل می‌کند | 401 | — | 401 |
| `GET/POST /tenants/{id}/push/devices`، `DELETE …/push/devices/{did}` | `tenant.read`؛ فقط دستگاه‌های **خود** کاربر؛ دستگاه دیگری 404 | 401 | **404** | 404 |
| `POST /api/v1/client-reports` | بدون نیاز به ورود (خطا ممکن است پیش از ورود رخ دهد)؛ محدودیت نرخ برای هر IP؛ ایمیل، شماره، token و رشته‌های شبیه کلید پیش از ثبت در لاگ حذف می‌شوند؛ اگر توکن دسترسی معتبر باشد فقط شناسه کاربر ثبت می‌شود | 202 | — | 429 در سرریز |

قواعد (تست شده روی PostgreSQL): `push_devices` RLS اجباری دارد؛ توکن FCM رمزشده ذخیره می‌شود و در پاسخ API نمی‌آید؛ ثبت دوباره همان توکن (ورود تازه، شاید کاربر دیگر) ردیف قبلی را باطل و ردیف تازه می‌سازد، پس هر توکن فقط مال یک کاربر است؛ پاسخ `UNREGISTERED` از FCM دستگاه را باطل می‌کند (`tests/test_native.py`، `tests/test_client_reports.py`).

## تجاری‌سازی و SaaS (فاز 12)

| مسیر | نیاز | بدون ورود | tenant دیگر | نتیجه |
|---|---|---|---|---|
| `GET /tenants/{id}/billing`، `…/invoices`، `…/payments` | `tenant.billing.read` (مالک، مدیر سازمان، ممیز) | 401 | **404** | 403 برای نقش آموزشی |
| `POST /tenants/{id}/billing/subscription`، `…/change`، `…/cancel`، `…/resume`، `…/invoices/{iid}/checkout` | `tenant.billing.manage` (فقط مالک سازمان) با MFA وقتی سیاست روشن است | 401 | **404** | audit هر تغییر |
| `/platform/billing/*`، `POST /platform/tenants/{id}/status` | `platform.billing.read` برای خواندن؛ `platform.billing.manage` (MFA) برای قیمت، پرداخت دستی، Refund، ابطال و تأیید درخواست؛ `platform.tenants.manage` برای تعلیق | 401 | — | 403 برای کاربر Tenant |
| `GET /public/plans`، `POST /public/leads`، `POST /public/feedback` | بدون ورود؛ سقف ساعتی برای هر IP (`SCHOOL_PUBLIC_FORM_MAX_PER_HOUR`)؛ تله ربات و رضایت در فرم | 200/202 | — | 429 در سرریز |
| `POST /billing/stripe/webhook`، `GET /billing/zarinpal/callback` | بدون ورود؛ Stripe فقط با امضای معتبر در بازه ۳۰۰ ثانیه؛ زرین‌پال فقط پس از `verify` سمت سرور | — | — | 400 امضای نادرست |

قواعد (تست شده روی PostgreSQL در `tests/test_billing.py`): `subscriptions`، `invoices`، `payments` و `billing_events` RLS اجباری دارند؛ Super Admin به داده آموزشی Tenant دسترسی ندارد؛ فاکتور یک Tenant با شناسه آن برای Tenant دیگر 404 است؛ پرداختی که مبلغ یا ارزِ آن با فاکتور نمی‌خواند فاکتور را نمی‌بندد؛ رویداد webhook و شماره پیگیری بانک هر کدام یک بار پذیرفته می‌شوند؛ Tenant معلق فقط می‌خواند؛ پلن بدون دستیار هوش مصنوعی یا با سهمیه تمام‌شده به هیچ مدلی نمی‌رسد.

## حفاظت از دانش‌آموز و مشاوره (ممیزی انتشار، migration 0021)

دو permission جدید: `safeguarding.manage` برای مالک و ادمین سازمان، مدیر مدرسه، مدیر آموزشگاه (principal) و مشاور؛ `counseling.notes` فقط برای مشاور. معاون آموزشی، معلم، حسابرس، ناظر منطقه و پشتیبان هیچ‌کدام را ندارند.

| کار | گزارش‌دهنده (هر عضو مدرسه) | کادر با `safeguarding.manage` در همان مدرسه | مشاور همان مدرسه | دیگران |
|---|---|---|---|---|
| ثبت گزارش رفتار یا محتوای نامناسب (`POST /safety-reports`) | بله، فقط برای مدرسه‌ای که در آن نقش دارد یا ولیِ تأییدشده یکی از دانش‌آموزان آن است؛ حداکثر ۱۰ گزارش باز | بله | بله | 404 |
| دیدن وضعیت گزارش‌های خود (`GET /my-safety-reports`) | فقط گزارش‌های خودش، بدون متن کامل دیگران | — | — | — |
| صف گزارش‌های مدرسه و ثبت اقدام (`/schools/{s}/safety-reports`) | 403 | بله؛ بستن گزارش بدون نوشتن اقدام 422؛ گزارش بسته 409 | بله | 403 |
| یادداشت مشاوره (`/schools/{s}/students/{u}/counseling-notes`) | 403 | 403 (حتی مدیر مدرسه) | بله، فقط برای دانش‌آموز همان مدرسه؛ متن با `SCHOOL_DATA_ENCRYPTION_KEY` رمز می‌شود | 403 |

هر دیدن صف یا یادداشت‌ها و هر تصمیم در audit ثبت می‌شود؛ ردیف audit متن گزارش یا یادداشت را ندارد. تست: `apps/api/tests/test_safeguarding.py`.

## برندینگ سازمان و مدرسه (REM-010، migration 0024)

permission تازه `branding.manage`: مالک و ادمین سازمان، مدیر مدرسه و مدیر آموزشگاه (principal). معاون آموزشی، معلم، دانش‌آموز، ولی، حسابرس، ناظر منطقه و پشتیبان آن را ندارند.

| کار | هر عضو Tenant | مالک یا ادمین سازمان | مدیر مدرسه یا principal | دیگران |
|---|---|---|---|---|
| دیدن برند مؤثر (`GET /tenants/{t}/branding?school_id=`) | بله | بله | بله | 404 برای Tenant دیگر؛ مدرسه Tenant دیگر 404 |
| تغییر برند سازمان (`PATCH /tenants/{t}/branding`، `…/branding/logo`) | 403 | بله | 403 | 404 |
| تغییر برند یک مدرسه (`PATCH /tenants/{t}/schools/{s}/branding`، `…/branding/logo`) | 403 | بله، هر مدرسه | فقط مدرسه خودش؛ مدرسه دیگر 403 | 404 |
| لوگو (`GET /branding/{t}/{id}/logo/{v}`) | بدون ورود؛ فقط با شناسه Tenant، شناسه ردیف و نسخه درست (۱۶ نویسه hash)؛ نسخه قدیمی یا حدسی 404 | | | |

هر تغییر نام، رنگ و لوگو در audit ثبت می‌شود (`branding.updated`، `branding.logo_set`، `branding.logo_removed`). تست: `apps/api/tests/test_branding.py`.

## انتقال دانش‌آموز بین مدارس (REM-011، migration 0025)

permission تازه `students.transfer`: مالک و ادمین سازمان (همه مدارس)، مدیر مدرسه و principal (مدرسه خودشان) و ناظر منطقه (مدارس منطقه). معاون آموزشی، معلم، دانش‌آموز، ولی، حسابرس و پشتیبان آن را ندارند.

| کار | کادر مدرسه مبدأ | کادر مدرسه مقصد | کادر مدرسه سوم | دیگران |
|---|---|---|---|---|
| درخواست (`POST /schools/{s}/transfers`) | بله، فقط برای دانش‌آموز فعال همان مدرسه؛ مقصد Tenant دیگر 404؛ درخواست باز دوم 409 | 403 | 403 | 403 |
| فهرست (`GET /transfers`) | درخواست‌های مدرسه‌اش | درخواست‌های مدرسه‌اش | خالی | 403؛ Tenant دیگر 404 |
| پذیرش (`…/accept`) یا رد با یادداشت (`…/reject`) | 403 | بله؛ پاسخ دوم 409 | 404 | 403 / 404 |
| پس‌گرفتن (`…/cancel`) | بله، تا پیش از پاسخ | 403 | 404 | 403 / 404 |

هر درخواست، پذیرش، رد و پس‌گرفتن در audit ثبت می‌شود (`transfer.*`). جدول `school_transfers` RLS اجباری دارد. تست: `apps/api/tests/test_transfers.py`.

## پاک‌سازی داده فردی و سیاست نگهداری (REM-014، migration 0027)

permission تازه `data.erase`: فقط مالک و ادمین سازمان. مدیر مدرسه، principal، معاون، معلم، دانش‌آموز، ولی، حسابرس، ناظر منطقه و دسترسی موقت پشتیبانی آن را ندارند (پشتیبانی حتی با نقش ادمین 403 می‌گیرد).

| کار | مالک و ادمین سازمان | دیگر نقش‌ها | پشتیبانی | Tenant دیگر |
|---|---|---|---|---|
| سیاست نگهداری (`GET /tenants/{t}/privacy/policy`) | بله | 403 | 403 | 404 |
| فهرست پاک‌سازی‌ها (`GET …/privacy/erasures`) | بله | 403 | 403 | 404 |
| درخواست (`POST …/privacy/erasures`) | بله؛ شخص غیرعضو 404؛ خود 422 `cannot_erase_self`؛ مالک فعال 422 `cannot_erase_owner`؛ ایمیل نادرست 422 `confirm_email_mismatch`؛ درخواست باز دوم 409 `erasure_pending` | 403 | 403 | 404 |
| لغو (`POST …/privacy/erasures/{id}/cancel`) | بله، تا پیش از اجرا؛ پس از آن 409 `erasure_finished` | 403 | 403 | 404 |

ناشناس‌سازی حساب سراسری فقط وقتی انجام می‌شود که شخص در هیچ Tenant دیگری نقش فعال و هیچ نقش سکو نداشته باشد. هر درخواست، لغو، اجرا و شکست در audit ثبت می‌شود (`privacy.erasure_*`) و حذف‌های نگهداری با `privacy.retention_purged`. جدول `data_erasure_requests` RLS اجباری دارد. تست: `apps/api/tests/test_privacy.py`.
