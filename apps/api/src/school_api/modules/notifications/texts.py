"""Built-in wording of every notification, in Persian and English, and the helpers that put
dates and names into it. A tenant may override a text (notification_templates); placeholders
are `$name` (string.Template), and an unknown one is left as written, never evaluated.

`$about` is empty for the student themself and "(Name)" for a guardian, so one text serves
both. Values put into a text are cleaned: control characters removed, length capped.
"""

import re
from datetime import date, datetime
from string import Template
from zoneinfo import ZoneInfo

TEXTS: dict[str, dict[str, tuple[str, str]]] = {
    "assignment_new": {
        "fa": ("تکلیف جدید $about: $title", "درس $subject، مهلت $due."),
        "en": ("New assignment $about: $title", "$subject, due $due."),
    },
    "assignment_due_soon": {
        "fa": ("مهلت تکلیف نزدیک است $about", "«$title» در درس $subject تا $due تحویل داده شود."),
        "en": ("Assignment due soon $about", '"$title" in $subject is due $due.'),
    },
    "grade_recorded": {
        "fa": ("نمره ثبت شد $about: $title", "نمره $score از $max در درس $subject."),
        "en": ("Grade recorded $about: $title", "$score out of $max in $subject."),
    },
    "attendance_absent": {
        "fa": ("غیبت $about", "در درس $subject در تاریخ $date غایب ثبت شد."),
        "en": ("Absence $about", "Marked absent in $subject on $date."),
    },
    "attendance_late": {
        "fa": ("تأخیر $about", "در درس $subject در تاریخ $date با $minutes دقیقه تأخیر ثبت شد."),
        "en": ("Late arrival $about", "Marked $minutes minutes late in $subject on $date."),
    },
    "exam_new": {
        "fa": ("آزمون جدید $about: $title", "درس $subject، از $opens تا $closes."),
        "en": ("New exam $about: $title", "$subject, open from $opens to $closes."),
    },
    "exam_results": {
        "fa": ("نتیجه آزمون $about: $title", "نتیجه آزمون درس $subject منتشر شد."),
        "en": ("Exam results $about: $title", "The results of the $subject exam are out."),
    },
    "live_new": {
        "fa": ("کلاس زنده $about: $title", "درس $subject، $starts."),
        "en": ("Live class $about: $title", "$subject, $starts."),
    },
    "live_changed": {
        "fa": ("تغییر کلاس زنده $about: $title", "$change"),
        "en": ("Live class changed $about: $title", "$change"),
    },
    "message": {
        "fa": ("$title", "$body\n\n— $sender"),
        "en": ("$title", "$body\n\n— $sender"),
    },
    "conversation": {
        "fa": ("پیام جدید: $subject", "$sender: $body"),
        "en": ("New message: $subject", "$sender: $body"),
    },
    "academic_alert": {
        "fa": ("هشدار آموزشی $about", "$reason"),
        "en": ("Learning alert $about", "$reason"),
    },
    "weekly_report": {
        "fa": ("گزارش هفته $about", "$summary"),
        "en": ("Weekly report $about", "$summary"),
    },
    "guardian_link": {
        "fa": ("درخواست اتصال به فرزند", "$result"),
        "en": ("Child link request", "$result"),
    },
    "review_due": {
        "fa": ("وقت مرور", "امروز $count مبحث برای مرور دارید: $units."),
        "en": ("Time to review", "You have $count topics to review today: $units."),
    },
}

