"""Phase 4: weekly schedules with conflict detection, holidays, the school calendar, the
caller's own timetable, courses and curriculum units."""

from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from school_api.modules.planning.models import ScheduleEntry
from tests.conftest import World, auth, grant, login, main_school, make_school, make_user
from tests.test_phase_3 import Academic, build_academics, s_url, t_url


@dataclass
class Plan:
    academic: Academic
    owner: dict[str, str]
    second_teacher: str
    # Assignments: teacher_a teaches maths to 7/1 and 7/2; the second teacher teaches 7/1.
    math_a: str
    math_b: str
    other_a: str
    schedule: str


@pytest.fixture
def plan(client: TestClient, world: World, db: Session) -> Plan:
    token = login(client, "owner@a.example.com")
    owner = auth(token)
    ac = build_academics(client, token, world.tenant_a.id, main_school(db, world.tenant_a))
    tid, sid = world.tenant_a.id, ac.school.id
    second = make_user(db, "teacher2@a.example.com")
    grant(db, second, world.tenant_a, "teacher")
    db.commit()

    def post(path: str, body: dict[str, object]) -> str:
        r = client.post(s_url(tid, sid, path), json=body, headers=owner)
        assert r.status_code == 201, r.text
        return str(r.json()["id"])

    physics = post("/subjects", {"name": "علوم", "code": "sci-7", "grade_level_id": ac.grade})

    def assign(classroom: str, subject: str, teacher: object) -> str:
        return post(
            "/teacher-assignments",
            {"classroom_id": classroom, "subject_id": subject, "teacher_user_id": str(teacher)},
        )

    math_a = assign(ac.class_a, ac.subject, world.teacher_a.id)
    math_b = assign(ac.class_b, ac.subject, world.teacher_a.id)
    other_a = assign(ac.class_a, physics, second.id)
    schedule = post("/schedules", {"academic_year_id": ac.year, "name": "برنامه نیمسال اول"})
    return Plan(ac, owner, str(second.id), math_a, math_b, other_a, schedule)


def _entry(
    client: TestClient,
    world: World,
    plan: Plan,
    assignment: str,
    weekday: int,
    start: str,
    end: str,
    room: str | None = None,
    schedule: str | None = None,
) -> Any:
    return client.post(
        s_url(
            world.tenant_a.id,
            plan.academic.school.id,
            f"/schedules/{schedule or plan.schedule}/entries",
        ),
        json={
            "teacher_assignment_id": assignment,
            "weekday": weekday,
            "starts_at": start,
            "ends_at": end,
            "room": room,
        },
        headers=plan.owner,
    )


# --- Schedules and conflicts ----------------------------------------------------------------


def test_weekly_schedule_is_recorded_and_listed(
    client: TestClient, world: World, plan: Plan
) -> None:
    r = _entry(client, world, plan, plan.math_a, 0, "07:30", "08:15", "کلاس ۱۰۱")
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["weekday"], body["starts_at"], body["ends_at"]) == (0, "07:30", "08:15")
    assert body["classroom_name"] == "۷/۱" and body["subject_name"] == "ریاضی"
    # Back-to-back periods (half-open ranges) do not clash.
    assert _entry(client, world, plan, plan.math_a, 0, "08:15", "09:00").status_code == 201
    assert _entry(client, world, plan, plan.other_a, 1, "07:30", "08:15").status_code == 201
    listed = client.get(
        s_url(world.tenant_a.id, plan.academic.school.id, f"/schedules/{plan.schedule}/entries"),
        headers=plan.owner,
    )
    assert listed.status_code == 200
    assert [(e["weekday"], e["starts_at"]) for e in listed.json()] == [
        (0, "07:30"),
        (0, "08:15"),
        (1, "07:30"),
    ]


