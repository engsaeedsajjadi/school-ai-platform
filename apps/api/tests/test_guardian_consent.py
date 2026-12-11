"""Guardian relation verification and consent records (phase 3b, D-17, D-26)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from school_api.db.context import set_tenant
from school_api.db.session import get_sessionmaker
from school_api.modules.audit.models import AuditEvent
from school_api.modules.identity.models import User
from school_api.modules.tenancy import service
from school_api.modules.tenancy.models import ConsentRecord
from tests.conftest import World, auth, grant, login, main_school, make_school, make_user

POLICY = service.CONSENT_POLICY_VERSION


def url(tenant_id: object, path: str) -> str:
    return f"/api/v1/tenants/{tenant_id}{path}"


def link(client: TestClient, token: str, world: World, guardian: User, student: User) -> str:
    r = client.post(
        url(world.tenant_a.id, "/guardian-relations"),
        json={
            "guardian_user_id": str(guardian.id),
            "student_user_id": str(student.id),
            "relationship": "mother",
        },
        headers=auth(token),
    )
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def verify(client: TestClient, token: str, world: World, relation_id: str) -> int:
    return client.post(
        url(world.tenant_a.id, f"/guardian-relations/{relation_id}/verify"),
        json={"method": "school_records", "note": "birth certificate checked at the office"},
        headers=auth(token),
    ).status_code


def decide(
    client: TestClient,
    token: str,
    world: World,
    student: User,
    consent_type: str,
    decision: str,
    policy: str = POLICY,
) -> Any:
    return client.post(
        url(world.tenant_a.id, f"/my-children/{student.id}/consents"),
        json={"consent_type": consent_type, "decision": decision, "policy_version": policy},
        headers=auth(token),
    )


def states(body: dict[str, Any]) -> dict[str, str]:
    return {c["consent_type"]: c["state"] for c in body["consents"]}


@pytest.fixture
def parents(world: World, db: Session) -> tuple[User, User]:
    mother = make_user(db, "mother@a.example.com")
    father = make_user(db, "father@a.example.com")
    for p in (mother, father):
        grant(db, p, world.tenant_a, "parent_guardian")
    db.commit()
    return mother, father


# --- Verification ---------------------------------------------------------------------------


def test_verification_records_who_when_how_and_only_once(
    client: TestClient, world: World, db: Session, parents: tuple[User, User]
) -> None:
    owner = login(client, "owner@a.example.com")
    rel = link(client, owner, world, parents[0], world.student_a)
    assert verify(client, owner, world, rel) == 200
    listed = client.get(url(world.tenant_a.id, "/guardian-relations"), headers=auth(owner)).json()
    row = next(r for r in listed if r["id"] == rel)
    assert row["status"] == "active"
    assert row["verification_method"] == "school_records" and row["verified_at"]
    # verifying again, or verifying a revoked relation, is a conflict
    assert verify(client, owner, world, rel) == 409
    client.post(url(world.tenant_a.id, f"/guardian-relations/{rel}/revoke"), headers=auth(owner))
    assert verify(client, owner, world, rel) == 409
    audit = db.scalars(
        select(AuditEvent.action).where(AuditEvent.target_id == rel).order_by(AuditEvent.id)
    ).all()
    assert "guardian_relation.verified" in audit


def test_verification_is_staff_only_and_scoped(
    client: TestClient, world: World, db: Session, parents: tuple[User, User]
) -> None:
    other_school = make_school(db, world.tenant_a, "north")
    other_admin = make_user(db, "admin-north@a.example.com")
    grant(db, other_admin, world.tenant_a, "school_admin", school=other_school)
    db.commit()
    owner = login(client, "owner@a.example.com")
    rel = link(client, owner, world, parents[0], world.student_a)
    # teacher: no permission; the mother herself: no permission
    assert verify(client, login(client, "teacher@a.example.com"), world, rel) == 403
    assert verify(client, login(client, "mother@a.example.com"), world, rel) == 403
    # admin of another school: the relation is not visible to them
    assert verify(client, login(client, "admin-north@a.example.com"), world, rel) == 404
    # owner of tenant B, through B's URL: not found either
    r = client.post(
        url(world.tenant_b.id, f"/guardian-relations/{rel}/verify"),
        json={"method": "school_records"},
        headers=auth(login(client, "owner@b.example.com")),
    )
    assert r.status_code == 404
    # the admin of the student's own school can verify
    main_admin = make_user(db, "admin-main@a.example.com")
    grant(db, main_admin, world.tenant_a, "school_admin", school=main_school(db, world.tenant_a))
    db.commit()
    assert verify(client, login(client, "admin-main@a.example.com"), world, rel) == 200


def test_verify_rejects_unknown_method(
    client: TestClient, world: World, parents: tuple[User, User]
) -> None:
    owner = login(client, "owner@a.example.com")
    rel = link(client, owner, world, parents[0], world.student_a)
    r = client.post(
        url(world.tenant_a.id, f"/guardian-relations/{rel}/verify"),
        json={"method": "phone_call"},
        headers=auth(owner),
    )
    assert r.status_code == 422


# --- Consents -------------------------------------------------------------------------------


def test_guardian_grants_and_withdraws_consent(
    client: TestClient, world: World, db: Session, parents: tuple[User, User]
) -> None:
    owner = login(client, "owner@a.example.com")
    verify(client, owner, world, link(client, owner, world, parents[0], world.student_a))
    mother = login(client, "mother@a.example.com")
    page = client.get(
        url(world.tenant_a.id, f"/my-children/{world.student_a.id}/consents"),
        headers=auth(mother),
    )
    assert page.status_code == 200
    assert page.json()["policy_version"] == POLICY
    assert set(states(page.json()).values()) == {"none"}

    r = decide(client, mother, world, world.student_a, "class_recording", "granted")
    assert r.status_code == 200, r.text
    assert states(r.json())["class_recording"] == "granted"
    assert service.has_consent(db, world.tenant_a.id, world.student_a.id, "class_recording")
    assert not service.has_consent(db, world.tenant_a.id, world.student_a.id, "ai_tutoring")

    r = decide(client, mother, world, world.student_a, "class_recording", "withdrawn")
    assert states(r.json())["class_recording"] == "withdrawn"
    assert not service.has_consent(db, world.tenant_a.id, world.student_a.id, "class_recording")
    # both decisions stay as history, and both were audited
    assert db.scalar(select(func.count()).select_from(ConsentRecord)) == 2
    actions = set(db.scalars(select(AuditEvent.action)).all())
    assert {"consent.granted", "consent.withdrawn"} <= actions


def test_stale_policy_version_is_refused(
    client: TestClient, world: World, parents: tuple[User, User]
) -> None:
    owner = login(client, "owner@a.example.com")
    verify(client, owner, world, link(client, owner, world, parents[0], world.student_a))
    mother = login(client, "mother@a.example.com")
    r = decide(client, mother, world, world.student_a, "ai_tutoring", "granted", policy="old")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "policy_outdated"


def test_only_a_verified_guardian_of_the_child_can_decide(
    client: TestClient, world: World, db: Session, parents: tuple[User, User]
) -> None:
    owner = login(client, "owner@a.example.com")
    link(client, owner, world, parents[0], world.student_a)  # pending, not verified
    mother = login(client, "mother@a.example.com")
    father = login(client, "father@a.example.com")  # no relation at all
    for token in (mother, father):
        r = decide(client, token, world, world.student_a, "data_processing", "granted")
        assert r.status_code == 404
        assert (
            client.get(
                url(world.tenant_a.id, f"/my-children/{world.student_a.id}/consents"),
                headers=auth(token),
            ).status_code
            == 404
        )
    # staff and students cannot decide for a child
    for email in ("owner@a.example.com", "teacher@a.example.com", "student@a.example.com"):
        r = decide(
            client, login(client, email), world, world.student_a, "data_processing", "granted"
        )
        assert r.status_code == 403, email
    # a student of tenant B through tenant A's URL is not a child of anyone here
    b_student = make_user(db, "kid@b.example.com")
    grant(db, b_student, world.tenant_b, "student")
    db.commit()
    r = decide(client, mother, world, b_student, "data_processing", "granted")
    assert r.status_code == 404
    assert db.scalar(select(func.count()).select_from(ConsentRecord)) == 0


def test_latest_decision_of_an_active_guardian_wins(
    client: TestClient, world: World, db: Session, parents: tuple[User, User]
) -> None:
    owner = login(client, "owner@a.example.com")
    verify(client, owner, world, link(client, owner, world, parents[0], world.student_a))
    father_rel = link(client, owner, world, parents[1], world.student_a)
    verify(client, owner, world, father_rel)
    mother = login(client, "mother@a.example.com")
    father = login(client, "father@a.example.com")
    decide(client, mother, world, world.student_a, "media_publication", "granted")
    r = decide(client, father, world, world.student_a, "media_publication", "withdrawn")
    assert states(r.json())["media_publication"] == "withdrawn"
    # the mother sees the father's withdrawal, marked as not hers
    page = client.get(
        url(world.tenant_a.id, f"/my-children/{world.student_a.id}/consents"),
        headers=auth(mother),
    ).json()
    item = next(c for c in page["consents"] if c["consent_type"] == "media_publication")
    assert item["state"] == "withdrawn" and item["decided_by_me"] is False
    # once the father's relation is revoked, his decisions no longer count
    client.post(
        url(world.tenant_a.id, f"/guardian-relations/{father_rel}/revoke"), headers=auth(owner)
    )
    assert service.has_consent(db, world.tenant_a.id, world.student_a.id, "media_publication")


def test_consent_history_is_staff_read_and_scoped(
    client: TestClient, world: World, db: Session, parents: tuple[User, User]
) -> None:
    other_school = make_school(db, world.tenant_a, "north")
    other_admin = make_user(db, "admin-north@a.example.com")
    grant(db, other_admin, world.tenant_a, "school_admin", school=other_school)
    auditor = make_user(db, "auditor@a.example.com")
    grant(db, auditor, world.tenant_a, "auditor")
    db.commit()
    owner = login(client, "owner@a.example.com")
    verify(client, owner, world, link(client, owner, world, parents[0], world.student_a))
    decide(
        client,
        login(client, "mother@a.example.com"),
        world,
        world.student_a,
        "ai_tutoring",
        "granted",
    )
    history_url = url(world.tenant_a.id, "/consents")
    for email in ("owner@a.example.com", "auditor@a.example.com"):
        rows = client.get(history_url, headers=auth(login(client, email))).json()
        assert [(r["consent_type"], r["decision"]) for r in rows] == [("ai_tutoring", "granted")]
    # filter by student
    rows = client.get(
        history_url, params={"student_user_id": str(world.teacher_a.id)}, headers=auth(owner)
    ).json()
    assert rows == []
    # an admin of another school sees nothing of this student
    north = login(client, "admin-north@a.example.com")
    assert client.get(history_url, headers=auth(north)).json() == []
    for email in ("teacher@a.example.com", "mother@a.example.com", "student@a.example.com"):
        assert client.get(history_url, headers=auth(login(client, email))).status_code == 403
    # tenant B's owner sees nothing of tenant A
    b = login(client, "owner@b.example.com")
    assert client.get(url(world.tenant_b.id, "/consents"), headers=auth(b)).json() == []
    assert client.get(history_url, headers=auth(b)).status_code == 404


# --- Database guarantees --------------------------------------------------------------------


def _one_consent(client: TestClient, world: World, parents: tuple[User, User]) -> None:
    owner = login(client, "owner@a.example.com")
    verify(client, owner, world, link(client, owner, world, parents[0], world.student_a))
    r = decide(
        client,
        login(client, "mother@a.example.com"),
        world,
        world.student_a,
        "ai_tutoring",
        "granted",
    )
    assert r.status_code == 200


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE consent_records SET decision = 'withdrawn'",
        "DELETE FROM consent_records",
        "TRUNCATE consent_records",
    ],
)
def test_consent_records_are_append_only_for_the_app_role(
    client: TestClient, world: World, parents: tuple[User, User], statement: str
) -> None:
    _one_consent(client, world, parents)
    with get_sessionmaker()() as s:
        set_tenant(s, world.tenant_a.id)
        with pytest.raises(DBAPIError, match=r"append-only|permission denied"):
            s.execute(text(statement))


def test_consent_records_are_tenant_isolated(
    client: TestClient, world: World, parents: tuple[User, User]
) -> None:
    _one_consent(client, world, parents)
    with get_sessionmaker()() as s:
        assert s.scalar(select(func.count()).select_from(ConsentRecord)) == 0
        set_tenant(s, world.tenant_b.id)
        assert s.scalar(select(func.count()).select_from(ConsentRecord)) == 0
    with get_sessionmaker()() as s:
        set_tenant(s, world.tenant_a.id)
        assert s.scalar(select(func.count()).select_from(ConsentRecord)) == 1
