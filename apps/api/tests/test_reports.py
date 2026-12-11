"""Multi-level reports: aggregates per school, region and tenant, limited to the caller's scope."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from school_api.modules.tenancy.models import GuardianStudentRelation
from tests.conftest import (
    World,
    auth,
    grant,
    login,
    main_school,
    make_region,
    make_school,
    make_user,
)
from tests.test_phase_3 import Academic, build_academics, s_url, t_url


@pytest.fixture
def academic(client: TestClient, world: World, db: Session) -> Academic:
    token = login(client, "owner@a.example.com")
    return build_academics(client, token, world.tenant_a.id, main_school(db, world.tenant_a))


def _overview(client: TestClient, world: World, email: str) -> Any:
    return client.get(
        t_url(world.tenant_a.id, "/reports/overview"), headers=auth(login(client, email))
    )


def _by_code(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["code"]: s for s in body["schools"]}


def test_counts_follow_the_academic_state(
    client: TestClient, world: World, academic: Academic, db: Session
) -> None:
    tid, sid = world.tenant_a.id, academic.school.id
    owner = auth(login(client, "owner@a.example.com"))
    second = make_user(db, "s2@a.example.com")
    grant(db, second, world.tenant_a, "student")
    guardian = make_user(db, "parent@a.example.com")
    grant(db, guardian, world.tenant_a, "parent_guardian")
    db.add(
        GuardianStudentRelation(
            tenant_id=tid,
            guardian_user_id=guardian.id,
            student_user_id=world.student_a.id,
            relationship="mother",
        )
    )
    db.commit()
    r = client.post(
        s_url(tid, sid, f"/classrooms/{academic.class_a}/enrollments"),
        json={"student_user_id": str(world.student_a.id)},
        headers=owner,
    )
    assert r.status_code == 201
    r = client.post(
        s_url(tid, sid, "/teacher-assignments"),
        json={
            "classroom_id": academic.class_a,
            "subject_id": academic.subject,
            "teacher_user_id": str(world.teacher_a.id),
        },
        headers=owner,
    )
    assert r.status_code == 201

    res = _overview(client, world, "owner@a.example.com")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["tenant_wide"] is True
    main = _by_code(body)["main"]
    assert main["has_active_year"] is True
    assert main["counts"] == {
        "students": 2,
        "teachers": 1,
        "classrooms": 2,
        "enrollments": 1,
        "unenrolled_students": 1,
        "classrooms_without_teacher": 1,
        "guardians_verified": 0,
        "guardians_pending": 1,
    }
    assert body["totals"] == main["counts"]
    # Aggregates only: nothing that names or identifies a person.
    text = res.text
    for person in (world.student_a, second, guardian, world.teacher_a):
        assert str(person.id) not in text and person.email not in text


def test_school_admin_sees_only_own_school(client: TestClient, world: World, db: Session) -> None:
    other = make_school(db, world.tenant_a, "other")
    grant(db, make_user(db, "s-other@a.example.com"), world.tenant_a, "student", other)
    grant(db, make_user(db, "head@a.example.com"), world.tenant_a, "school_admin")
    db.commit()

    owner = _overview(client, world, "owner@a.example.com").json()
    assert set(_by_code(owner)) == {"main", "other"}
    assert owner["totals"]["students"] == 2

    head = _overview(client, world, "head@a.example.com").json()
    assert head["tenant_wide"] is False
    assert set(_by_code(head)) == {"main"}
    assert head["totals"]["students"] == 1
    assert head["regions"] == []


def test_regions_roll_up_their_subtree(client: TestClient, world: World, db: Session) -> None:
    province = make_region(db, world.tenant_a, "fars")
    region = make_region(db, world.tenant_a, "fars-r1", "region", province)
    district = make_region(db, world.tenant_a, "fars-d1", "district", region)
    inside = make_school(db, world.tenant_a, "shiraz-1")
    inside.region_id = district.id
    near = make_school(db, world.tenant_a, "shiraz-2")
    near.region_id = region.id
    # A second region under the same province that the regional admin does not oversee.
    sibling = make_region(db, world.tenant_a, "fars-r2", "region", province)
    far = make_school(db, world.tenant_a, "far")
    far.region_id = sibling.id
    for code, school in (("a", inside), ("b", inside), ("c", near), ("d", far)):
        grant(db, make_user(db, f"st-{code}@a.example.com"), world.tenant_a, "student", school)
    grant(
        db, make_user(db, "regional@a.example.com"), world.tenant_a, "regional_admin", region=region
    )
    db.commit()

    owner = _overview(client, world, "owner@a.example.com").json()
    regions = {r["name"]: r for r in owner["regions"]}
    assert regions["Region fars"]["school_count"] == 3
    assert regions["Region fars"]["counts"]["students"] == 4
    assert regions["Region fars-r1"]["counts"]["students"] == 3
    assert regions["Region fars-d1"]["counts"]["students"] == 2
    assert regions["Region fars-r2"]["counts"]["students"] == 1

    reg = _overview(client, world, "regional@a.example.com")
    assert reg.status_code == 200
    body = reg.json()
    assert set(_by_code(body)) == {"shiraz-1", "shiraz-2"}
    # The province is only partly in scope, so its figure is not shown.
    assert {r["name"] for r in body["regions"]} == {"Region fars-r1", "Region fars-d1"}
    assert body["totals"]["students"] == 3


def test_roles_without_reports_are_refused(client: TestClient, world: World, db: Session) -> None:
    grant(db, make_user(db, "parent@a.example.com"), world.tenant_a, "parent_guardian")
    db.commit()
    for email in ("teacher@a.example.com", "student@a.example.com", "parent@a.example.com"):
        assert _overview(client, world, email).status_code == 403


def test_other_tenant_and_anonymous_cannot_read(client: TestClient, world: World) -> None:
    url = t_url(world.tenant_a.id, "/reports/overview")
    assert client.get(url).status_code == 401
    other = auth(login(client, "owner@b.example.com"))
    assert client.get(url, headers=other).status_code == 404
    assert client.get(url, headers=auth(login(client, "nobody@x.example.com"))).status_code == 404


def test_school_without_active_year_reports_zero_classes(
    client: TestClient, world: World, db: Session
) -> None:
    body = _overview(client, world, "owner@a.example.com").json()
    main = _by_code(body)["main"]
    assert main["has_active_year"] is False
    assert main["counts"]["classrooms"] == 0
    assert main["counts"]["unenrolled_students"] == 1
    assert main_school(db, world.tenant_a).code == "main"


def test_academics_in_another_tenant_do_not_leak(
    client: TestClient, world: World, db: Session
) -> None:
    token = login(client, "owner@b.example.com")
    build_academics(client, token, world.tenant_b.id, main_school(db, world.tenant_b))
    body = _overview(client, world, "owner@a.example.com").json()
    assert body["totals"]["classrooms"] == 0
