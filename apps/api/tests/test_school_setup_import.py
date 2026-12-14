"""One Excel workbook for all of a school's data (D-112): template, dry-run preview, commit."""

import csv
import io
from datetime import date, time
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.jalali import parse_jalali, to_gregorian, to_jalali
from school_api.modules.academics.models import (
    AcademicYear,
    Classroom,
    Enrollment,
    GradeLevel,
    Subject,
    TeacherAssignment,
)
from school_api.modules.identity.models import User
from school_api.modules.imports import setup
from school_api.modules.planning.models import Course, Holiday, Schedule, ScheduleEntry
from school_api.modules.tenancy.models import GuardianStudentRelation, Membership
from tests.conftest import World, auth, grant, login, main_school, make_user
from tests.test_imports import url, work

KIND = "school_setup"


def book(sheets: dict[str, list[list[object]]]) -> bytes:
    """A workbook with the given sheets: {title: [header, row, ...]}."""
    wb = openpyxl.Workbook()
    first = wb.active
    assert first is not None
    wb.remove(first)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def headers(sheet: str) -> list[object]:
    return [c.header for c in setup.SHEETS_BY_KEY[sheet].columns]


def send(client: TestClient, token: str, tenant_id: object, school_id: object, data: bytes) -> Any:
    r = client.post(
        url(tenant_id),
        data={"kind": KIND, "school_id": str(school_id)},
        files={"file": ("school.xlsx", data, setup_media())},
        headers=auth(token),
    )
    return r


def setup_media() -> str:
    return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def detail(client: TestClient, token: str, tenant_id: object, batch_id: str) -> Any:
    r = client.get(url(tenant_id, f"/{batch_id}"), headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


def rows_by(d: Any) -> dict[tuple[str, int], tuple[str, list[str]]]:
    return {(r["sheet"], r["row_number"]): (r["status"], r["issues"]) for r in d["rows"]}


# --- Calendar and cell parsing --------------------------------------------------------------


def test_jalali_conversion_round_trips() -> None:
    assert to_gregorian(1405, 1, 1) == date(2026, 3, 21)
    assert to_gregorian(1405, 9, 23) == date(2026, 12, 14)
    assert to_gregorian(1403, 12, 30) == date(2025, 3, 20)  # a leap Esfand
    with pytest.raises(ValueError):
        to_gregorian(1404, 12, 30)  # 1404 is a common year
    with pytest.raises(ValueError):
        to_gregorian(1405, 7, 31)  # the second half of the year has 30-day months
    day = date(2020, 1, 1)
    for _ in range(3000):
        assert to_gregorian(*to_jalali(day.year, day.month, day.day)) == day
        day = date.fromordinal(day.toordinal() + 1)
    assert parse_jalali("۱۴۰۵/۷/۱") == date(2026, 9, 23)
    assert parse_jalali(" 1405-07-01 ") == date(2026, 9, 23)
    # A spreadsheet that read "1405/07/01" as a date cell keeps the Jalali digits as the year.
    assert parse_jalali(date(1405, 7, 1)) == date(2026, 9, 23)
    assert parse_jalali(date(2026, 9, 23)) is None  # Gregorian is refused, not guessed
    assert parse_jalali("1405/13/01") is None and parse_jalali("hello") is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("07:30", "07:30"),
        ("۷:۳۰", "07:30"),
        ("0730", "07:30"),
        ("8", "08:00"),
        (time(13, 5), "13:05"),
        (0.3125, "07:30"),
        ("24:00", "24:00"),
        ("25:00", None),
        ("7:3", None),
    ],
)
def test_clock_cells(raw: object, expected: str | None) -> None:
    assert setup.parse_clock(raw) == expected


def test_names_are_compared_with_persian_letters() -> None:
    # Arabic yeh and kaf, a zero-width non-joiner and extra spaces do not make a new name.
    assert setup.norm("كلاس  يك") == setup.norm("کلاس یک")
    assert setup.WEEKDAYS[setup._squash("سه‌شنبه")] == 3
    assert setup.WEEKDAYS[setup._squash("سه شنبه")] == 3


