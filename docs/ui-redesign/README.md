# بازطراحی Premium رابط کاربری

شاخه: `ui/premium-enterprise-redesign` (از `qa/full-ui-audit-and-fixes`، `e80b6f8`).

| فاز | وضعیت | سند |
|---|---|---|
| ۰. شناسایی | انجام شد | [ui-inventory.md](ui-inventory.md)، [implementation-plan.md](implementation-plan.md) |
| ۱. پایه طراحی | انجام شد | [design-system.md](design-system.md) |
| ۲. پوسته برنامه | انجام شد (بدون E2E) | [implementation-plan.md](implementation-plan.md#فاز-۲-پوسته-برنامه)، [design-system.md](design-system.md#پوسته-برنامه) |
| ۳. داشبورد نقش‌ها | انجام شد (بدون E2E) | [role-experience-matrix.md](role-experience-matrix.md) |
| ۴. صفحه‌های اصلی | انجام شد (بدون E2E) | [implementation-plan.md](implementation-plan.md#فاز-۴-صفحه‌های-اصلی) |
| ۵. تجربه پیشرفته | انجام شد (بدون E2E) | [implementation-plan.md](implementation-plan.md#فاز-۵-تجربه-پیشرفته)، [design-system.md](design-system.md#الگوهای-فاز-۴-و-۵) |
| ۶. واکنش‌گرایی، دسترس‌پذیری و کارایی | انجام شد، بدون بررسی در مرورگر | [accessibility-report.md](accessibility-report.md)، [performance-report.md](performance-report.md) |
| ۷. آزمون نهایی | شروع نشده | testing-report.md، final-report.md |

وضعیت کلی: **NOT READY**. فازهای ۰ تا ۶ انجام شده است.

آخرین بررسی‌ها: typecheck و lint بدون خطا، آزمون واحد وب ۲۲۲ از ۲۲۲ (۳۵ فایل)، آزمون توکن‌ها ۶ از ۶ (با دو جفت تضاد رنگ تازه)، `next build` موفق. آزمون E2E و تصویر واقعی در این محیط اجرا نشده، چون مرورگری در دسترس نیست (جزئیات در نقشه اجرا).
