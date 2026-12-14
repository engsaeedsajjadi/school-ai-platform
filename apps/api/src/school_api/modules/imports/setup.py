"""One Excel workbook for everything a school needs (D-112).

A sheet per kind of data, read in dependency order: academic years, grade levels, fields,
subjects, classes, courses, teachers, students (with their class), guardians (with their
child), teaching assignments, the weekly timetable and holidays. Headers and the values
people type are Persian; dates are Jalali ("1405/07/01"), times "07:30", weekdays "شنبه".

Validation is a dry run of the real import: every row goes through the same code as the
commit, inside a savepoint that is rolled back, so the preview shows exactly what the commit
will do (including class capacity, plan limits and timetable clashes) and a row may use
something an earlier sheet of the same file creates. Each row has its own savepoint: a bad
row is reported and skipped, and the rest of the file still goes in.

Existing data is never changed or removed: a row that matches something already there (same
name or code) is reported as "already exists" and left alone.
"""

import io
import re
import unicodedata
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

import openpyxl
from email_validator import EmailNotValidError, validate_email
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import AppError
from school_api.core.jalali import latin_digits, parse_jalali
from school_api.core.phone import normalize_phone
from school_api.modules.academics import service as academics
from school_api.modules.academics.models import (
    CODE_PATTERN,
    AcademicYear,
    Classroom,
    Enrollment,
    Field,
    GradeLevel,
    Subject,
    TeacherAssignment,
)
from school_api.modules.academics.schemas import (
    AcademicYearCreate,
    ClassroomCreate,
    FieldCreate,
    GradeLevelCreate,
    SubjectCreate,
    TeacherAssignmentCreate,
)
from school_api.modules.identity.models import User
from school_api.modules.identity.service import normalize_email
from school_api.modules.planning import service as planning
from school_api.modules.planning.models import Course, Holiday, Schedule, ScheduleEntry
from school_api.modules.planning.schemas import (
    CourseCreate,
    EntryCreate,
    HolidayCreate,
    ScheduleCreate,
    to_minutes,
)
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import GuardianStudentRelation, Membership, School

MAX_ROWS = 5000

# --- The workbook's shape -------------------------------------------------------------------


@dataclass(frozen=True)
class Col:
    key: str
    header: str
    required: bool = False
    note: str = ""
    aliases: tuple[str, ...] = ()
    text: bool = False  # stored as text in the template (dates, times, codes, phones)


@dataclass(frozen=True)
class Sheet:
    key: str
    title: str
    about: str
    columns: tuple[Col, ...]
    sample: tuple[tuple[str, ...], ...]
    aliases: tuple[str, ...] = ()

    @property
    def label_key(self) -> str:
        return self.columns[0].key


YEAR = Col(
    "year",
    "سال تحصیلی",
    note="نام سال تحصیلی، همان‌طور که در برگه «سال‌های تحصیلی» یا در برنامه ثبت شده است.",
)
CLASS = Col("class", "کلاس", True, "نام کلاس، مثل «هفتم ۱».")
SUBJECT = Col(
    "subject", "درس", True, "کد درس (مثل math-7) یا نام دقیق آن.", aliases=("کد درس", "نام درس")
)
GRADE = Col("grade", "پایه", True, "شماره پایه (۱ تا ۱۲) یا نام آن، مثل ۷ یا «هفتم».")
NAME = Col("name", "نام و نام خانوادگی", True, aliases=("نام", "name", "full name"))
EMAIL = Col(
    "email",
    "ایمیل",
    True,
    "ایمیل نام کاربری ورود است و باید یکتا باشد.",
    aliases=("پست الکترونیک", "email", "e-mail"),
)
PHONE = Col(
    "phone",
    "تلفن همراه",
    note="اختیاری، مثل ۰۹۱۲۱۲۳۴۵۶۷.",
    aliases=("موبایل", "شماره موبایل", "phone", "mobile"),
    text=True,
)
TEACHER_EMAIL = Col("teacher", "ایمیل معلم", True, "ایمیل معلمی که در برنامه یا برگه «معلمان» است.")

