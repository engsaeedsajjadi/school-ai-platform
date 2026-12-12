# ممیزی عملکردی (Functional Audit)

تاریخ: 2026-12-12 (UTC). کد: `integration/complete-platform-release` (PR #16).

## روش
برای هر قابلیت سه لایه بررسی شد: (۱) ماژول API و جدول‌های آن در migration با RLS، (۲) رابط کاربری وب یا اپ، (۳) آزمونی که **کل مسیر** را می‌رود. «مسیر کامل» یعنی یک spec در Playwright (`apps/web/e2e/*.spec.ts`) که در CI روی stack واقعی (API با نقش غیرمدیر و RLS، worker، PostgreSQL، Valkey، SeaweedFS، Mailpit، LiveKit و Ollama) از UI تا پایگاه داده و برگشت اجرا می‌شود؛ یا اگر UI ندارد، آزمون API روی PostgreSQL واقعی. وجود endpoint یا کامپوننت به‌تنهایی کافی شمرده نشد.

وضعیت‌ها: **VERIFIED** (مسیر کامل در این ممیزی یا CI همین کد اجرا و پاس شد)، **PARTIAL** (کد و آزمون هست ولی بخشی از مسیر به سرویس بیرونی نیاز دارد که اینجا در دسترس نبود)، **BLOCKED** (به حساب یا کلید مالک نیاز دارد)، **MISSING** (ساخته نشده).

شمار آزمون‌ها از خود فایل‌ها شمرده شده (`def test_`)؛ نتیجه اجرا در [FINAL_TEST_REPORT.md](FINAL_TEST_REPORT.md).

## Foundation و هویت
| قابلیت | API / داده | UI | آزمون مسیر | وضعیت |
|---|---|---|---|---|
| ورود، نشست، refresh با چرخش و تشخیص reuse | `identity` (`auth_sessions`، migration 0001، 0016، 0020) | `/login` | `test_auth.py` (23)، E2E `login-and-bootstrap` | VERIFIED |
| مدیریت کاربر و عضویت، نقش‌ها | `tenancy` | `/t/[id]` اعضا | `test_tenancy.py` (19)، `test_authz_matrix.py`، E2E `tenant-workspace` | VERIFIED |
| Tenant و مدرسه | `tenancy`، `platform` | `/admin`، `/t/[id]` | `test_phase_c.py` (31) | VERIFIED |
| ارتباط ولی و تأیید آن | `guardian_relations`، 0004 | بخش اولیا | `test_guardian_consent.py` (10)، E2E `guardians` | VERIFIED |
| MFA (TOTP، RFC 6238) | `identity/mfa.py`، `core/totp.py` | تنظیمات حساب | `test_phase_c.py` (بردارهای RFC)، `test_auth.py` | VERIFIED |
| ثبت رخداد (audit) | `audit` | گزارش‌ها | `test_migrations_and_audit.py` | VERIFIED |
| Row Level Security | همه جدول‌های مدرسه | — | `test_rls.py` (7) با نقش `NOBYPASSRLS` روی PostgreSQL واقعی | VERIFIED |
| بازیابی رمز فراموش‌شده / گم شدن TOTP | — | — | — | **MISSING** در نسخه پیش از ممیزی؛ اکنون دستور اپراتور `reset-credentials` (این ممیزی، `test_cli.py`). بازیابی خودکار با ایمیل همچنان MISSING |

## مدیریت مدرسه
| قابلیت | آزمون | وضعیت |
|---|---|---|
| سال تحصیلی، پایه، کلاس، درس، معلم، دانش‌آموز، ثبت‌نام، تخصیص معلم | `test_phase_3.py` (26)، E2E `academics` | VERIFIED |
| ورود از Excel (کار پس‌زمینه، رمز موقت یک‌بار) | `test_imports.py` (17)، E2E `imports` | VERIFIED |
| پروفایل دانش‌آموز و معلم، گزارش‌ها | `test_profiles.py`، `test_reports.py` | VERIFIED |

## برنامه‌ریزی آموزشی
| قابلیت | آزمون | وضعیت |
|---|---|---|
| برنامه هفتگی با تشخیص تداخل (exclusion constraint، btree_gist) | `test_planning.py` (18)، E2E `planning` | VERIFIED |
| تعطیلات، تقویم جلالی، برنامه من | همان | VERIFIED |

## LMS
| قابلیت | آزمون | وضعیت |
|---|---|---|
| محتوای آموزشی و ذخیره فایل (S3، لینک امضاشده) | `test_lms.py` (21) روی SeaweedFS واقعی، E2E `learning` | VERIFIED |
| تکلیف، ارسال نسخه‌دار، روبریک، نمره | `test_assignments.py` (15)، E2E `assignments` | VERIFIED |
| یادگیری آفلاین، همگام‌سازی و حل تعارض | `test_lms.py` (sync)، E2E `learning` (PWA) | VERIFIED برای وب؛ رفتار آفلاین روی گوشی واقعی آزموده نشده |

## آزمون
| قابلیت | آزمون | وضعیت |
|---|---|---|
| بانک سؤال با ۸ نوع (`single_choice`، `multi_choice`، `essay`، `fill_blank`، `true_false`، `matching`، `short_answer`، `image`) | `test_question_kinds.py`، `test_exams.py` | VERIFIED |
| ساخت دستی و تصادفی، زمان‌دار، autosave، تصحیح خودکار و دستی، تحلیل | `test_exams.py` (9)، E2E `exams` | VERIFIED |

## کلاس زنده
| قابلیت | آزمون | وضعیت |
|---|---|---|
| نشست، صدور token (TTL ۱۰ دقیقه، مجوز بر پایه نقش)، webhook امضاشده | `test_live.py` (27)، `test_live_unit.py` (14) | VERIFIED |
| حضور، چت، نظرسنجی، دست بالا، تخته، اتاق گروهی | `test_live.py`، E2E `live` با LiveKit واقعی در CI | VERIFIED در CI |
| ضبط با رضایت، Egress، حذف خودکار پس از مهلت | `test_live_livekit.py` (در CI با Egress واقعی) | VERIFIED در CI؛ اینجا SKIPPED (LiveKit محلی نبود) |
| LiveKit تولیدی (Cloud یا سرور خود) | — | BLOCKED (حساب مالک) |

## اعلان و پنل والدین
| قابلیت | آزمون | وضعیت |
|---|---|---|
| موتور اعلان، درون‌برنامه، ایمیل (Mailpit)، Web Push، تلاش دوباره و صرف‌نظر | `test_notifications.py` (18) | VERIFIED |
| SMS (Kavenegar) | قرارداد روی سرور محلی در تست | PARTIAL؛ ارسال واقعی BLOCKED |
| Push موبایل (FCM) | قرارداد روی سرور محلی در تست | PARTIAL؛ گوشی واقعی BLOCKED |
| داشبورد والد، پیشرفت، حضور، نمره، تکالیف فرزند | `test_parent_portal.py`، E2E `parent-portal`؛ و آزمون پویای این ممیزی (والد فقط فرزند خود: ۱۵ مسیر، فرزند دیگر 404) | VERIFIED |

## موتور AI
| قابلیت | آزمون | وضعیت |
|---|---|---|
| انتزاع provider، مسیریابی و fallback، سهمیه و ledger | `test_ai.py` (27) | VERIFIED |
| معلم هوشمند، دستیار معلم، RAG با منبع و دامنه دید کاربر (`lms._visible`) | `test_ai.py`، E2E `ai` با Ollama واقعی در CI | VERIFIED در CI؛ اینجا ۲ تست مدل SKIPPED |
| محافظت injection، جداسازی Tenant و context | `test_ai.py` | VERIFIED |
| Claude زنده | adapter با SDK رسمی | BLOCKED (کلید مالک) |

## یادگیری تطبیقی
| قابلیت | آزمون | وضعیت |
|---|---|---|
| تخمین تسلط، پروفایل، پیشنهاد، مرور فاصله‌دار (SM-2)، تحلیل، مداخله معلم | `test_adaptive.py` (11)، `test_adaptive_unit.py` (15)، E2E `adaptive` | VERIFIED |

## موبایل و دسکتاپ
| قابلیت | آزمون | وضعیت |
|---|---|---|
| Android، iOS (Expo)، دسکتاپ (Tauri) | `native.yml`: lint، type، ۲۵ تست Jest، bundle، APK، build شبیه‌ساز iOS، build دسکتاپ روی سه سیستم‌عامل | VERIFIED (build)؛ اینجا lint دسکتاپ به‌خاطر نبود GTK اجرا نشد |
| ذخیره امن (keystore)، refresh بومی | `test_native.py` (9) | VERIFIED در API |
| Push روی دستگاه، امضا و انتشار در فروشگاه | — | BLOCKED (حساب‌های مالک) |

## SaaS
| قابلیت | آزمون | وضعیت |
|---|---|---|
| پلن، اشتراک، فاکتور، محدودیت مصرف، Super Admin | `test_billing.py` (17)، E2E `billing` | VERIFIED |
| Stripe و زرین‌پال (امضا، تأیید سمت سرور، جلوگیری از پرداخت تکراری) | همان، روی سرور محلی | VERIFIED قرارداد؛ پرداخت زنده BLOCKED |
| صفحه تجاری (`/welcome`، `/pricing`، `/signup`، `/demo` …) | E2E `billing` (ثبت‌نام تا انتقال بانکی) | VERIFIED |

## شکاف‌های عملکردی باقی‌مانده
1. بازیابی خودکار رمز با ایمیل وجود ندارد (اکنون فقط دستور اپراتور).
2. حذف خودکار کامل داده یک مدرسه یا کاربر (حق حذف) وجود ندارد.
3. فاکتور رسمی (سامانه مؤدیان) و تبدیل ارز ساخته نشده.
4. استقرار بدون وقفه (چند میزبان) طراحی نشده.
