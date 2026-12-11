import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.modules.audit.models import AuditEvent
from school_api.modules.tenancy.models import Membership, Tenant
from tests.conftest import PASSWORD, World, auth, grant, login, random_uuid

BOOTSTRAP = {
    "organization_name": "مجتمع آموزشی نمونه",
    "tenant_name": "دبیرستان نمونه",
    "tenant_slug": "nemooneh",
    "owner_email": "Principal@Nemooneh.example.com",
    "owner_display_name": "مدیر نمونه",
    "owner_initial_password": "a-long-initial-password",
}


def test_platform_admin_bootstraps_tenant_end_to_end(
    client: TestClient, world: World, db: Session
) -> None:
    token = login(client, "admin@platform.example.com")
    r = client.post("/api/v1/platform/tenants", json=BOOTSTRAP, headers=auth(token))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["tenant"]["slug"] == "nemooneh" and body["owner_created"] is True

    # The new owner can log in and sees exactly their tenant.
    owner_token = login(client, "principal@nemooneh.example.com", "a-long-initial-password")
    me = client.get("/api/v1/auth/me", headers=auth(owner_token)).json()
    assert [(m["tenant_slug"], m["role"]) for m in me["memberships"]] == [
        ("nemooneh", "organization_owner")
    ]
    tenant_id = body["tenant"]["id"]
    assert client.get(f"/api/v1/tenants/{tenant_id}", headers=auth(owner_token)).status_code == 200
    actions = set(db.scalars(select(AuditEvent.action)).all())
    assert {"tenant.bootstrap", "membership.role_granted"} <= actions


def test_bootstrap_existing_user_keeps_password(client: TestClient, world: World) -> None:
    token = login(client, "admin@platform.example.com")
    payload = {**BOOTSTRAP, "owner_email": "teacher@a.example.com", "owner_initial_password": None}
    r = client.post("/api/v1/platform/tenants", json=payload, headers=auth(token))
    assert r.status_code == 201
    assert r.json()["owner_created"] is False
    login(client, "teacher@a.example.com", PASSWORD)  # unchanged


def test_bootstrap_rejects_a_deactivated_owner(
    client: TestClient, world: World, db: Session
) -> None:
    """A deactivated account cannot sign in, so it must not become the only owner."""
    world.teacher_a.is_active = False
    db.commit()
    token = login(client, "admin@platform.example.com")
    payload = {**BOOTSTRAP, "owner_email": "teacher@a.example.com", "owner_initial_password": None}
    r = client.post("/api/v1/platform/tenants", json=payload, headers=auth(token))
    assert r.status_code == 409
    assert r.json()["error"]["details"] == {"field": "owner_email"}
    assert db.scalar(select(Tenant.id).where(Tenant.slug == "nemooneh")) is None


