# سیستم طراحی (Phase 1)

این سند منبع سیستم طراحی Premium Enterprise است. مقدار رنگ‌ها در دو جا یکسان نگه داشته می‌شوند و تست، اختلاف را رد می‌کند:

- `apps/web/app/globals.css`: متغیرهای CSS (منبع وب)
- `packages/design-tokens/src/index.ts`: همان مقادیر برای موبایل و دسکتاپ

`packages/design-tokens/test/tokens.test.ts` بررسی می‌کند که:
- هر `--color-*` در هر دو پوسته‌ی روشن و تیره با توکن برابر باشد.
- بلوک تیره‌ی «پیروی از سیستم» با بلوک تیره‌ی انتخابی یکی باشد.
- کنتراست WCAG AA برای همه‌ی جفت‌هایی که متن دارند برقرار باشد. حداقل ۴٫۵ برای متن، و ۳ برای حاشیه‌ی کنترل و حلقه‌ی فوکوس.

## رنگ‌ها

پالت پیشنهادی بریف حفظ شد. هرجا رنگ پیشنهادی برای متن کنتراست کافی نداشت، تیره‌تر (روشن) یا روشن‌تر (تیره) شد. رنگ پیشنهادی برای سطح‌های تزئینی همچنان قابل استفاده است.

| توکن | روشن | تیره | کاربرد |
|---|---|---|---|
| `bg` | `#f8fafc` | `#0b1220` | زمینه‌ی صفحه |
| `surface` | `#ffffff` | `#111c2e` | کارت و پنل |
| `surface-muted` | `#f1f5f9` | `#17243a` | سرستون جدول، ناحیه‌ی آرام |
| `surface-elevated` | `#ffffff` | `#1c2b45` | منوی بازشو، Toast |
| `border` | `#e2e8f0` | `#263449` | جداکننده |
| `border-strong` | `#74839a` | `#6b7f9e` | حاشیه‌ی کنترل‌ها (≥۳:۱) |
| `text` / `text-muted` | `#0f172a` / `#475569` | `#e2e8f0` / `#9aa8bd` | متن |
| `primary` | `#4f46e5` (Indigo) | `#818cf8` | دکمه‌ی اصلی، پیوند، حالت فعال |
| `primary-strong` | `#4338ca` | `#a5b4fc` | hover |
| `primary-soft` | `#eef2ff` | `#1e2250` | زمینه‌ی انتخاب‌شده |
| `brand` | `#172554` (Navy) | `#c7d2fe` | نشان و عنوان‌های برند |
| `accent` | `#0f766e` (Teal) | `#2dd4bf` | تأکید ثانویه |
| `success` / `-bg` | `#15803d` / `#f0fdf4` | `#4ade80` / `#0f2a1c` | |
| `warning` / `-bg` | `#b45309` / `#fffbeb` | `#fbbf24` / `#2d2208` | Amber |
| `danger` / `-bg` / `on-danger` | `#b91c1c` / `#fef2f2` / `#fff` | `#f87171` / `#3a1517` / `#0b1220` | |
| `info` / `-bg` | `#1d4ed8` / `#eff6ff` | `#60a5fa` / `#10223f` | Blue |
| `focus` | `#2563eb` | `#93c5fd` | حلقه‌ی فوکوس ۳px |
| `sidebar*` | Navy `#172554` | `#0e1830` | نوار کناری |
| `overlay` | `#0f172a99` | `#000000b3` | پس‌زمینه‌ی Modal و Drawer |

چند تفاوت با بریف که به‌خاطر کنتراست لازم بود:
- Success: `#16A34A` روی سفید ۳٫۳ است و برای متن رد می‌شود؛ از `#15803d` استفاده شد.
- Warning: `#D97706` با ۳٫۲ رد می‌شود؛ از `#b45309` استفاده شد.
- Teal: `#0D9488` با ۳٫۷ رد می‌شود؛ از `#0f766e` استفاده شد.
- Secondary Blue: `#3B82F6` با ۳٫۷ رد می‌شود؛ برای متن info از `#1d4ed8` استفاده شد.

**برندینگ مستأجر:** کلاس `.branded`، رنگ‌های `primary`، `primary-strong` و `on-primary` را با رنگ خودِ مدرسه جایگزین می‌کند (منطق `lib/branding.ts` بدون تغییر). رنگ `primary-soft` هم با `color-mix` از همان رنگ برند ساخته می‌شود.

**ناسازگاری قبلی برطرف شد:** تست توکن روی شاخه‌ی پایه شکست می‌خورد، چون رنگ accent در CSS (`#a84b25`) با رنگ توکن (`#b4532a`) فرق داشت. الان هر دو یکی‌اند و تست سبز است.

## تایپوگرافی

فونت: Vazirmatn Variable (بسته‌ی موجود `@fontsource-variable/vazirmatn`). مقیاس‌ها در `@theme` تعریف شده‌اند و کلاس Tailwind دارند:

