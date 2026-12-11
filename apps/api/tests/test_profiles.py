"""Student and teacher profiles, and self-service name/phone (phase 3b, D-08)."""

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from school_api.db.context import set_tenant
from school_api.db.session import get_sessionmaker
from school_api.modules.profiles.models import StudentProfile
from tests.conftest import World, auth, grant, login, make_school, make_user


def url(tenant_id: object, path: str) -> str:
    return f"/api/v1/tenants/{tenant_id}{path}"


def test_staff_edit_and_read_profiles(client: TestClient, world: World, db: Session) -> None:
    owner = login(client, "owner@a.example.com")
    tid = world.tenant_a.id
    r = client.put(
        url(tid, f"/people/{world.student_a.id}/profile/student"),
        json={"student_number": "۱۴۰۵۰۰۱", "birth_date": "2014-03-21"},
        headers=auth(owner),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["student"] == {"student_number": "1405001", "birth_date": "2014-03-21"}
    assert body["teacher"] is None and body["can_edit"] is True
    r = client.put(
        url(tid, f"/people/{world.teacher_a.id}/profile/teacher"),
        json={"employee_number": "T-77", "specialty": "ریاضی", "qualification": "کارشناسی ارشد"},
        headers=auth(owner),
    )
    assert r.json()["teacher"]["specialty"] == "ریاضی"
    # a teacher profile cannot be written for a student, nor a student profile for a teacher
    r = client.put(
        url(tid, f"/people/{world.student_a.id}/profile/teacher"),
        json={"employee_number": "x"},
        headers=auth(owner),
    )
    assert r.status_code == 404
    # the number is unique in the tenant
    other = make_user(db, "other-kid@a.example.com")
    grant(db, other, world.tenant_a, "student")
    db.commit()
    r = client.put(
        url(tid, f"/people/{other.id}/profile/student"),
        json={"student_number": "1405001"},
        headers=auth(owner),
    )
    assert r.status_code == 409 and r.json()["error"]["details"] == {"field": "student_number"}
    for bad in ({"birth_date": "2999-01-01"}, {"student_number": "a b"}, {"extra": 1}):
        r = client.put(
            url(tid, f"/people/{other.id}/profile/student"), json=bad, headers=auth(owner)
        )
        assert r.status_code == 422, bad


def test_profile_scope_and_roles(client: TestClient, world: World, db: Session) -> None:
    north = make_school(db, world.tenant_a, "north")
    north_admin = make_user(db, "admin-north@a.example.com")
    grant(db, north_admin, world.tenant_a, "school_admin", school=north)
    db.commit()
    tid = world.tenant_a.id
    path = url(tid, f"/people/{world.student_a.id}/profile")
    # another school's admin: not visible; teacher: no members.read; tenant B: not found
    assert (
        client.get(path, headers=auth(login(client, "admin-north@a.example.com"))).status_code
        == 404
    )
    r = client.put(
        path + "/student",
        json={"student_number": "1"},
        headers=auth(login(client, "admin-north@a.example.com")),
    )
    assert r.status_code == 404
    assert client.get(path, headers=auth(login(client, "teacher@a.example.com"))).status_code == 403
    b = login(client, "owner@b.example.com")
    assert (
        client.get(
            url(world.tenant_b.id, f"/people/{world.student_a.id}/profile"), headers=auth(b)
        ).status_code
        == 404
    )
    # the student reads their own profile, but cannot edit anything
    student = login(client, "student@a.example.com")
    me = client.get(url(tid, "/my-profile"), headers=auth(student)).json()
    assert me["roles"] == ["student"] and me["can_edit"] is False
    assert client.put(path + "/student", json={}, headers=auth(student)).status_code == 403


def test_profile_shows_only_roles_in_the_callers_scope(
    client: TestClient, world: World, db: Session
) -> None:
    """A person who studies at one school and teaches at another (e.g. adult education)."""
    north = make_school(db, world.tenant_a, "north")
    grant(db, world.student_a, world.tenant_a, "teacher", north)
    grant(db, make_user(db, "admin-north@a.example.com"), world.tenant_a, "school_admin", north)
    db.commit()
    path = url(world.tenant_a.id, f"/people/{world.student_a.id}/profile")
    north_view = client.get(path, headers=auth(login(client, "admin-north@a.example.com"))).json()
    assert north_view["roles"] == ["teacher"]
    assert north_view["student"] is None and north_view["teacher"] is not None
    owner_view = client.get(path, headers=auth(login(client, "owner@a.example.com"))).json()
    assert owner_view["roles"] == ["student", "teacher"]


def test_profiles_are_tenant_isolated(client: TestClient, world: World) -> None:
    owner = login(client, "owner@a.example.com")
    client.put(
        url(world.tenant_a.id, f"/people/{world.student_a.id}/profile/student"),
        json={"student_number": "9"},
        headers=auth(owner),
    )
    with get_sessionmaker()() as s:
        assert s.scalar(select(func.count()).select_from(StudentProfile)) == 0
        set_tenant(s, world.tenant_b.id)
        assert s.scalar(select(func.count()).select_from(StudentProfile)) == 0


def test_self_service_name_and_phone(client: TestClient, world: World, db: Session) -> None:
    token = login(client, "teacher@a.example.com")
    r = client.patch(
        "/api/v1/auth/me",
        json={"display_name": "معلم نمونه", "phone": "۰۹۱۲۱۲۳۴۵۶۷"},
        headers=auth(token),
    )
    assert r.status_code == 200, r.text
    assert (r.json()["display_name"], r.json()["phone"]) == ("معلم نمونه", "+989121234567")
    # the number belongs to one account only
    other = login(client, "student@a.example.com")
    r = client.patch("/api/v1/auth/me", json={"phone": "+989121234567"}, headers=auth(other))
    assert r.status_code == 409 and r.json()["error"]["details"] == {"field": "phone"}
    r = client.patch("/api/v1/auth/me", json={"phone": "12"}, headers=auth(other))
    assert r.status_code == 422
    # null removes it; email cannot be changed here
    r = client.patch("/api/v1/auth/me", json={"phone": None}, headers=auth(token))
    assert r.json()["phone"] is None
    assert (
        client.patch(
            "/api/v1/auth/me", json={"email": "x@example.com"}, headers=auth(token)
        ).status_code
        == 422
    )


def test_language_and_theme_preferences(client: TestClient, world: World) -> None:
    token = login(client, "teacher@a.example.com")
    me = client.get("/api/v1/auth/me", headers=auth(token)).json()
    assert (me["locale"], me["theme"]) == ("fa", "system")
    r = client.patch("/api/v1/auth/me", json={"locale": "en", "theme": "dark"}, headers=auth(token))
    assert r.status_code == 200, r.text
    assert (r.json()["locale"], r.json()["theme"]) == ("en", "dark")
    # Kept on the account, so another sign-in gets the same interface.
    again = client.get("/api/v1/auth/me", headers=auth(login(client, "teacher@a.example.com")))
    assert (again.json()["locale"], again.json()["theme"]) == ("en", "dark")
    for bad in ({"locale": "de"}, {"theme": "blue"}, {"locale": None, "theme": "sepia"}):
        assert client.patch("/api/v1/auth/me", json=bad, headers=auth(token)).status_code == 422
