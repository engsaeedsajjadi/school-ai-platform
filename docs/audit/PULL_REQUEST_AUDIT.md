# ممیزی Pull Requestها (Pull Request Audit)

تاریخ: 2026-12-12 (UTC). منبع: `GET /repos/{owner}/{repo}/pulls?state=all` (همه صفحه‌ها؛ ۱۶ PR شامل PR #16 همین ممیزی)، `pulls/{n}`، `pulls/{n}/reviews`، `commits/{sha}/check-runs` و خود diff هر شاخه. issue لینک‌شده‌ای وجود ندارد (مخزن issue ندارد).

## خلاصه
- PR #1 تا #8 **ادغام‌شده** در `main` با merge commit، به ترتیب پشته.
- PR #9 تا #15 **باز و پیش‌نویس**، روی هم چیده شده (base هر کدام شاخه فاز قبلی است). base در PR #9 هنوز `feat/phase-6b-exams` است، نه `main`.
- چون فاز 13 همه 7 تا 12 را دارد، PR #9 تا #15 با **PR #16** (`integration/complete-platform-release` → `main`) جایگزین می‌شوند. پس از ادغام #16، PRهای #9 تا #15 خودکار «merged» دیده نمی‌شوند ولی همه commitهایشان در `main` خواهد بود؛ بستن آنها با مالک است.
- بازبینی انسانی: PR #1 تا #4 بازبینی خودکار (Codex، همه `COMMENTED`) داشتند؛ PR #5 به بعد هیچ review ثبت‌شده‌ای ندارند. **هیچ PR تأیید (APPROVED) انسانی ندارد.** branch protection روی `main` فعال نیست (merge مستقیم PR #1 تا #8 بدون review ممکن بود).

## جدول PRها
| PR | عنوان (کوتاه) | head → base | وضعیت | commit | فایل | +/− | CI روی head | در main | تصمیم |
|---|---|---|---|---|---|---|---|---|---|
| #1 | Foundation | foundation → main | MERGED 2026-12-11 | 17 | 110 | +12907/−2 | سبز | بله | — |
| #2 | Identity & tenancy | phase-c → main | MERGED | 26 | 64 | +7883/−470 | سبز | بله | — |
| #3 | School mgmt 3a | phase-3 → main | MERGED | 22 | 44 | +9464/−731 | سبز | بله | — |
| #4 | School mgmt 3b | phase-3b → main | MERGED | 16 | 94 | +10644/−972 | سبز | بله | — |
| #5 | Academic planning | phase-4 → main | MERGED | 3 | 31 | +8327/−668 | سبز | بله | — |
| #6 | LMS & offline | phase-5 → main | MERGED | 4 | 58 | +15363/−3536 | سبز | بله | — |
| #7 | Assignments 6a | phase-6a → main | MERGED | 4 | 42 | +16805/−5390 | سبز | بله | — |
| #8 | Question bank & exams 6b | phase-6b → main | MERGED 2026-12-12 | 4 | 38 | +20419/−5025 | سبز | بله | — |
| #9 | Live classroom | phase-7 → phase-6b | OPEN، draft | 13 | 49 | +24058/−5986 | ۴/۴ سبز (`cf7c7c3`) | خیر | جایگزین با #16 |
| #10 | Notifications & parent portal | phase-8 → phase-7 | OPEN، draft | 10 | 63 | +21353/−3220 | ۴/۴ سبز | خیر | جایگزین با #16 |
| #11 | AI engine | phase-9 → phase-8 | OPEN، draft | 13 | 46 | +13371/−2496 | ۴/۴ سبز | خیر | جایگزین با #16 |
| #12 | Adaptive learning | phase-10 → phase-9 | OPEN، draft | 4 | 49 | +14843/−5446 | ۴/۴ سبز | خیر | جایگزین با #16 |
| #13 | Mobile & desktop | phase-11 → phase-10 | OPEN، draft | 13 | 151 | +58280/−509 | ۹ سبز، E2E «in_progress» مانده (اجرای لغوشده) | خیر | جایگزین با #16 |
| #14 | SaaS & billing | phase-12 → phase-11 | OPEN، draft | 14 | 76 | +28860/−6840 | ۱۰/۱۰ سبز | خیر | جایگزین با #16 |
| #15 | Production hardening | phase-13 → phase-12 | OPEN، draft | 37 | 113 | +6524/−154 | روی `ae94f18`: job `production` **شکست**؛ روی `32817da`: ۱۱/۱۱ سبز | خیر | ادغام‌شده در #16 |
| #16 | Release integration | integration → main | OPEN، draft (همین ممیزی) | — | — | — | [FINAL_TEST_REPORT](FINAL_TEST_REPORT.md) | — | برای بازبینی مالک |

«+/−» نسبت به base خود PR است، پس برای PRهای پشته‌ای بزرگ‌تر از کار خود فاز به نظر می‌رسد وقتی base عقب‌تر بوده است.

## پرسش‌های هر PR
| پرسش | پاسخ برای #9 تا #15 |
|---|---|
| در main هست؟ | خیر. پس از #16 بله. |
| پیاده‌سازی کامل است؟ | برای کد و تست مخزن بله (ممیزی عملکردی: [FUNCTIONAL_AUDIT.md](FUNCTIONAL_AUDIT.md)). هر جا حساب بیرونی لازم است (LiveKit تولیدی، SMS، FCM/APNs، Claude، Stripe/زرین‌پال زنده، امضای فروشگاه) **BLOCKED** است و در خود PR هم گفته شده. |
| تست‌ها واقعی‌اند؟ | بله: pytest روی PostgreSQL واقعی با نقش غیرمدیر (RLS فعال)، Valkey، SeaweedFS، Mailpit، و در CI LiveKit و Egress و مدل باز Ollama واقعی؛ E2E با Playwright روی stack واقعی. mock فقط در تست‌های unit مشخص. هیچ تستی skip دائمی یا حذف نشده است. |
| وابسته به PR ادغام‌نشده؟ | هر PR به PR قبلی پشته وابسته است؛ #16 این زنجیره را یک‌جا حل می‌کند. |
| regression؟ | pytest کامل و E2E هر فاز تست‌های فازهای قبل را هم اجرا می‌کند؛ در این ممیزی هم کل مجموعه روی کد یکپارچه اجرا شد. |
| ضعف امنیتی؟ | یک یافته Medium (نبود سقف حجم بدنه درخواست، از فاز 0 به بعد) پیدا و در #16 رفع شد. جزئیات: [SECURITY_AUDIT.md](SECURITY_AUDIT.md). |
| base درست؟ | برای ادغام مستقیم خیر (#9 روی شاخه ادغام‌شده 6b است)؛ #16 درست به `main` می‌رود. |
| تصمیم | merge از طریق #16؛ #9 تا #15 نگه داشته شوند تا مالک پس از ادغام #16 ببندد. |

## نظرهای بازبینی
PR #1 تا #4 به ترتیب 27، 19، 7 و 8 review خودکار از نوع `COMMENTED` و 34، 24، 8 و 10 نظر روی خط کد دارند؛ مطابق یادداشت پروژه، اصلاح‌ها در پایین‌ترین PR اعمال و به بالا merge شدند. #5 تا #15 هیچ نظری ندارند (بازبین خودکار به سقف مصرف رسیده بود).

## توصیه
1. پیش از ادغام #16 یک بازبینی انسانی، و فعال کردن branch protection روی `main` با الزام CI سبز.
2. پس از ادغام #16، بستن #9 تا #15 با اشاره به #16 (شاخه‌ها حذف نشوند تا مالک تصمیم بگیرد).