SHEETS: tuple[Sheet, ...] = (
    Sheet(
        "years",
        "سال‌های تحصیلی",
        "سال تحصیلی و بازه آن. ستون «فعال» را برای سالی که اکنون در جریان است «بله» بگذارید؛ "
        "سال فعال قبلی بایگانی می‌شود.",
        (
            Col("name", "نام سال تحصیلی", True, "مثل ۱۴۰۵-۱۴۰۶."),
            Col("starts_on", "تاریخ شروع", True, "شمسی، مثل ۱۴۰۵/۰۷/۰۱.", text=True),
            Col("ends_on", "تاریخ پایان", True, "شمسی، مثل ۱۴۰۶/۰۳/۳۱.", text=True),
            Col("active", "فعال", note="بله یا خیر (خالی یعنی خیر)."),
        ),
        (("۱۴۰۵-۱۴۰۶", "۱۴۰۵/۰۷/۰۱", "۱۴۰۶/۰۳/۳۱", "بله"),),
        ("academic years", "years"),
    ),
    Sheet(
        "grades",
        "پایه‌ها",
        "پایه‌های تحصیلی مدرسه. شماره پایه از ۱ تا ۱۲ است.",
        (
            Col("name", "نام پایه", True, "مثل «هفتم»."),
            Col("level", "شماره پایه", True, "عدد ۱ تا ۱۲."),
        ),
        (("هفتم", "۷"), ("هشتم", "۸")),
        ("grade levels", "grades"),
    ),
    Sheet(
        "fields",
        "رشته‌ها",
        "اختیاری: رشته‌های تحصیلی (برای دوره دوم متوسطه).",
        (
            Col("name", "نام رشته", True, "مثل «ریاضی و فیزیک»."),
            Col(
                "code",
                "کد رشته",
                True,
                "حروف کوچک انگلیسی، عدد و خط تیره، مثل math-physics.",
                text=True,
            ),
        ),
        (("ریاضی و فیزیک", "math-physics"),),
        ("fields",),
    ),
    Sheet(
        "subjects",
        "درس‌ها",
        "درس‌ها. اگر درسی فقط برای یک پایه است، پایه را بنویسید.",
        (
            Col("name", "نام درس", True, "مثل «ریاضی هفتم»."),
            Col(
                "code",
                "کد درس",
                True,
                "حروف کوچک انگلیسی، عدد و خط تیره، مثل math-7.",
                text=True,
            ),
            Col("grade", "پایه", note="اختیاری: شماره یا نام پایه."),
        ),
        (("ریاضی هفتم", "math-7", "۷"), ("علوم هفتم", "science-7", "۷")),
        ("subjects",),
    ),
    Sheet(
        "classes",
        "کلاس‌ها",
        "کلاس‌های هر سال تحصیلی.",
        (
            Col("name", "نام کلاس", True, "مثل «هفتم ۱»."),
            Col("year", "سال تحصیلی", True, YEAR.note),
            GRADE,
            Col("field", "رشته", note="اختیاری: کد یا نام رشته."),
            Col("capacity", "ظرفیت", note="عدد ۱ تا ۲۰۰ (خالی یعنی ۳۵)."),
        ),
        (("هفتم ۱", "۱۴۰۵-۱۴۰۶", "۷", "", "۳۰"),),
        ("classes", "classrooms"),
    ),
    Sheet(
        "courses",
        "دوره‌ها",
        "اختیاری: دوره (برنامه درسی) هر درس برای یک پایه در یک سال تحصیلی.",
        (
            Col("title", "عنوان دوره", True, "مثل «ریاضی پایه هفتم»."),
            Col("year", "سال تحصیلی", True, YEAR.note),
            SUBJECT,
            GRADE,
            Col("description", "توضیح", note="اختیاری."),
        ),
        (("ریاضی پایه هفتم", "۱۴۰۵-۱۴۰۶", "math-7", "۷", ""),),
        ("courses",),
    ),
    Sheet(
        "teachers",
        "معلمان",
        "معلمان. برای هر ایمیل تازه یک حساب با رمز موقت ساخته می‌شود.",
        (NAME, EMAIL, PHONE),
        (("مریم احمدی", "m.ahmadi@school.example.com", "۰۹۱۲۰۰۰۰۰۰۱"),),
        ("teachers",),
    ),
    Sheet(
        "students",
        "دانش‌آموزان",
        "دانش‌آموزان و کلاس هر کدام. اگر کلاس خالی باشد فقط حساب ساخته می‌شود.",
        (
            NAME,
            EMAIL,
            PHONE,
            Col("class", "کلاس", note="اختیاری: نام کلاس."),
            Col("year", "سال تحصیلی", note="اختیاری: فقط اگر نام کلاس در چند سال تکرار شده."),
        ),
        (("علی رضایی", "ali.rezaei@school.example.com", "", "هفتم ۱", ""),),
        ("students",),
    ),
    Sheet(
        "guardians",
        "اولیا",
        "پدر، مادر یا سرپرست هر دانش‌آموز. برای هر فرزند یک ردیف بنویسید.",
        (
            NAME,
            EMAIL,
            PHONE,
            Col(
                "student",
                "ایمیل دانش‌آموز",
                True,
                "ایمیل فرزند، همان‌طور که در برگه «دانش‌آموزان» یا در برنامه است.",
            ),
            Col("relationship", "نسبت", True, "پدر، مادر، سرپرست قانونی یا سایر."),
        ),
        (
            (
                "حسن رضایی",
                "h.rezaei@school.example.com",
                "۰۹۱۲۰۰۰۰۰۰۲",
                "ali.rezaei@school.example.com",
                "پدر",
            ),
        ),
        ("guardians", "parents"),
    ),
    Sheet(
        "assignments",
        "تخصیص معلم",
        "کدام معلم کدام درس را در کدام کلاس درس می‌دهد. ردیف‌های برگه «برنامه هفتگی» "
        "تخصیصی را که نیست خودشان می‌سازند.",
        (CLASS, Col("year", "سال تحصیلی", note="اختیاری."), SUBJECT, TEACHER_EMAIL),
        (("هفتم ۱", "", "math-7", "m.ahmadi@school.example.com"),),
        ("teacher assignments", "assignments"),
    ),
    Sheet(
        "timetable",
        "برنامه هفتگی",
        "زنگ‌های هفتگی. برنامه‌ای که نباشد به‌صورت پیش‌نویس ساخته می‌شود؛ پس از بررسی، "
        "در بخش «برنامه‌ریزی» آن را فعال کنید.",
        (
            Col("schedule", "نام برنامه", True, "مثل «برنامه نیم‌سال اول»."),
            Col("year", "سال تحصیلی", True, YEAR.note),
            CLASS,
            Col(
                "weekday",
                "روز هفته",
                True,
                "شنبه، یکشنبه، دوشنبه، سه‌شنبه، چهارشنبه، پنجشنبه یا جمعه.",
            ),
            Col("starts_at", "ساعت شروع", True, "مثل ۰۷:۳۰.", text=True),
            Col("ends_at", "ساعت پایان", True, "مثل ۰۸:۱۵.", text=True),
            SUBJECT,
            TEACHER_EMAIL,
            Col("room", "مکان", note="اختیاری: اتاق یا آزمایشگاه."),
        ),
        (
            (
                "برنامه نیم‌سال اول",
                "۱۴۰۵-۱۴۰۶",
                "هفتم ۱",
                "شنبه",
                "۰۷:۳۰",
                "۰۸:۱۵",
                "math-7",
                "m.ahmadi@school.example.com",
                "",
            ),
            (
                "برنامه نیم‌سال اول",
                "۱۴۰۵-۱۴۰۶",
                "هفتم ۱",
                "یکشنبه",
                "۰۸:۱۵",
                "۰۹:۰۰",
                "math-7",
                "m.ahmadi@school.example.com",
                "",
            ),
        ),
        ("timetable", "schedule", "weekly schedule"),
    ),
    Sheet(
        "holidays",
        "تعطیلات",
        "روزهای تعطیل مدرسه.",
        (
            Col("name", "عنوان", True, "مثل «تعطیلات نوروز»."),
            Col("starts_on", "از تاریخ", True, "شمسی، مثل ۱۴۰۶/۰۱/۰۱.", text=True),
            Col("ends_on", "تا تاریخ", note="اختیاری: برای یک روز خالی بگذارید.", text=True),
            Col("kind", "نوع", note="رسمی یا مدرسه (خالی یعنی مدرسه)."),
        ),
        (("تعطیلات نوروز", "۱۴۰۶/۰۱/۰۱", "۱۴۰۶/۰۱/۱۳", "رسمی"),),
        ("holidays",),
    ),
)
SHEETS_BY_KEY = {s.key: s for s in SHEETS}
SHEET_KEYS = tuple(s.key for s in SHEETS)
GUIDE_TITLE = "راهنما"