def test_template_has_a_guide_and_every_sheet(client: TestClient, world: World) -> None:
    owner = login(client, "owner@a.example.com")
    r = client.get(url(world.tenant_a.id, "/template"), params={"kind": KIND}, headers=auth(owner))
    assert r.status_code == 200
    assert 'filename="school-setup-template.xlsx"' in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == [setup.GUIDE_TITLE, *(s.title for s in setup.SHEETS)]
    ws = wb["برنامه هفتگی"]
    assert [c.value for c in ws[1]] == headers("timetable")
    assert ws.sheet_view.rightToLeft
    # The empty template is a file with known sheets and no rows.
    with pytest.raises(setup.FileProblemError) as err:
        setup.parse_workbook(r.content)
    assert err.value.code == "empty_file"


# --- End to end -----------------------------------------------------------------------------


def test_sample_school_previews_then_imports_everything(
    client: TestClient, world: World, db: Session
) -> None:
    school = main_school(db, world.tenant_a)
    owner = login(client, "owner@a.example.com")
    sample = client.get(
        url(world.tenant_a.id, "/template"),
        params={"kind": KIND, "sample": "true"},
        headers=auth(owner),
    ).content
    r = send(client, owner, world.tenant_a.id, school.id, sample)
    assert r.status_code == 202, r.text
    batch_id = r.json()["id"]
    assert work() == 1

    d = detail(client, owner, world.tenant_a.id, batch_id)
    assert d["status"] == "validated", d
    assert d["invalid_rows"] == 0, [r for r in d["rows"] if r["status"] == "invalid"]
    assert set(d["sheets"]) == set(setup.SHEET_KEYS)
    counts = d["summary"]["validation"]
    assert counts["timetable"] == {"valid": 2} and counts["guardians"] == {"valid": 1}
    first = next(r for r in d["rows"] if r["sheet"] == "years")
    assert first["data"]["starts_on"] == "۱۴۰۵/۰۷/۰۱"
    # A dry run: nothing was written.
    db.expire_all()
    assert db.scalar(select(Classroom).where(Classroom.school_id == school.id)) is None
    assert db.scalar(select(User).where(User.email == "ali.rezaei@school.example.com")) is None

    assert (
        client.post(url(world.tenant_a.id, f"/{batch_id}/commit"), headers=auth(owner)).status_code
        == 202
    )
    assert work() == 1
    d = detail(client, owner, world.tenant_a.id, batch_id)
    assert d["status"] == "committed", d
    assert all(r["status"] in ("created", "skipped", "linked") for r in d["rows"]), d["rows"]
    assert all(r["data"] is None for r in d["rows"])  # preview cells are erased
    assert d["created_accounts"] == 3

    db.expire_all()
    year = db.scalars(select(AcademicYear).where(AcademicYear.school_id == school.id)).one()
    assert (year.name, year.starts_on, year.ends_on, year.status) == (
        "۱۴۰۵-۱۴۰۶",
        date(2026, 9, 23),
        date(2027, 6, 21),
        "active",
    )
    assert {
        g.level for g in db.scalars(select(GradeLevel).where(GradeLevel.school_id == school.id))
    } == {7, 8}
    classroom = db.scalars(select(Classroom).where(Classroom.school_id == school.id)).one()
    assert (classroom.name, classroom.capacity) == ("هفتم ۱", 30)
    student = db.scalars(select(User).where(User.email == "ali.rezaei@school.example.com")).one()
    assert db.scalar(
        select(Enrollment.id).where(
            Enrollment.student_user_id == student.id, Enrollment.classroom_id == classroom.id
        )
    )
    guardian = db.scalars(select(User).where(User.email == "h.rezaei@school.example.com")).one()
    relation = db.scalars(
        select(GuardianStudentRelation).where(
            GuardianStudentRelation.guardian_user_id == guardian.id
        )
    ).one()
    assert (relation.student_user_id, relation.relationship) == (student.id, "father")
    assert db.scalar(
        select(Membership.id).where(
            Membership.user_id == guardian.id, Membership.role == "parent_guardian"
        )
    )
    schedule = db.scalars(select(Schedule).where(Schedule.school_id == school.id)).one()
    assert schedule.status == "draft"
    entries = db.scalars(
        select(ScheduleEntry)
        .where(ScheduleEntry.schedule_id == schedule.id)
        .order_by(ScheduleEntry.weekday)
    ).all()
    assert [(e.weekday, e.start_minute, e.end_minute) for e in entries] == [
        (0, 450, 495),
        (1, 495, 540),
    ]
    assert db.scalars(
        select(TeacherAssignment).where(TeacherAssignment.school_id == school.id)
    ).one()
    assert (
        db.scalars(select(Course).where(Course.school_id == school.id)).one().title
        == "ریاضی پایه هفتم"
    )
    holiday = db.scalars(select(Holiday).where(Holiday.school_id == school.id)).one()
    assert (holiday.kind, holiday.starts_on, holiday.ends_on) == (
        "official",
        date(2027, 3, 21),
        date(2027, 4, 2),
    )

    # Temporary passwords: one line per new account, with the role.
    r = client.post(url(world.tenant_a.id, f"/{batch_id}/credentials"), headers=auth(owner))
    lines = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert lines[0] == ["نام و نام خانوادگی", "ایمیل", "نقش", "رمز موقت"]
    assert sorted(line[2] for line in lines[1:]) == ["دانش‌آموز", "معلم", "ولی"]

    # The same file again changes nothing: every row already exists.
    batch2 = send(client, owner, world.tenant_a.id, school.id, sample).json()["id"]
    work()
    d2 = detail(client, owner, world.tenant_a.id, batch2)
    assert d2["status"] == "invalid" and d2["error"] == "no_valid_rows"
    assert {r["status"] for r in d2["rows"]} == {"skipped"}