| کلاس | اندازه | ارتفاع خط | وزن |
|---|---|---|---|
| `text-display` | 36px | 1.25 | 800 |
| `text-h1` | 28px | 1.3 | 750 |
| `text-h2` | 22px | 1.4 | 700 |
| `text-h3` | 18px | 1.5 | 650 |
| `text-h4` | 16px | 1.55 | 650 |
| `text-body-lg` | 17px | 1.8 | |
| `text-body` | 15px | 1.75 | |
| `text-body-sm` | 14px | 1.7 | |
| `text-caption` | 13px | 1.6 | |
| `text-label` | 14px | 1.5 | 600 |
| `.numeric` | | | ارقام هم‌عرض (tabular) |

متن فارسی ارتفاع خط بیشتری می‌خواهد، پس متن بدنه ۱٫۷ تا ۱٫۸ است.

کلاس `.ltr-code` شناسه‌ها، کدها و نشانی‌ها را چپ‌به‌راست و با ارقام لاتین نگه می‌دارد. این‌ها نباید فارسی شوند.

## فاصله، گوشه، سایه، حرکت

- **فاصله:** مقیاس ۴px در Tailwind، یعنی ۴، ۸، ۱۲، ۱۶، ۲۰، ۲۴ و ۳۲. کارت‌ها روی موبایل ۱۶ و روی دسکتاپ ۲۰ padding دارند.
- **گوشه:** `--radius-sm` ۶، `-md` ۱۰، `-lg` ۱۶ و `-xl` ۲۰ (Modal).
- **سایه:** `xs`، `card`، `md` و `lg`. در حالت تیره سایه پررنگ‌تر است و یک خط نوری ۳٪ دارد.
- **حرکت:**
  - مدت‌ها: `--motion-fast` ۱۲۰ms، `-base` ۲۰۰ms، `-slow` ۳۲۰ms.
  - Easing: `--ease-standard` و `--ease-emphasized`.
  - انیمیشن‌ها: `animate-fade-in`، `animate-rise-in` و `animate-drawer-in`. Drawer از سمت شروع خواندن باز می‌شود، یعنی راست در فارسی و چپ در انگلیسی.
  - هیچ انیمیشنی تکرار نمی‌شود جز skeleton.
  - با `prefers-reduced-motion` همه‌ی حرکت‌ها صفر می‌شوند.
- **اندازه‌ی پوسته:** `--sidebar-width` ۱۷rem، `--sidebar-width-collapsed` ۴٫۵rem، `--header-height` ۴rem.

## آیکون

از `lucide-react` با نسخه‌ی پین‌شده‌ی `1.91.0` استفاده می‌شود. هر آیکون جدا import می‌شود و tree-shake می‌شود.
- آیکون کنار متن، `aria-hidden` دارد.
- دکمه‌ی فقط‌آیکون (`IconButton`) بدون `label` ساخته نمی‌شود. همین label هم نام دسترس‌پذیر است و هم tooltip.

## کامپوننت‌ها

**`components/ui.tsx`** (کامپوننت‌های پایه، API قبلی بدون تغییر و فقط با گزینه‌های افزوده):
- `Card`: افزوده‌ها `description` و `icon`. هنوز `<section aria-label>` است، پس همه‌ی تست‌های E2E که بخش را با نامش پیدا می‌کنند کار می‌کنند.
- `Button`: variantهای primary، secondary، ghost، danger و subtle، اندازه‌های sm، md و lg، و `icon`. حالت busy یک spinner نشان می‌دهد. همه‌ی اندازه‌ها حداقل ۴۴px ارتفاع دارند.
- `Field`، `Select`: افزوده‌ی `hint` برای Select، و پیام خطا با آیکون.
- `Alert`: لحن‌های danger، success، warning و info، به‌علاوه‌ی `title`. فقط danger نقش `alert` دارد.
- `Badge`: لحن‌های neutral، primary، success، warning، danger و info، به‌علاوه‌ی `dot`.
- `buttonClass()` برای پیوندهایی که شبیه دکمه‌اند، و `controlClass` برای کنترل‌های سفارشی.

**`components/ds/`** (کامپوننت‌های تازه؛ از `@/components/ds` import می‌شوند):

| فایل | کامپوننت‌ها |
|---|---|
| `controls.tsx` | IconButton، Textarea، Check (checkbox/radio)، Switch (`role="switch"` روی checkbox واقعی)، SearchInput |
| `overlay.tsx` | Modal و Drawer روی `<dialog>` بومی (focus trap، Escape، inert و بازگشت فوکوس)، Popover (Dropdown)، Tooltip |
| `navigation.tsx` | Tabs (الگوی ARIA با کلید جهت‌دار وابسته به RTL، Home/End)، Accordion (`<details>`)، Pagination |
| `data.tsx` | StatCard (فقط عدد واقعی؛ روند ساختگی ندارد)، Avatar، DescriptionList، LinkCard |
| `feedback.tsx` | EmptyState، ErrorState (با تلاش دوباره)، Skeleton، Progress (`role="progressbar"`) |
| `layout.tsx` | PageHeader، Breadcrumb، Grid، FilterBar |
| `toast.tsx` | ToastProvider و useToast (پیام کوتاه بدون جابه‌جایی فوکوس؛ خطای فرم همچنان Alert است) |

