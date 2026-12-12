# فهرست شاخه‌های Git (Git Branch Inventory)

تاریخ: 2026-12-12 (UTC). منبع: `git clone` کامل مخزن، `git fetch origin` و GitHub REST API. هیچ عددی از توضیح PRها برداشته نشده؛ همه از خود گراف commit به دست آمده است.

## خلاصه
- **۱۶ شاخه remote** (۱۵ شاخه فاز + `main`) و **۰ tag**. شاخه دیگری وجود ندارد (`git branch -r`).
- `main` @ `591a2d8` (merge PR #8). شاخه‌های فاز 0 تا 6b همگی **جد `main`** هستند (`git merge-base --is-ancestor`).
- شاخه‌های فاز 7 تا 12 همگی **جد `feat/phase-13-production-hardening`** هستند. پس فاز 13 کل کار 7 تا 13 را دارد.
- نقطه جدا شدن فاز 7 تا 13 از `main`: `5d171fb` (head فاز 6b). تنها commit در `main` که در فاز 13 نیست، خود merge commit `591a2d8` است که هیچ تغییر فایلی ندارد (`git diff 5d171fb 591a2d8` خالی).
- هیچ شاخه‌ای کار یکتایی بیرون از `main ∪ phase-13` ندارد. هیچ شاخه‌ای فایل حذف یا rename نکرده است.
- شاخه یکپارچه‌سازی: `integration/complete-platform-release` = `main` + merge (`--no-ff`) فاز 13 + اصلاحات ممیزی. PR #16.

## جدول شاخه‌ها
«پایه» برای هر فاز، merge-base با شاخه فاز قبلی است؛ تعداد commit فقط commitهای غیر merge خود همان فاز است. «پشت/جلو» نسبت به `main`. فایل‌ها: افزوده/تغییر/حذف/rename نسبت به پایه.

| شاخه | HEAD | پایه | commit | پشت/جلو main | فایل A/M/D/R | تست جدید | Migration | در main | در phase-13 | وضعیت |
|---|---|---|---|---|---|---|---|---|---|---|
| `feat/foundation-health-auth-tenant` | `71f7948` | ریشه | 21 | 87/0 | 113/1/0/0 | 15 | 0001 | بله | بله | ALREADY_INTEGRATED |
| `feat/phase-c-identity-tenancy` | `6f122d3` | `71f7948` | 15 | 61/0 | 21/43/0/0 | 5 | 0002 | بله | بله | ALREADY_INTEGRATED |
| `feat/phase-3-school-management` | `9392cc4` | `6f122d3` | 10 | 39/0 | 15/29/0/0 | 4 | 0003 | بله | بله | ALREADY_INTEGRATED |
| `feat/phase-3b-school-management` | `22bd911` | `9392cc4` | 12 | 23/0 | 45/49/0/0 | 12 | 0004–0007 | بله | بله | ALREADY_INTEGRATED |
| `feat/phase-4-academic-planning` | `367b989` | `22bd911` | 3 | 20/0 | 11/20/0/0 | 3 | 0008 | بله | بله | ALREADY_INTEGRATED |
| `feat/phase-5-lms-offline` | `a969cd1` | `367b989` | 4 | 16/0 | 24/34/0/0 | 4 | 0009 | بله | بله | ALREADY_INTEGRATED |
| `feat/phase-6a-assignments` | `f09aef2` | `a969cd1` | 4 | 12/0 | 18/24/0/0 | 3 | 0010 | بله | بله | ALREADY_INTEGRATED |
| `feat/phase-6b-exams` | `5d171fb` | `f09aef2` | 4 | 1/0 | 19/19/0/0 | 4 | 0011 | بله | بله | ALREADY_INTEGRATED |
| `feat/phase-7-live-classroom` | `cf7c7c3` | `5d171fb` | 13 | 1/13 | 24/25/0/0 | 5 | 0012 | خیر | بله | SUPERSEDED (در phase-13) |
| `feat/phase-8-notifications-parent-portal` | `d589ca8` | `cf7c7c3` | 10 | 1/23 | 34/29/0/0 | 6 | 0013 | خیر | بله | SUPERSEDED (در phase-13) |
| `feat/phase-9-ai-engine` | `d7bf8af` | `d589ca8` | 13 | 1/36 | 23/23/0/0 | 4 | 0014 | خیر | بله | SUPERSEDED (در phase-13) |
| `feat/phase-10-adaptive-learning` | `bec16ba` | `d7bf8af` | 4 | 1/40 | 14/35/0/0 | 4 | 0015 | خیر | بله | SUPERSEDED (در phase-13) |
| `feat/phase-11-mobile-desktop` | `334aa3a` | `bec16ba` | 13 | 1/53 | 123/28/0/0 | 10 | 0016 | خیر | بله | SUPERSEDED (در phase-13) |
| `feat/phase-12-saas-commercialization` | `019fe10` | `334aa3a` | 13 (+1 merge) | 1/67 | 42/34/0/0 | 4 | 0017 | خیر | بله | SUPERSEDED (در phase-13) |
| `feat/phase-13-production-hardening` | `32817da` | `019fe10` | 37 | 1/104 | 47/66/0/0 | 8 | 0018–0020 | خیر | — | REQUIRED_FOR_INTEGRATION (ادغام شد) |
| `main` | `591a2d8` | — | — | 0/0 | — | — | 0001–0011 | — | — | پایه |

«SUPERSEDED» یعنی همه commitهای شاخه، با همان SHA، در فاز 13 هست و ادغام جداگانه آن کاری اضافه نمی‌کند. هیچ شاخه‌ای `DUPLICATE`، `INCOMPLETE`، `BLOCKED` یا خطرناک تشخیص داده نشد. همه شاخه‌های ALREADY_INTEGRATED و SUPERSEDED پس از ادغام PR #16 **SAFE_TO_ARCHIVE_AFTER_APPROVAL** هستند؛ هیچ شاخه‌ای حذف یا بایگانی نشده است.

**هشدار هم‌زمانی:** شاخه فاز 13 در حین این ممیزی دو commit تازه گرفت (`876fe4a`، `32817da`، اصلاح job `production` در CI). هر دو در شاخه یکپارچه‌سازی merge شدند. اگر پیش از ادغام #16 commit دیگری روی فاز 13 بیاید، باید دوباره merge شود.

## آنچه هر فاز افزود
| فاز | مسیر API (کل پس از فاز / عملیات) | صفحه وب | وابستگی‌ها | CI/استقرار |
|---|---|---|---|---|
| 0–1 Foundation | 9 / 10 | 2 | pyproject، uv.lock، package.json، pnpm-lock | ci.yml، Dockerfileهای API و وب، Caddyfile، docker-compose.yml |
| 2 Identity/Tenancy | 21 / 26 | 3 | pyproject، uv.lock | ci.yml، compose |
| 3a School mgmt | 36 / 50 | 3 | pyproject | — |
| 3b | 50 / 67 | 3 | pyproject، uv.lock | ci.yml، compose |
| 4 Academic planning | 65 / 91 | 3 | — | — |
| 5 LMS/offline | 80 / 113 | 4 | pyproject، uv.lock، web package.json | ci.yml (SeaweedFS)، compose |
| 6a Assignments | 98 / 137 | 4 | — | compose |
| 6b Exams | 124 / 173 | 4 | — | compose |
| 7 Live classroom | 157 / 217 | 5 | `livekit-api==2.0.1` (runtime)، `livekit==1.3.0` (dev)، web `livekit-client 2.26.3` | ci.yml (LiveKit، Egress) |
| 8 Notifications/portal | 194 / 261 | 5 | `http-ece==1.2.2` (فقط گروه dev، برای آزمون Web Push) | ci.yml (Mailpit)، compose |
| 9 AI engine | 209 / 279 | 5 | `anthropic==2.20.0`، `pypdf==7.3.1` (و افزونه پایگاه داده pgvector) | ci.yml (Ollama) |
| 10 Adaptive | 221 / 292 | 5 | — | — |
| 11 Mobile/desktop | 225 / 297 | 5 | apps/mobile، apps/desktop (Cargo)، packages/* | ci.yml، **native.yml** جدید |
| 12 SaaS | 264 / 339 | 16 | — | ci.yml |
| 13 Production | 264 / 339 (+`/metrics`) | 16 | `prometheus-client>=0.21` (تنها وابستگی با بازه؛ نسخه دقیق در uv.lock) | ci.yml (job `production`)، `docker-compose.prod.yml`، هر دو Dockerfile، Caddyfile، deploy/monitoring |

تغییرات حساس امنیتی که جداگانه بازبینی شد (جزئیات در [SECURITY_AUDIT.md](SECURITY_AUDIT.md)): RLS در هر migration، `core/authz.py`، توکن LiveKit و webhook (فاز 7)، push و unsubscribe امضاشده (فاز 8)، gateway و RAG هوش مصنوعی (فاز 9)، refresh token بومی (فاز 11، migration 0016)، webhook و callback پرداخت (فاز 12)، محدودیت نرخ، CSP، HSTS و image تولیدی (فاز 13).

## روش بازتولید
```bash
git fetch origin
for b in $(git branch -r | grep -v HEAD); do
  echo "$b $(git rev-parse --short $b) $(git rev-list --left-right --count origin/main...$b)"
  git merge-base --is-ancestor $b origin/main && echo "  in main"
  git merge-base --is-ancestor $b origin/feat/phase-13-production-hardening && echo "  in phase-13"
done
```