@pytest.mark.parametrize(
    ("assignment", "room", "kinds"),
    [
        ("other_a", None, {"classroom"}),  # same class, another teacher
        ("math_b", None, {"teacher"}),  # same teacher, another class
        ("math_b", "کلاس ۱۰۱", {"teacher", "room"}),
    ],
)
def test_overlapping_slot_is_refused_with_the_clash(
    client: TestClient, world: World, plan: Plan, assignment: str, room: str | None, kinds: set[str]
) -> None:
    first = _entry(client, world, plan, plan.math_a, 2, "10:00", "10:45", "کلاس ۱۰۱")
    assert first.status_code == 201
    r = _entry(client, world, plan, getattr(plan, assignment), 2, "10:30", "11:15", room)
    assert r.status_code == 409, r.text
    error = r.json()["error"]
    assert error["code"] == "schedule_conflict"
    conflicts = error["details"]["conflicts"]
    assert {c["kind"] for c in conflicts} == kinds
    assert {c["entry"]["id"] for c in conflicts} == {first.json()["id"]}


def test_room_clash_between_different_classes_and_teachers(
    client: TestClient, world: World, plan: Plan
) -> None:
    first = _entry(client, world, plan, plan.math_a, 3, "09:00", "09:45", "آزمایشگاه")
    assert first.status_code == 201
    second_class = client.post(
        s_url(world.tenant_a.id, plan.academic.school.id, "/teacher-assignments"),
        json={
            "classroom_id": plan.academic.class_b,
            "subject_id": plan.academic.subject,
            "teacher_user_id": plan.second_teacher,
        },
        headers=plan.owner,
    )
    assert second_class.status_code == 201
    r = _entry(client, world, plan, second_class.json()["id"], 3, "09:15", "10:00", "آزمایشگاه")
    assert r.status_code == 409
    assert [c["kind"] for c in r.json()["error"]["details"]["conflicts"]] == ["room"]
    other_room = _entry(client, world, plan, second_class.json()["id"], 3, "09:15", "10:00", "۲۰۲")
    assert other_room.status_code == 201


def test_database_refuses_overlaps_even_without_the_service(
    client: TestClient, world: World, plan: Plan, db: Session
) -> None:
    r = _entry(client, world, plan, plan.math_a, 4, "08:00", "09:00")
    assert r.status_code == 201
    first = db.get(ScheduleEntry, r.json()["id"])
    assert first is not None
    db.add(
        ScheduleEntry(
            tenant_id=first.tenant_id,
            school_id=first.school_id,
            schedule_id=first.schedule_id,
            teacher_assignment_id=first.teacher_assignment_id,
            classroom_id=first.classroom_id,
            teacher_user_id=first.teacher_user_id,
            weekday=4,
            start_minute=8 * 60 + 30,
            end_minute=9 * 60 + 30,
        )
    )
    with pytest.raises(IntegrityError, match="ex_schedule_entries_classroom_overlap"):
        db.flush()
    db.rollback()


def test_entry_must_match_the_assignment_of_its_classroom_and_teacher(
    client: TestClient, world: World, plan: Plan, db: Session
) -> None:
    """The composite key stops a row from claiming another teacher than its assignment's."""
    r = _entry(client, world, plan, plan.math_a, 5, "08:00", "09:00")
    first = db.get(ScheduleEntry, r.json()["id"])
    assert first is not None
    first.teacher_user_id = world.owner_a.id
    with pytest.raises(IntegrityError, match="fk_schedule_entries_tenant_id_teacher_assignments"):
        db.flush()
    db.rollback()


def test_invalid_slots_are_rejected(client: TestClient, world: World, plan: Plan) -> None:
    assert _entry(client, world, plan, plan.math_a, 0, "09:00", "08:00").status_code == 422
    assert _entry(client, world, plan, plan.math_a, 7, "08:00", "09:00").status_code == 422
    assert _entry(client, world, plan, plan.math_a, 0, "8:00", "09:00").status_code == 422
    assert _entry(client, world, plan, plan.math_a, 0, "25:00", "26:00").status_code == 422