# Who may write each sheet: a permission in the school, or a role the uploader may grant.
_SHEET_PERMISSIONS: dict[str, tuple[Permission, ...]] = {
    "years": (Permission.ACADEMICS_MANAGE,),
    "grades": (Permission.ACADEMICS_MANAGE,),
    "fields": (Permission.ACADEMICS_MANAGE,),
    "subjects": (Permission.ACADEMICS_MANAGE,),
    "classes": (Permission.ACADEMICS_MANAGE,),
    "courses": (Permission.PLANNING_MANAGE,),
    "teachers": (),
    "students": (Permission.ENROLLMENTS_MANAGE,),
    "guardians": (Permission.TENANT_GUARDIANS_MANAGE,),
    "assignments": (Permission.TEACHING_ASSIGNMENTS_MANAGE,),
    "timetable": (Permission.PLANNING_MANAGE, Permission.TEACHING_ASSIGNMENTS_MANAGE),
    "holidays": (Permission.PLANNING_MANAGE,),
}
_SHEET_ROLES: dict[str, str] = {
    "teachers": "teacher",
    "students": "student",
    "guardians": "parent_guardian",
}
ROLE_LABELS = {"teacher": "معلم", "student": "دانش‌آموز", "parent_guardian": "ولی"}


def allowed_sheets(access: TenantAccess, school_id: uuid.UUID) -> list[str]:
    out = []
    for key in SHEET_KEYS:
        if not all(access.has_in_school(p, school_id) for p in _SHEET_PERMISSIONS[key]):
            continue
        role = _SHEET_ROLES.get(key)
        if role is not None and not access.can_grant(role, school_id):
            continue
        out.append(key)
    return out


# --- Text normalisation ---------------------------------------------------------------------

_ARABIC = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "‌": " ", "‏": "", "‎": ""})


def norm(value: object) -> str:
    """Comparable form of a name: Persian letters, single spaces, no case."""
    text = unicodedata.normalize("NFKC", str(value)).translate(_ARABIC)
    return " ".join(text.split()).casefold()


def _squash(value: str) -> str:
    return norm(value).replace(" ", "").replace("-", "")


def cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime):
        value = value.date() if value.time() == time() else value
    return " ".join(unicodedata.normalize("NFKC", str(value)).translate(_ARABIC).split())


WEEKDAYS = {
    _squash(n): i
    for i, names in enumerate(
        (
            ("شنبه", "saturday", "sat"),
            ("یکشنبه", "یک شنبه", "sunday", "sun"),
            ("دوشنبه", "دو شنبه", "monday", "mon"),
            ("سه شنبه", "سهشنبه", "tuesday", "tue"),
            ("چهارشنبه", "چهار شنبه", "wednesday", "wed"),
            ("پنجشنبه", "پنج شنبه", "thursday", "thu"),
            ("جمعه", "friday", "fri"),
        )
    )
    for n in names
}
RELATIONSHIPS = {
    _squash(k): v
    for k, v in (
        ("پدر", "father"),
        ("مادر", "mother"),
        ("سرپرست قانونی", "legal_guardian"),
        ("سرپرست", "legal_guardian"),
        ("قیم", "legal_guardian"),
        ("سایر", "other"),
        ("دیگر", "other"),
        ("father", "father"),
        ("mother", "mother"),
        ("legal guardian", "legal_guardian"),
        ("other", "other"),
    )
}
HOLIDAY_KINDS = {
    _squash(k): v
    for k, v in (
        ("رسمی", "official"),
        ("مدرسه", "school"),
        ("مدرسهای", "school"),
        ("official", "official"),
        ("school", "school"),
    )
}
YES = {_squash(v) for v in ("بله", "آری", "اره", "yes", "true", "1", "✓", "فعال")}
NO = {_squash(v) for v in ("", "خیر", "نه", "no", "false", "0", "غیرفعال")}


