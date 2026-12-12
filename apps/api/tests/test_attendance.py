"""Phase 8: the class attendance register."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from school_api.modules.planning.service import school_today
from tests.conftest import World, auth, login
from tests.test_assignments import Hw
from tests.test_assignments import hw as _hw  # noqa: F401 - the 6a fixture
from tests.test_notifications import mark


@pytest.fixture
def hw(_hw: Hw) -> Hw:  # noqa: F811 - the 6a fixture, under its own name here
    return _hw


def sheet(client: TestClient, hw: Hw, headers: dict[str, str], ta: str | None = None) -> object:
    return client.get(
        hw.s("/attendance"),
        params={"teacher_assignment_id": ta or hw.ta, "on_date": str(school_today(hw.ac.school))},
        headers=headers,
    )


def test_a_teacher_marks_their_own_lessons_and_sees_the_class_roster(
    client: TestClient, hw: Hw, db: Session
) -> None:
    r = sheet(client, hw, hw.teacher)
    assert r.status_code == 200, r.text  # type: ignore[attr-defined]
    body = r.json()  # type: ignore[attr-defined]
    assert body["subject_name"] == "ریاضی" and body["classroom_name"] == "۷/۱"
    assert {row["student_user_id"] for row in body["rows"]} == {hw.student_id, hw.student2_id}
    assert all(row["status"] is None for row in body["rows"])

    r = mark(client, hw, hw.student_id, "late", late_minutes=12, note="اتوبوس دیر رسید")
    assert r.status_code == 200, r.text
    row = next(x for x in r.json()["rows"] if x["student_user_id"] == hw.student_id)
    assert (row["status"], row["late_minutes"], row["row_version"]) == ("late", 12, 1)
    # Late needs minutes, and only then.
    assert mark(client, hw, hw.student_id, "late").status_code == 422
    assert mark(client, hw, hw.student_id, "present", late_minutes=3).status_code == 422
    # A student outside the class, or listed twice, is refused.
    other = db.scalar(
        text("SELECT student_user_id FROM enrollments WHERE classroom_id = :c"),
        {"c": hw.ac.class_b},
    )
    assert mark(client, hw, str(other), "present").status_code == 422
    twice = client.put(
        hw.s("/attendance"),
        json={
            "teacher_assignment_id": hw.ta,
            "on_date": str(school_today(hw.ac.school)),
            "marks": [
                {"student_user_id": hw.student_id, "status": "present"},
                {"student_user_id": hw.student_id, "status": "absent"},
            ],
        },
        headers=hw.teacher,
    )
    assert twice.status_code == 422

    # Another teacher's lesson does not exist for them; a student cannot mark at all.
    assert sheet(client, hw, hw.other_teacher).status_code == 404  # type: ignore[attr-defined]
    assert mark(client, hw, hw.student_id, "absent", headers=hw.other_teacher).status_code == 404
    assert mark(client, hw, hw.student_id, "absent", headers=hw.student).status_code == 403

    # A change keeps the old and new status in the audit log.
    assert mark(client, hw, hw.student_id, "present").status_code == 200
    rows = db.execute(
        text(
            "SELECT action, details->>'old_status', details->>'new_status' FROM audit_events"
            " WHERE action LIKE 'attendance.%' ORDER BY created_at"
        )
    ).all()
    assert [tuple(r) for r in rows] == [
        ("attendance.marked", "", "late"),
        ("attendance.changed", "late", "present"),
    ]


def test_teachers_mark_a_week_back_managers_correct_older_days_nobody_marks_tomorrow(
    client: TestClient, hw: Hw
) -> None:
    today = school_today(hw.ac.school)
    assert (
        mark(client, hw, hw.student_id, "absent", on=today - timedelta(days=7)).status_code == 200
    )
    old = today - timedelta(days=8)
    r = mark(client, hw, hw.student_id, "absent", on=old)
    assert r.status_code == 409
    assert mark(client, hw, hw.student_id, "excused", on=old, headers=hw.owner).status_code == 200
    tomorrow = today + timedelta(days=1)
    assert mark(client, hw, hw.student_id, "present", on=tomorrow).status_code == 422
    r = mark(client, hw, hw.student_id, "present", on=tomorrow, headers=hw.owner)
    assert r.status_code == 422


def test_students_see_their_marks_without_the_teachers_notes_and_staff_see_a_summary(
    client: TestClient, hw: Hw, world: World
) -> None:
    today = school_today(hw.ac.school)
    assert mark(client, hw, hw.student_id, "absent", note="تماس با خانه").status_code == 200
    r = mark(client, hw, hw.student_id, "late", on=today - timedelta(days=1), late_minutes=5)
    assert r.status_code == 200
    assert mark(client, hw, hw.student2_id, "present").status_code == 200
    mine = client.get(hw.t("/my-attendance"), headers=hw.student).json()
    assert [(m["status"], m["subject_name"]) for m in mine] == [
        ("absent", "ریاضی"),
        ("late", "ریاضی"),
    ]
    assert all("note" not in m for m in mine)
    # Being present is the normal case: only exceptions are listed.
    assert client.get(hw.t("/my-attendance"), headers=hw.student2).json() == []
    params = {
        "classroom_id": hw.ac.class_a,
        "start": str(today - timedelta(days=30)),
        "end": str(today),
    }
    rows = client.get(hw.s("/attendance/summary"), params=params, headers=hw.teacher).json()
    by = {r["student_user_id"]: r for r in rows}
    assert (by[hw.student_id]["absent"], by[hw.student_id]["late"]) == (1, 1)
    assert by[hw.student2_id]["present"] == 1
    # One row per student, named and in name order, each mark counted once.
    assert len(rows) == 2 and all(r["display_name"] for r in rows)
    assert [r["display_name"] for r in rows] == sorted(r["display_name"] for r in rows)
    assert {k: by[hw.student_id][k] for k in ("present", "absent", "late", "excused")} == {
        "present": 0,
        "absent": 1,
        "late": 1,
        "excused": 0,
    }
    too_long = {**params, "start": str(today - timedelta(days=400))}
    r = client.get(hw.s("/attendance/summary"), params=too_long, headers=hw.teacher)
    assert r.status_code == 422
    # The other tenant reaches none of it.
    owner_b = auth(login(client, "owner@b.example.com"))
    assert client.get(hw.s("/attendance/summary"), params=params, headers=owner_b).status_code in (
        403,
        404,
    )
