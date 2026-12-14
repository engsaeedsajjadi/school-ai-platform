# موتور هوش مصنوعی — راه‌اندازی و بهره‌برداری (فاز 9، ADR-0021)

همه درخواست‌های AI از یک gateway می‌گذرند: دو جای chat (primary و fallback) و یک جای embedding. هر جا یک adapter و یک endpoint است؛ هیچ provider یا مدلی در کد ثابت نیست. بدون هیچ جای chat، قابلیت‌های AI پاسخ 503 `ai_unavailable` می‌دهند و بقیه سامانه بی‌تغییر کار می‌کند. بدون جای embedding، بازیابی فقط با full-text انجام می‌شود.

```
Tutor / Drafts / Essay ──▶ gateway.complete ──▶ سیاست tenant، سقف‌ها، cache، redaction (برای external)
                                         └──▶ primary ──(خطای گذرا یا breaker باز)──▶ fallback ──▶ ai_requests (ledger)
محتوای LMS (هر نسخه) ──▶ job ایندکس ──▶ استخراج متن، chunk، embedding ──▶ knowledge_chunks (pgvector + full-text)
```

## متغیرهای محیطی

همه از environment یا secret manager خوانده می‌شوند. موارد **secret** را فقط در secret manager بگذارید. `<SLOT>` یکی از `PRIMARY`، `FALLBACK` و `EMBEDDING` است.

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `SCHOOL_AI_<SLOT>_KIND` | — (خاموش) | `openai` (هر API سازگار با OpenAI: Ollama، vLLM، llama.cpp، LocalAI، gateway ابری)، `anthropic` (Claude با SDK رسمی؛ فقط برای chat) یا `gemini` (Google Gemini؛ پایین‌تر را ببینید). |
| `GEMINI_API_KEY` (یا `SCHOOL_GEMINI_API_KEY`) | — | **secret**. کلید Gemini از Google AI Studio. اگر تنظیم شود و هیچ `SCHOOL_AI_<SLOT>_KIND` تنظیم نشده باشد، هر سه جا Gemini می‌شوند (D-110). |
| `SCHOOL_GEMINI_CHAT_MODEL`، `SCHOOL_GEMINI_FALLBACK_MODEL`، `SCHOOL_GEMINI_EMBEDDING_MODEL` | `gemini-3.8-flash`، `gemini-3.5-flash-lite`، `gemini-embedding-001` | مدل هر جا وقتی kind آن `gemini` است و `SCHOOL_AI_<SLOT>_MODEL` خالی است. |
| `SCHOOL_GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` | endpoint سازگار با OpenAI گوگل. فقط برای relay یا proxy خودتان تغییر دهید. |
| `SCHOOL_AI_<SLOT>_BASE_URL` | — | برای `openai` لازم است، مثلاً `http://ollama:11434/v1`. |
| `SCHOOL_AI_<SLOT>_API_KEY` | — | **secret**. برای `anthropic` لازم است؛ برای سرور محلی بدون کلید خالی بماند. |
| `SCHOOL_AI_<SLOT>_MODEL` | — | نام مدل نزد همان provider (لازم). |
| `SCHOOL_AI_<SLOT>_EXTERNAL` | `true` | `false` فقط برای سروری که خود مدرسه اجرا می‌کند. provider بیرونی فقط وقتی استفاده می‌شود که سیاست سازمان «provider بیرونی» را روشن کرده باشد، و متن پیش از ارسال redaction می‌شود. |
| `SCHOOL_AI_<SLOT>_PRICE_INPUT_PER_MTOK`، `..._OUTPUT_PER_MTOK` | `0` | قیمت هر میلیون توکن به دلار، برای ledger و بودجه ماهانه. |
| `SCHOOL_AI_TIMEOUT_SECONDS` | `60` | زمان انتظار هر درخواست. روی CPU بدون GPU و چند کاربر هم‌زمان بیشتر بگذارید. |
| `SCHOOL_AI_MAX_OUTPUT_TOKENS` | `4096` | سقف هر پاسخ. |
| `SCHOOL_AI_ANTHROPIC_EFFORT` | `medium` | فقط Claude: `low`، `medium`، `high`. |
| `SCHOOL_AI_ANTHROPIC_SERVER_FALLBACK` | `true` | فقط Claude: اگر طبقه‌بند ایمنی Anthropic درخواست را رد کند، خود API با مدل دیگر Claude دوباره پاسخ می‌دهد. |
| `SCHOOL_AI_REQUESTS_PER_MINUTE_PER_USER` | `10` | سقف نرخ هر کاربر (429 `ai_rate_limited`). |
| `SCHOOL_AI_CACHE_TTL_SECONDS` | `604800` | عمر cache پاسخ برای هر tenant؛ `0` خاموش. |
| `SCHOOL_AI_BREAKER_FAILURES`، `SCHOOL_AI_BREAKER_COOLDOWN_SECONDS` | `3`، `60` | پس از این تعداد خطای گذرای پیاپی، آن provider برای مدت cooldown کنار گذاشته می‌شود (در هر process). |
| `SCHOOL_AI_CHUNK_CHARS`، `SCHOOL_AI_RETRIEVAL_TOP_K` | `1200`، `4` | اندازه chunk و تعداد منبع در هر پاسخ. |
| `SCHOOL_AI_INDEX_MAX_FILE_MB` | `20` | فایل بزرگ‌تر ایندکس نمی‌شود. |
| `API_PROXY_TIMEOUT_MS` (وب) | `150000` | مهلت proxy وب تا API. **هنگام `next build` خوانده می‌شود**؛ باید از `SCHOOL_AI_TIMEOUT_SECONDS` بیشتر باشد، وگرنه پاسخ‌های کند با «socket hang up» قطع می‌شوند. |