# Fixed phrases used inside the texts above (reasons, changes, summaries).
PHRASES: dict[str, dict[str, str]] = {
    "live_cancelled": {"fa": "کلاس لغو شد.", "en": "The class was cancelled."},
    "live_rescheduled": {"fa": "زمان جدید: $starts.", "en": "New time: $starts."},
    "link_approved": {
        "fa": "درخواست شما تأیید شد و اکنون می‌توانید اطلاعات $student را ببینید.",
        "en": "Your request was approved; you can now see $student's school information.",
    },
    "link_rejected": {
        "fa": "درخواست شما تأیید نشد. برای پیگیری با مدرسه تماس بگیرید.",
        "en": "Your request was not approved. Please contact the school.",
    },
    "alert_absences": {
        "fa": "$count غیبت در دو هفته گذشته ثبت شده است.",
        "en": "$count absences were recorded in the last two weeks.",
    },
    "alert_missing": {
        "fa": "$count تکلیف پس از مهلت تحویل داده نشده است.",
        "en": "$count assignments are past due and not handed in.",
    },
    "alert_low_score": {
        "fa": "نمره آزمون «$title» کمتر از نصف نمره کامل بود.",
        "en": 'The score in "$title" was below half of the full mark.',
    },
    "weekly_summary": {
        "fa": (
            "این هفته: $grades نمره جدید، $absences غیبت، $lates تأخیر، "
            "$due تکلیف در پیش، $exams آزمون در پیش."
        ),
        "en": (
            "This week: $grades new grades, $absences absences, $lates late arrivals, "
            "$due assignments coming up, $exams exams coming up."
        ),
    },
    "email_footer": {
        "fa": "این پیام خودکار است. برای تغییر تنظیمات، بخش «اعلان» را در سامانه باز کنید.",
        "en": "This is an automatic message. Change notifications under Notifications.",
    },
}

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(value: object, limit: int = 300) -> str:
    text = _CONTROL.sub("", str(value)).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def render(title_tpl: str, body_tpl: str, params: dict[str, object]) -> tuple[str, str]:
    long_values = ("body", "summary", "reason", "change")
    values = {k: clean(v, 2000 if k in long_values else 300) for k, v in params.items()}
    title = Template(title_tpl).safe_substitute(values)
    body = Template(body_tpl).safe_substitute(values)
    title = re.sub(r"\s+", " ", title).strip()
    return clean(title, 200) or "—", clean(body, 2000)


def phrase(key: str, locale: str, **params: object) -> str:
    texts = PHRASES[key]
    tpl = texts.get(locale) or texts["fa"]
    return Template(tpl).safe_substitute({k: clean(v) for k, v in params.items()})


# --- Dates in a message -------------------------------------------------------------------

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_FA_MONTHS = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)
_EN_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Gregorian to Jalali (the arithmetic used by the Iranian calendar converters)."""
    g_d_m = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + (365 * gy)
        + ((gy2 + 3) // 4)
        - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400)
        + gd
        + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + (days // 31), 1 + (days % 31)
    else:
        jm, jd = 7 + ((days - 186) // 30), 1 + ((days - 186) % 30)
    return jy, jm, jd


def fmt_date(value: datetime, locale: str, tz: str, with_time: bool = True) -> str:
    local = value.astimezone(ZoneInfo(tz))
    hm = f"{local.hour:02d}:{local.minute:02d}"
    if locale == "fa":
        y, m, d = to_jalali(local.year, local.month, local.day)
        text = f"{d} {_FA_MONTHS[m - 1]} {y}" + (f"، ساعت {hm}" if with_time else "")
        return text.translate(_FA_DIGITS)
    text = f"{local.day} {_EN_MONTHS[local.month - 1]} {local.year}"
    return text + (f", {hm}" if with_time else "")


def fmt_day(day: date, locale: str) -> str:
    """A calendar date without time zone conversion."""
    y, m, d = day.year, day.month, day.day
    if locale == "fa":
        jy, jm, jd = to_jalali(y, m, d)
        return f"{jd} {_FA_MONTHS[jm - 1]} {jy}".translate(_FA_DIGITS)
    return f"{d} {_EN_MONTHS[m - 1]} {y}"


def fmt_number(value: object, locale: str) -> str:
    text = f"{value:g}" if isinstance(value, float) else str(value)
    return text.translate(_FA_DIGITS) if locale == "fa" else text