کامپوننت‌های اشتراکی موجود هم بازطراحی شدند و رفتارشان تغییری نکرد:
- `tenant/shared.tsx`:
  - `Loading`: متن «در حال بارگذاری…» و «موردی ثبت نشده است.» حفظ شد، چون تست‌ها و ابزار ممیزی به آن‌ها تکیه دارند. حالا spinner و skeleton هم دارد.
  - `Table`: سرستون رنگی، حاشیه‌ی گرد، hover سطر و padding بیشتر. caption همچنان sr-only است.

کامپوننت‌هایی که برای فاز ۲ تا ۴ مانده‌اند: CommandPalette، NotificationPanel، UserMenu (پوسته)، DataTable با مرتب‌سازی، ChartContainer (نمودار SVG سبک از داده‌ی واقعی) و FileUploader. DatePicker و TimePicker موجود (تقویم جلالی در PR #32) دست نخوردند، چون منطق تاریخ بدون بررسی Backend تغییر نمی‌کند.

## تست‌ها

- `tests/design-system.test.tsx` (۸ تست):
  - نام دسترس‌پذیر و نقش‌ها
  - کیبورد Tabs و Pagination
  - Switch، Check، SearchInput
  - axe بدون هیچ violation برای هر گروه
- `packages/design-tokens`: ۶ تست، شامل بررسی‌های کنتراست تازه.

## پوسته برنامه

| جزء | فایل | نکته |
|---|---|---|
| قاب | `components/AppShell.tsx` | API بیرونی همان `children(user)`؛ پیوند «رفتن به محتوای اصلی»، `#content`؛ در حالت تغییر اجباری رمز، ناوبری پنهان است |
| زمینه صفحه | `components/shell/context.tsx` | `usePageChrome` و `ShellBreadcrumb`؛ هر صفحه فقط یک تنظیم‌کننده، با مقدار memo‌شده |
| نوار کناری | `components/shell/Sidebar.tsx` | باز و جمع (در `localStorage`)، گروه‌ها با `role="group"`، `aria-current`، بخش فعال با IntersectionObserver؛ در موبایل همان ناوبری در Drawer |
| سربرگ | `components/shell/Header.tsx` | مسیر صفحه از md به بالا، در موبایل نام صفحه و پیوند بازگشت؛ دکمه جست‌وجو، زنگ اعلان، زبان و حالت نمایش، نام کاربر، «خروج» |
| جست‌وجوی سریع | `components/shell/CommandPalette.tsx` | Ctrl+K یا ⌘K؛ فقط صفحه‌ها و بخش‌هایی که کاربر اجازه دارد؛ یکسان‌سازی «ي/ی»، «ك/ک»، نیم‌فاصله و رقم‌ها؛ API جست‌وجوی سراسری وجود ندارد و ساختگی ساخته نشده |
| فهرست بخش‌ها | `components/tenant/SectionIndex.tsx` | زیر lg، چسبیده زیر سربرگ؛ بخش‌های درون گروه‌ها را هم پیدا می‌کند و بخش تودرتو را نه |

آزمون: `tests/shell.test.tsx` (ناوبری سراسری بدون پیوند غیرمجاز، تطبیق فارسی، نام گروه‌ها و axe، فهرست بخش‌ها درون گروه‌ها، قاب بدون حلقه به‌روزرسانی، Ctrl+K، حالت تغییر اجباری رمز، مسیر صفحه و بازگشت).

## الگوهای فاز ۴ و ۵

| الگو | جا | کاربرد |
|---|---|---|
| `link` | `globals.css` (`@utility`) | پیوند و دکمه متنی داخل متن و جدول: رنگ اصلی، همیشه زیرخط‌دار تا فقط به رنگ وابسته نباشد. جای `text-accent underline` نشسته است. |
| `scroll-shadow` | `globals.css`، در `ScrollX` | سایه نرم لبه جدولی که به پهلو اسکرول می‌شود؛ در RTL و LTR یکسان کار می‌کند. |
| `tabular-nums` | `Table` در `shared.tsx` | اعداد جدول‌ها هم‌عرض و زیر هم. |
| `typing-caret` | `globals.css` | نشانگر چشمک‌زن پاسخ هم‌زمان معلم هوشمند؛ با کاهش حرکت می‌ایستد. |
| `AIServiceStatus` | `components/tenant/AIServiceStatus.tsx` | وضعیت سرویس هوش مصنوعی فقط از `/ai/status`: در دسترس بودن، پاسخ هم‌زمان، و برای معلم شمار مدل‌های فعال و بیرونی بودن سرویس. |
| `SchoolStudentsChart` | `ReportsSection.tsx` | نمودار میله‌ای دانش‌آموزان هر مدرسه از همان گزارش؛ جدول زیرش نمای جدولی نمودار است. فقط با دو مدرسه یا بیشتر. |

رنگ میله نمودار (`#4f46e5` روشن، `#818cf8` تیره) با اسکریپت اعتبارسنجی پالت بررسی شد و همه بررسی‌ها را گذراند.