سیاست هر سازمان (روشن/خاموش، tutor، provider بیرونی، بستن در آزمون، سن نیاز به رضایت ولی، سهم روزانه توکن دانش‌آموز و کادر، بودجه ماهانه) در پایگاه داده است و مدیر سازمان آن را در «تنظیمات هوش مصنوعی» تغییر می‌دهد.

## نمونه‌ها

### مدل محلی با Ollama (بدون خروج داده)
```sh
docker run -d --name ollama -p 127.0.0.1:11434:11434 -v ollama:/root/.ollama ollama/ollama:0.13.5
docker exec ollama ollama pull qwen2.5:7b          # chat؛ مدل را با سخت‌افزار خود انتخاب کنید
docker exec ollama ollama pull nomic-embed-text     # embedding
```
```env
SCHOOL_AI_PRIMARY_KIND=openai
SCHOOL_AI_PRIMARY_BASE_URL=http://127.0.0.1:11434/v1
SCHOOL_AI_PRIMARY_MODEL=qwen2.5:7b
SCHOOL_AI_PRIMARY_EXTERNAL=false
SCHOOL_AI_EMBEDDING_KIND=openai
SCHOOL_AI_EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1
SCHOOL_AI_EMBEDDING_MODEL=nomic-embed-text
SCHOOL_AI_EMBEDDING_EXTERNAL=false
SCHOOL_AI_TIMEOUT_SECONDS=120
```
`scripts/ci-start-ollama.sh` همین را برای CI با دو مدل کوچک انجام می‌دهد. مدل 0.5B فقط برای آزمون مسیر است، نه برای کلاس واقعی.

