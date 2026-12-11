"""Regions, regional scope, academic structure, enrollment and teaching assignments (phase 3)."""

import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from school_api.db.context import set_tenant
from school_api.db.session import get_sessionmaker
from school_api.modules.academics.models import (
    AcademicYear,
    Classroom,
    Enrollment,
    GradeLevel,
    TeacherAssignment,
)
from school_api.modules.audit.models import AuditEvent
from school_api.modules.tenancy.models import School
from tests.conftest import (
    World,
    auth,
    grant,
    login,
    main_school,
    make_region,
    make_school,
    make_user,
    random_uuid,
)


def t_url(tenant_id: object, path: str = "") -> str:
    return f"/api/v1/tenants/{tenant_id}{path}"


def s_url(tenant_id: object, school_id: object, path: str) -> str:
    return t_url(tenant_id, f"/schools/{school_id}{path}")


@dataclass
class Academic:
    """A ready school: active year, grade 7, a subject and two classes (capacity 2 and 30)."""

    school: School
    year: str
    grade: str
    subject: str
    class_a: str
    class_b: str


def build_academics(
    client: TestClient, token: str, tenant_id: uuid.UUID, school: School
) -> Academic:
    h = auth(token)

    def post(path: str, body: dict[str, object]) -> str:
        r = client.post(s_url(tenant_id, school.id, path), json=body, headers=h)
        assert r.status_code == 201, r.text
        return str(r.json()["id"])

    year = post(
        "/academic-years", {"name": "۱۴۰۵-۱۴۰۶", "starts_on": "2026-09-23", "ends_on": "2027-06-21"}
    )
    r = client.post(s_url(tenant_id, school.id, f"/academic-years/{year}/activate"), headers=h)
    assert r.status_code == 200 and r.json()["status"] == "active"
    grade = post("/grade-levels", {"name": "هفتم", "level": 7})
    subject = post("/subjects", {"name": "ریاضی", "code": "math-7", "grade_level_id": grade})
    base = {"academic_year_id": year, "grade_level_id": grade}
    class_a = post("/classrooms", {**base, "name": "۷/۱", "capacity": 2})
    class_b = post("/classrooms", {**base, "name": "۷/۲", "capacity": 30})
    return Academic(school, year, grade, subject, class_a, class_b)


@pytest.fixture
def academic(client: TestClient, world: World, db: Session) -> Academic:
    token = login(client, "owner@a.example.com")
    return build_academics(client, token, world.tenant_a.id, main_school(db, world.tenant_a))


# --- Regions ---------------------------------------------------------------------------------


def test_region_hierarchy_rules(client: TestClient, world: World) -> None:
    h = auth(login(client, "owner@a.example.com"))
    url = t_url(world.tenant_a.id, "/regions")

    def create(kind: str, code: str, parent: str | None = None) -> httpx.Response:
        return client.post(
            url, json={"kind": kind, "name": code, "code": code, "parent_id": parent}, headers=h
        )

    province = create("province", "tehran")
    assert province.status_code == 201
    pid = province.json()["id"]
    assert create("region", "r-1").status_code == 422  # a region needs a province parent
    assert create("province", "p-2", pid).status_code == 422  # a province has no parent
    region = create("region", "r-1", pid)
    assert region.status_code == 201
    assert create("district", "d-1", pid).status_code == 422  # district must sit under a region
    assert create("district", "d-1", region.json()["id"]).status_code == 201
    assert create("province", "tehran").status_code == 409  # duplicate code
    assert create("region", "r-x", random_uuid()).status_code == 404
    listed = client.get(url, headers=h).json()
    assert {r["code"] for r in listed} == {"tehran", "r-1", "d-1"}


def test_region_parent_from_another_tenant_is_not_found(
    client: TestClient, world: World, db: Session
) -> None:
    other = make_region(db, world.tenant_b, "b-province")
    db.commit()
    h = auth(login(client, "owner@a.example.com"))
    r = client.post(
        t_url(world.tenant_a.id, "/regions"),
        json={"kind": "region", "name": "xx", "code": "x-1", "parent_id": str(other.id)},
        headers=h,
    )
    assert r.status_code == 404
    school = main_school(db, world.tenant_a)
    r = client.patch(
        t_url(world.tenant_a.id, f"/schools/{school.id}/region"),
        json={"region_id": str(other.id)},
        headers=h,
    )
    assert r.status_code == 404