def test_row_errors_are_reported_per_sheet_row_and_column(
    client: TestClient, world: World, db: Session
) -> None:
    school = main_school(db, world.tenant_a)
    owner = login(client, "owner@a.example.com")
    data = book(
        {
            "سال‌های تحصیلی": [
                headers("years"),
                ["۱۴۰۵-۱۴۰۶", "1405/07/01", "1406/03/31", "بله"],
                ["بد", "1404/12/30", "1405/03/31", ""],  # no 30 Esfand in 1404
                ["وارونه", "1406/03/31", "1405/07/01", "شاید"],
            ],
            "پایه‌ها": [headers("grades"), ["هفتم", "۷"], ["سیزدهم", "13"]],
            "درس‌ها": [headers("subjects"), ["ریاضی", "MATH-7", "۷"], ["فارسی", "فارسی", ""]],
            "کلاس‌ها": [
                headers("classes"),
                ["هفتم ۱", "۱۴۰۵-۱۴۰۶", "هفتم", "", "1"],
                ["نهم ۱", "۱۴۰۵-۱۴۰۶", "۹", "", ""],
                ["هفتم ۲", "سال ناموجود", "۷", "", ""],
            ],
            "معلمان": [headers("teachers"), ["معلم تازه", "new.teacher@example.com", ""]],
            "دانش‌آموزان": [
                headers("students"),
                ["دانش‌آموز یک", "s1@example.com", "", "هفتم ۱", ""],
                ["دانش‌آموز دو", "s2@example.com", "", "هفتم ۱", ""],  # capacity 1: full
                ["بی‌کلاس", "not-an-email", "", "", ""],
            ],
            "اولیا": [
                headers("guardians"),
                ["ولی یک", "g1@example.com", "", "s1@example.com", "عمو"],
                ["ولی دو", "g2@example.com", "", "nobody@example.com", "مادر"],
            ],
            "برنامه هفتگی": [
                headers("timetable"),
                [
                    "برنامه",
                    "۱۴۰۵-۱۴۰۶",
                    "هفتم ۱",
                    "شنبه",
                    "07:30",
                    "08:15",
                    "math-7",
                    "new.teacher@example.com",
                    "",
                ],
                [
                    "برنامه",
                    "۱۴۰۵-۱۴۰۶",
                    "هفتم ۱",
                    "شنبه",
                    "08:00",
                    "08:45",
                    "math-7",
                    "new.teacher@example.com",
                    "",
                ],
                [
                    "برنامه",
                    "۱۴۰۵-۱۴۰۶",
                    "هفتم ۱",
                    "روز هشتم",
                    "09:00",
                    "08:00",
                    "math-7",
                    "new.teacher@example.com",
                    "",
                ],
                [
                    "برنامه",
                    "۱۴۰۵-۱۴۰۶",
                    "هفتم ۱",
                    "یکشنبه",
                    "09:00",
                    "08:00",
                    "math-7",
                    "new.teacher@example.com",
                    "",
                ],
            ],
            "یک برگه دیگر": [["هر چیزی"], ["نادیده"]],
        }
    )
    batch_id = send(client, owner, world.tenant_a.id, school.id, data).json()["id"]
    work()
    d = detail(client, owner, world.tenant_a.id, batch_id)
    got = rows_by(d)
    assert got[("years", 2)] == ("valid", ["activates_year"])
    assert got[("years", 3)] == ("invalid", ["date_invalid:تاریخ شروع"])
    assert got[("years", 4)] == ("invalid", ["yes_no:فعال"])
    assert got[("grades", 3)] == ("invalid", ["level_invalid:شماره پایه"])
    assert got[("subjects", 2)] == ("valid", [])  # MATH-7 is taken as math-7
    assert got[("subjects", 3)] == ("invalid", ["code_invalid:کد درس"])
    assert got[("classes", 2)] == ("valid", [])  # grade by name
    assert got[("classes", 3)] == ("invalid", ["grade_unknown:پایه"])
    assert got[("classes", 4)] == ("invalid", ["year_unknown:سال تحصیلی"])
    assert got[("students", 2)] == ("valid", [])
    assert got[("students", 3)] == ("invalid", ["class_full"])
    assert got[("students", 4)] == ("invalid", ["email_invalid:ایمیل"])
    assert got[("guardians", 2)] == ("invalid", ["relationship_invalid:نسبت"])
    assert got[("guardians", 3)] == ("invalid", ["student_unknown:ایمیل دانش‌آموز"])
    # The teacher and the class come from earlier sheets of the same file; the assignment is
    # made by the first timetable row.
    assert got[("timetable", 2)] == ("valid", ["schedule_created", "assignment_created"])
    assert got[("timetable", 3)] == ("invalid", ["schedule_conflict"])
    assert got[("timetable", 4)] == ("invalid", ["weekday_invalid:روز هفته"])
    assert got[("timetable", 5)] == ("invalid", ["time_order:ساعت پایان"])
    assert d["summary"]["validation"]["students"] == {"valid": 1, "invalid": 2}

    # Commit: valid rows go in, the rest is left out.
    client.post(url(world.tenant_a.id, f"/{batch_id}/commit"), headers=auth(owner))
    work()
    d = detail(client, owner, world.tenant_a.id, batch_id)
    assert d["status"] == "committed"
    got = rows_by(d)
    assert got[("timetable", 2)][0] == "created" and got[("timetable", 3)][0] == "invalid"
    db.expire_all()
    assert db.scalar(select(Subject.code).where(Subject.school_id == school.id)) == "math-7"
    assert db.scalar(select(User.id).where(User.email == "s2@example.com")) is None


