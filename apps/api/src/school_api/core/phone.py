"""Phone numbers as stored on users.phone: E.164 (D-08)."""

import re

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")


def normalize_phone(raw: str) -> str | None:
    """Iranian mobile numbers in common spellings -> E.164; None if not a valid number."""
    digits = re.sub(r"[\s\-()]", "", raw.translate(_DIGITS))
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    elif re.fullmatch(r"09\d{9}", digits):
        digits = "+98" + digits[1:]
    elif re.fullmatch(r"9\d{9}", digits):  # leading zero lost in a numeric spreadsheet cell
        digits = "+98" + digits
    return digits if E164.match(digits) else None
