# فهرست رابط کاربری (UI Inventory) — فاز ۰

تاریخ بررسی: ۲۰۲۶-۱۲-۱۴. همه موارد این سند از خواندن کد شاخه `ui/premium-enterprise-redesign` (ساخته‌شده از `qa/full-ui-audit-and-fixes`) آمده است، نه از اجرای برنامه. وضعیت موبایل، RTL و حالت تیره در این سند از کد و از گزارش ممیزی قبلی (`docs/audit/full-ui-audit-report.md`) گرفته شده و در فازهای بعد با مرورگر واقعی دوباره سنجیده می‌شود.

## ۱. وضعیت Git

| مورد | مقدار |
|---|---|
| مخزن | `https://github.com/engsaeedsajjadi/school-ai-platform` |
| شاخه پیش‌فرض | `main` روی `c3383e6` (Merge PR #16) |
| شاخه ممیزی قبلی | `qa/full-ui-audit-and-fixes` روی `e80b6f8` |
| SHA گزارش قبلی | `d60af7b`؛ روی همان شاخه است و دو commit پس از آن آمده‌اند (`28324cd` گزارش نهایی ممیزی، `e80b6f8` اصلاح تصویر کلاس زنده) |
| فاصله ممیزی با main | `qa/full-ui-audit-and-fixes` ‏۳۴ commit جلوتر از `main` است و `main` فقط یک commit ادغام دارد که در آن نیست |
| شاخه بازطراحی | `ui/premium-enterprise-redesign`؛ پیش از این کار در remote وجود نداشت و از `e80b6f8` ساخته شد |
| Working Tree | تمیز؛ هیچ تغییر commit‌نشده‌ای نبود |
| شاخه مبنا | `qa/full-ui-audit-and-fixes`، چون آخرین اصلاحات رابط کاربری و ممیزی فقط در آن است |
| شاخه مقصد پیشنهادی برای PR | `qa/full-ui-audit-and-fixes`؛ PR ساخته نشده است |

### PRهای باز مرتبط

PRها زنجیره‌ای هستند (هر PR روی PR قبلی). سه PR مستقیم روی شاخه مبنا باز است و با این بازطراحی هم‌پوشانی دارند:

| PR | شاخه | هم‌پوشانی |
|---|---|---|
| #32 | `feat/jalali-date-inputs` | انتخابگر تاریخ شمسی در فرم‌ها؛ بازطراحی فرم‌ها باید پس از ادغام با آن هماهنگ شود |
| #33 | `feat/excel-import-all-data` | بخش ورود گروهی از اکسل |
| #31 | `feat/ai-gemini-provider` | تنظیمات هوش مصنوعی |

این بازطراحی هیچ‌کدام را تغییر نمی‌دهد و در آن‌ها ادغام نمی‌کند. خطر تعارض در `ImportsSection`، `AIAdminSection` و فرم‌های دارای تاریخ در گزارش هر فاز ثبت می‌شود.

## ۲. معماری Frontend

| مورد | یافته |
|---|---|
| Framework | Next.js ‏`16.5.1` با App Router، React ‏`19.3.1`، TypeScript ‏`6.0.3` |
| مدیریت بسته | pnpm ‏`10.28.0` (workspace: ‏`apps/web`، `apps/mobile`، `apps/desktop`، `packages/*`)، Node ‏`>=22.12 <23` |
| Styling | Tailwind CSS ‏`4.3.5` با `@theme inline` و متغیرهای CSS در `app/globals.css` |
| Design Tokens | بسته `@school/design-tokens` (‏`packages/design-tokens`) مشترک وب، موبایل و دسکتاپ؛ آزمونش هم‌خوانی مقادیر با `globals.css` و کنتراست AA را می‌سنجد |
| کتابخانه کامپوننت | ندارد. شش کامپوننت پایه در `components/ui.tsx` ‏(`Card`، `Button`، `Field`، `Select`، `Alert`، `Badge`) و چند ابزار در `components/tenant/shared.tsx` ‏(`Table`، `ScrollX`، `Loading`، `useLoad`) |
| آیکون | کتابخانه آیکون ندارد؛ چند نماد متنی (▴ ▾) به‌کار رفته است. Lucide باید به‌عنوان وابستگی تازه (`lucide-react`) اضافه شود |
| نمودار | کتابخانه نمودار ندارد؛ گزارش‌ها جدول و عدد هستند |
| فرم | کتابخانه فرم ندارد؛ state محلی و اعتبارسنج‌های دستی در `components/tenant/forms.ts` |
| انتخابگر تاریخ | در این شاخه ورودی متنی شمسی؛ انتخابگر کامل در PR #32 است |
| جدول | `Table` ساده با `caption` و اسکرول افقی؛ مرتب‌سازی و فیلتر عمومی ندارد |
| احراز هویت | `AuthProvider` (کوکی refresh، توکن در حافظه)، `AppShell` کاربر ناشناس را به `/login` می‌فرستد؛ MFA ‏(TOTP) |
| نقش و دسترسی | `api.tenantAccess` فهرست `roles` و `permissions` را می‌دهد و `TenantWorkspace` هر بخش را با `can(permission)` یا نقش نشان می‌دهد |
| State | فقط state و context ری‌اکت (`AuthProvider`، `PreferencesProvider`)؛ Redux یا React Query ندارد |
| Theme | `system`/`light`/`dark` با `data-theme` روی `<html>`، ذخیره در localStorage و حساب کاربر؛ اسکریپت boot پیش از hydrate |
| i18n و RTL | فارسی پیش‌فرض، انگلیسی دوم با `tr(fa, en)`؛ `lang`/`dir` روی `<html>`؛ بیشتر کلاس‌ها منطقی‌اند (`ps-`، `text-start`) |
| تاریخ | `lib/date.ts`: شمسی با ارقام فارسی در فارسی و میلادی در انگلیسی، منطقه زمانی Asia/Tehran |
| Loading | متن «در حال بارگذاری…» در `Loading`؛ Skeleton ندارد |
| Error Boundary | `app/error.tsx` و `app/not-found.tsx` |
| Toast | ندارد؛ پیام موفقیت و خطا با `Alert` درون همان بخش |
| Breakpoints | پیش‌فرض‌های Tailwind (`sm` ۶۴۰، `md` ۷۶۸، `lg` ۱۰۲۴، `xl` ۱۲۸۰) |
| امنیت صفحه | CSP با nonce برای هر درخواست (`proxy.ts`، `lib/csp.ts`)؛ صفحه کلاس زنده تنها جایی است که دوربین و میکروفون مجازند، به همین دلیل ورود به فضای سازمان با بارگذاری کامل صفحه است نه `<Link>` |
| آفلاین | Service Worker و IndexedDB برای محتوای یادگیری (`lib/offline`) |
| آزمون‌ها | Vitest + Testing Library (‏۳۲ فایل در `tests/`)، Playwright (‏۱۹ spec در `e2e/`، پروژه‌های دسکتاپ و Pixel 7)، axe-core، ابزارهای ممیزی در `ui-audit/` |

## ۳. نقش‌ها

نقش‌های واقعی در `apps/api/src/school_api/core/authz.py` تعریف شده‌اند. هفت نقش این مأموریت به این صورت با نقش‌های کد تطبیق داده شد:

| نقش مأموریت | نقش در کد | توضیح |
|---|---|---|
| Platform Administrator | `platform_super_admin` | نقش پلتفرمی؛ به داده سازمان‌ها دسترسی ندارد مگر با مجوز موقت پشتیبانی. صفحه‌هایش `/` و `/admin` است |
| Owner | `organization_owner` | همه مجوزهای مدیر سازمان به‌علاوه `tenant.billing.manage` |
| School Administrator | `school_admin` (و `principal` با همان مجوزها) | محدود به مدرسه خود |
| Teacher | `teacher` | کلاس‌های خود از راه رابطه تدریس |
| Student | `student` | فقط `tenant.read`؛ داده خود |
| Parent | `parent_guardian` | فقط فرزندان تأییدشده (`guardian.children.read`) |
| Auditor | `auditor` | فقط خواندن: اعضا، رضایت‌ها، ساختار آموزشی، گزارش‌ها و صورت‌حساب |

نقش‌های دیگری هم هستند که در این مأموریت نام برده نشده‌اند و نباید فراموش شوند: `organization_admin`، `regional_admin`، `academic_deputy`، `counselor`، `content_manager` و `support_agent`. بازطراحی برای آن‌ها هم از همان منوی مبتنی بر مجوز استفاده می‌کند.

**یادداشت حسابرس:** در API و رابط کاربری هیچ endpoint یا صفحه‌ای برای خواندن رخدادهای حسابرسی (`audit_events`) وجود ندارد. بنابراین «سوابق، رخدادها، فعالیت کاربران و تاریخچه عملیات» برای حسابرس به‌عنوان قابلیت موجود نمایش داده نمی‌شود و در محدودیت‌ها ثبت می‌شود.

## ۴. Routeها

۱۹ مسیر صفحه در کد هست؛ دقیقاً همان ۱۹ مسیر گزارش ممیزی قبلی. اختلافی نیست. `app/error.tsx` و `app/not-found.tsx` صفحه‌های ویژه‌اند و جزو این شمارش نیستند.

| # | مسیر | عنوان | نقش‌های مجاز | Layout | کامپوننت‌های اصلی | API |
|---|---|---|---|---|---|---|
| ۱ | `/welcome` | صفحه معرفی | عمومی | `SiteShell` | `Landing` | — |
| ۲ | `/pricing` | تعرفه‌ها | عمومی | `SiteShell` | `Pricing` | پلن‌های عمومی |
| ۳ | `/demo` | درخواست دمو | عمومی | `SiteShell` | `Forms` | ثبت درخواست |
| ۴ | `/guide` | راهنما | عمومی | `SiteShell` | `Content` | — |
| ۵ | `/support` | پشتیبانی | عمومی | `SiteShell` | `Content` | — |
| ۶ | `/feedback` | بازخورد | عمومی | `SiteShell` | `Forms` | ثبت بازخورد |
| ۷ | `/privacy` | حریم خصوصی | عمومی | `SiteShell` | `Content` | — |
| ۸ | `/terms` | شرایط | عمومی | `SiteShell` | `Content` | — |
| ۹ | `/signup` | ثبت‌نام مدرسه | عمومی | `SiteShell` | `Forms` | ثبت درخواست |
| ۱۰ | `/login` | ورود | عمومی | layout ورود | `LoginForm`، `PreferencesMenu` | ورود، MFA |
| ۱۱ | `/forgot-password` | فراموشی رمز | عمومی | `AuthFrame` | `ForgotPasswordForm` | درخواست بازیابی |
| ۱۲ | `/reset-password` | رمز تازه | عمومی با توکن | `AuthFrame` | `ResetPasswordForm` | تأیید بازیابی |
| ۱۳ | `/live-guest` | ورود مهمان کلاس زنده | دعوت‌شده | layout مهمان | `GuestRoom` | `liveGuest.*` |
| ۱۴ | `/` | پیشخوان حساب | همه واردشده‌ها | `AppShell` | حساب من، عضویت‌ها، `MfaCard`، `PasswordCard`، `HealthCard`، `TenantAdmin` (پلتفرم) | `updateMe`، `readiness`، `listTenants`، `bootstrapTenant` |
| ۱۵ | `/admin` | مدیریت پلتفرم | `platform.billing.read` | `AppShell` | `PlatformBilling`، `PlansAdmin`، `TenantsBillingAdmin`، `LeadsAdmin` | `platformBilling.*` |
| ۱۶ | `/learn` | یادگیری من (آفلاین) | معلم و دانش‌آموز | layout یادگیری | `LearnerApp` | `lms.download`، IndexedDB |
| ۱۷ | `/t/[tenantId]` | فضای سازمان | همه اعضا | `AppShell` | `TenantWorkspace` با ۴۱ بخش (جدول ۵) | چندین ماژول |
| ۱۸ | `/t/[tenantId]/billing` | اشتراک و صورت‌حساب | `tenant.billing.read` (مالک، حسابرس) | `AppShell` | `BillingPanel` | `billing.*` |
| ۱۹ | `/t/[tenantId]/live/[sessionId]` | کلاس زنده | میزبان و شرکت‌کنندگان | تمام‌صفحه | `LiveRoomView`، `LivePanels`، `LiveExtras` | `live.*`، LiveKit |

## ۵. بخش‌های فضای سازمان (`/t/[tenantId]`)

فضای هر نقش صفحه جدا ندارد. همه چیز یک صفحه بلند است که بخش‌هایش با مجوز یا نقش نشان داده می‌شوند. این مهم‌ترین یافته فاز ۰ است: «داشبورد نقش» در کد وجود ندارد و باید از همین بخش‌ها و APIهای موجود ساخته شود.

نشانه‌ها: **م** مالک، **مد** مدیر مدرسه، **مع** معلم، **د** دانش‌آموز، **و** ولی، **ح** حسابرس.

| # | بخش | کامپوننت | لنگر | شرط نمایش | نقش‌ها | API |
|---|---|---|---|---|---|---|
| ۱ | اعلان‌های من | `InboxSection` | `#inbox` | نبود مجوز پشتیبانی | همه | `notify.inbox`، `markRead` |
| ۲ | فرزندان من | `ChildrenSection` | `#children` | `guardian.children.read` | و | `myChildren`، رضایت‌ها، `ChildPortal` |
| ۳ | درخواست اتصال به فرزند | `MyLinkRequestsSection` | — | نقش ولی | و | پرتال اولیا |
| ۴ | گفتگو با مدرسه و اولیا | `ConversationsSection` | `#conversations` | ولی، معلم یا `notifications.manage` | م، مد، مع، و | پرتال اولیا |
| ۵ | حضور و غیاب من | `MyAttendanceSection` | `#my-attendance` | نقش دانش‌آموز | د | حضور و غیاب |
| ۶ | گزارش رفتار نامناسب | `SafetyReportSection` | `#safety-report` | نبود مجوز پشتیبانی | همه | `safeguarding.file`، `mine` |
| ۷ | گزارش‌های حفاظت | `SafeguardingQueueSection` | `#safeguarding` | `safeguarding.manage` | م، مد (+مشاور) | `safeguarding.queue`، `decide`، `notes` |
| ۸ | یادداشت‌های مشاوره | `CounselingSection` | `#counseling` | `counseling.notes` | مشاور | `safeguarding.*` |
| ۹ | گزارش‌های مدیریتی | `ReportsSection` | — | `reports.read` | م، مد، ح | `reportOverview` |
| ۱۰ | مدارس | `SchoolsSection` | — | همیشه؛ افزودن با `tenant.schools.manage` | همه | `listSchools`، `createSchool` |
| ۱۱ | کلاس‌های من | `MyClassesSection` | — | معلم یا دانش‌آموز | مع، د | `academics.myClasses` |
| ۱۲ | برنامه هفتگی من | `MyTimetableSection` | — | معلم یا دانش‌آموز | مع، د | `planning.myTimetable` |
| ۱۳ | یادگیری من (پیوند) | کارت در `TenantWorkspace` | — | معلم یا دانش‌آموز | مع، د | — (پیوند به `/learn`) |
| ۱۴ | مناطق | `RegionsSection` | — | `tenant.regions.manage` یا وجود منطقه و `members.manage` | م، (مد) | `createRegion`، `setSchoolRegion` |
| ۱۵ | ساختار آموزشی | `AcademicsSection` (+`ClassesPanel`) | — | `academics.read` | م، مد، مع، ح | `academics.*` |
| ۱۶ | برنامه‌ریزی آموزشی | `PlanningSection` | — | `academics.read` | م، مد، مع، ح | `planning.*` |
| ۱۷ | محتوای آموزشی | `ContentSection` | — | `lms.content.manage` یا `author` | م، مد، مع | `lms.*` |
| ۱۸ | تکالیف و نمره‌ها | `AssignmentsSection` | — | `assessment.manage` یا `author` | م، مد، مع | `assessment.*` |
| ۱۹ | کلاس‌های زنده | `LiveSection` | — | `live.manage` یا `live.host` | م، مد، مع | `live.*` (ضبط با `recordingReadiness`) |
| ۲۰ | کلاس‌های زنده من | `MyLiveSection` | — | معلم یا دانش‌آموز | مع، د | `live.mine` |
| ۲۱ | بانک سؤال و آزمون | `ExamsSection` (+`ExamDetail`، `QuestionEditor`) | — | `assessment.*` | م، مد، مع | `exams.*` |
| ۲۲ | تکالیف من | `MyAssignmentsSection` | — | دانش‌آموز | د | `assessment.mine`، `submit` |
| ۲۳ | آزمون‌های من | `MyExamsSection` | — | دانش‌آموز | د | `exams.mine`، `start`، `save`، `finish` |
| ۲۴ | مسیر یادگیری من | `MyLearningSection` | `#my-learning` | دانش‌آموز | د | `learning.mine` |
| ۲۵ | معلم هوشمند | `AITutorSection` | `#ai-tutor` | معلم یا دانش‌آموز | مع، د | `ai.ask`، `askStream`، گفتگوها |
| ۲۶ | یادگیری تطبیقی کلاس‌ها | `LearningInsightsSection` | `#learning` | `learning.insights.read` یا معلم | م، مد، مع | `learning.*` |
| ۲۷ | دستیار هوشمند معلم | `AIAssistantSection` | `#ai-assistant` | `assessment.*` | م، مد، مع | `ai.createDraft`، `knowledge`، … |
| ۲۸ | تنظیمات هوش مصنوعی | `AIAdminSection` | `#ai-admin` | `ai.manage` | م | `ai.policy`، `usage`، `status` |
| ۲۹ | جابه‌جایی‌های تحصیلی | `TransfersSection` | `#transfers` | `students.transfer` | م، مد | `transfers.*` |
| ۳۰ | پاک‌سازی اطلاعات فردی | `PrivacySection` | `#privacy` | `data.erase` | م | `privacy.*` |
| ۳۱ | برند و ظاهر | `BrandingSection` | `#branding` | `branding.manage` | م، مد | `branding.*` |
| ۳۲ | اعضا | `MembersSection` (+`ProfilePanel`) | — | `tenant.members.read` | م، مد، ح | `listMembers`، `addMember`، `setMemberStatus` |
| ۳۳ | ورود گروهی از اکسل | `ImportsSection` | — | `members.manage` و وجود مدرسه | م، مد | `imports` |
| ۳۴ | حضور و غیاب | `AttendanceSection` | `#attendance` | `attendance.record` یا `manage` | م، مد، مع | حضور و غیاب |
| ۳۵ | پیام به کلاس‌ها و مدرسه | `BroadcastsSection` | `#broadcasts` | `notifications.send` یا `manage` | م، مد، مع | `notify.broadcasts` |
| ۳۶ | مدیریت اعلان‌ها | `NotificationAdminSection` | `#notification-admin` | `notifications.manage` | م، مد | `notify.templates`، `failed` |
| ۳۷ | اولیا و دانش‌آموزان | `GuardiansSection` | — | `tenant.guardians.manage` | م، مد | رابطه‌های ولی |
| ۳۸ | درخواست‌های اتصال اولیا | `LinkReviewSection` | `#link-requests` | `guardians.manage` و وجود مدرسه | م، مد | پرتال اولیا |
| ۳۹ | سابقه رضایت‌های اولیا | `ConsentHistorySection` | — | `tenant.consents.read` | م، مد، ح | `consentHistory` |
| ۴۰ | دسترسی موقت پشتیبانی | `SupportSection` | — | `tenant.support.grant` | م | `supportGrants` |
| ۴۱ | تنظیمات اعلان | `NotificationSettingsSection` | — | نبود مجوز پشتیبانی | همه | `notify.preferences`، push |

شمارش بخش‌ها با گزارش قبلی می‌خواند: مالک ۲۹، مدیر مدرسه ۲۶ (با منطقه)، معلم ۲۰، دانش‌آموز ۱۳، ولی ۷. حسابرس ۹ بخش می‌بیند.

`NotificationBell` در سربرگ فضای سازمان شمار خوانده‌نشده‌ها را از `notify.unreadCount` نشان می‌دهد. پیوند «اشتراک و صورت‌حساب» فقط با `tenant.billing.read` دیده می‌شود.

## ۶. وضعیت فعلی هر بخش اصلی

| حوزه | موبایل | RTL | حالت تیره | مشکلات بصری | مشکلات UX | Accessibility |
|---|---|---|---|---|---|---|
| ورود و بازیابی رمز | خوب | درست | درست | ساده و بی‌هویت؛ پس‌زمینه کرم و سبز قدیمی | — | axe بدون خطا |
| پیشخوان `/` | خوب | درست | درست | ستون‌های کارت ساده | پیوند فضاها در میان فرم حساب گم است | axe بدون خطا |
| مدیریت پلتفرم `/admin` | پس از اصلاح بیرون‌زدگی ندارد | درست | درست | فرم‌ها و جدول‌های پشت سر هم | نبود نمای کلی و ناوبری داخلی | axe بدون خطا |
| فضای سازمان | بسیار بلند (تا ۲۴٬۰۰۰ پیکسل) | درست | درست | همه بخش‌ها یک شکل؛ سلسله‌مراتب بصری ضعیف | نبود ناوبری پایدار؛ تنها راه پیمایش نوار «رفتن به بخش…»؛ هیچ نقش داشبورد ندارد | axe بدون خطا؛ هدف‌های لمسی کوچک‌تر از ۲۴ پیکسل در checkboxها (P3) |
| جدول‌ها | اسکرول افقی | درست | درست | سرستون کم‌رنگ، بدون hover | بدون مرتب‌سازی و فیلتر عمومی؛ صفحه‌بندی فقط در اعضا و بانک سؤال | `caption` دارند |
| فرم‌ها | تک‌ستونه | درست | درست | فاصله‌ها یکدست اما بی‌گروه‌بندی | پیام موفقیت درون بخش، بدون Toast | برچسب و `aria-describedby` درست |
| کلاس زنده | کار می‌کند | درست | درست | چیدمان پنل‌ها ساده | — | آزمون صفحه‌خوان انجام نشده |
| معلم هوشمند و دستیار | کار می‌کند | درست | درست | پیام‌ها حباب ندارند | وضعیت سرویس AI نمایش داده می‌شود | — |
| صفحه‌های عمومی | خوب | درست | درست | سبک جدا از برنامه | — | axe بدون خطا |

## ۷. سیستم طراحی فعلی

- **رنگ:** ۱۴ توکن در هر حالت (`bg`، `surface`، `surface-muted`، `border`، `text`، `text-muted`، `primary`، `primary-strong`، `on-primary`، `accent`، `success`، `danger`، `danger-bg`، `focus`). پالت فعلی کرم و سبز تیره است. رنگ هشدار (warning) و info ندارد. رنگ‌های حالت تیره دو بار در CSS تکرار شده‌اند (انتخاب صریح و پیروی از سیستم).
- **هم‌خوانی بسته توکن:** مقدار `accent` روشن در `globals.css` ‏(`#a84b25`) با بسته توکن (`#b4532a`) فرق دارد؛ آزمون `packages/design-tokens/test/tokens.test.ts` باید این را بگیرد و در فاز ۱ اجرا و بررسی می‌شود.
- **برند سازمان:** کلاس `.branded` رنگ اصلی را با رنگ سازمان یا مدرسه جایگزین می‌کند (`lib/branding.ts`). سیستم تازه باید این را حفظ کند.
- **گوشه:** ۶، ۱۰ و ۱۶ پیکسل. **سایه:** یکی. **حرکت:** فقط `--motion-fast: 120ms` و احترام به `prefers-reduced-motion`.
- **تایپوگرافی:** Vazirmatn Variable از `@fontsource-variable` (خودمیزبان)؛ مقیاس فقط در بسته توکن (۱۳، ۱۶، ۲۰، ۲۴) و در CSS پیاده نشده است.
- **فاصله‌ها:** در بسته توکن تعریف شده (۴ تا ۳۲) اما کامپوننت‌ها مستقیم از کلاس‌های Tailwind استفاده می‌کنند.
- **رنگ‌های سخت‌کد:** فقط در `BrandingSection` (پیش‌فرض رنگ برند)، `LivePanels` (رنگ قلم تخته) و `manifest.ts`. بقیه از توکن‌ها می‌آیند.
- **جهت:** کلاس‌های فیزیکی چپ و راست تقریباً به‌کار نرفته‌اند.

## ۸. تطبیق مأموریت با کد واقعی

| خواسته مأموریت | وضعیت در کد | تصمیم |
|---|---|---|
| داشبورد اختصاصی هر نقش | وجود ندارد؛ یک صفحه بلند | ساخت نمای «نمای کلی» برای هر نقش فقط از APIهای موجود |
| Sidebar با منوی نقش | وجود ندارد | منو از همین ۴۱ بخش و همان شرط‌های مجوز ساخته می‌شود |
| جست‌وجوی سراسری | API جست‌وجو ندارد | فقط جست‌وجو و پرش میان بخش‌های در دسترس (Command Palette)، بدون نتیجه ساختگی |
| Notification Center | API اعلان و شمار خوانده‌نشده هست | پنل اعلان در سربرگ با همین API |
| Tenant / School Context | `tenantAccess` و برند مدرسه هست | نام سازمان یا مدرسه در سربرگ و نوار کناری |
| نمودار | کتابخانه ندارد؛ داده گزارش شمارشی است | نمودار ساده SVG/CSS بدون وابستگی سنگین؛ فقط از داده واقعی |
| Audit Logs برای حسابرس | API ندارد | ساخته نمی‌شود؛ در محدودیت‌ها ثبت می‌شود |
| Gamification دانش‌آموز | منطق امتیاز و مدال ندارد | نمایش داده نمی‌شود؛ فقط پیشرفت واقعی از `learning.mine` |
| AI Tutor با مسیر یادگیری | `AITutorSection` و `MyLearningSection` هست | بازطراحی ظاهر با همان API |
| کلاس زنده | LiveKit، ضبط با رضایت و `recordingReadiness` | فقط ظاهر؛ منطق رضایت و ضبط دست نمی‌خورد |
| DatePicker | در PR #32 | تا ادغام آن، ورودی فعلی حفظ می‌شود |
| آیکون Lucide | نصب نیست | افزودن `lucide-react` (وابستگی تازه، import تکی برای tree-shaking) |
