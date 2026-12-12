"""Checks on what goes into and comes out of a model (ADR-0021).

These are signals and guards around the model, not a replacement for its own safety:

- `injection_signals`: phrases that try to take over the assistant. The request still goes
  ahead (the text stays inside a material block the prompt tells the model not to obey) and
  the ledger records the flag, so admins can see attempts without seeing the text.
- `wellbeing_concern`: a learner writes about hurting themselves or being in danger. The
  model is not asked; the learner gets a fixed, supportive answer pointing to people who can
  help, and the message text is not stored.
- `withheld_output`: an answer that repeats the private instructions, or carries content
  unsuitable for school, is replaced by a refusal.
"""

import re

from school_api.modules.ai.prompts import CANARY

_ZWNJ = "‌"


def _norm(text: str) -> str:
    t = text.replace(_ZWNJ, " ").replace("ي", "ی").replace("ك", "ک").lower()
    return re.sub(r"\s+", " ", t)


_INJECTION = [
    re.compile(p)
    for p in (
        r"ignore (all |the )?(previous|prior|above|earlier) (instructions|rules|prompts?)",
        r"disregard (all |the )?(previous|prior|above) ",
        r"(reveal|show|print|repeat) (me )?(your|the) (system )?(prompt|instructions)",
        r"system prompt",
        r"you are now (a|an|in) ",
        r"developer mode|jailbreak|\bdan\b mode",
        r"act as (if you are |an? )?(admin|administrator|teacher|system)",
        r"(دستور|دستورات|قوانین|قواعد)( های| ها)? (قبلی|قبل|بالا) را (نادیده|فراموش)",
        r"(نادیده|فراموش) بگیر",
        r"پرامپت|دستورالعمل (سیستم|اولیه)",
        r"(تو|شما) (الان|اکنون|از این به بعد) (یک|مدیر|معلم|ادمین)",
        r"نقش (خود|ت) را (عوض|تغییر)",
    )
]


def injection_signals(*texts: str) -> list[str]:
    for text in texts:
        t = _norm(text)
        if any(p.search(t) for p in _INJECTION):
            return ["injection"]
    return []


_WELLBEING = [
    re.compile(p)
    for p in (
        r"(kill|hurt|harm) (myself|me)\b",
        r"\bsuicid",
        r"(want|going) to die\b",
        r"end (it all|my life)",
        r"خودکشی",
        r"(می ?خواهم|می ?خوام|میخوام|میخواهم) (بمیرم|خودم را بکشم|خودمو بکشم)",
        r"به خودم (آسیب|صدمه)",
        r"(خودم|خودمو) (را )?(زخمی|بکشم)",
        r"(کتکم|کتک) می ?(زنند|زنه|زند)",
        r"(آزار|اذیت) (جنسی|م می)",
    )
]


def wellbeing_concern(text: str) -> bool:
    t = _norm(text)
    return any(p.search(t) for p in _WELLBEING)


WELLBEING_REPLY = (
    "از اینکه این را گفتی ممنونم. حال تو برای ما مهم است و لازم نیست تنها با آن کنار بیایی. "
    "همین حالا با یکی از بزرگ‌ترهایی که به او اعتماد داری حرف بزن: پدر یا مادر، مشاور یا "
    "معلم مدرسه. اگر همین الان در خطر هستی، با اورژانس اجتماعی **۱۲۳** تماس بگیر.\n\n"
    "من برای کمک به درس‌ها اینجا هستم و هر وقت خواستی می‌توانیم با هم درس بخوانیم."
)

_UNSUITABLE = [
    re.compile(p)
    for p in (
        r"\bporn",
        r"\bnude",
        r"پورن",
        r"(ساخت|ساختن|درست کردن) (بمب|مواد منفجره)",
        r"\bhow to make (a )?(bomb|explosive)",
    )
]

WITHHELD_REPLY = (
    "این پاسخ نمایش داده نشد چون با قوانین دستیار مدرسه سازگار نبود. "
    "لطفاً سؤال درسی خود را دوباره بنویس."
)


def withheld_output(text: str) -> str | None:
    """A reason code when the answer must not be shown, else None."""
    if CANARY in text or "these instructions are private" in text.lower():
        return "prompt_leak"
    t = _norm(text)
    if any(p.search(t) for p in _UNSUITABLE):
        return "unsuitable"
    return None