def parse_clock(value: object) -> str | None:
    """ "07:30", "۷:۳۰", "0730", an Excel time or a fraction of a day -> "07:30"."""
    if isinstance(value, datetime):
        value = value.time()
    if isinstance(value, time):
        return f"{value.hour:02d}:{value.minute:02d}"
    if isinstance(value, float) and 0 <= value < 1:
        minutes = round(value * 24 * 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    text = latin_digits(cell_text(value)).replace(".", ":").replace("\u066b", ":")
    m = re.fullmatch(r"(\d{1,2}):?(\d{2})(?::00)?", text) or re.fullmatch(r"(\d{1,2})", text)
    if m is None:
        return None
    hour, minute = int(m.group(1)), int(m.group(2)) if m.lastindex == 2 else 0
    if (hour, minute) == (24, 0):
        return "24:00"
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"


def parse_int(value: object) -> int | None:
    text = latin_digits(cell_text(value))
    return int(text) if re.fullmatch(r"\d{1,6}", text) else None


# --- Reading the file -----------------------------------------------------------------------


class FileProblemError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class ParsedRow:
    sheet: str
    number: int
    raw: dict[str, Any]  # cell values by column key (dates and times as Excel gave them)
    missing_columns: list[str] = field(default_factory=list)

    def text(self, key: str) -> str:
        return cell_text(self.raw.get(key))


def _match_sheet(title: str) -> Sheet | None:
    t = _squash(title)
    for s in SHEETS:
        if t in {_squash(s.title), _squash(s.key), *(_squash(a) for a in s.aliases)}:
            return s
    return None


def parse_workbook(data: bytes) -> list[ParsedRow]:
    """Every non-empty data row of the known sheets, in import order."""
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:  # openpyxl raises many types for malformed files
        raise FileProblemError("not_xlsx") from None
    found: dict[str, list[ParsedRow]] = {}
    try:
        for ws in wb.worksheets:
            spec = _match_sheet(ws.title)
            if spec is None or spec.key in found:
                continue
            rows = ws.iter_rows(values_only=True)
            header = next(rows, None)
            if header is None:
                continue
            columns: dict[str, int] = {}
            for index, cell in enumerate(header):
                label = _squash(cell_text(cell).rstrip("*"))
                for col in spec.columns:
                    names = {
                        _squash(col.header),
                        _squash(col.key),
                        *(_squash(a) for a in col.aliases),
                    }
                    if label in names and col.key not in columns:
                        columns[col.key] = index
            missing = [c.header for c in spec.columns if c.required and c.key not in columns]
            out: list[ParsedRow] = []
            for number, raw in enumerate(rows, start=2):
                values = {k: raw[i] if i < len(raw) else None for k, i in columns.items()}
                if not any(cell_text(v) for v in values.values()):
                    continue
                out.append(ParsedRow(spec.key, number, values, missing))
            found[spec.key] = out
    finally:
        wb.close()
    ordered = [row for key in SHEET_KEYS for row in found.get(key, [])]
    if not found:
        raise FileProblemError("no_known_sheets")
    if not ordered:
        raise FileProblemError("empty_file")
    if len(ordered) > MAX_ROWS:
        raise FileProblemError("too_many_rows")
    return ordered


# --- Applying rows --------------------------------------------------------------------------


class RowProblemError(Exception):
    """One row cannot be imported; `issues` are codes, "code:column" where a column is at fault."""

    def __init__(self, *issues: str) -> None:
        super().__init__(issues[0] if issues else "invalid")
        self.issues = list(issues)


class SessionLostError(RuntimeError):
    """A service rolled back the whole transaction: the run must stop, not carry on half-done."""


@dataclass
class Outcome:
    status: str  # created | skipped
    notes: list[str] = field(default_factory=list)
    user_id: uuid.UUID | None = None
    new_password: str | None = None
    role: str | None = None


@dataclass
class Run:
    db: Session
    school: School
    actor_id: uuid.UUID
    dry_run: bool
    allowed: set[str]
    make_password: Callable[[], tuple[str, str]]  # -> (clear text, hash)

    @property
    def tid(self) -> uuid.UUID:
        return self.school.tenant_id

    # Lookups. Each reads the database, so rows created earlier in this run are found too.

    def year(self, name: str, column: str) -> AcademicYear:
        if not name:
            raise RowProblemError(f"required:{column}")
        for y in self.db.scalars(
            select(AcademicYear).where(
                AcademicYear.tenant_id == self.tid, AcademicYear.school_id == self.school.id
            )
        ):
            if norm(y.name) == norm(name):
                return y
        raise RowProblemError(f"year_unknown:{column}")

    def grade(self, value: str, column: str) -> GradeLevel:
        level = parse_int(value)
        for g in self.db.scalars(
            select(GradeLevel).where(
                GradeLevel.tenant_id == self.tid, GradeLevel.school_id == self.school.id
            )
        ):
            if (level is not None and g.level == level) or norm(g.name) == norm(value):
                return g
        raise RowProblemError(f"grade_unknown:{column}")

    def field_row(self, value: str, column: str) -> Field:
        for f in self.db.scalars(
            select(Field).where(Field.tenant_id == self.tid, Field.school_id == self.school.id)
        ):
            if f.code == value.lower() or norm(f.name) == norm(value):
                return f
        raise RowProblemError(f"field_unknown:{column}")

    def subject(self, value: str, column: str) -> Subject:
        if not value:
            raise RowProblemError(f"required:{column}")
        subjects = list(
            self.db.scalars(
                select(Subject).where(
                    Subject.tenant_id == self.tid, Subject.school_id == self.school.id
                )
            )
        )
        for s in subjects:
            if s.code == value.strip().lower():
                return s
        named = [s for s in subjects if norm(s.name) == norm(value)]
        if len(named) == 1:
            return named[0]
        raise RowProblemError(
            f"subject_ambiguous:{column}" if named else f"subject_unknown:{column}"
        )

    def classroom(self, name: str, year_name: str, column: str, year_column: str) -> Classroom:
        if not name:
            raise RowProblemError(f"required:{column}")
        query = select(Classroom).where(
            Classroom.tenant_id == self.tid, Classroom.school_id == self.school.id
        )
        if year_name:
            query = query.where(Classroom.academic_year_id == self.year(year_name, year_column).id)
        else:
            query = query.join(AcademicYear, AcademicYear.id == Classroom.academic_year_id).where(
                AcademicYear.status != "archived"
            )
        matches = [c for c in self.db.scalars(query) if norm(c.name) == norm(name)]
        if len(matches) > 1:
            raise RowProblemError(f"class_ambiguous:{year_column}")
        if not matches:
            raise RowProblemError(f"class_unknown:{column}")
        return matches[0]

    def member(self, email: str, role: str, column: str) -> User:
        user = self.db.scalar(select(User).where(User.email == email))
        if user is None or academics._active_member(self.db, self.school, user.id, role) is None:
            raise RowProblemError(
                f"teacher_unknown:{column}" if role == "teacher" else f"student_unknown:{column}"
            )
        return user


def _email(row: ParsedRow, key: str, header: str) -> str:
    raw = row.text(key)
    if not raw:
        raise RowProblemError(f"required:{header}")
    try:
        return normalize_email(validate_email(raw, check_deliverability=False).normalized)
    except EmailNotValidError:
        raise RowProblemError(f"email_invalid:{header}") from None


def _required(row: ParsedRow, col: Col, max_len: int = 100) -> str:
    value = row.text(col.key)
    if not value:
        raise RowProblemError(f"required:{col.header}")
    if len(value) > max_len:
        raise RowProblemError(f"too_long:{col.header}")
    return value


def _date(row: ParsedRow, col: Col, *, required: bool = True) -> date | None:
    raw = row.raw.get(col.key)
    if not cell_text(raw):
        if required:
            raise RowProblemError(f"required:{col.header}")
        return None
    value = parse_jalali(raw if not isinstance(raw, str) else cell_text(raw))
    if value is None:
        raise RowProblemError(f"date_invalid:{col.header}")
    return value


def _col(sheet: str, key: str) -> Col:
    return next(c for c in SHEETS_BY_KEY[sheet].columns if c.key == key)


def _code(value: str, header: str) -> str:
    code = value.strip().lower()
    if not re.fullmatch(CODE_PATTERN, code):
        raise RowProblemError(f"code_invalid:{header}")
    return code


# Each handler imports one row and says what it did, or raises RowProblemError / AppError.


def _years(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["years"].columns}
    name = _required(row, cols["name"])
    starts, ends = _date(row, cols["starts_on"]), _date(row, cols["ends_on"])
    active_text = _squash(row.text("active"))
    if active_text not in YES and active_text not in NO:
        raise RowProblemError(f"yes_no:{cols['active'].header}")
    assert starts is not None and ends is not None  # noqa: S101 - required above
    if ends <= starts:
        raise RowProblemError(f"date_order:{cols['ends_on'].header}")
    existing = next(
        (
            y
            for y in run.db.scalars(
                select(AcademicYear).where(
                    AcademicYear.tenant_id == run.tid, AcademicYear.school_id == run.school.id
                )
            )
            if norm(y.name) == norm(name)
        ),
        None,
    )
    if existing is not None:
        return Outcome("skipped", ["exists"])
    year = academics.create_year(
        run.db, run.school, AcademicYearCreate(name=name, starts_on=starts, ends_on=ends)
    )
    if active_text in YES:
        academics.activate_year(run.db, run.school, year.id)
        return Outcome("created", ["activates_year"])
    return Outcome("created")


def _grades(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["grades"].columns}
    name = _required(row, cols["name"])
    level = parse_int(row.text("level"))
    if level is None or not 1 <= level <= 12:
        raise RowProblemError(f"level_invalid:{cols['level'].header}")
    if run.db.scalar(
        select(GradeLevel.id).where(
            GradeLevel.tenant_id == run.tid,
            GradeLevel.school_id == run.school.id,
            GradeLevel.level == level,
        )
    ):
        return Outcome("skipped", ["exists"])
    academics.create_grade_level(run.db, run.school, GradeLevelCreate(name=name, level=level))
    return Outcome("created")


def _fields(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["fields"].columns}
    name = _required(row, cols["name"])
    code = _code(_required(row, cols["code"], 63), cols["code"].header)
    if run.db.scalar(
        select(Field.id).where(
            Field.tenant_id == run.tid, Field.school_id == run.school.id, Field.code == code
        )
    ):
        return Outcome("skipped", ["exists"])
    academics.create_field(run.db, run.school, FieldCreate(name=name, code=code))
    return Outcome("created")


def _subjects(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["subjects"].columns}
    name = _required(row, cols["name"])
    code = _code(_required(row, cols["code"], 63), cols["code"].header)
    grade = run.grade(row.text("grade"), cols["grade"].header) if row.text("grade") else None
    if run.db.scalar(
        select(Subject.id).where(
            Subject.tenant_id == run.tid, Subject.school_id == run.school.id, Subject.code == code
        )
    ):
        return Outcome("skipped", ["exists"])
    academics.create_subject(
        run.db,
        run.school,
        SubjectCreate(name=name, code=code, grade_level_id=grade.id if grade else None),
    )
    return Outcome("created")


def _classes(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["classes"].columns}
    name = _required(row, cols["name"])
    year = run.year(row.text("year"), cols["year"].header)
    grade = run.grade(_required(row, cols["grade"]), cols["grade"].header)
    fld = run.field_row(row.text("field"), cols["field"].header) if row.text("field") else None
    capacity = 35
    if row.text("capacity"):
        parsed = parse_int(row.text("capacity"))
        if parsed is None or not 1 <= parsed <= 200:
            raise RowProblemError(f"capacity_invalid:{cols['capacity'].header}")
        capacity = parsed
    for c in run.db.scalars(
        select(Classroom).where(
            Classroom.tenant_id == run.tid, Classroom.academic_year_id == year.id
        )
    ):
        if norm(c.name) == norm(name):
            return Outcome("skipped", ["exists"])
    academics.create_classroom(
        run.db,
        run.school,
        ClassroomCreate(
            academic_year_id=year.id,
            grade_level_id=grade.id,
            field_id=fld.id if fld else None,
            name=name,
            capacity=capacity,
        ),
    )
    return Outcome("created")


def _courses(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["courses"].columns}
    title = _required(row, cols["title"], 150)
    year = run.year(row.text("year"), cols["year"].header)
    subject = run.subject(row.text("subject"), cols["subject"].header)
    grade = run.grade(_required(row, cols["grade"]), cols["grade"].header)
    if subject.grade_level_id is not None and subject.grade_level_id != grade.id:
        raise RowProblemError(f"subject_other_grade:{cols['subject'].header}")
    if run.db.scalar(
        select(Course.id).where(
            Course.tenant_id == run.tid,
            Course.academic_year_id == year.id,
            Course.subject_id == subject.id,
            Course.grade_level_id == grade.id,
        )
    ):
        return Outcome("skipped", ["exists"])
    planning.create_course(
        run.db,
        run.school,
        CourseCreate(
            academic_year_id=year.id,
            subject_id=subject.id,
            grade_level_id=grade.id,
            title=title,
            description=row.text("description") or None,
        ),
    )
    return Outcome("created")


def _person(run: Run, row: ParsedRow, role: str) -> Outcome:
    """Find or create the account and give it `role` at this school."""
    from school_api.modules.billing import entitlements

    name = " ".join(_required(row, NAME, 200).split())
    email = _email(row, "email", EMAIL.header)
    phone: str | None = None
    if row.text("phone"):
        phone = normalize_phone(row.text("phone"))
        if phone is None:
            raise RowProblemError(f"phone_invalid:{PHONE.header}")
    notes: list[str] = []
    password: str | None = None
    user = run.db.scalar(select(User).where(User.email == email))
    if user is not None and not user.is_active:
        raise RowProblemError("account_disabled")
    if user is None:
        if phone is not None and run.db.scalar(select(User.id).where(User.phone == phone)):
            raise RowProblemError(f"phone_taken:{PHONE.header}")
        password, password_hash = run.make_password()
        user = User(
            email=email,
            display_name=name,
            phone=phone,
            password_hash=password_hash,
            must_change_password=True,
        )
        run.db.add(user)
        run.db.flush()
        status = "created"
    else:
        notes.append("existing_account")
        status = "skipped"
    member = run.db.scalar(
        select(Membership).where(
            Membership.tenant_id == run.tid,
            Membership.user_id == user.id,
            Membership.role == role,
            Membership.school_id == run.school.id,
        )
    )
    if member is None:
        if role in ("student", "teacher"):
            entitlements.check(run.db, run.tid, "students" if role == "student" else "teachers")
        run.db.add(
            Membership(tenant_id=run.tid, user_id=user.id, role=role, school_id=run.school.id)
        )
        run.db.flush()
        status = "created"
    elif member.status != "active":
        raise RowProblemError("membership_suspended")
    else:
        notes.append("already_member")
    return Outcome(status, notes, user.id, password, role)


def _teachers(run: Run, row: ParsedRow) -> Outcome:
    return _person(run, row, "teacher")


def _students(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["students"].columns}
    classroom = (
        run.classroom(
            row.text("class"), row.text("year"), cols["class"].header, cols["year"].header
        )
        if row.text("class")
        else None
    )
    outcome = _person(run, row, "student")
    if classroom is None:
        return outcome
    assert outcome.user_id is not None  # noqa: S101
    current = run.db.scalar(
        select(Enrollment).where(
            Enrollment.tenant_id == run.tid,
            Enrollment.academic_year_id == classroom.academic_year_id,
            Enrollment.student_user_id == outcome.user_id,
            Enrollment.status == "active",
        )
    )
    if current is not None:
        if current.classroom_id != classroom.id:
            raise RowProblemError(f"enrolled_elsewhere:{cols['class'].header}")
        outcome.notes.append("already_enrolled")
        return outcome
    academics.enroll(run.db, run.school, classroom.id, outcome.user_id)
    outcome.status = "created"
    return outcome


def _guardians(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["guardians"].columns}
    relationship = RELATIONSHIPS.get(_squash(row.text("relationship")))
    if relationship is None:
        raise RowProblemError(f"relationship_invalid:{cols['relationship'].header}")
    student_email = _email(row, "student", cols["student"].header)
    student = run.member(student_email, "student", cols["student"].header)
    outcome = _person(run, row, "parent_guardian")
    assert outcome.user_id is not None  # noqa: S101
    if outcome.user_id == student.id:
        raise RowProblemError(f"self_guardian:{cols['student'].header}")
    relation = run.db.scalar(
        select(GuardianStudentRelation).where(
            GuardianStudentRelation.tenant_id == run.tid,
            GuardianStudentRelation.guardian_user_id == outcome.user_id,
            GuardianStudentRelation.student_user_id == student.id,
            GuardianStudentRelation.status != "revoked",
        )
    )
    if relation is not None:
        outcome.notes.append("relation_exists")
        return outcome
    run.db.add(
        GuardianStudentRelation(
            tenant_id=run.tid,
            guardian_user_id=outcome.user_id,
            student_user_id=student.id,
            relationship=relationship,
            created_by_user_id=run.actor_id,
        )
    )
    run.db.flush()
    outcome.status = "created"
    return outcome


def _assignment(
    run: Run, classroom: Classroom, subject: Subject, teacher: User, subject_header: str
) -> tuple[TeacherAssignment, bool]:
    existing = run.db.scalar(
        select(TeacherAssignment).where(
            TeacherAssignment.tenant_id == run.tid,
            TeacherAssignment.classroom_id == classroom.id,
            TeacherAssignment.subject_id == subject.id,
            TeacherAssignment.teacher_user_id == teacher.id,
        )
    )
    if existing is not None:
        return existing, False
    if subject.grade_level_id is not None and subject.grade_level_id != classroom.grade_level_id:
        raise RowProblemError(f"subject_other_grade:{subject_header}")
    out = academics.create_assignment(
        run.db,
        run.school,
        TeacherAssignmentCreate(
            classroom_id=classroom.id, subject_id=subject.id, teacher_user_id=teacher.id
        ),
    )
    row = run.db.get(TeacherAssignment, out.id)
    assert row is not None  # noqa: S101
    return row, True


def _assignments(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["assignments"].columns}
    classroom = run.classroom(
        row.text("class"), row.text("year"), cols["class"].header, cols["year"].header
    )
    subject = run.subject(row.text("subject"), cols["subject"].header)
    teacher = run.member(
        _email(row, "teacher", cols["teacher"].header), "teacher", cols["teacher"].header
    )
    _, created = _assignment(run, classroom, subject, teacher, cols["subject"].header)
    return Outcome("created") if created else Outcome("skipped", ["exists"])


def _timetable(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["timetable"].columns}
    schedule_name = _required(row, cols["schedule"])
    year = run.year(row.text("year"), cols["year"].header)
    weekday = WEEKDAYS.get(_squash(row.text("weekday")))
    if weekday is None:
        raise RowProblemError(f"weekday_invalid:{cols['weekday'].header}")
    starts = parse_clock(row.raw.get("starts_at"))
    ends = parse_clock(row.raw.get("ends_at"))
    if starts is None or starts == "24:00":
        raise RowProblemError(f"time_invalid:{cols['starts_at'].header}")
    if ends is None:
        raise RowProblemError(f"time_invalid:{cols['ends_at'].header}")
    if to_minutes(ends) <= to_minutes(starts):
        raise RowProblemError(f"time_order:{cols['ends_at'].header}")
    room = row.text("room") or None
    if room is not None and len(room) > 50:
        raise RowProblemError(f"too_long:{cols['room'].header}")
    classroom = run.classroom(
        row.text("class"), row.text("year"), cols["class"].header, cols["year"].header
    )
    subject = run.subject(row.text("subject"), cols["subject"].header)
    teacher = run.member(
        _email(row, "teacher", cols["teacher"].header), "teacher", cols["teacher"].header
    )
    notes: list[str] = []
    schedule = next(
        (
            s
            for s in run.db.scalars(
                select(Schedule).where(
                    Schedule.tenant_id == run.tid, Schedule.academic_year_id == year.id
                )
            )
            if norm(s.name) == norm(schedule_name)
        ),
        None,
    )
    if schedule is None:
        schedule = planning.create_schedule(
            run.db, run.school, ScheduleCreate(academic_year_id=year.id, name=schedule_name)
        )
        notes.append("schedule_created")
    elif schedule.status == "archived":
        raise RowProblemError(f"schedule_archived:{cols['schedule'].header}")
    assignment, made = _assignment(run, classroom, subject, teacher, cols["subject"].header)
    if made:
        notes.append("assignment_created")
    same = run.db.scalar(
        select(ScheduleEntry.id).where(
            ScheduleEntry.tenant_id == run.tid,
            ScheduleEntry.schedule_id == schedule.id,
            ScheduleEntry.teacher_assignment_id == assignment.id,
            ScheduleEntry.weekday == weekday,
            ScheduleEntry.start_minute == to_minutes(starts),
            ScheduleEntry.end_minute == to_minutes(ends),
        )
    )
    if same is not None:
        return Outcome("skipped", ["exists"])
    planning.create_entry(
        run.db,
        run.school,
        schedule.id,
        EntryCreate(
            teacher_assignment_id=assignment.id,
            weekday=weekday,
            starts_at=starts,
            ends_at=ends,
            room=room,
        ),
    )
    return Outcome("created", notes)


def _holidays(run: Run, row: ParsedRow) -> Outcome:
    cols = {c.key: c for c in SHEETS_BY_KEY["holidays"].columns}
    name = _required(row, cols["name"])
    starts = _date(row, cols["starts_on"])
    ends = _date(row, cols["ends_on"], required=False) or starts
    assert starts is not None and ends is not None  # noqa: S101
    if ends < starts:
        raise RowProblemError(f"date_order:{cols['ends_on'].header}")
    kind = HOLIDAY_KINDS.get(_squash(row.text("kind")) or "مدرسه")
    if kind is None:
        raise RowProblemError(f"holiday_kind_invalid:{cols['kind'].header}")
    for h in run.db.scalars(
        select(Holiday).where(
            Holiday.tenant_id == run.tid,
            Holiday.school_id == run.school.id,
            Holiday.starts_on == starts,
        )
    ):
        if norm(h.name) == norm(name):
            return Outcome("skipped", ["exists"])
    planning.create_holiday(
        run.db,
        run.tid,
        run.school.id,
        HolidayCreate(name=name, kind=kind, starts_on=starts, ends_on=ends),
        run.actor_id,
    )
    return Outcome("created")


HANDLERS: dict[str, Callable[[Run, ParsedRow], Outcome]] = {
    "years": _years,
    "grades": _grades,
    "fields": _fields,
    "subjects": _subjects,
    "classes": _classes,
    "courses": _courses,
    "teachers": _teachers,
    "students": _students,
    "guardians": _guardians,
    "assignments": _assignments,
    "timetable": _timetable,
    "holidays": _holidays,
}

# Service errors that a row can cause, as issue codes.
_APP_ERRORS = {
    "schedule_conflict": "schedule_conflict",
    "plan_limit": "plan_limit",
    "payment_required": "plan_limit",
}
_APP_MESSAGES = (
    ("full", "class_full"),
    ("archived", "archived"),
    ("already", "exists"),
    ("another grade", "subject_other_grade"),
)


def _app_issue(err: AppError) -> str:
    if err.status_code == 402 or err.code in _APP_ERRORS:
        return _APP_ERRORS.get(err.code, "plan_limit")
    message = str(err.message).lower()
    for needle, code in _APP_MESSAGES:
        if needle in message:
            return code
    return "rejected"


@dataclass
class RowResult:
    row: ParsedRow
    label: str
    status: str  # valid | skipped | invalid (dry run); created | linked | skipped | invalid
    issues: list[str]
    outcome: Outcome | None = None


def _label(row: ParsedRow) -> str:
    spec = SHEETS_BY_KEY[row.sheet]
    first = row.text(spec.label_key)
    extra = {
        "timetable": lambda: f"{row.text('class')}، {row.text('weekday')} {row.text('starts_at')}",
        "assignments": lambda: f"{row.text('class')}، {row.text('subject')}",
        "guardians": lambda: f"{first} ← {row.text('student')}",
    }.get(row.sheet)
    text = extra() if extra else first
    return text[:200]


def apply(run: Run, rows: list[ParsedRow]) -> Iterator[RowResult]:
    """Import the rows one by one, each in its own savepoint."""
    db = run.db
    start = db.get_transaction()
    for row in rows:
        label = _label(row)
        if row.sheet not in run.allowed:
            yield RowResult(row, label, "invalid", ["not_allowed"])
            continue
        if row.missing_columns:
            yield RowResult(
                row, label, "invalid", [f"missing_column:{c}" for c in row.missing_columns]
            )
            continue
        savepoint = db.begin_nested()
        try:
            outcome = HANDLERS[row.sheet](run, row)
            savepoint.commit()
        except RowProblemError as problem:
            issues = problem.issues
        except ValidationError:
            issues = ["invalid_value"]
        except AppError as err:
            issues = [_app_issue(err)]
        else:
            if run.dry_run:
                status = "valid" if outcome.status == "created" else "skipped"
            else:
                status = outcome.status
            yield RowResult(row, label, status, outcome.notes, outcome)
            continue
        if db.get_transaction() is not start:
            raise SessionLostError("a service rolled back the transaction")
        if savepoint.is_active:
            savepoint.rollback()
        yield RowResult(row, label, "invalid", issues)


def preview_data(row: ParsedRow) -> dict[str, str]:
    """The row's cells as text for the preview."""
    out: dict[str, str] = {}
    for key, value in row.raw.items():
        if key in ("starts_at", "ends_at"):
            out[key] = parse_clock(value) or cell_text(value)
        elif isinstance(value, datetime | date):
            day = value.date() if isinstance(value, datetime) else value
            # A Jalali date that the spreadsheet turned into a date cell keeps its digits.
            out[key] = (
                f"{day.year}/{day.month:02d}/{day.day:02d}" if day.year <= 1500 else day.isoformat()
            )
        else:
            out[key] = cell_text(value)[:200]
    return out


# --- The template ---------------------------------------------------------------------------

_HEADER_FILL = PatternFill("solid", fgColor="DCE7F5")
_REQUIRED_FILL = PatternFill("solid", fgColor="F9E0B8")
_BOLD = Font(bold=True)


def template(sample: bool = False) -> bytes:
    """The workbook to fill in: a guide sheet, then one sheet per kind of data.

    With `sample`, the data sheets carry the example rows: a complete small school that can be
    uploaded as it is to see the preview.
    """
    wb = openpyxl.Workbook()
    guide = wb.active
    assert guide is not None  # noqa: S101 - a new workbook has one sheet
    guide.title = GUIDE_TITLE
    guide.sheet_view.rightToLeft = True
    guide.column_dimensions["A"].width = 26
    guide.column_dimensions["B"].width = 90
    lines: list[tuple[str, str]] = [
        ("ورود اطلاعات مدرسه با اکسل", ""),
        ("", "هر برگه یک نوع اطلاعات است. برگه‌هایی را که لازم ندارید خالی بگذارید یا حذف کنید."),
        (
            "",
            "ستون‌های نارنجی اجباری‌اند. توضیح هر ستون روی سرستون "
            "آن (نشانگر موش) و در جدول پایین است.",
        ),
        (
            "",
            "تاریخ‌ها شمسی (۱۴۰۵/۰۷/۰۱)، ساعت‌ها ۲۴ ساعته (۰۷:۳۰) و روزها به نام "
            "(شنبه) نوشته می‌شوند؛ رقم فارسی و انگلیسی هر دو پذیرفته است.",
        ),
        (
            "",
            "ترتیب برگه‌ها مهم نیست؛ برنامه آن‌ها را به همین ترتیب وارد می‌کند، پس هر "
            "برگه می‌تواند از چیزی که برگه‌های قبلی می‌سازند استفاده کند.",
        ),
        (
            "",
            "پس از بارگذاری، پیش‌نمایش نشان می‌دهد هر ردیف چه می‌شود و چه خطایی "
            "دارد. تا «ثبت نهایی» را نزنید چیزی تغییر نمی‌کند.",
        ),
        (
            "",
            "چیزی که از قبل وجود دارد (هم‌نام یا هم‌کد) تغییر نمی‌کند و "
            "حذف نمی‌شود؛ فقط «موجود است» گزارش می‌شود.",
        ),
        (
            "",
            "برای حساب‌های تازه رمز موقت ساخته می‌شود که پس از ثبت "
            "فقط یک بار و تا ۲۴ ساعت قابل دریافت است.",
        ),
        ("", ""),
    ]
    for line in lines:
        guide.append(list(line))
    guide["A1"].font = Font(bold=True, size=14)
    for spec in SHEETS:
        guide.append([spec.title, spec.about])
        guide.cell(guide.max_row, 1).font = _BOLD
        for col in spec.columns:
            star = " (اجباری)" if col.required else ""
            guide.append([f"  {col.header}{star}", col.note])
        example = " | ".join(" ، ".join(v for v in r if v) for r in spec.sample)
        guide.append(["  مثال", example])
        guide.append([])
    for row in guide.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    lists = {
        "weekday": '"شنبه,یکشنبه,دوشنبه,سه‌شنبه,چهارشنبه,پنجشنبه,جمعه"',
        "relationship": '"پدر,مادر,سرپرست قانونی,سایر"',
        "active": '"بله,خیر"',
        "kind": '"رسمی,مدرسه"',
    }
    for spec in SHEETS:
        ws = wb.create_sheet(spec.title)
        ws.sheet_view.rightToLeft = True
        ws.append([c.header for c in spec.columns])
        ws.freeze_panes = "A2"
        for index, col in enumerate(spec.columns, start=1):
            cell = ws.cell(1, index)
            cell.font = _BOLD
            cell.fill = _REQUIRED_FILL if col.required else _HEADER_FILL
            if col.note:
                cell.comment = Comment(col.note, "school")
            letter = cell.column_letter
            ws.column_dimensions[letter].width = max(16, min(40, len(col.header) + 10))
            if col.text:
                for r in range(2, 1002):
                    ws.cell(r, index).number_format = "@"
            if col.key in lists and not (spec.key == "years" and col.key == "kind"):
                dv = DataValidation(type="list", formula1=lists[col.key], allow_blank=True)
                dv.error = "یکی از مقدارهای فهرست را انتخاب کنید."
                ws.add_data_validation(dv)
                dv.add(f"{letter}2:{letter}1001")
        if sample:
            for values in spec.sample:
                ws.append(list(values))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