def test_assignment_of_another_year_or_school_is_refused(
    client: TestClient, world: World, plan: Plan, db: Session
) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    year2 = client.post(
        s_url(tid, sid, "/academic-years"),
        json={"name": "۱۴۰۶-۱۴۰۷", "starts_on": "2027-09-23", "ends_on": "2028-06-21"},
        headers=plan.owner,
    ).json()["id"]
    later = client.post(
        s_url(tid, sid, "/schedules"),
        json={"academic_year_id": year2, "name": "سال بعد"},
        headers=plan.owner,
    )
    assert later.status_code == 201
    r = _entry(client, world, plan, plan.math_a, 0, "08:00", "09:00", schedule=later.json()["id"])
    assert r.status_code == 422

    other = make_school(db, world.tenant_a, "second")
    db.commit()
    elsewhere = build_academics(client, login(client, "owner@a.example.com"), tid, other)
    foreign = client.post(
        s_url(tid, other.id, "/teacher-assignments"),
        json={
            "classroom_id": elsewhere.class_a,
            "subject_id": elsewhere.subject,
            "teacher_user_id": str(world.teacher_a.id),
        },
        headers=plan.owner,
    )
    # teacher_a is a teacher of the main school only.
    assert foreign.status_code == 422
    teacher_here = make_user(db, "t-second@a.example.com")
    grant(db, teacher_here, world.tenant_a, "teacher", school=other)
    db.commit()
    foreign = client.post(
        s_url(tid, other.id, "/teacher-assignments"),
        json={
            "classroom_id": elsewhere.class_a,
            "subject_id": elsewhere.subject,
            "teacher_user_id": str(teacher_here.id),
        },
        headers=plan.owner,
    )
    assert foreign.status_code == 201
    r = _entry(client, world, plan, foreign.json()["id"], 0, "08:00", "09:00")
    assert r.status_code == 404


def test_activation_replaces_the_active_schedule_and_archive_freezes_it(
    client: TestClient, world: World, plan: Plan
) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    url = s_url(tid, sid, f"/schedules/{plan.schedule}")
    r = client.patch(url, json={"status": "active"}, headers=plan.owner)
    assert r.status_code == 200 and r.json()["status"] == "active"
    assert client.delete(url, headers=plan.owner).status_code == 409
    newer = client.post(
        s_url(tid, sid, "/schedules"),
        json={"academic_year_id": plan.academic.year, "name": "نسخه دوم"},
        headers=plan.owner,
    ).json()["id"]
    r = client.patch(
        s_url(tid, sid, f"/schedules/{newer}"), json={"status": "active"}, headers=plan.owner
    )
    assert r.status_code == 200
    listed = {
        s["id"]: s["status"]
        for s in client.get(s_url(tid, sid, "/schedules"), headers=plan.owner).json()
    }
    assert listed == {plan.schedule: "archived", newer: "active"}
    # Archived: read-only, and it cannot go back to draft.
    assert _entry(client, world, plan, plan.math_a, 0, "08:00", "09:00").status_code == 409
    assert client.patch(url, json={"status": "draft"}, headers=plan.owner).status_code == 422
    assert client.delete(url, headers=plan.owner).status_code == 204


def test_scheduled_assignment_cannot_be_deleted(
    client: TestClient, world: World, plan: Plan
) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    entry = _entry(client, world, plan, plan.math_a, 0, "08:00", "09:00").json()
    url = s_url(tid, sid, f"/teacher-assignments/{plan.math_a}")
    r = client.delete(url, headers=plan.owner)
    assert r.status_code == 409, r.text
    removed = client.delete(
        s_url(tid, sid, f"/schedules/{plan.schedule}/entries/{entry['id']}"), headers=plan.owner
    )
    assert removed.status_code == 204
    assert client.delete(url, headers=plan.owner).status_code == 204


# --- The caller's own timetable -------------------------------------------------------------