def test_assign_school_to_region_is_audited(client: TestClient, world: World, db: Session) -> None:
    region = make_region(db, world.tenant_a, "isfahan")
    db.commit()
    school = main_school(db, world.tenant_a)
    h = auth(login(client, "owner@a.example.com"))
    url = t_url(world.tenant_a.id, f"/schools/{school.id}/region")
    r = client.patch(url, json={"region_id": str(region.id)}, headers=h)
    assert r.status_code == 200 and r.json()["region_id"] == str(region.id)
    assert db.scalar(select(AuditEvent).where(AuditEvent.action == "school.region_changed"))
    teacher = auth(login(client, "teacher@a.example.com"))
    assert client.patch(url, json={"region_id": None}, headers=teacher).status_code == 403


def test_region_code_unique_per_tenant_in_db(db: Session, world: World) -> None:
    make_region(db, world.tenant_a, "same")
    make_region(db, world.tenant_b, "same")  # another tenant may reuse a code
    db.commit()
    with pytest.raises(IntegrityError):
        make_region(db, world.tenant_a, "same")
    db.rollback()


# --- Regional admin scope --------------------------------------------------------------------


@dataclass
class RegionWorld:
    inside: School  # in a district below the admin's province
    outside: School
    admin_email: str


@pytest.fixture
def region_world(world: World, db: Session) -> RegionWorld:
    province = make_region(db, world.tenant_a, "fars")
    region = make_region(db, world.tenant_a, "fars-r1", "region", province)
    district = make_region(db, world.tenant_a, "fars-d1", "district", region)
    inside = make_school(db, world.tenant_a, "shiraz-1")
    inside.region_id = district.id
    outside = make_school(db, world.tenant_a, "elsewhere")
    admin = make_user(db, "regional@a.example.com")
    grant(db, admin, world.tenant_a, "regional_admin", region=province)
    grant(db, make_user(db, "t-in@a.example.com"), world.tenant_a, "teacher", inside)
    grant(db, make_user(db, "t-out@a.example.com"), world.tenant_a, "teacher", outside)
    db.commit()
    return RegionWorld(inside, outside, admin.email)


def test_regional_admin_sees_only_schools_below_the_region(
    client: TestClient, world: World, region_world: RegionWorld
) -> None:
    h = auth(login(client, region_world.admin_email))
    access = client.get(t_url(world.tenant_a.id, "/access"), headers=h).json()
    assert access["school_ids"] == [str(region_world.inside.id)]
    assert len(access["region_ids"]) == 1
    schools = client.get(t_url(world.tenant_a.id, "/schools"), headers=h).json()
    assert [s["code"] for s in schools] == ["shiraz-1"]
    members = client.get(t_url(world.tenant_a.id, "/members"), headers=h).json()["items"]
    assert {m["email"] for m in members} == {"t-in@a.example.com"}


def test_regional_admin_staffs_region_schools_only(
    client: TestClient, world: World, region_world: RegionWorld
) -> None:
    h = auth(login(client, region_world.admin_email))
    url = t_url(world.tenant_a.id, "/members")

    def add(email: str, role: str, school: School | None, **extra: object) -> int:
        body = {
            "email": email,
            "display_name": "Staff",
            "role": role,
            "school_id": str(school.id) if school else None,
            "initial_password": "long-enough-password",
            **extra,
        }
        return client.post(url, json=body, headers=h).status_code

    assert add("p1@a.example.com", "principal", region_world.inside) == 201
    assert add("p2@a.example.com", "principal", region_world.outside) == 403
    assert add("p3@a.example.com", "organization_admin", None) == 403
    regions = client.get(t_url(world.tenant_a.id, "/regions"), headers=h).json()
    assert add("r2@a.example.com", "regional_admin", None, region_id=regions[0]["id"]) == 403


def test_regional_admin_reads_but_does_not_manage_academics(
    client: TestClient, world: World, region_world: RegionWorld
) -> None:
    h = auth(login(client, region_world.admin_email))
    inside = s_url(world.tenant_a.id, region_world.inside.id, "/grade-levels")
    outside = s_url(world.tenant_a.id, region_world.outside.id, "/grade-levels")
    assert client.get(inside, headers=h).status_code == 200
    assert client.get(outside, headers=h).status_code == 404
    body = {"name": "اول", "level": 1}
    assert client.post(inside, json=body, headers=h).status_code == 403


