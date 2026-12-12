"""Safeguarding (spec v2 §21.4, §4.1 Counselor): safety reports and counseling notes."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from school_api.modules.tenancy.models import GuardianStudentRelation
from tests.conftest import World, auth, grant, login, main_school, make_school, make_user

T = "/api/v1/tenants/{}"


def _report(school_id: str, **extra: object) -> dict[str, object]:
    return {
        "school_id": school_id,
        "category": "bullying",
        "context": "live_class",
        "description": "Someone keeps writing insults in the class chat.",
        **extra,
    }


def test_a_report_reaches_the_schools_safeguarding_staff_only(
    client: TestClient, db: Session, world: World
) -> None:
    tid = world.tenant_a.id
    school = main_school(db, world.tenant_a)
    admin = make_user(db, "sa@a.example.com")
    grant(db, admin, world.tenant_a, "school_admin", school)
    db.commit()
    base, sid = T.format(tid), str(school.id)
    student = auth(login(client, world.student_a.email))

    r = client.post(
        f"{base}/safety-reports",
        json=_report(sid, subject_user_id=str(world.teacher_a.id)),
        headers=student,
    )
    assert r.status_code == 201, r.text
    report_id = r.json()["id"]
    assert r.json()["status"] == "open" and "description" not in r.json()
    mine = client.get(f"{base}/my-safety-reports", headers=student).json()
    assert [m["id"] for m in mine] == [report_id]

    # The reporter and the teacher do not read the queue; the school admin does.
    for who in (student, auth(login(client, world.teacher_a.email))):
        assert client.get(f"{base}/schools/{sid}/safety-reports", headers=who).status_code == 403
    staff = auth(login(client, admin.email))
    queue = client.get(f"{base}/schools/{sid}/safety-reports", headers=staff).json()
    assert queue[0]["description"].startswith("Someone keeps")
    assert queue[0]["subject_user_id"] == str(world.teacher_a.id)
    assert queue[0]["reporter_name"]

    decide = f"{base}/schools/{sid}/safety-reports/{report_id}/decision"
    assert client.post(decide, json={"status": "resolved"}, headers=staff).status_code == 422
    r = client.post(decide, json={"status": "in_review"}, headers=staff)
    assert r.status_code == 200 and r.json()["handled_at"]
    r = client.post(
        decide, json={"status": "resolved", "resolution": "Spoke with the class."}, headers=staff
    )
    assert r.status_code == 200 and r.json()["status"] == "resolved"
    assert client.post(decide, json={"status": "in_review"}, headers=staff).status_code == 409
    assert client.get(f"{base}/my-safety-reports", headers=student).json()[0]["status"] == (
        "resolved"
    )

    # The audit trail names the report and the decisions, never the text.
    rows = db.execute(
        text(
            "SELECT action, details::text FROM audit_events "
            "WHERE action LIKE 'safeguarding.%' ORDER BY created_at"
        )
    ).all()
    assert [a for a, _ in rows] == [
        "safeguarding.report_filed",
        "safeguarding.reports_viewed",
        "safeguarding.report_decided",
        "safeguarding.report_decided",
    ]
    assert all("insults" not in d for _, d in rows)


def test_reports_are_validated_scoped_and_limited(
    client: TestClient, db: Session, world: World
) -> None:
    tid = world.tenant_a.id
    school = main_school(db, world.tenant_a)
    other = make_school(db, world.tenant_a, "other")
    db.commit()
    base = T.format(tid)
    student = auth(login(client, world.student_a.email))

    # Not one of the student's schools, a school of another tenant, a stranger as subject.
    assert (
        client.post(f"{base}/safety-reports", json=_report(str(other.id)), headers=student)
    ).status_code == 404
    foreign = main_school(db, world.tenant_b)
    db.commit()
    assert (
        client.post(f"{base}/safety-reports", json=_report(str(foreign.id)), headers=student)
    ).status_code == 404
    r = client.post(
        f"{base}/safety-reports",
        json=_report(str(school.id), subject_user_id=str(world.outsider.id)),
        headers=student,
    )
    assert r.status_code == 422
    short = _report(str(school.id), description="too short")
    assert client.post(f"{base}/safety-reports", json=short, headers=student).status_code == 422

    for _ in range(10):
        r = client.post(f"{base}/safety-reports", json=_report(str(school.id)), headers=student)
        assert r.status_code == 201
    r = client.post(f"{base}/safety-reports", json=_report(str(school.id)), headers=student)
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_open_reports"

    # The owner of another tenant cannot read this tenant's queue.
    owner_b = auth(login(client, world.owner_b.email))
    r = client.get(f"{base}/schools/{school.id}/safety-reports", headers=owner_b)
    assert r.status_code in (403, 404)


def test_a_verified_guardian_reports_to_the_childs_school(
    client: TestClient, db: Session, world: World
) -> None:
    school = main_school(db, world.tenant_a)
    parent = make_user(db, "mum@a.example.com")
    grant(db, parent, world.tenant_a, "parent_guardian", school)
    db.add(
        GuardianStudentRelation(
            tenant_id=world.tenant_a.id,
            guardian_user_id=parent.id,
            student_user_id=world.student_a.id,
            relationship="mother",
            status="active",
            verified_at=datetime.now(UTC),
            verification_method="school_records",
        )
    )
    db.commit()
    r = client.post(
        f"{T.format(world.tenant_a.id)}/safety-reports",
        json=_report(str(school.id), category="unknown_contact", context="conversation"),
        headers=auth(login(client, parent.email)),
    )
    assert r.status_code == 201, r.text


def test_counseling_notes_are_for_the_schools_counselors_only(
    client: TestClient, db: Session, world: World
) -> None:
    school = main_school(db, world.tenant_a)
    other = make_school(db, world.tenant_a, "other")
    counselor = make_user(db, "counselor@a.example.com")
    far_counselor = make_user(db, "far@a.example.com")
    principal = make_user(db, "principal@a.example.com")
    grant(db, counselor, world.tenant_a, "counselor", school)
    grant(db, far_counselor, world.tenant_a, "counselor", other)
    grant(db, principal, world.tenant_a, "principal", school)
    db.commit()
    url = (
        f"{T.format(world.tenant_a.id)}/schools/{school.id}"
        f"/students/{world.student_a.id}/counseling-notes"
    )
    mine = auth(login(client, counselor.email))
    r = client.post(
        url, json={"body": "Talked about exam stress.", "follow_up_on": "2026-12-20"}, headers=mine
    )
    assert r.status_code == 201, r.text
    notes = client.get(url, headers=mine).json()
    assert [n["body"] for n in notes] == ["Talked about exam stress."]
    assert notes[0]["follow_up_on"] == "2026-12-20"

    # Stored encrypted; principal, teacher, the student and another school's counselor are out.
    raw = db.execute(text("SELECT body_encrypted FROM counseling_notes")).scalar_one()
    assert "exam stress" not in raw
    for user in (principal, world.teacher_a, world.student_a, world.owner_a):
        assert client.get(url, headers=auth(login(client, user.email))).status_code == 403
    assert client.get(url, headers=auth(login(client, far_counselor.email))).status_code == 403

    # A user who is not a student of the school is not found, even for its counselor.
    not_student = url.replace(str(world.student_a.id), str(world.teacher_a.id))
    assert client.get(not_student, headers=mine).status_code == 404

    actions = (
        db.execute(
            text(
                "SELECT action FROM audit_events WHERE action LIKE 'counseling.%' "
                "ORDER BY created_at"
            )
        )
        .scalars()
        .all()
    )
    assert actions == ["counseling.note_added", "counseling.notes_viewed"]