def test_missing_columns_unknown_files_and_rights(
    client: TestClient, world: World, db: Session
) -> None:
    school = main_school(db, world.tenant_a)
    owner = login(client, "owner@a.example.com")
    data = book({"کلاس‌ها": [["نام کلاس", "ظرفیت"], ["هفتم ۱", "30"]]})
    batch_id = send(client, owner, world.tenant_a.id, school.id, data).json()["id"]
    work()
    d = detail(client, owner, world.tenant_a.id, batch_id)
    assert rows_by(d)[("classes", 2)] == (
        "invalid",
        ["missing_column:سال تحصیلی", "missing_column:پایه"],
    )

    other = book({"Sheet": [["a", "b"], ["1", "2"]]})
    batch_id = send(client, owner, world.tenant_a.id, school.id, other).json()["id"]
    work()
    d = detail(client, owner, world.tenant_a.id, batch_id)
    assert (d["status"], d["error"]) == ("invalid", "no_known_sheets")

    # A teacher may not upload a school setup at all.
    teacher = login(client, "teacher@a.example.com")
    assert send(client, teacher, world.tenant_a.id, school.id, data).status_code == 403

    # A counselor-like role that may only add teachers would see other sheets refused per row.
    deputy = make_user(db, "deputy@a.example.com")
    grant(db, deputy, world.tenant_a, "academic_deputy", school=school)
    db.commit()
    token = login(client, "deputy@a.example.com")
    r = send(client, token, world.tenant_a.id, school.id, data)
    if r.status_code == 202:
        allowed = set(r.json()["sheets"])
        assert allowed and allowed <= set(setup.SHEET_KEYS)
        work()
        d = detail(client, token, world.tenant_a.id, r.json()["id"])
        if "classes" not in allowed:
            assert rows_by(d)[("classes", 2)][1][0] == "not_allowed"
    else:
        assert r.status_code == 403
