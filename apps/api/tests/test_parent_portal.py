"""Phase 8: the parent portal.

A guardian sees only children linked to them by an active, school-verified relation. They can
ask the school to link a child (the answer never tells whether the student exists), follow
each child's work, grades, exams, attendance, timetable and live classes, and write to the
child's teachers or the school office.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from school_api.modules.identity.models import User
from tests.conftest import World, auth, grant, login, make_user
from tests.test_assignments import Hw, _published, _send
from tests.test_assignments import hw as _hw  # noqa: F401 - the 6a fixture
from tests.test_notifications import add_guardian, inbox, mark

SECTIONS = (
    "overview",
    "assignments",
    "exams",
    "attendance",
    "timetable",
    "live-sessions",
    "grades",
    "report-card",
    "progress",
    "week",
    "alerts",
    "teachers",
)


@pytest.fixture
def hw(_hw: Hw) -> Hw:  # noqa: F811 - the 6a fixture, under its own name here
    return _hw


def child(client: TestClient, hw: Hw, headers: dict[str, str], sid: str, section: str) -> Any:
    return client.get(hw.t(f"/my-children/{sid}/{section}"), headers=headers)


def set_profile(client: TestClient, hw: Hw, student_id: str, number: str, born: str) -> None:
    r = client.put(
        hw.t(f"/people/{student_id}/profile/student"),
        json={"student_number": number, "birth_date": born},
        headers=hw.owner,
    )
    assert r.status_code == 200, r.text


def new_guardian(db: Session, world: World, client: TestClient, email: str) -> dict[str, str]:
    g = make_user(db, email)
    grant(db, g, world.tenant_a, "parent_guardian")
    db.commit()
    return auth(login(client, email))


# --- Linking a child ---------------------------------------------------------------------------


def test_a_parent_asks_to_link_a_child_and_the_school_checks_it(
    client: TestClient, hw: Hw, db: Session, world: World
) -> None:
    set_profile(client, hw, hw.student_id, "1405001", "2014-03-21")
    gh = new_guardian(db, world, client, "parent@a.example.com")
    url = hw.t("/my-link-requests")
    body = {
        "school_id": str(hw.ac.school.id),
        "student_number": "1405001",
        "relationship": "father",
    }
    wrong = client.post(url, json={**body, "student_birth_date": "2014-01-01"}, headers=gh)
    right = client.post(url, json={**body, "student_birth_date": "2014-03-21"}, headers=gh)
    assert wrong.status_code == 201 and right.status_code == 201
    # The same number again is the same open request; the reply never says who matched.
    assert right.json()["id"] == wrong.json()["id"]
    unknown = client.post(
        url,
        json={**body, "student_number": "9999999", "student_birth_date": "2014-03-21"},
        headers=gh,
    )
    assert unknown.status_code == 201
    assert set(unknown.json()) == set(right.json())
    assert "matched_student_user_id" not in right.json()
    # Students and teachers cannot ask.
    assert (
        client.post(
            url, json={**body, "student_birth_date": "2014-03-21"}, headers=hw.student
        ).status_code
        == 403
    )
    # Requests are reviewed by school staff who manage guardians, not by teachers.
    review = hw.s("/link-requests")
    assert client.get(review, headers=hw.teacher).status_code == 403
    listed = {r["student_number"]: r for r in client.get(review, headers=hw.owner).json()}
    assert listed["1405001"]["matched_student_user_id"] is None  # birth date 2014-01-01
    assert listed["9999999"]["matched_student_user_id"] is None
    rid = listed["1405001"]["id"]
    approve = hw.s(f"/link-requests/{rid}/approve")
    r = client.post(approve, json={"method": "school_records"}, headers=hw.owner)
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_match"

    # The parent corrects the date with a new request (the old one withdrawn).
    assert client.post(hw.t(f"/my-link-requests/{rid}/withdraw"), headers=gh).status_code == 200
    again = client.post(url, json={**body, "student_birth_date": "2014-03-21"}, headers=gh)
    assert again.status_code == 201 and again.json()["id"] != rid
    listed = {r["id"]: r for r in client.get(review, headers=hw.owner).json()}
    assert listed[again.json()["id"]]["matched_student_user_id"] == hw.student_id
    assert listed[again.json()["id"]]["matched_student_name"] == "student"
    assert child(client, hw, gh, hw.student_id, "overview").status_code == 404
    r = client.post(
        hw.s(f"/link-requests/{again.json()['id']}/approve"),
        json={"method": "in_person_documents", "note": "کارت ملی دیده شد"},
        headers=hw.owner,
    )
    assert r.status_code == 200, r.text
    assert (
        client.post(
            hw.s(f"/link-requests/{again.json()['id']}/approve"),
            json={"method": "in_person_documents"},
            headers=hw.owner,
        ).status_code
        == 409
    )
    kids = client.get(hw.t("/my-children"), headers=gh).json()
    assert [k["student_user_id"] for k in kids] == [hw.student_id]
    assert child(client, hw, gh, hw.student_id, "overview").status_code == 200
    assert [n["category"] for n in inbox(client, hw, gh)] == ["guardian_link"]
    # The unknown number is turned down with a reason the parent sees.
    r = client.post(
        hw.s(f"/link-requests/{unknown.json()['id']}/reject"),
        json={"reason": "این شماره در مدرسه ثبت نشده است."},
        headers=hw.owner,
    )
    assert r.status_code == 200
    mine = {m["id"]: m for m in client.get(url, headers=gh).json()}
    assert mine[unknown.json()["id"]]["status"] == "rejected"
    assert mine[unknown.json()["id"]]["decision_reason"] == "این شماره در مدرسه ثبت نشده است."
    actions = db.scalars(
        text("SELECT action FROM audit_events WHERE action LIKE 'guardian_link.%'")
    ).all()
    assert sorted(set(actions)) == [
        "guardian_link.approved",
        "guardian_link.rejected",
        "guardian_link.requested",
    ]


def test_open_requests_are_limited(client: TestClient, hw: Hw, db: Session, world: World) -> None:
    gh = new_guardian(db, world, client, "parent@a.example.com")
    codes = [
        client.post(
            hw.t("/my-link-requests"),
            json={
                "school_id": str(hw.ac.school.id),
                "student_number": f"10{i}",
                "student_birth_date": "2014-03-21",
                "relationship": "mother",
            },
            headers=gh,
        ).status_code
        for i in range(6)
    ]
    assert codes == [201] * 5 + [429]


# --- What a parent sees ------------------------------------------------------------------------


def test_one_parent_follows_several_children_and_nobody_else(
    client: TestClient, hw: Hw, db: Session, world: World
) -> None:
    g, gh = add_guardian(client, db, world, hw.student_id, "mother@a.example.com")
    second = db.get(User, uuid.UUID(hw.student2_id))
    from tests.test_guardian_consent import link, verify

    owner = login(client, "owner@a.example.com")
    assert second is not None
    rel2 = link(client, owner, world, g, second)
    assert verify(client, owner, world, rel2) == 200
    kids = {k["student_user_id"] for k in client.get(hw.t("/my-children"), headers=gh).json()}
    assert kids == {hw.student_id, hw.student2_id}
    for sid in (hw.student_id, hw.student2_id):
        for section in SECTIONS:
            r = child(client, hw, gh, sid, section)
            assert r.status_code == 200, (section, r.text)

    # A child not linked to them, a student of another tenant, or a made-up id: all 404.
    outsider = db.scalar(
        text("SELECT student_user_id FROM enrollments WHERE classroom_id = :c"),
        {"c": hw.ac.class_b},
    )
    for sid in (str(outsider), str(world.student_a.id).replace("-", "")[:0] + str(uuid.uuid4())):
        for section in SECTIONS:
            assert child(client, hw, gh, sid, section).status_code == 404, section
    # Another parent, teachers and students have no children here.
    other = new_guardian(db, world, client, "other@a.example.com")
    for h in (other, hw.teacher, hw.student2):
        assert child(client, hw, h, hw.student_id, "grades").status_code in (403, 404)
    # The other tenant cannot reach this tenant's children.
    owner_b = auth(login(client, "owner@b.example.com"))
    assert child(client, hw, owner_b, hw.student_id, "overview").status_code in (403, 404)

    # Every look at a child's data is recorded.
    looks = db.scalar(
        text("SELECT count(*) FROM audit_events WHERE action = 'guardian.child_viewed'")
    )
    assert looks == 2 * len(SECTIONS)

    # When the school revokes a relation, that child disappears at once.
    client.post(hw.t(f"/guardian-relations/{rel2}/revoke"), headers=auth(owner))
    assert child(client, hw, gh, hw.student2_id, "overview").status_code == 404
    assert child(client, hw, gh, hw.student_id, "overview").status_code == 200


def test_a_parent_sees_work_grades_and_absences_as_the_child_does(
    client: TestClient, hw: Hw, db: Session, world: World
) -> None:
    _, gh = add_guardian(client, db, world, hw.student_id, "mother@a.example.com")
    a = _published(client, hw)
    rows = child(client, hw, gh, hw.student_id, "assignments").json()
    assert [r["id"] for r in rows] == [a["id"]]
    sub = _send(client, hw, a["id"], hw.student).json()["submission"]
    assert child(client, hw, gh, hw.student_id, "grades").json() == []
    url = hw.s(f"/assignments/{a['id']}/submissions/{sub['id']}/grade")
    assert client.post(url, json={"score": 15}, headers=hw.teacher).status_code == 200
    (g,) = child(client, hw, gh, hw.student_id, "grades").json()
    assert (g["source"], g["score"], g["max_score"]) == ("assignment", "15.00", "20.00")
    card = child(client, hw, gh, hw.student_id, "report-card").json()
    assert card["official"] is False and card["overall_percent"] == "75.0"
    assert mark(client, hw, hw.student_id, "absent", note="یادداشت داخلی").status_code == 200
    (rec,) = child(client, hw, gh, hw.student_id, "attendance").json()
    assert rec["status"] == "absent" and "note" not in rec
    ov = child(client, hw, gh, hw.student_id, "overview").json()
    assert ov["absences_30d"] == 1 and ov["average_percent"] == "75.0"
    # The other child in the class is not in this view.
    assert child(client, hw, gh, hw.student2_id, "grades").status_code == 404


# --- Writing to the school ---------------------------------------------------------------------


def test_parents_write_to_their_childs_teacher_or_the_office(
    client: TestClient, hw: Hw, db: Session, world: World
) -> None:
    g, gh = add_guardian(client, db, world, hw.student_id, "mother@a.example.com")
    teachers = child(client, hw, gh, hw.student_id, "teachers").json()
    assert [t["teacher_user_id"] for t in teachers] == [str(world.teacher_a.id)]
    start = hw.t(f"/my-children/{hw.student_id}/conversations")
    t2 = db.scalar(text("SELECT id FROM users WHERE email = 'teacher2@a.example.com'"))
    r = client.post(
        start,
        json={"subject": "تکلیف", "body": "سلام", "teacher_user_id": str(t2)},
        headers=gh,
    )
    assert r.status_code == 422  # not a teacher of this child
    r = client.post(
        start,
        json={
            "subject": "تکلیف فصل ۱",
            "body": "سلام، فرزندم سؤال ۳ را متوجه نشده است.",
            "teacher_user_id": str(world.teacher_a.id),
        },
        headers=gh,
    )
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    assert r.json()["my_side"] == "guardian"
    # The teacher is told and can answer; the other teacher cannot see it.
    assert [n["category"] for n in inbox(client, hw, hw.teacher)] == ["conversation"]
    (c,) = client.get(hw.t("/conversations"), headers=hw.teacher).json()
    assert c["unread"] is True and c["my_side"] == "staff"
    msgs = client.get(hw.t(f"/conversations/{cid}/messages"), headers=hw.teacher).json()
    assert [m["mine"] for m in msgs] == [False]
    assert client.get(hw.t("/conversations"), headers=hw.other_teacher).json() == []
    assert (
        client.get(hw.t(f"/conversations/{cid}/messages"), headers=hw.other_teacher).status_code
        == 404
    )
    assert client.get(hw.t(f"/conversations/{cid}/messages"), headers=hw.student).status_code == 404
    reply = client.post(
        hw.t(f"/conversations/{cid}/messages"),
        json={"body": "حتماً، فردا توضیح می‌دهم."},
        headers=hw.teacher,
    )
    assert reply.status_code == 201
    assert inbox(client, hw, gh)[0]["category"] == "conversation"
    # Staff reading a parent's thread is audited.
    assert db.scalar(text("SELECT count(*) FROM audit_events WHERE action = 'conversation.read'"))
    # Without a teacher, the school office gets it.
    office = client.post(
        start, json={"subject": "مدارک ثبت‌نام", "body": "چه مدارکی لازم است؟"}, headers=gh
    )
    assert office.status_code == 201
    assert [n["category"] for n in inbox(client, hw, hw.owner)] == ["conversation"]
    # Closing stops new messages.
    closed = client.post(hw.t(f"/conversations/{cid}/close"), headers=gh)
    assert closed.status_code == 200 and closed.json()["status"] == "closed"
    late = client.post(hw.t(f"/conversations/{cid}/messages"), json={"body": "x"}, headers=gh)
    assert late.status_code == 409
    # A parent whose link is revoked loses the threads about that child.
    rel = db.scalar(
        text("SELECT id FROM guardian_student_relations WHERE guardian_user_id = :g"), {"g": g.id}
    )
    client.post(hw.t(f"/guardian-relations/{rel}/revoke"), headers=hw.owner)
    assert client.get(hw.t(f"/conversations/{cid}/messages"), headers=gh).status_code == 404
    assert client.post(start, json={"subject": "x", "body": "y"}, headers=gh).status_code == 404
