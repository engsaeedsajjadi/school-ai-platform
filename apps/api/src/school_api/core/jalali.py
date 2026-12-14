"""The Jalali (Solar Hijri) calendar for input: the school calendar that people type and read.

Storage and the API keep Gregorian dates; text typed by people (spreadsheet cells, forms)
is Jalali, e.g. "1405/07/01" or "۱۴۰۵/۷/۱". The arithmetic is the 33-year cycle used by
the common Iranian converters, valid for the years schools use (1300-1500).
"""

import re
from datetime import date, datetime

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_DATE = re.compile(r"^\s*(\d{4})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*$")


def latin_digits(text: str) -> str:
    """Persian and Arabic-Indic digits to ASCII digits."""
    return text.translate(_DIGITS)


def to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Gregorian to Jalali."""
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
        return jy, 1 + (days // 31), 1 + (days % 31)
    return jy, 7 + ((days - 186) // 30), 1 + ((days - 186) % 30)


def to_gregorian(jy: int, jm: int, jd: int) -> date:
    """Jalali to Gregorian. Raises ValueError for a day that does not exist in that month
    (e.g. 30 Esfand in a common year)."""
    if not (1 <= jm <= 12 and 1 <= jd <= (31 if jm <= 6 else 30)):
        raise ValueError("not a Jalali date")
    jy += 1595
    days = -355668 + (365 * jy) + ((jy // 33) * 8) + (((jy % 33) + 3) // 4) + jd
    days += (jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    month_days = (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    gm = 0
    while gm < 12 and gd > month_days[gm]:
        gd -= month_days[gm]
        gm += 1
    result = date(gy, gm + 1, gd)
    # Esfand 30 of a common year lands on 1 Farvardin of the next year: not a real date.
    if to_jalali(result.year, result.month, result.day) != (jy - 1595, jm, jd):
        raise ValueError("not a Jalali date")
    return result


def parse_jalali(value: object) -> date | None:
    """A Jalali date typed in a cell or a form, as a Gregorian date; None if it is not one.

    Accepts "1405/07/01", "۱۴۰۵-۷-۱" and a spreadsheet date cell that Excel or LibreOffice made
    from such text (its year is the Jalali year, e.g. 1405-07-01).
    """
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        if 1300 <= value.year <= 1500:
            try:
                return to_gregorian(value.year, value.month, value.day)
            except ValueError:
                return None
        return None
    if not isinstance(value, str):
        return None
    m = _DATE.match(latin_digits(value))
    if m is None:
        return None
    jy, jm, jd = (int(g) for g in m.groups())
    if not 1300 <= jy <= 1500:
        return None
    try:
        return to_gregorian(jy, jm, jd)
    except ValueError:
        return None


def format_jalali(day: date) -> str:
    """ "1405/07/01" for a Gregorian date."""
    jy, jm, jd = to_jalali(day.year, day.month, day.day)
    return f"{jy}/{jm:02d}/{jd:02d}"
