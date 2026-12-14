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
| ۷. آزمون نهایی | انجام شد، بدون E2E و تصویر | [testing-report.md](testing-report.md)، [final-report.md](final-report.md) |

وضعیت کلی: **PARTIAL**. کد هر هفت فاز انجام شده؛ E2E، تصویر و بررسی در مرورگر انجام نشده است ([final-report.md](final-report.md)).

آخرین بررسی‌ها: typecheck و lint بدون خطا (وب، موبایل، api-client، design-tokens)، آزمون واحد وب ۲۲۲ از ۲۲۲ (۳۵ فایل)، توکن‌ها ۶ از ۶، موبایل ۲۵ از ۲۵، api-client روی API زنده‌ی محلی ۴ از ۴، `next build` موفق. آزمون E2E (۴۶) و تصویر واقعی در این محیط اجرا نشده، چون مرورگری در دسترس نیست ([testing-report.md](testing-report.md)).