def test_teacher_and_student_see_their_own_week(
    client: TestClient, world: World, plan: Plan, db: Session
) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    r = client.post(
        s_url(tid, sid, f"/classrooms/{plan.academic.class_a}/enrollments"),
        json={"student_user_id": str(world.student_a.id)},
        headers=plan.owner,
    )
    assert r.status_code == 201
    _entry(client, world, plan, plan.math_a, 0, "07:30", "08:15")
    _entry(client, world, plan, plan.math_b, 0, "08:15", "09:00")
    _entry(client, world, plan, plan.other_a, 1, "07:30", "08:15")
    mine = t_url(tid, "/my-timetable")

    def week(email: str) -> list[tuple[int, str, str]]:
        r = client.get(mine, headers=auth(login(client, email)))
        assert r.status_code == 200, r.text
        return [(e["weekday"], e["starts_at"], e["classroom_name"]) for e in r.json()]

    # A draft schedule is not anyone's timetable yet.
    assert week("teacher@a.example.com") == []
    client.patch(
        s_url(tid, sid, f"/schedules/{plan.schedule}"),
        json={"status": "active"},
        headers=plan.owner,
    )
    assert week("teacher@a.example.com") == [(0, "07:30", "۷/۱"), (0, "08:15", "۷/۲")]
    assert week("student@a.example.com") == [(0, "07:30", "۷/۱"), (1, "07:30", "۷/۱")]
    assert week("teacher2@a.example.com") == [(1, "07:30", "۷/۱")]
    assert week("owner@a.example.com") == []


def test_term_schedule_applies_only_during_its_term(
    client: TestClient, world: World, plan: Plan
) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    term = client.post(
        s_url(tid, sid, f"/academic-years/{plan.academic.year}/terms"),
        json={"name": "نیمسال اول", "starts_on": "2026-09-23", "ends_on": "2027-01-20"},
        headers=plan.owner,
    ).json()["id"]
    sched = client.post(
        s_url(tid, sid, "/schedules"),
        json={"academic_year_id": plan.academic.year, "term_id": term, "name": "نیمسال اول"},
        headers=plan.owner,
    ).json()["id"]
    assert _entry(client, world, plan, plan.math_a, 2, "10:00", "11:00", schedule=sched)
    client.patch(
        s_url(tid, sid, f"/schedules/{sched}"), json={"status": "active"}, headers=plan.owner
    )
    h = auth(login(client, "teacher@a.example.com"))
    during = client.get(t_url(tid, "/my-timetable?on=2026-12-12"), headers=h).json()
    after = client.get(t_url(tid, "/my-timetable?on=2027-02-01"), headers=h).json()
    assert [e["schedule_name"] for e in during] == ["نیمسال اول"]
    assert after == []


def test_term_of_another_year_is_refused(client: TestClient, world: World, plan: Plan) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    year2 = client.post(
        s_url(tid, sid, "/academic-years"),
        json={"name": "۱۴۰۶-۱۴۰۷", "starts_on": "2027-09-23", "ends_on": "2028-06-21"},
        headers=plan.owner,
    ).json()["id"]
    term = client.post(
        s_url(tid, sid, f"/academic-years/{year2}/terms"),
        json={"name": "اول", "starts_on": "2027-09-23", "ends_on": "2028-01-20"},
        headers=plan.owner,
    ).json()["id"]
    r = client.post(
        s_url(tid, sid, "/schedules"),
        json={"academic_year_id": plan.academic.year, "term_id": term, "name": "x"},
        headers=plan.owner,
    )
    assert r.status_code == 422


# --- Holidays and calendar ------------------------------------------------------------------


