# محافظت از شاخه `main` (SEC-04)

**وضعیت در 2026-12-12:** `main` محافظت نمی‌شود. `GET /repos/.../branches/main/protection` پاسخ `Branch not protected` می‌دهد و مخزن هیچ ruleset ندارد. تنظیمات GitHub فقط با اجازه مالک تغییر می‌کند. این سند و فایل‌هایش همه چیز را برای اعمال آماده می‌کنند، ولی خودشان چیزی را تغییر نمی‌دهند.

## چه چیزی اعمال می‌شود

قواعد در [`.github/rulesets/main.json`](../../.github/rulesets/main.json) آمده‌اند. این فایل یک ruleset مخزن GitHub برای شاخه پیش‌فرض است.

| قاعده | اثر |
|---|---|
| `deletion` | شاخه `main` حذف نمی‌شود. |
| `non_fast_forward` | force-push و بازنویسی تاریخچه روی `main` ممنوع است. |
| `pull_request` | هر تغییر فقط از راه PR وارد می‌شود. گفتگوهای بازبینی باید بسته شوند. با push جدید، تأییدهای قبلی باطل می‌شوند. روش ادغام merge یا squash است. |
| `required_status_checks` (strict) | پنج job در CI باید روی آخرین commit شاخه، که با `main` به‌روز است، سبز باشند: API، Web، E2E، Supply chain و Production. |
| bypass | فقط نقش admin مخزن، و فقط از راه PR (`bypass_mode: pull_request`)، برای وضعیت اضطراری. push مستقیم برای admin هم بسته است. |

**تعداد تأیید لازم صفر است.** مخزن یک مالک دارد و GitHub به نویسنده PR اجازه تأیید PR خودش را نمی‌دهد. با یک تأیید اجباری، هیچ PRی ادغام نمی‌شد. وقتی بازبین دوم اضافه شد، `required_approving_review_count` را به `1` تغییر دهید.

**jobهای Native در فهرست اجباری نیستند.** Mobile، Android، iOS و Desktop فقط وقتی اجرا می‌شوند که `apps/mobile` یا `apps/desktop` تغییر کند. check اجباری‌ای که اجرا نشود، PR را برای همیشه منتظر نگه می‌دارد.

## اعمال (فقط مالک)

```bash
scripts/branch-protection.sh check            # بدون شبکه؛ CI هم در job Supply chain آن را اجرا می‌کند
scripts/branch-protection.sh status           # فقط خواندن: وضعیت فعلی روی GitHub
CONFIRM=main scripts/branch-protection.sh apply   # ساخت یا به‌روزرسانی ruleset؛ token با دسترسی admin
```

راه دیگر از رابط وب: Settings ← Rules ← Rulesets ← New ruleset ← Import a ruleset، و انتخاب فایل `main.json`.

بعد از اعمال، `status` باید سطر `Protect main	active` را نشان دهد. یک push مستقیم آزمایشی به `main` هم باید رد شود.

## نگهداری

اگر نام یک job در `ci.yml` عوض شود، check اجباری با نام قبلی دیگر هرگز گزارش نمی‌شود و همه PRها گیر می‌کنند. `scripts/branch-protection.sh check` در CI همین را می‌گیرد: اگر نامی در ruleset با jobهای `ci.yml` نخواند، job Supply chain شکست می‌خورد. پس از تغییر نام، `main.json` را به‌روز کنید و دوباره `apply` کنید.
