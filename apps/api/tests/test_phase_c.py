"""Schools, member management, guardians, support access and MFA (phase C)."""

import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from school_api.core import totp
from school_api.core.config import get_settings
from school_api.modules.audit.models import AuditEvent
from school_api.modules.tenancy.models import Membership
from tests.conftest import (
    PASSWORD,
    World,
    auth,
    grant,
    login,
    main_school,
    make_school,
    make_user,
    random_uuid,
)


def tenant_url(world_tenant_id: object, path: str = "") -> str:
    return f"/api/v1/tenants/{world_tenant_id}{path}"


# --- Schools ---------------------------------------------------------------------------------


def test_owner_creates_and_lists_schools(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    r = client.post(
        tenant_url(world.tenant_a.id, "/schools"),
        json={"name": "دبستان شماره ۲", "code": "branch-2"},
        headers=auth(token),
    )
    assert r.status_code == 201, r.text
    assert r.json()["timezone"] == "Asia/Tehran"
    codes = [
        s["code"]
        for s in client.get(tenant_url(world.tenant_a.id, "/schools"), headers=auth(token)).json()
    ]
    assert sorted(codes) == ["branch-2", "main"]
    dup = client.post(
        tenant_url(world.tenant_a.id, "/schools"),
        json={"name": "x school", "code": "branch-2"},
        headers=auth(token),
    )
    assert dup.status_code == 409


def test_school_validation_and_permissions(client: TestClient, world: World) -> None:
    owner = login(client, "owner@a.example.com")
    bad = client.post(
        tenant_url(world.tenant_a.id, "/schools"),
        json={"name": "x school", "code": "ok-code", "timezone": "Mars/Base"},
        headers=auth(owner),
    )
    assert bad.status_code == 422
    teacher = login(client, "teacher@a.example.com")
    r = client.post(
        tenant_url(world.tenant_a.id, "/schools"),
        json={"name": "x school", "code": "nope"},
        headers=auth(teacher),
    )
    assert r.status_code == 403
    # Schools of tenant B are invisible to A's owner.
    assert (
        client.get(tenant_url(world.tenant_b.id, "/schools"), headers=auth(owner)).status_code
        == 404
    )


# --- Members ---------------------------------------------------------------------------------


def test_owner_adds_new_teacher_who_can_log_in(
    client: TestClient, world: World, db: Session
) -> None:
    owner = login(client, "owner@a.example.com")
    school = main_school(db, world.tenant_a)
    r = client.post(
        tenant_url(world.tenant_a.id, "/members"),
        json={
            "email": "New.Teacher@a.example.com",
            "display_name": "معلم جدید",
            "role": "teacher",
            "school_id": str(school.id),
            "initial_password": "teacher-initial-pass",
        },
        headers=auth(owner),
    )
    assert r.status_code == 201, r.text
    assert r.json()["user_created"] is True
    token = login(client, "new.teacher@a.example.com", "teacher-initial-pass")
    me = client.get("/api/v1/auth/me", headers=auth(token)).json()
    assert me["memberships"][0]["school_id"] == str(school.id)
    granted = db.scalars(
        select(AuditEvent).where(AuditEvent.action == "membership.role_granted")
    ).all()
    assert any(e.details.get("role") == "teacher" for e in granted)


def test_role_scope_rules(client: TestClient, world: World, db: Session) -> None:
    owner = login(client, "owner@a.example.com")
    school = main_school(db, world.tenant_a)
    base = {
        "email": "x@a.example.com",
        "display_name": "x person",
        "initial_password": "long-enough-password",
    }
    url = tenant_url(world.tenant_a.id, "/members")
    # school role without a school, tenant role with a school
    assert (
        client.post(url, json={**base, "role": "teacher"}, headers=auth(owner)).status_code == 422
    )
    assert (
        client.post(
            url,
            json={**base, "role": "organization_admin", "school_id": str(school.id)},
            headers=auth(owner),
        ).status_code
        == 422
    )
    # a school of another tenant is "not found" here
    other = main_school(db, world.tenant_b)
    r = client.post(
        url, json={**base, "role": "teacher", "school_id": str(other.id)}, headers=auth(owner)
    )
    assert r.status_code == 404


def test_org_admin_cannot_create_owner_or_admin(
    client: TestClient, world: World, db: Session
) -> None:
    admin = make_user(db, "orgadmin@a.example.com")
    grant(db, admin, world.tenant_a, "organization_admin")
    db.commit()
    token = login(client, "orgadmin@a.example.com")
    url = tenant_url(world.tenant_a.id, "/members")
    for role in ("organization_owner", "organization_admin"):
        r = client.post(
            url,
            json={
                "email": f"{role}@a.example.com",
                "display_name": "esc",
                "role": role,
                "initial_password": "long-enough-password",
            },
            headers=auth(token),
        )
        assert r.status_code == 403, role


def test_school_admin_is_limited_to_own_school(
    client: TestClient, world: World, db: Session
) -> None:
    main = main_school(db, world.tenant_a)
    other = make_school(db, world.tenant_a, "other")
    sa = make_user(db, "schooladmin@a.example.com")
    grant(db, sa, world.tenant_a, "school_admin", main)
    other_teacher = make_user(db, "other-teacher@a.example.com")
    grant(db, other_teacher, world.tenant_a, "teacher", other)
    db.commit()
    token = login(client, "schooladmin@a.example.com")
    url = tenant_url(world.tenant_a.id, "/members")
    base = {"display_name": "someone", "initial_password": "long-enough-password"}
    ok = client.post(
        url,
        json={**base, "email": "t1@a.example.com", "role": "teacher", "school_id": str(main.id)},
        headers=auth(token),
    )
    assert ok.status_code == 201
    assert (
        client.post(
            url,
            json={
                **base,
                "email": "t2@a.example.com",
                "role": "teacher",
                "school_id": str(other.id),
            },
            headers=auth(token),
        ).status_code
        == 403
    )
    # cannot create another school_admin (escalation) even in own school
    assert (
        client.post(
            url,
            json={
                **base,
                "email": "t3@a.example.com",
                "role": "school_admin",
                "school_id": str(main.id),
            },
            headers=auth(token),
        ).status_code
        == 403
    )
    listed = {m["email"] for m in client.get(url, headers=auth(token)).json()["items"]}
    assert "other-teacher@a.example.com" not in listed
    assert "owner@a.example.com" not in listed  # tenant-wide members are outside its scope
    assert {"teacher@a.example.com", "t1@a.example.com"} <= listed


def test_suspend_member_and_self_protection(client: TestClient, world: World, db: Session) -> None:
    owner = login(client, "owner@a.example.com")
    teacher_token = login(client, "teacher@a.example.com")
    m_teacher = db.scalars(select(Membership).where(Membership.user_id == world.teacher_a.id)).one()
    m_owner = db.scalars(select(Membership).where(Membership.user_id == world.owner_a.id)).one()
    r = client.patch(
        tenant_url(world.tenant_a.id, f"/members/{m_teacher.id}"),
        json={"status": "suspended"},
        headers=auth(owner),
    )
    assert r.status_code == 200 and r.json()["status"] == "suspended"
    assert client.get(tenant_url(world.tenant_a.id), headers=auth(teacher_token)).status_code == 404
    assert (
        client.patch(
            tenant_url(world.tenant_a.id, f"/members/{m_owner.id}"),
            json={"status": "suspended"},
            headers=auth(owner),
        ).status_code
        == 403
    )
    # a membership id of tenant B cannot be reached through tenant A
    m_b = db.scalars(select(Membership).where(Membership.user_id == world.owner_b.id)).one()
    assert (
        client.patch(
            tenant_url(world.tenant_a.id, f"/members/{m_b.id}"),
            json={"status": "suspended"},
            headers=auth(owner),
        ).status_code
        == 404
    )


def test_owners_suspending_each_other_keep_one_active_owner(
    client: TestClient, world: World, db: Session
) -> None:
    """Status changes in a tenant are serialised: while another request (here simulated by
    this session holding the tenant's lock) suspends owner A, owner A's own request to
    suspend owner B waits, then sees that B is the last active owner and is refused."""
    import threading

    from sqlalchemy import text as sql

    from school_api.modules.tenancy.service import _MEMBER_STATUS_LOCK_NS

    owner2 = make_user(db, "owner2@a.example.com")
    m_owner2 = grant(db, owner2, world.tenant_a, "organization_owner")
    db.commit()
    token = login(client, "owner@a.example.com")
    m_owner1 = db.scalars(select(Membership).where(Membership.user_id == world.owner_a.id)).one()

    db.execute(
        sql("SELECT pg_advisory_xact_lock(:ns, hashtext(:t))"),
        {"ns": _MEMBER_STATUS_LOCK_NS, "t": str(world.tenant_a.id)},
    )
    m_owner1.status = "suspended"  # owner 2 suspends owner 1 "at the same time"
    db.flush()
    statuses: list[int] = []
    racing = threading.Thread(
        target=lambda: statuses.append(
            client.patch(
                tenant_url(world.tenant_a.id, f"/members/{m_owner2.id}"),
                json={"status": "suspended"},
                headers=auth(token),
            ).status_code
        )
    )
    racing.start()
    racing.join(timeout=1.0)
    assert racing.is_alive(), "the second status change did not wait for the tenant lock"
    db.commit()
    racing.join(timeout=10)
    assert statuses == [409]
    db.refresh(m_owner2)
    assert m_owner2.status == "active"


def test_owner_can_suspend_another_owner(client: TestClient, world: World, db: Session) -> None:
    owner2 = make_user(db, "owner2@a.example.com")
    m_owner2 = grant(db, owner2, world.tenant_a, "organization_owner")
    db.commit()
    token = login(client, "owner@a.example.com")
    r = client.patch(
        tenant_url(world.tenant_a.id, f"/members/{m_owner2.id}"),
        json={"status": "suspended"},
        headers=auth(token),
    )
    assert r.status_code == 200


def test_deactivated_account_cannot_be_given_a_role(
    client: TestClient, world: World, db: Session
) -> None:
    gone = make_user(db, "gone@x.example.com", active=False)
    db.commit()
    owner = login(client, "owner@a.example.com")
    r = client.post(
        tenant_url(world.tenant_a.id, "/members"),
        json={"email": "gone@x.example.com", "display_name": "Gone", "role": "auditor"},
        headers=auth(owner),
    )
    assert r.status_code == 409
    assert r.json()["error"]["details"] == {"field": "email"}
    assert db.scalar(select(Membership.id).where(Membership.user_id == gone.id)) is None


def test_racing_a_new_account_adds_the_role_to_it(
    client: TestClient, world: World, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another admin created the same email between our lookup and our insert."""
    from school_api.modules.identity.service import find_user_by_email as real
    from school_api.modules.tenancy import service

    racer = make_user(db, "race@a.example.com")
    db.commit()
    calls = {"n": 0}

    def first_lookup_misses(session: Session, email: str):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        return None if calls["n"] == 1 else real(session, email)

    monkeypatch.setattr(service, "find_user_by_email", first_lookup_misses)
    r = client.post(
        tenant_url(world.tenant_a.id, "/members"),
        json={
            "email": "race@a.example.com",
            "display_name": "Race",
            "role": "auditor",
            "initial_password": "long-enough-password",
        },
        headers=auth(login(client, "owner@a.example.com")),
    )
    assert r.status_code == 201, r.text
    assert r.json()["user_created"] is False and calls["n"] == 2
    roles = db.scalars(select(Membership.role).where(Membership.user_id == racer.id)).all()
    assert roles == ["auditor"]


def test_teacher_cannot_manage_members(client: TestClient, world: World) -> None:
    token = login(client, "teacher@a.example.com")
    r = client.post(
        tenant_url(world.tenant_a.id, "/members"),
        json={
            "email": "z@a.example.com",
            "display_name": "zz",
            "role": "student",
            "initial_password": "long-enough-password",
        },
        headers=auth(token),
    )
    assert r.status_code == 403


# --- Guardians -------------------------------------------------------------------------------


def verify(client: TestClient, token: str, tenant_id: object, relation_id: str) -> None:
    r = client.post(
        tenant_url(tenant_id, f"/guardian-relations/{relation_id}/verify"),
        json={"method": "in_person_documents"},
        headers=auth(token),
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "active"


@pytest.fixture
def family(world: World, db: Session) -> dict[str, object]:
    parent = make_user(db, "parent@a.example.com")
    grant(db, parent, world.tenant_a, "parent_guardian")
    other_student = make_user(db, "other-student@a.example.com")
    grant(db, other_student, world.tenant_a, "student")
    b_student = make_user(db, "student@b.example.com")
    grant(db, b_student, world.tenant_b, "student")
    db.commit()
    return {"parent": parent, "other_student": other_student, "b_student": b_student}


def test_guardian_sees_only_linked_children(
    client: TestClient, world: World, db: Session, family: dict[str, object]
) -> None:
    owner = login(client, "owner@a.example.com")
    parent = family["parent"]
    r = client.post(
        tenant_url(world.tenant_a.id, "/guardian-relations"),
        json={
            "guardian_user_id": str(parent.id),  # type: ignore[attr-defined]
            "student_user_id": str(world.student_a.id),
            "relationship": "mother",
        },
        headers=auth(owner),
    )
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "pending"
    relation_id = r.json()["id"]
    token = login(client, "parent@a.example.com")
    # A pending relation gives no access; staff verification does.
    kids = client.get(tenant_url(world.tenant_a.id, "/my-children"), headers=auth(token)).json()
    assert kids == []
    verify(client, owner, world.tenant_a.id, relation_id)
    kids = client.get(tenant_url(world.tenant_a.id, "/my-children"), headers=auth(token)).json()
    assert [k["student_user_id"] for k in kids] == [str(world.student_a.id)]
    # the parent cannot manage relations or list members
    assert (
        client.get(
            tenant_url(world.tenant_a.id, "/guardian-relations"), headers=auth(token)
        ).status_code
        == 403
    )
    assert (
        client.get(tenant_url(world.tenant_a.id, "/members"), headers=auth(token)).status_code
        == 403
    )
    # revoking the relation removes the child at once
    assert (
        client.post(
            tenant_url(world.tenant_a.id, f"/guardian-relations/{relation_id}/revoke"),
            headers=auth(owner),
        ).status_code
        == 200
    )
    assert (
        client.get(tenant_url(world.tenant_a.id, "/my-children"), headers=auth(token)).json() == []
    )
    # A revoked link stays as history and the pair can be linked again; only one is active.
    body = {
        "guardian_user_id": str(parent.id),  # type: ignore[attr-defined]
        "student_user_id": str(world.student_a.id),
        "relationship": "mother",
    }
    url = tenant_url(world.tenant_a.id, "/guardian-relations")
    again = client.post(url, json=body, headers=auth(owner))
    assert again.status_code == 201
    assert client.post(url, json=body, headers=auth(owner)).status_code == 409
    verify(client, owner, world.tenant_a.id, again.json()["id"])
    statuses = sorted(r["status"] for r in client.get(url, headers=auth(owner)).json())
    assert statuses == ["active", "revoked"]
    kids = client.get(tenant_url(world.tenant_a.id, "/my-children"), headers=auth(token)).json()
    assert [k["student_user_id"] for k in kids] == [str(world.student_a.id)]


def test_school_scoped_guardian_sees_children_of_that_school_only(
    client: TestClient, world: World, db: Session
) -> None:
    school_a = main_school(db, world.tenant_a)
    school_b = make_school(db, world.tenant_a, "second")
    parent = make_user(db, "scoped-parent@a.example.com")
    grant(db, parent, world.tenant_a, "parent_guardian", school=school_a)
    child_b = make_user(db, "child-b@a.example.com")
    grant(db, child_b, world.tenant_a, "student", school=school_b)
    db.commit()
    owner = login(client, "owner@a.example.com")
    url = tenant_url(world.tenant_a.id, "/guardian-relations")
    for student in (world.student_a, child_b):
        r = client.post(
            url,
            json={
                "guardian_user_id": str(parent.id),
                "student_user_id": str(student.id),
                "relationship": "father",
            },
            headers=auth(owner),
        )
        assert r.status_code == 201, r.text
        verify(client, owner, world.tenant_a.id, r.json()["id"])
    token = login(client, "scoped-parent@a.example.com")
    kids = client.get(tenant_url(world.tenant_a.id, "/my-children"), headers=auth(token)).json()
    assert [(k["student_user_id"], k["school_ids"]) for k in kids] == [
        (str(world.student_a.id), [str(school_a.id)])
    ]


def test_guardian_relation_validation(
    client: TestClient, world: World, family: dict[str, object]
) -> None:
    owner = login(client, "owner@a.example.com")
    url = tenant_url(world.tenant_a.id, "/guardian-relations")
    parent = family["parent"]
    # student of tenant B cannot be linked from tenant A
    r = client.post(
        url,
        json={
            "guardian_user_id": str(parent.id),  # type: ignore[attr-defined]
            "student_user_id": str(family["b_student"].id),  # type: ignore[attr-defined]
            "relationship": "father",
        },
        headers=auth(owner),
    )
    assert r.status_code == 422
    # a teacher is not a guardian
    r = client.post(
        url,
        json={
            "guardian_user_id": str(world.teacher_a.id),
            "student_user_id": str(world.student_a.id),
            "relationship": "other",
        },
        headers=auth(owner),
    )
    assert r.status_code == 422


def test_non_guardian_roles_cannot_read_children(client: TestClient, world: World) -> None:
    for email in ("teacher@a.example.com", "student@a.example.com", "owner@a.example.com"):
        token = login(client, email)
        assert (
            client.get(
                tenant_url(world.tenant_a.id, "/my-children"), headers=auth(token)
            ).status_code
            == 403
        ), email


# --- Support access --------------------------------------------------------------------------


def test_support_access_is_granted_time_bound_and_audited(
    client: TestClient, world: World, db: Session
) -> None:
    make_user(db, "agent@ops.example.com", platform_role="support_agent")
    db.commit()
    agent = login(client, "agent@ops.example.com")
    members_url = tenant_url(world.tenant_a.id, "/members")
    assert client.get(members_url, headers=auth(agent)).status_code == 404  # no grant yet

    owner = login(client, "owner@a.example.com")
    r = client.post(
        tenant_url(world.tenant_a.id, "/support-grants"),
        json={
            "support_user_email": "agent@ops.example.com",
            "reason": "Investigating login issue #123",
            "duration_hours": 2,
        },
        headers=auth(owner),
    )
    assert r.status_code == 201, r.text
    grant_id = r.json()["id"]
    assert client.get(members_url, headers=auth(agent)).status_code == 200
    # read-only: no management
    assert (
        client.post(
            tenant_url(world.tenant_a.id, "/schools"),
            json={"name": "evil school", "code": "evil"},
            headers=auth(agent),
        ).status_code
        == 403
    )
    # not valid for another tenant
    assert (
        client.get(tenant_url(world.tenant_b.id, "/members"), headers=auth(agent)).status_code
        == 404
    )
    accesses = db.scalars(select(AuditEvent).where(AuditEvent.action == "support.access")).all()
    assert accesses and all(e.tenant_id == world.tenant_a.id for e in accesses)

    # expiry
    db.execute(
        text("UPDATE support_access_grants SET expires_at = :t, created_at = :c"),
        {
            "t": datetime.now(UTC) - timedelta(seconds=1),
            "c": datetime.now(UTC) - timedelta(hours=1),
        },
    )
    db.commit()
    assert client.get(members_url, headers=auth(agent)).status_code == 404
    # revoke is idempotent and recorded
    assert (
        client.post(
            tenant_url(world.tenant_a.id, f"/support-grants/{grant_id}/revoke"), headers=auth(owner)
        ).json()["active"]
        is False
    )


def test_support_grant_requires_support_agent_and_limits(client: TestClient, world: World) -> None:
    owner = login(client, "owner@a.example.com")
    url = tenant_url(world.tenant_a.id, "/support-grants")
    body = {
        "support_user_email": "teacher@a.example.com",
        "reason": "this is a long enough reason",
        "duration_hours": 1,
    }
    assert client.post(url, json=body, headers=auth(owner)).status_code == 422
    too_long = {**body, "duration_hours": get_settings().support_grant_max_hours + 1}
    assert client.post(url, json=too_long, headers=auth(owner)).status_code == 422
    teacher = login(client, "teacher@a.example.com")
    assert client.get(url, headers=auth(teacher)).status_code == 403


# --- Access summary --------------------------------------------------------------------------


def test_access_endpoint_reports_roles_and_scope(
    client: TestClient, world: World, db: Session
) -> None:
    token = login(client, "teacher@a.example.com")
    r = client.get(tenant_url(world.tenant_a.id, "/access"), headers=auth(token)).json()
    assert r["roles"] == ["teacher"]
    assert r["permissions"] == [
        "academics.read",
        "assessment.author",
        "attendance.record",
        "live.host",
        "lms.content.author",
        "notifications.send",
        "tenant.read",
    ]
    assert r["region_ids"] == []
    assert r["school_ids"] == [str(main_school(db, world.tenant_a).id)]
    assert r["member_school_ids"] == []  # a teacher manages no members anywhere
    assert client.get(tenant_url(random_uuid(), "/access"), headers=auth(token)).status_code == 404


def test_tenant_admin_with_a_school_membership_still_manages_every_school(
    client: TestClient, world: World, db: Session
) -> None:
    """An organisation owner who also teaches at one school keeps tenant-wide member scope:
    the assignable schools come from the effective scope, not from which rows carry a school."""
    school = main_school(db, world.tenant_a)
    grant(db, world.owner_a, world.tenant_a, "teacher", school=school)
    db.commit()
    token = login(client, "owner@a.example.com")
    r = client.get(tenant_url(world.tenant_a.id, "/access"), headers=auth(token)).json()
    assert r["school_ids"] == [str(school.id)]
    assert r["member_school_ids"] is None


# --- MFA -------------------------------------------------------------------------------------


def _enrol(client: TestClient, token: str) -> str:
    setup = client.post("/api/v1/auth/mfa/totp/setup", headers=auth(token))
    assert setup.status_code == 200, setup.text
    secret: str = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/")
    wrong = client.post(
        "/api/v1/auth/mfa/totp/enable",
        json={"code": "000000", "password": PASSWORD},
        headers=auth(token),
    )
    assert wrong.status_code == 422
    ok = client.post(
        "/api/v1/auth/mfa/totp/enable",
        json={"code": totp.code_at(secret, time.time()), "password": PASSWORD},
        headers=auth(token),
    )
    assert ok.status_code == 200 and ok.json()["mfa_enabled"] is True
    return secret


def test_mfa_enrolment_and_two_step_login(client: TestClient, world: World, db: Session) -> None:
    token = login(client, "owner@a.example.com")
    secret = _enrol(client, token)
    stored = db.scalar(
        text("SELECT mfa_totp_secret_enc FROM users WHERE id = :i"), {"i": world.owner_a.id}
    )
    assert stored and secret not in stored  # encrypted at rest

    r = client.post(
        "/api/v1/auth/login", json={"email": "owner@a.example.com", "password": PASSWORD}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["mfa_required"] is True and "access_token" not in body
    assert "set-cookie" not in r.headers  # no session before the second factor

    bad = client.post(
        "/api/v1/auth/mfa/verify", json={"mfa_token": body["mfa_token"], "code": "123456"}
    )
    assert bad.status_code == 401
    # the code from enrolment was already used in this time step: a fresh step is needed
    next_step_code = totp.code_at(secret, time.time() + 30)
    good = client.post(
        "/api/v1/auth/mfa/verify", json={"mfa_token": body["mfa_token"], "code": next_step_code}
    )
    assert good.status_code == 200, good.text
    assert "access_token" in good.json()
    # replaying the same code fails
    again = client.post(
        "/api/v1/auth/mfa/verify", json={"mfa_token": body["mfa_token"], "code": next_step_code}
    )
    assert again.status_code == 401


def test_mfa_token_cannot_be_used_as_access_token(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    _enrol(client, token)
    r = client.post(
        "/api/v1/auth/login", json={"email": "owner@a.example.com", "password": PASSWORD}
    )
    assert client.get("/api/v1/auth/me", headers=auth(r.json()["mfa_token"])).status_code == 401


def test_mfa_verify_is_rate_limited(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    _enrol(client, token)
    challenge = client.post(
        "/api/v1/auth/login", json={"email": "owner@a.example.com", "password": PASSWORD}
    )
    mfa_token = challenge.json()["mfa_token"]
    codes = [
        client.post(
            "/api/v1/auth/mfa/verify", json={"mfa_token": mfa_token, "code": "000000"}
        ).status_code
        for _ in range(get_settings().mfa_max_failures + 1)
    ]
    assert codes[-1] == 429


def test_mfa_policy_blocks_admin_actions_without_second_factor(
    client: TestClient, world: World, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "mfa_required_for_admins", True)
    token = login(client, "owner@a.example.com")
    r = client.post(
        tenant_url(world.tenant_a.id, "/schools"),
        json={"name": "need mfa", "code": "need-mfa"},
        headers=auth(token),
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"
    # The refused privileged attempt is on the audit trail like any other denial.
    denied = db.scalars(
        select(AuditEvent).where(
            AuditEvent.action == "authz.denied", AuditEvent.actor_user_id == world.owner_a.id
        )
    ).all()
    assert [(e.tenant_id, e.details) for e in denied] == [
        (world.tenant_a.id, {"permission": "tenant.schools.manage", "reason": "mfa_required"})
    ]
    # reading is still allowed
    assert (
        client.get(tenant_url(world.tenant_a.id, "/members"), headers=auth(token)).status_code
        == 200
    )
    _enrol(client, token)  # enabling MFA upgrades the current session
    r = client.post(
        tenant_url(world.tenant_a.id, "/schools"),
        json={"name": "need mfa", "code": "need-mfa"},
        headers=auth(token),
    )
    assert r.status_code == 201
    admin = login(client, "admin@platform.example.com")
    assert client.get("/api/v1/platform/tenants", headers=auth(admin)).status_code == 200
    assert client.post("/api/v1/platform/tenants", json={}, headers=auth(admin)).status_code in (
        403,
        422,
    )


def test_disable_mfa_requires_code(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    secret = _enrol(client, token)
    assert (
        client.post(
            "/api/v1/auth/mfa/totp/disable",
            json={"code": "000000", "password": PASSWORD},
            headers=auth(token),
        ).status_code
        == 422
    )
    r = client.post(
        "/api/v1/auth/mfa/totp/disable",
        json={"code": totp.code_at(secret, time.time() + 30), "password": PASSWORD},
        headers=auth(token),
    )
    assert r.status_code == 200 and r.json()["mfa_enabled"] is False


def test_stolen_session_cannot_enrol_its_own_factor(client: TestClient, world: World) -> None:
    """A session without the password cannot activate a secret it set up, so it cannot be
    elevated to pwd+totp or lock the real user out of their account."""
    token = login(client, "owner@a.example.com")
    secret = client.post("/api/v1/auth/mfa/totp/setup", headers=auth(token)).json()["secret"]
    r = client.post(
        "/api/v1/auth/mfa/totp/enable",
        json={"code": totp.code_at(secret, time.time()), "password": "not-the-password"},
        headers=auth(token),
    )
    assert r.status_code == 422
    me = client.get("/api/v1/auth/me", headers=auth(token)).json()
    assert me["mfa_enabled"] is False
    missing = client.post(
        "/api/v1/auth/mfa/totp/enable",
        json={"code": totp.code_at(secret, time.time())},
        headers=auth(token),
    )
    assert missing.status_code == 422


def test_disable_mfa_is_rate_limited(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    secret = _enrol(client, token)
    limit = get_settings().mfa_max_failures
    for _ in range(limit):
        r = client.post(
            "/api/v1/auth/mfa/totp/disable",
            json={"code": "000000", "password": PASSWORD},
            headers=auth(token),
        )
        assert r.status_code == 422
    # Even the right code is refused once the guesses are spent.
    r = client.post(
        "/api/v1/auth/mfa/totp/disable",
        json={"code": totp.code_at(secret, time.time() + 30), "password": PASSWORD},
        headers=auth(token),
    )
    assert r.status_code == 429
    assert client.get("/api/v1/auth/me", headers=auth(token)).json()["mfa_enabled"] is True


def test_totp_matches_rfc6238_vectors() -> None:
    import base64

    secret = base64.b32encode(b"12345678901234567890").decode()
    # RFC 6238 Appendix B (SHA-1), truncated to 6 digits
    for ts, expected in ((59, "287082"), (1111111109, "081804"), (2000000000, "279037")):
        assert totp.code_at(secret, ts) == expected
    step = totp.verify(secret, "287082", last_step=None, now=59)
    assert step == 1
    assert totp.verify(secret, "287082", last_step=1, now=59) is None  # replay


def test_school_scoped_member_lists_only_own_schools(
    client: TestClient, world: World, db: Session
) -> None:
    other = make_school(db, world.tenant_a, "other")
    db.commit()
    teacher = login(client, "teacher@a.example.com")
    seen = client.get(tenant_url(world.tenant_a.id, "/schools"), headers=auth(teacher)).json()
    assert [s["code"] for s in seen] == ["main"]
    owner = login(client, "owner@a.example.com")
    all_codes = client.get(tenant_url(world.tenant_a.id, "/schools"), headers=auth(owner)).json()
    assert sorted(s["code"] for s in all_codes) == sorted(["main", other.code])


# --- Member search and paging (for pickers in large schools) ---------------------------------


def test_member_list_filters_and_pages(client: TestClient, world: World, db: Session) -> None:
    other = make_school(db, world.tenant_a, "second")
    for i in range(3):
        grant(db, make_user(db, f"kid{i}@a.example.com"), world.tenant_a, "student")
    grant(db, make_user(db, "far_away@a.example.com"), world.tenant_a, "student", other)
    db.commit()
    token = login(client, "owner@a.example.com")
    url = tenant_url(world.tenant_a.id, "/members")

    def emails(**params: str) -> list[str]:
        r = client.get(url, params=params, headers=auth(token))
        assert r.status_code == 200, r.text
        return [m["email"] for m in r.json()["items"]]

    assert len(emails(role="student")) == 5  # student@a + kid0..2 + far_away
    assert emails(role="student", school_id=str(other.id)) == ["far_away@a.example.com"]
    assert emails(q="KID1") == ["kid1@a.example.com"]
    # LIKE wildcards are literal: "_" matches only an underscore, "%" matches nothing here.
    assert emails(q="r_a") == ["far_away@a.example.com"]
    assert emails(q="%") == []
    page = client.get(url, params={"role": "student", "limit": 2, "offset": 2}, headers=auth(token))
    assert page.json()["total"] == 5 and len(page.json()["items"]) == 2
    assert client.get(url, params={"role": "nope"}, headers=auth(token)).status_code == 422


def test_member_search_stays_inside_scope(client: TestClient, world: World, db: Session) -> None:
    other = make_school(db, world.tenant_a, "second")
    grant(db, make_user(db, "hidden@a.example.com"), world.tenant_a, "student", other)
    admin = make_user(db, "sa@a.example.com")
    grant(db, admin, world.tenant_a, "school_admin")  # main school only
    db.commit()
    token = login(client, admin.email)
    r = client.get(
        tenant_url(world.tenant_a.id, "/members"),
        params={"q": "hidden", "school_id": str(other.id)},
        headers=auth(token),
    )
    assert r.status_code == 200 and r.json()["items"] == []