def test_school_and_tenant_holidays(
    client: TestClient, world: World, plan: Plan, db: Session
) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    tenant_holiday = client.post(
        t_url(tid, "/holidays"),
        json={
            "name": "تعطیلات نوروز",
            "kind": "official",
            "starts_on": "2027-03-20",
            "ends_on": "2027-04-02",
        },
        headers=plan.owner,
    )
    assert tenant_holiday.status_code == 201, tenant_holiday.text
    school_holiday = client.post(
        s_url(tid, sid, "/holidays"),
        json={"name": "اردوی مدرسه", "starts_on": "2026-12-15", "ends_on": "2026-12-15"},
        headers=plan.owner,
    )
    assert school_holiday.status_code == 201
    listed = client.get(s_url(tid, sid, "/holidays"), headers=plan.owner).json()
    assert [h["name"] for h in listed] == ["اردوی مدرسه", "تعطیلات نوروز"]
    ranged = client.get(
        s_url(tid, sid, "/holidays?from=2027-01-01&to=2027-12-31"), headers=plan.owner
    ).json()
    assert [h["name"] for h in ranged] == ["تعطیلات نوروز"]
    # A school endpoint cannot remove the tenant's holiday.
    r = client.delete(
        s_url(tid, sid, f"/holidays/{tenant_holiday.json()['id']}"), headers=plan.owner
    )
    assert r.status_code == 404

    # A school admin plans their school, not the whole tenant.
    admin = make_user(db, "school-admin@a.example.com")
    grant(db, admin, world.tenant_a, "school_admin")
    db.commit()
    h = auth(login(client, "school-admin@a.example.com"))
    body = {"name": "x", "starts_on": "2027-01-01", "ends_on": "2027-01-01"}
    assert client.post(t_url(tid, "/holidays"), json=body, headers=h).status_code == 403
    assert client.post(s_url(tid, sid, "/holidays"), json=body, headers=h).status_code == 201
    teacher = auth(login(client, "teacher@a.example.com"))
    assert client.post(s_url(tid, sid, "/holidays"), json=body, headers=teacher).status_code == 403

    bad = {"name": "x", "starts_on": "2027-01-02", "ends_on": "2027-01-01"}
    assert (
        client.post(s_url(tid, sid, "/holidays"), json=bad, headers=plan.owner).status_code == 422
    )


def test_calendar_marks_weekends_holidays_and_terms(
    client: TestClient, world: World, plan: Plan
) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    client.post(
        s_url(tid, sid, f"/academic-years/{plan.academic.year}/terms"),
        json={"name": "نیمسال اول", "starts_on": "2026-09-23", "ends_on": "2027-01-20"},
        headers=plan.owner,
    )
    client.post(
        s_url(tid, sid, "/holidays"),
        json={"name": "اردوی مدرسه", "starts_on": "2026-12-15", "ends_on": "2026-12-15"},
        headers=plan.owner,
    )
    # A student reads the calendar of their school.
    h = auth(login(client, "student@a.example.com"))
    r = client.get(s_url(tid, sid, "/calendar?from=2026-12-11&to=2026-12-15"), headers=h)
    assert r.status_code == 200, r.text
    days = {d["date"]: d for d in r.json()}
    # 2026-12-11 is a Friday (جمعه), 2026-12-12 a Saturday (شنبه).
    assert (days["2026-12-11"]["weekday"], days["2026-12-11"]["weekend"]) == (6, True)
    assert (days["2026-12-12"]["weekday"], days["2026-12-12"]["school_day"]) == (0, True)
    assert days["2026-12-12"]["term_name"] == "نیمسال اول"
    assert days["2026-12-15"]["holidays"] == ["اردوی مدرسه"]
    assert days["2026-12-15"]["school_day"] is False
    assert (
        client.get(
            s_url(tid, sid, "/calendar?from=2026-01-01&to=2026-12-31"), headers=h
        ).status_code
        == 422
    )


# --- Courses and curriculum -----------------------------------------------------------------