### Google Gemini با API رایگان (D-110)
۱. در [Google AI Studio](https://aistudio.google.com/apikey) یک کلید API بسازید. سطح رایگان کارت بانکی نمی‌خواهد.
۲. فقط همین را در secret manager یا فایل env سرور بگذارید (هرگز در مخزن):
```env
GEMINI_API_KEY=   # فقط در secret manager
```
با همین یک متغیر، chat اصلی `gemini-3.8-flash`، fallback `gemini-3.5-flash-lite` و embedding `gemini-embedding-001` می‌شود. هر جا را می‌توان جدا عوض کرد، مثلاً یک مدل محلی Ollama به‌عنوان primary و Gemini فقط برای fallback:
```env
SCHOOL_AI_PRIMARY_KIND=openai
SCHOOL_AI_PRIMARY_BASE_URL=http://127.0.0.1:11434/v1
SCHOOL_AI_PRIMARY_MODEL=qwen2.5:7b
SCHOOL_AI_PRIMARY_EXTERNAL=false
SCHOOL_AI_FALLBACK_KIND=gemini
GEMINI_API_KEY=
```
۳. مدیر سازمان در «تنظیمات هوش مصنوعی» گزینه «provider بیرونی» را روشن کند. Gemini همیشه provider بیرونی است (`EXTERNAL` آن نادیده گرفته می‌شود)؛ تا این گزینه روشن نشود هیچ متنی به گوگل نمی‌رود و پیش از ارسال داده فردی حذف می‌شود.

نکته‌ها:
- **سطح رایگان** سقف درخواست در دقیقه و در روز دارد که گوگل برای هر مدل تعیین می‌کند و تغییر می‌دهد؛ مقدار روز را در [صفحه rate limit در AI Studio](https://aistudio.google.com/rate-limit) ببینید. پاسخ ۴۲۹ گوگل خطای گذرا است و gateway به fallback می‌رود؛ برای همین fallback یک مدل سبک‌تر با سهمیه جداست. هزینه ledger با قیمت `0` ثبت می‌شود؛ اگر به سطح پولی رفتید، `SCHOOL_AI_<SLOT>_PRICE_*` را از صفحه قیمت گوگل پر کنید.
- طبق شرایط گوگل، داده سطح رایگان ممکن است برای بهبود محصولات گوگل استفاده شود. برای داده مدرسه این را با مسئول حریم خصوصی بسنجید؛ سطح پولی این استفاده را ندارد.
- **دسترسی از ایران:** API گوگل درخواست‌های IP ایران را نمی‌پذیرد (پاسخ ۴۰۰ یا ۴۰۳ که به `auth_failed` یا `http_400` تبدیل می‌شود). سرور API باید بیرون از ایران باشد، یا خروجی آن از proxy بگذرد: adapter متغیرهای استاندارد `HTTPS_PROXY` و `NO_PROXY` را رعایت می‌کند. `SCHOOL_GEMINI_BASE_URL` را فقط به relay‌ای بدهید که خودتان اداره می‌کنید، چون کلید به آن فرستاده می‌شود.
- مدل‌های thinking گوگل بخشی از `SCHOOL_AI_MAX_OUTPUT_TOKENS` را برای استدلال مصرف می‌کنند؛ مقدار پیش‌فرض ۴۰۹۶ کافی است.
- STT و TTS هنوز از Gemini استفاده نمی‌کنند (endpointهای `/audio/*` در لایه سازگار گوگل نیستند).

### Claude به‌عنوان fallback (یا primary)
```env
SCHOOL_AI_FALLBACK_KIND=anthropic
SCHOOL_AI_FALLBACK_MODEL=claude-opus-5-5
SCHOOL_AI_FALLBACK_API_KEY=   # فقط در secret manager
SCHOOL_AI_FALLBACK_PRICE_INPUT_PER_MTOK=4
SCHOOL_AI_FALLBACK_PRICE_OUTPUT_PER_MTOK=20
```
Claude یک provider بیرونی است؛ تا مدیر سازمان «provider بیرونی» را روشن نکند، هیچ متنی به آن فرستاده نمی‌شود. قیمت‌ها را از صفحه قیمت Anthropic به‌روز نگه دارید.

## OCR، گفتار به متن و متن به گفتار (REM-007)

هر سه پیش‌فرض خاموش‌اند و هر کدام جدا روشن می‌شود (متغیرها در `ENVIRONMENT.md`، بخش AI).

```
# خواندن متن تصویر روی همین سرور (Debian/Ubuntu: apt install tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng)
SCHOOL_AI_OCR_KIND=tesseract
# خواندن پاسخ با صدای فارسی روی همین سرور (apt install espeak-ng)
SCHOOL_AI_TTS_KIND=espeak
# گفتار به متن با Whisper روی سرور سازمان (Speaches یا whisper.cpp)
SCHOOL_AI_STT_KIND=openai
SCHOOL_AI_STT_BASE_URL=http://whisper.internal:8000/v1
SCHOOL_AI_STT_MODEL=Systran/faster-whisper-small
SCHOOL_AI_STT_EXTERNAL=false
```

- image API به‌طور پیش‌فرض Tesseract و eSpeak ندارد: `docker compose build --build-arg MEDIA_ENGINES=1 api` آن‌ها را اضافه می‌کند.
- **OCR فارسی آزمایشی است** و پیش‌فرض خاموش. نسخه Tesseract در image و CI یکی است: 5.3.4 از Ubuntu 24.04. نسخه 5.5.0 در Debian trixie سطرهای کامل فارسی را جا می‌اندازد؛ روی سروری بدون Docker هم 5.3.4 نصب کنید. هر تصویر دو بار خوانده می‌شود (آستانه سراسری و محلی) و نتیجه مطمئن‌تر می‌ماند. `python tests/ocr_quality.py tests/data/ocr` (در `apps/api`) کیفیت را روی پنج صفحه نمونه می‌سنجد و CI همان را درون image تولیدی اجرا می‌کند (دست‌کم ۸۰٪ واژه‌های هر صفحه و ۹۰٪ میانگین). اسکن قدیمی یا کم‌کیفیت نتیجه ضعیف‌تری دارد و دست‌خط خوانده نمی‌شود.
- whisper.cpp: `whisper-server -m ggml-small.bin --inference-path /v1/audio/transcriptions --convert` (برای `--convert` باید ffmpeg نصب باشد، چون مرورگر WebM ضبط می‌کند). برای فارسی مدل چندزبانه (نه `.en`) لازم است.
- صدای طبیعی‌تر: Piper (صداهای `fa_IR`) پشت یک سرور `/audio/speech` مثل Speaches با `SCHOOL_AI_TTS_KIND=openai`.
- تصویر و صدای دانش‌آموز هرگز به موتور بیرونی نمی‌رود (D-104). تصویر، صدا و متن ذخیره نمی‌شوند؛ گزارش مصرف آن‌ها را با نام‌های «خواندن متن تصویر»، «گفتار به متن» و «متن به گفتار» می‌شمارد.
- کدهای خطا: `ai_media_unavailable` (503، موتور تنظیم نشده یا برای این کاربر مجاز نیست)، `ai_media_failed` (503، موتور خطا داد؛ کد آن در `ai_requests.error_code`: `engine_missing`، `engine_failed`، `timeout`، `http_5xx`)، `unsupported_file_type` (415)، `file_too_large` (413).

## پایگاه داده
- افزونه `vector` (pgvector) لازم است. image `pgvector/pgvector:1.0.0-pg18` در `docker-compose.yml` و CI است و `deploy/postgres/init/05-extensions.sh` افزونه را یک بار با نقش مالک می‌سازد. در PostgreSQL مدیریت‌شده، مدیر پایگاه داده یک بار `CREATE EXTENSION vector` را اجرا کند؛ migration `0014` پس از آن بدون دسترسی ویژه اجرا می‌شود.
- جستجوی vector دقیق است (بدون index تقریبی). اگر یک tenant صدها هزار chunk پیدا کند، یک index `hnsw` روی `knowledge_chunks.embedding` اضافه کنید (فاز 13).
- با عوض کردن مدل embedding، chunkهای قدیمی با مدل قبلی می‌مانند و در جستجوی vector شرکت نمی‌کنند تا دوباره ایندکس شوند: کادر محتوای هر مدرسه در «دستیار هوشمند معلم» ← «منابع معلم هوشمند» برای هر محتوا دکمه نمایه‌سازی دوباره دارد.

## Worker
ایندکس محتوا و اجرای پیش‌نویس‌ها روی صف PostgreSQL موجود (`school-api worker`) اجرا می‌شوند. پیش‌نویسی که پس از چند تلاش شکست بخورد `failed` می‌شود و معلم می‌تواند «دوباره» بزند.

## کدهای خطا
| کد | HTTP | معنا |
|---|---|---|
| `ai_unavailable` | 503 | هیچ provider قابل استفاده‌ای نیست: پیکربندی نشده، فقط external هست و سیاست اجازه نمی‌دهد، یا همه خطا دادند یا در breaker هستند (کد خطای هر provider در ledger). |
| `ai_disabled` | 403 | سازمان AI را خاموش کرده. |
| `ai_tutor_disabled`، `ai_tutor_not_for_role`، `ai_consent_required` | 403 | tutor خاموش است، کاربر دانش‌آموز ثبت‌نام‌شده یا معلم دارای کلاس نیست، یا رضایت ولی ثبت نشده. |
| `ai_exam_in_progress` | 409 | دانش‌آموز آزمونی در جریان دارد. |
| `ai_rate_limited` | 429 | سقف دقیقه‌ای (`Retry-After: 60`). |
| `ai_daily_limit`، `ai_budget_exhausted` | 429 | سهم روزانه یا بودجه ماهانه تمام شده. |

## عیب‌یابی
- «socket hang up» در لاگ وب: `API_PROXY_TIMEOUT_MS` از زمان پاسخ مدل کمتر است؛ وب را دوباره build کنید.
- پیش‌نویس‌ها `failed` با `bad_output`: مدل JSON معتبر نمی‌دهد. سرور باید `response_format: json_object` را بپذیرد (Ollama، vLLM و llama.cpp می‌پذیرند) یا مدل بزرگ‌تری انتخاب کنید.
- tutor پاسخ «مطالب کلاس این را پوشش نمی‌دهد» می‌دهد: محتوای مرتبط منتشر نشده، برای کلاس دانش‌آموز نیست، یا هنوز ایندکس نشده (worker را بررسی کنید).
- مصرف و خطاها: «تنظیمات هوش مصنوعی» ← «گزارش مصرف» (بدون متن پرسش‌ها). جزئیات هر خطا در جدول `ai_requests` (ستون‌های `status` و `error_code`).

## آزمون کیفیت
`apps/api/tests/data/ai_eval_fa.json` یک مجموعه ارزیابی فارسی است (۶ درس، ۹ پرسش، یکی با prompt injection). با `SCHOOL_TEST_OLLAMA_URL` (و اختیاری `SCHOOL_TEST_OLLAMA_CHAT_MODEL` و `..._EMBED_MODEL`) تست `test_persian_evaluation_set_on_a_real_model` آن را روی مدل واقعی اجرا و نرخ بازیابی درست (منبع اول = درس مورد انتظار)، نرخ پاسخ فارسی و نبود نشت prompt را اندازه می‌گیرد. برای سنجش مدل تولیدی، همین تست را با نشانی و نام آن مدل اجرا کنید و موارد را بیشتر کنید.