def test_bootstrap_racing_a_new_owner_account_reports_the_email(
    client: TestClient, world: World, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another bootstrap created the owner's account between our lookup and our insert."""
    from school_api.modules.tenancy import service

    monkeypatch.setattr(service, "find_user_by_email", lambda _db, _email: None)
    token = login(client, "admin@platform.example.com")
    payload = {**BOOTSTRAP, "owner_email": "teacher@a.example.com"}
    r = client.post("/api/v1/platform/tenants", json=payload, headers=auth(token))
    assert r.status_code == 409
    assert r.json()["error"]["details"] == {"field": "owner_email"}


def test_bootstrap_new_user_requires_password(client: TestClient, world: World) -> None:
    token = login(client, "admin@platform.example.com")
    payload = {**BOOTSTRAP, "owner_initial_password": None}
    r = client.post("/api/v1/platform/tenants", json=payload, headers=auth(token))
    assert r.status_code == 422


def test_bootstrap_rejects_duplicate_slug_and_bad_input(client: TestClient, world: World) -> None:
    token = login(client, "admin@platform.example.com")
    dup = {**BOOTSTRAP, "tenant_slug": "school-a"}
    assert client.post("/api/v1/platform/tenants", json=dup, headers=auth(token)).status_code == 409
    for bad in (
        {"tenant_slug": "Bad Slug"},
        {"owner_initial_password": "short"},
        {"tenant_id": random_uuid()},
    ):
        r = client.post("/api/v1/platform/tenants", json={**BOOTSTRAP, **bad}, headers=auth(token))
        assert r.status_code == 422, bad


def test_tenant_owner_cannot_escalate_to_platform(
    client: TestClient, world: World, db: Session
) -> None:
    token = login(client, "owner@a.example.com")
    r = client.post("/api/v1/platform/tenants", json=BOOTSTRAP, headers=auth(token))
    assert r.status_code == 403
    assert client.get("/api/v1/platform/tenants", headers=auth(token)).status_code == 403
    # Both refused privileged attempts are on the audit trail, like tenant-level denials.
    denied = db.scalars(select(AuditEvent).where(AuditEvent.action == "authz.denied")).all()
    assert sorted(e.details["permission"] for e in denied) == [
        "platform.tenants.create",
        "platform.tenants.read",
    ]
    assert {e.actor_user_id for e in denied} == {world.owner_a.id}


def test_anonymous_cannot_bootstrap(client: TestClient, world: World) -> None:
    assert client.post("/api/v1/platform/tenants", json=BOOTSTRAP).status_code == 401


def test_platform_tenant_list_paginates(client: TestClient, world: World) -> None:
    token = login(client, "admin@platform.example.com")
    r = client.get("/api/v1/platform/tenants?limit=1", headers=auth(token))
    assert r.status_code == 200
    assert r.json()["total"] == 2 and len(r.json()["items"]) == 1
    assert client.get("/api/v1/platform/tenants?limit=1000", headers=auth(token)).status_code == 422


# --- Cross-tenant isolation (negative tests) ---------------------------------------------


def test_owner_of_a_cannot_read_tenant_b(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    b = world.tenant_b.id
    assert client.get(f"/api/v1/tenants/{b}", headers=auth(token)).status_code == 404
    assert client.get(f"/api/v1/tenants/{b}/members", headers=auth(token)).status_code == 404


def test_missing_and_foreign_tenant_are_indistinguishable(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    foreign = client.get(f"/api/v1/tenants/{world.tenant_b.id}", headers=auth(token))
    missing = client.get(f"/api/v1/tenants/{random_uuid()}", headers=auth(token))
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json()["error"]["message"] == missing.json()["error"]["message"]


def test_members_list_contains_only_own_tenant(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    r = client.get(f"/api/v1/tenants/{world.tenant_a.id}/members", headers=auth(token))
    assert r.status_code == 200
    emails = {m["email"] for m in r.json()["items"]}
    assert emails == {"owner@a.example.com", "teacher@a.example.com", "student@a.example.com"}


def test_platform_admin_has_no_implicit_tenant_data_access(
    client: TestClient, world: World
) -> None:
    token = login(client, "admin@platform.example.com")
    r = client.get(f"/api/v1/tenants/{world.tenant_a.id}/members", headers=auth(token))
    assert r.status_code == 404


def test_suspended_tenant_blocks_access(client: TestClient, world: World, db: Session) -> None:
    token = login(client, "owner@a.example.com")
    tenant = db.get(Tenant, world.tenant_a.id)
    assert tenant is not None
    tenant.status = "suspended"
    db.commit()
    assert (
        client.get(f"/api/v1/tenants/{world.tenant_a.id}", headers=auth(token)).status_code == 404
    )


def test_suspended_membership_blocks_access(client: TestClient, world: World, db: Session) -> None:
    token = login(client, "owner@a.example.com")
    m = db.scalars(select(Membership).where(Membership.user_id == world.owner_a.id)).one()
    m.status = "suspended"
    db.commit()
    assert (
        client.get(f"/api/v1/tenants/{world.tenant_a.id}", headers=auth(token)).status_code == 404
    )


def test_role_in_one_tenant_does_not_carry_to_another(
    client: TestClient, world: World, db: Session
) -> None:
    # teacher@a is owner nowhere; give them 'student' in B: they must not see B's members.
    grant(db, world.teacher_a, world.tenant_b, "student")
    db.commit()
    token = login(client, "teacher@a.example.com")
    assert (
        client.get(f"/api/v1/tenants/{world.tenant_b.id}", headers=auth(token)).status_code == 200
    )
    r = client.get(f"/api/v1/tenants/{world.tenant_b.id}/members", headers=auth(token))
    assert r.status_code == 403


def test_teacher_cannot_list_members_and_denial_is_audited(
    client: TestClient, world: World, db: Session
) -> None:
    token = login(client, "teacher@a.example.com")
    r = client.get(f"/api/v1/tenants/{world.tenant_a.id}/members", headers=auth(token))
    assert r.status_code == 403
    denied = db.scalars(select(AuditEvent).where(AuditEvent.action == "authz.denied")).one()
    assert denied.tenant_id == world.tenant_a.id and denied.actor_user_id == world.teacher_a.id


def test_non_uuid_tenant_id_is_validation_error(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    assert client.get("/api/v1/tenants/1", headers=auth(token)).status_code == 422


def test_slug_race_maps_to_conflict(client: TestClient, world: World, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Simulate a concurrent creator: the pre-check passes but the INSERT hits the unique key."""
    from school_api.modules.tenancy import service

    real_scalar = Session.scalar
    calls = {"n": 0}

    def scalar_skipping_slug_check(self, stmt, *a, **kw):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] == 1 and "tenants.slug" in str(stmt):
            return None
        return real_scalar(self, stmt, *a, **kw)

    token = login(client, "admin@platform.example.com")
    monkeypatch.setattr(Session, "scalar", scalar_skipping_slug_check)
    assert service  # imported for clarity: the patched check lives in service.bootstrap_tenant
    r = client.post(
        "/api/v1/platform/tenants",
        json={**BOOTSTRAP, "tenant_slug": "school-a"},
        headers=auth(token),
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"