def test_moving_a_school_out_of_the_region_removes_access(
    client: TestClient, world: World, region_world: RegionWorld, db: Session
) -> None:
    h = auth(login(client, region_world.admin_email))
    url = s_url(world.tenant_a.id, region_world.inside.id, "/grade-levels")
    assert client.get(url, headers=h).status_code == 200
    db.get(School, region_world.inside.id).region_id = None  # type: ignore[union-attr]
    db.commit()
    assert client.get(url, headers=h).status_code == 404


def test_regional_role_needs_a_region(client: TestClient, world: World) -> None:
    h = auth(login(client, "owner@a.example.com"))
    body = {
        "email": "reg@a.example.com",
        "display_name": "Reg",
        "role": "regional_admin",
        "initial_password": "long-enough-password",
    }
    url = t_url(world.tenant_a.id, "/members")
    assert client.post(url, json=body, headers=h).status_code == 422
    assert client.post(url, json={**body, "region_id": random_uuid()}, headers=h).status_code == 404
    teacher = {**body, "role": "teacher", "region_id": random_uuid()}
    assert client.post(url, json=teacher, headers=h).status_code == 422


# --- Academic structure ----------------------------------------------------------------------


def test_one_active_year_and_term_rules(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    h = auth(login(client, "owner@a.example.com"))
    sid = academic.school.id
    tid = world.tenant_a.id
    bad = {"name": "x", "starts_on": "2027-01-01", "ends_on": "2026-01-01"}
    assert client.post(s_url(tid, sid, "/academic-years"), json=bad, headers=h).status_code == 422
    nxt = client.post(
        s_url(tid, sid, "/academic-years"),
        json={"name": "۱۴۰۶-۱۴۰۷", "starts_on": "2027-09-23", "ends_on": "2028-06-21"},
        headers=h,
    ).json()["id"]
    assert (
        client.post(s_url(tid, sid, f"/academic-years/{nxt}/activate"), headers=h).status_code
        == 200
    )
    years = {
        y["id"]: y["status"]
        for y in client.get(s_url(tid, sid, "/academic-years"), headers=h).json()
    }
    assert years == {nxt: "active", academic.year: "archived"}
    again = client.post(s_url(tid, sid, f"/academic-years/{academic.year}/activate"), headers=h)
    assert again.status_code == 422  # archived years stay archived
    terms = s_url(tid, sid, f"/academic-years/{nxt}/terms")
    first = {"name": "نیمسال اول", "starts_on": "2027-09-23", "ends_on": "2028-01-20"}
    assert client.post(terms, json=first, headers=h).status_code == 201
    overlap = {"name": "x", "starts_on": "2028-01-01", "ends_on": "2028-03-01"}
    assert client.post(terms, json=overlap, headers=h).status_code == 409
    outside = {"name": "y", "starts_on": "2028-05-01", "ends_on": "2028-08-01"}
    assert client.post(terms, json=outside, headers=h).status_code == 422
    assert len(client.get(terms, headers=h).json()) == 1


def test_database_allows_one_active_year_per_school(
    db: Session, world: World, academic: Academic
) -> None:
    from datetime import date

    db.add(
        AcademicYear(
            tenant_id=world.tenant_a.id,
            school_id=academic.school.id,
            name="dup",
            starts_on=date(2030, 1, 1),
            ends_on=date(2030, 6, 1),
            status="active",
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_parents_must_belong_to_the_same_school(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    other = make_school(db, world.tenant_a, "second")
    db.commit()
    h = auth(login(client, "owner@a.example.com"))
    tid = world.tenant_a.id
    # A grade level of school A cannot be used by a subject or class of school B.
    r = client.post(
        s_url(tid, other.id, "/subjects"),
        json={"name": "x", "code": "x", "grade_level_id": academic.grade},
        headers=h,
    )
    assert r.status_code == 404
    r = client.post(
        s_url(tid, other.id, "/classrooms"),
        json={
            "academic_year_id": academic.year,
            "grade_level_id": academic.grade,
            "name": "x",
        },
        headers=h,
    )
    assert r.status_code == 404
    # And the database refuses it too (composite foreign key), even bypassing the service.
    db.add(
        Classroom(
            tenant_id=tid,
            school_id=other.id,
            academic_year_id=uuid.UUID(academic.year),
            grade_level_id=uuid.UUID(academic.grade),
            name="sneaky",
            capacity=10,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_duplicates_are_conflicts(client: TestClient, world: World, academic: Academic) -> None:
    h = auth(login(client, "owner@a.example.com"))
    sid, tid = academic.school.id, world.tenant_a.id
    dup = client.post(
        s_url(tid, sid, "/grade-levels"), json={"name": "هفتم", "level": 7}, headers=h
    )
    assert dup.status_code == 409
    assert (
        client.post(
            s_url(tid, sid, "/fields"), json={"name": "ریاضی", "code": "math"}, headers=h
        ).status_code
        == 201
    )
    assert (
        client.post(
            s_url(tid, sid, "/fields"), json={"name": "x", "code": "math"}, headers=h
        ).status_code
        == 409
    )
    assert (
        client.post(
            s_url(tid, sid, "/fields"), json={"name": "x", "code": "Bad Code"}, headers=h
        ).status_code
        == 422
    )


# --- Enrollment ------------------------------------------------------------------------------


def _student(db: Session, world: World, email: str, school: School | None = None) -> str:
    u = make_user(db, email)
    grant(db, u, world.tenant_a, "student", school)
    db.commit()
    return str(u.id)


def test_enrollment_rules(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    h = auth(login(client, "owner@a.example.com"))
    tid, sid = world.tenant_a.id, academic.school.id
    s1 = str(world.student_a.id)
    s2 = _student(db, world, "s2@a.example.com")
    s3 = _student(db, world, "s3@a.example.com")
    enroll_a = s_url(tid, sid, f"/classrooms/{academic.class_a}/enrollments")

    def enroll(url: str, student: str) -> httpx.Response:
        return client.post(url, json={"student_user_id": student}, headers=h)

    first = enroll(enroll_a, s1)
    assert first.status_code == 201
    assert enroll(enroll_a, s1).status_code == 409  # one class per student per year
    assert enroll(enroll_a, s2).status_code == 201
    assert enroll(enroll_a, s3).status_code == 409  # capacity 2
    assert enroll(enroll_a, str(world.teacher_a.id)).status_code == 422  # not a student
    assert enroll(enroll_a, str(world.outsider.id)).status_code == 422
    classes = client.get(s_url(tid, sid, "/classrooms"), headers=h).json()
    assert {c["name"]: c["enrolled"] for c in classes} == {"۷/۱": 2, "۷/۲": 0}

    # Transfer s1 to class B: history is kept, the seat in A is freed.
    eid = first.json()["id"]
    moved = client.post(
        s_url(tid, sid, f"/enrollments/{eid}/transfer"),
        json={"classroom_id": academic.class_b},
        headers=h,
    )
    assert moved.status_code == 200 and moved.json()["classroom_id"] == academic.class_b
    roster_a = client.get(enroll_a, headers=h).json()
    assert {(r["student_user_id"], r["status"]) for r in roster_a} == {
        (s1, "transferred"),
        (s2, "active"),
    }
    assert enroll(enroll_a, s3).status_code == 201
    again = client.post(
        s_url(tid, sid, f"/enrollments/{eid}/transfer"),
        json={"classroom_id": academic.class_a},
        headers=h,
    )
    assert again.status_code == 409  # that enrollment already ended
    wid = moved.json()["id"]
    out = client.post(s_url(tid, sid, f"/enrollments/{wid}/withdraw"), headers=h)
    assert out.status_code == 200 and out.json()["ended_at"] is not None
    actions = set(db.scalars(select(AuditEvent.action)).all())
    assert {"enrollment.created", "enrollment.transferred", "enrollment.withdrawn"} <= actions


def test_student_of_another_school_cannot_be_enrolled(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    other = make_school(db, world.tenant_a, "other")
    stranger = _student(db, world, "elsewhere@a.example.com", other)
    h = auth(login(client, "owner@a.example.com"))
    r = client.post(
        s_url(world.tenant_a.id, academic.school.id, f"/classrooms/{academic.class_b}/enrollments"),
        json={"student_user_id": stranger},
        headers=h,
    )
    assert r.status_code == 422


def test_transfer_across_years_is_refused(
    client: TestClient, world: World, academic: Academic
) -> None:
    h = auth(login(client, "owner@a.example.com"))
    tid, sid = world.tenant_a.id, academic.school.id
    year2 = client.post(
        s_url(tid, sid, "/academic-years"),
        json={"name": "next", "starts_on": "2027-09-23", "ends_on": "2028-06-21"},
        headers=h,
    ).json()["id"]
    c = client.post(
        s_url(tid, sid, "/classrooms"),
        json={"academic_year_id": year2, "grade_level_id": academic.grade, "name": "۸/۱"},
        headers=h,
    ).json()["id"]
    e = client.post(
        s_url(tid, sid, f"/classrooms/{academic.class_b}/enrollments"),
        json={"student_user_id": str(world.student_a.id)},
        headers=h,
    ).json()["id"]
    r = client.post(
        s_url(tid, sid, f"/enrollments/{e}/transfer"), json={"classroom_id": c}, headers=h
    )
    assert r.status_code == 422


# --- Teacher assignments and relationship-based access ---------------------------------------


def test_grade_specific_subject_only_for_classes_of_that_grade(
    client: TestClient, world: World, academic: Academic
) -> None:
    h = auth(login(client, "owner@a.example.com"))
    tid, sid = world.tenant_a.id, academic.school.id
    grade8 = client.post(
        s_url(tid, sid, "/grade-levels"), json={"name": "هشتم", "level": 8}, headers=h
    )
    eighth = client.post(
        s_url(tid, sid, "/classrooms"),
        json={
            "academic_year_id": academic.year,
            "grade_level_id": grade8.json()["id"],
            "name": "۸/۱",
            "capacity": 30,
        },
        headers=h,
    ).json()["id"]
    general = client.post(
        s_url(tid, sid, "/subjects"), json={"name": "ورزش", "code": "sport"}, headers=h
    ).json()["id"]
    assign = s_url(tid, sid, "/teacher-assignments")

    def body(classroom: str, subject: str) -> dict[str, str]:
        return {
            "classroom_id": classroom,
            "subject_id": subject,
            "teacher_user_id": str(world.teacher_a.id),
        }

    # Grade 7 maths cannot go to a grade 8 class; it can to a grade 7 class.
    refused = client.post(assign, json=body(eighth, academic.subject), headers=h)
    assert refused.status_code == 422
    assert (
        client.post(assign, json=body(academic.class_a, academic.subject), headers=h).status_code
        == 201
    )
    # A subject without a grade fits any class.
    assert client.post(assign, json=body(eighth, general), headers=h).status_code == 201


def test_teacher_sees_roster_of_own_class_only(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    owner = auth(login(client, "owner@a.example.com"))
    tid, sid = world.tenant_a.id, academic.school.id
    client.post(
        s_url(tid, sid, f"/classrooms/{academic.class_a}/enrollments"),
        json={"student_user_id": str(world.student_a.id)},
        headers=owner,
    )
    assign = s_url(tid, sid, "/teacher-assignments")
    body = {
        "classroom_id": academic.class_a,
        "subject_id": academic.subject,
        "teacher_user_id": str(world.teacher_a.id),
    }
    created = client.post(assign, json=body, headers=owner)
    assert created.status_code == 201
    assert client.post(assign, json=body, headers=owner).status_code == 409
    not_teacher = {**body, "teacher_user_id": str(world.student_a.id)}
    assert client.post(assign, json=not_teacher, headers=owner).status_code == 422

    teacher = auth(login(client, "teacher@a.example.com"))
    own = client.get(
        s_url(tid, sid, f"/classrooms/{academic.class_a}/enrollments"), headers=teacher
    )
    assert own.status_code == 200 and [r["student_user_id"] for r in own.json()] == [
        str(world.student_a.id)
    ]
    other = client.get(
        s_url(tid, sid, f"/classrooms/{academic.class_b}/enrollments"), headers=teacher
    )
    assert other.status_code == 403
    assert client.post(assign, json=body, headers=teacher).status_code == 403  # cannot self-assign

    mine = client.get(t_url(tid, "/my-classes"), headers=teacher).json()
    assert [(c["role"], c["classroom_id"], c["subject_name"]) for c in mine] == [
        ("teacher", academic.class_a, "ریاضی")
    ]
    student = auth(login(client, "student@a.example.com"))
    assert [
        c["classroom_id"] for c in client.get(t_url(tid, "/my-classes"), headers=student).json()
    ] == [academic.class_a]
    # A student never reads a roster.
    r = client.get(s_url(tid, sid, f"/classrooms/{academic.class_a}/enrollments"), headers=student)
    assert r.status_code == 403

    # Removing the assignment removes the access.
    aid = created.json()["id"]
    assert client.delete(f"{assign}/{aid}", headers=owner).status_code == 204
    again = client.get(
        s_url(tid, sid, f"/classrooms/{academic.class_a}/enrollments"), headers=teacher
    )
    assert again.status_code == 403
    assert client.get(t_url(tid, "/my-classes"), headers=teacher).json() == []


def test_suspended_teacher_loses_roster_access(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    owner = auth(login(client, "owner@a.example.com"))
    tid, sid = world.tenant_a.id, academic.school.id
    client.post(
        s_url(tid, sid, "/teacher-assignments"),
        json={
            "classroom_id": academic.class_a,
            "subject_id": academic.subject,
            "teacher_user_id": str(world.teacher_a.id),
        },
        headers=owner,
    )
    teacher = auth(login(client, "teacher@a.example.com"))
    url = s_url(tid, sid, f"/classrooms/{academic.class_a}/enrollments")
    assert client.get(url, headers=teacher).status_code == 200
    from school_api.modules.tenancy.models import Membership

    m = db.scalars(select(Membership).where(Membership.user_id == world.teacher_a.id)).one()
    m.status = "suspended"
    db.commit()
    assert client.get(url, headers=teacher).status_code == 404  # no active membership at all


# --- Scope and cross-tenant ------------------------------------------------------------------


def test_school_admin_manages_only_own_school(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    other = make_school(db, world.tenant_a, "other-school")
    admin = make_user(db, "sa@a.example.com")
    grant(db, admin, world.tenant_a, "school_admin", other)
    db.commit()
    h = auth(login(client, admin.email))
    own = s_url(world.tenant_a.id, other.id, "/grade-levels")
    assert client.post(own, json={"name": "اول", "level": 1}, headers=h).status_code == 201
    foreign = s_url(world.tenant_a.id, academic.school.id, "/grade-levels")
    assert client.get(foreign, headers=h).status_code == 404
    assert client.post(foreign, json={"name": "دوم", "level": 2}, headers=h).status_code == 404


def test_academic_deputy_runs_academics_but_not_membership(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    deputy = make_user(db, "deputy@a.example.com")
    grant(db, deputy, world.tenant_a, "academic_deputy")
    db.commit()
    h = auth(login(client, deputy.email))
    tid, sid = world.tenant_a.id, academic.school.id
    r = client.post(
        s_url(tid, sid, f"/classrooms/{academic.class_b}/enrollments"),
        json={"student_user_id": str(world.student_a.id)},
        headers=h,
    )
    assert r.status_code == 201
    member = {
        "email": "new@a.example.com",
        "display_name": "New",
        "role": "student",
        "school_id": str(sid),
        "initial_password": "long-enough-password",
    }
    assert client.post(t_url(tid, "/members"), json=member, headers=h).status_code == 403


def test_other_tenant_cannot_reach_academics(
    client: TestClient, world: World, academic: Academic
) -> None:
    h = auth(login(client, "owner@b.example.com"))
    sid = academic.school.id
    # Through tenant A's path: no membership there -> 404, same as a missing tenant.
    assert client.get(s_url(world.tenant_a.id, sid, "/classrooms"), headers=h).status_code == 404
    # Through its own tenant's path with A's school id: not a school of B -> 404.
    assert client.get(s_url(world.tenant_b.id, sid, "/classrooms"), headers=h).status_code == 404
    r = client.post(
        s_url(world.tenant_b.id, sid, f"/classrooms/{academic.class_a}/enrollments"),
        json={"student_user_id": str(world.student_a.id)},
        headers=h,
    )
    assert r.status_code == 404


def test_rls_hides_academic_rows_of_other_tenants(world: World, academic: Academic) -> None:
    with get_sessionmaker()() as s:
        for model in (AcademicYear, GradeLevel, Classroom, Enrollment, TeacherAssignment):
            assert (s.scalar(select(func.count()).select_from(model)) or 0) == 0, model
        set_tenant(s, world.tenant_b.id)
        assert (s.scalar(select(func.count()).select_from(Classroom)) or 0) == 0
    with get_sessionmaker()() as s:
        set_tenant(s, world.tenant_b.id)
        s.add(
            GradeLevel(tenant_id=world.tenant_a.id, school_id=academic.school.id, name="x", level=3)
        )
        with pytest.raises(ProgrammingError, match="row-level security"):
            s.flush()


def _run_while_locked(db: Session, call: Callable[[], int]) -> int:
    """Run an API call in a thread while `db` holds row locks; check it waits, then commit."""
    statuses: list[int] = []
    racing = threading.Thread(target=lambda: statuses.append(call()))
    racing.start()
    racing.join(timeout=1.0)
    assert racing.is_alive(), "the request did not wait for the row lock"
    db.commit()
    racing.join(timeout=10)
    assert len(statuses) == 1
    return statuses[0]


def test_concurrent_overlapping_terms_are_serialised(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    h = auth(login(client, "owner@a.example.com"))
    tid, sid = world.tenant_a.id, academic.school.id
    terms = s_url(tid, sid, f"/academic-years/{academic.year}/terms")
    # Another request holds the year and is inserting an overlapping term.
    db.execute(text("SELECT id FROM academic_years WHERE id = :y FOR UPDATE"), {"y": academic.year})
    db.execute(
        text(
            "INSERT INTO terms (id, tenant_id, school_id, academic_year_id, name, starts_on,"
            " ends_on, created_at) VALUES (gen_random_uuid(), :t, :s, :y, 'first',"
            " '2026-09-23', '2027-01-20', now())"
        ),
        {"t": tid, "s": sid, "y": academic.year},
    )
    body = {"name": "second", "starts_on": "2027-01-01", "ends_on": "2027-03-01"}
    status = _run_while_locked(db, lambda: client.post(terms, json=body, headers=h).status_code)
    assert status == 409
    assert [t["name"] for t in client.get(terms, headers=h).json()] == ["first"]


def test_concurrent_transfer_and_withdraw_end_one_enrollment(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    h = auth(login(client, "owner@a.example.com"))
    tid, sid = world.tenant_a.id, academic.school.id
    enroll_a = s_url(tid, sid, f"/classrooms/{academic.class_a}/enrollments")
    eid = client.post(enroll_a, json={"student_user_id": str(world.student_a.id)}, headers=h)
    eid = eid.json()["id"]
    # Another request holds the enrollment and is withdrawing it.
    db.execute(
        text("UPDATE enrollments SET status = 'withdrawn', ended_at = now() WHERE id = :e"),
        {"e": eid},
    )
    status = _run_while_locked(
        db,
        lambda: (
            client.post(
                s_url(tid, sid, f"/enrollments/{eid}/transfer"),
                json={"classroom_id": academic.class_b},
                headers=h,
            ).status_code
        ),
    )
    assert status == 409
    roster_b = client.get(
        s_url(tid, sid, f"/classrooms/{academic.class_b}/enrollments"), headers=h
    ).json()
    assert roster_b == []  # the withdrawn student was not moved into class B


def test_mfa_policy_covers_academic_writes(
    client: TestClient, world: World, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from school_api.core.config import get_settings

    monkeypatch.setattr(get_settings(), "mfa_required_for_admins", True)
    school = main_school(db, world.tenant_a)
    h = auth(login(client, "owner@a.example.com"))
    tid, sid, rand = world.tenant_a.id, school.id, uuid.uuid4()
    writes = [
        ("/academic-years", {"name": "x", "starts_on": "2026-09-23", "ends_on": "2027-06-21"}),
        (f"/enrollments/{rand}/withdraw", {}),
        ("/teacher-assignments", {"teacher_user_id": str(rand)}),
    ]
    for path, body in writes:
        r = client.post(s_url(tid, sid, path), json=body, headers=h)
        assert r.status_code == 403, path
        assert r.json()["error"]["code"] == "mfa_required", path
    # reading stays open to a password-only session
    assert client.get(s_url(tid, sid, "/academic-years"), headers=h).status_code == 200