def test_course_with_ordered_curriculum_units(client: TestClient, world: World, plan: Plan) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    ac = plan.academic
    body = {
        "academic_year_id": ac.year,
        "subject_id": ac.subject,
        "grade_level_id": ac.grade,
        "title": "ریاضی هفتم",
    }
    course = client.post(s_url(tid, sid, "/courses"), json=body, headers=plan.owner)
    assert course.status_code == 201, course.text
    cid = course.json()["id"]
    assert (
        client.post(s_url(tid, sid, "/courses"), json=body, headers=plan.owner).status_code == 409
    )
    units_url = s_url(tid, sid, f"/courses/{cid}/units")
    ids = []
    for title in ("راهبردهای حل مسئله", "عددهای صحیح", "جبر و معادله"):
        r = client.post(units_url, json={"title": title, "planned_sessions": 6}, headers=plan.owner)
        assert r.status_code == 201
        ids.append(r.json()["id"])
    assert [u["position"] for u in client.get(units_url, headers=plan.owner).json()] == [1, 2, 3]

    r = client.put(
        units_url + "/order", json={"unit_ids": [ids[2], ids[0], ids[1]]}, headers=plan.owner
    )
    assert r.status_code == 200, r.text
    assert [u["title"] for u in r.json()] == ["جبر و معادله", "راهبردهای حل مسئله", "عددهای صحیح"]
    bad = client.put(units_url + "/order", json={"unit_ids": [ids[0], ids[1]]}, headers=plan.owner)
    assert bad.status_code == 422

    assert client.delete(f"{units_url}/{ids[2]}", headers=plan.owner).status_code == 204
    left = client.get(units_url, headers=plan.owner).json()
    assert [(u["position"], u["title"]) for u in left] == [
        (1, "راهبردهای حل مسئله"),
        (2, "عددهای صحیح"),
    ]
    r = client.patch(
        f"{units_url}/{ids[0]}", json={"objectives": "حل مسئله با رسم شکل"}, headers=plan.owner
    )
    assert r.status_code == 200 and r.json()["title"] == "راهبردهای حل مسئله"

    # Teachers read the curriculum but do not edit it.
    teacher = auth(login(client, "teacher@a.example.com"))
    assert client.get(units_url, headers=teacher).status_code == 200
    assert client.post(units_url, json={"title": "x"}, headers=teacher).status_code == 403


def test_course_subject_must_fit_the_grade(client: TestClient, world: World, plan: Plan) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    grade8 = client.post(
        s_url(tid, sid, "/grade-levels"), json={"name": "هشتم", "level": 8}, headers=plan.owner
    ).json()["id"]
    r = client.post(
        s_url(tid, sid, "/courses"),
        json={
            "academic_year_id": plan.academic.year,
            "subject_id": plan.academic.subject,
            "grade_level_id": grade8,
            "title": "x",
        },
        headers=plan.owner,
    )
    assert r.status_code == 422


# --- Isolation ------------------------------------------------------------------------------


def test_other_tenant_cannot_reach_the_plan(client: TestClient, world: World, plan: Plan) -> None:
    tid, sid = world.tenant_a.id, plan.academic.school.id
    _entry(client, world, plan, plan.math_a, 0, "08:00", "09:00")
    h = auth(login(client, "owner@b.example.com"))
    for path in (
        "/schedules",
        f"/schedules/{plan.schedule}/entries",
        "/holidays",
        "/courses",
        "/calendar?from=2026-12-12&to=2026-12-13",
    ):
        assert client.get(s_url(tid, sid, path), headers=h).status_code in (403, 404), path
    # Tenant A's ids under tenant B's own path: not found.
    tb = world.tenant_b.id
    r = client.get(s_url(tb, sid, f"/schedules/{plan.schedule}/entries"), headers=h)
    assert r.status_code == 404
    assert client.get(t_url(tb, "/my-timetable"), headers=h).json() == []


def test_every_tenant_table_has_forced_row_level_security(db: Session) -> None:
    rows = db.execute(
        text(
            """
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'tenant_id'
            WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname != 'tenants'
            """
        )
    ).all()
    tables = {r[0] for r in rows}
    assert {"schedules", "schedule_entries", "holidays", "courses", "curriculum_units"} <= tables
    # audit_events is written for every tenant and the platform; documented in ADR-0003.
    unprotected = sorted(r[0] for r in rows if not (r[1] and r[2]))
    assert unprotected == ["audit_events"]
