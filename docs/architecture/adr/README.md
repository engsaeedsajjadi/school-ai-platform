# Architecture Decision Records

قالب هر ADR: Context، Options، Decision، Consequences، Security impact، Migration plan، Date.
وضعیت‌ها: Proposed، Accepted، Superseded.

| # | عنوان | وضعیت |
|---|---|---|
| [0001](0001-monorepo-layout-and-tooling.md) | ساختار monorepo و ابزارها | Accepted |
| [0002](0002-core-api-modular-monolith.md) | Core API: FastAPI modular monolith با SQLAlchemy همگام | Accepted |
| [0003](0003-tenant-isolation-strategy.md) | جداسازی tenant و tenant context | Accepted |
| [0004](0004-authentication-and-sessions.md) | احراز هویت و session | Accepted |
| [0005](0005-same-origin-web-to-api.md) | ارتباط هم‌مبدأ وب و API، CSRF | Accepted |
| [0006](0006-valkey-instead-of-redis-server.md) | Valkey به‌جای Redis server | Accepted |
| [0007](0007-frontend-toolchain-versions.md) | نسخه TypeScript و ESLint | Accepted |
| [0008](0008-errors-logging-correlation.md) | error envelope، لاگ و correlation id | Accepted |
| [0009](0009-platform-operators-no-implicit-tenant-access.md) | اپراتور پلتفرم بدون دسترسی ضمنی به داده tenant | Accepted |
| [0010](0010-mfa-totp.md) | ورود دومرحله‌ای TOTP و رمزنگاری راز | Accepted |
| [0011](0011-time-bound-support-access.md) | دسترسی زمان‌دار پشتیبانی با اجازه tenant | Accepted |
| [0012](0012-background-jobs-postgres-queue.md) | کارهای پس‌زمینه با صف PostgreSQL | Accepted |
| [0013](0013-ui-kit-i18n-and-theming.md) | کیت رابط، دوزبانگی fa/en و حالت روشن/تیره | Accepted |
| [0014](0014-timetable-conflicts-in-the-database.md) | تداخل برنامه هفتگی در خود پایگاه داده رد می‌شود | Accepted |
| [0015](0015-object-storage-seaweedfs.md) | ذخیره فایل محتوا در object storage سازگار با S3 (SeaweedFS) | Accepted |
| [0016](0016-offline-sync.md) | یادگیری آفلاین، همگام‌سازی idempotent و حل تعارض | Accepted |
| [0017](0017-assessment-grades-and-submissions.md) | تکلیف، ارسال نسخه‌دار و نمره‌ای که همیشه یک انسان ثبت می‌کند | Accepted |
| [0018](0018-exams-attempts-and-results.md) | آزمون، پاسخ‌نامه با مهلت سروری، ذخیره نسخه‌دار پاسخ و نتیجه‌ای که معلم آزاد می‌کند | Accepted |
| [0019](0019-livekit-live-classroom.md) | کلاس زنده با LiveKit و جداسازی کنترل‌پلین از مدیا | Accepted |
| [0020](0020-notifications-and-parent-portal.md) | موتور اعلان یکپارچه، دفتر حضور و غیاب کلاس و پنل والدین | Accepted |
| [0021](0021-ai-education-engine.md) | موتور هوش مصنوعی آموزشی: gateway چند-provider، RAG در pgvector، پیش‌نویسی که فقط انسان می‌پذیرد | Accepted |
| [0022](0022-adaptive-learning.md) | یادگیری تطبیقی: مدل دانش شفاف روی واحدهای برنامه درسی، مرور SM-2 و پیشنهادی که معلم اصلاح می‌کند | Accepted |
| [0023](0023-native-clients.md) | اپ بومی: Expo برای موبایل و پوسته Tauri برای دسکتاپ روی API client و design tokens مشترک | Accepted |
| [0024](0024-saas-billing.md) | SaaS: پلن‌های قابل تنظیم، اشتراک، فاکتور، درگاه پرداخت پشت Adapter و پنل Super Admin | Accepted |
| [0025](0025-production-operations.md) | Production: Compose روی یک میزبان، کنترل پذیرش، Prometheus و Grafana، استقرار با پشتیبان و بازگشت دستی | Accepted |
