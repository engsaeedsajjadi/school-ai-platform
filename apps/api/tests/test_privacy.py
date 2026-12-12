"""REM-014 part 2: erasure on request and timed retention (D-109)."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from school_api import cli
from school_api.core.config import get_settings
from school_api.db.session import get_sessionmaker
from school_api.modules.ai.models import AIConversation, AIMessage, AIRequest
from school_api.modules.audit.models import AuditEvent
from school_api.modules.identity.models import AuthSession, PasswordResetToken, User
from school_api.modules.jobs import service as jobs
from school_api.modules.jobs.models import BackgroundJob
from school_api.modules.notifications.models import Notification
from school_api.modules.privacy import service as privacy
from school_api.modules.privacy.models import DataErasureRequest
from school_api.modules.profiles.models import StudentProfile
from school_api.modules.tenancy.models import Membership, Tenant
from tests.conftest import PASSWORD, World, auth, grant, login, main_school, make_user

T = "/api/v1/tenants"


@pytest.fixture
def no_grace(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("SCHOOL_DATA_ERASURE_GRACE_DAYS", "0")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def _erase(client: TestClient, tenant: Tenant, who: User, token: str, **extra: str) -> Any:
    body = {"user_id": str(who.id), "reason": "درخواست کتبی ولی", "confirm_email": who.email}
    body.update(extra)
    return client.post(f"{T}/{tenant.id}/privacy/erasures", json=body, headers=auth(token))


def _seed(db: Session, tenant: Tenant, user: User, old: bool = False) -> None:
    """Personal data of `user` in `tenant`: a profile, a notification, a tutor conversation."""
    school = main_school(db, tenant)
    when = datetime.now(UTC) - timedelta(days=400 if old else 1)
    db.add(
        StudentProfile(
            tenant_id=tenant.id, user_id=user.id, student_number=f"s-{uuid.uuid4().hex[:6]}"
        )
    )
    db.add(
        Notification(
            tenant_id=tenant.id,
            user_id=user.id,
            category="assignment_new",
            title="تکلیف تازه",
            body="متن",
            created_at=when,
        )
    )
    conv = AIConversation(
        tenant_id=tenant.id, school_id=school.id, user_id=user.id, title="کسر", updated_at=when
    )
    db.add(conv)
    db.flush()
    db.add(
        AIMessage(
            tenant_id=tenant.id,
            conversation_id=conv.id,
            role="user",
            mode="explain",
            content="کسر چیست؟",
        )
    )
    db.add(
        AIRequest(
            tenant_id=tenant.id,
            school_id=school.id,
            user_id=user.id,
            feature="tutor",
            purpose="explain",
            status="ok",
        )
    )
    db.commit()


def _count(db: Session, model: type, **where: object) -> int:
    db.expire_all()
    q = select(func.count()).select_from(model)
    for k, v in where.items():
        q = q.where(getattr(model, k) == v)
    return int(db.scalar(q) or 0)


def test_erasure_waits_for_its_grace_period_and_can_be_cancelled(
    client: TestClient, db: Session, world: World
) -> None:
    w = world
    owner = login(client, w.owner_a.email)
    # The admin types the address again; a mismatch, oneself and the owner are refused.
    r = _erase(client, w.tenant_a, w.student_a, owner, confirm_email="other@a.example.com")
    assert r.status_code == 422 and r.json()["error"]["code"] == "confirm_email_mismatch"
    r = _erase(client, w.tenant_a, w.owner_a, owner)
    assert r.json()["error"]["code"] == "cannot_erase_self"
    admin = make_user(db, "orgadmin@a.example.com")
    grant(db, admin, w.tenant_a, "organization_admin")
    db.commit()
    r = _erase(client, w.tenant_a, w.owner_a, login(client, admin.email))
    assert r.json()["error"]["code"] == "cannot_erase_owner"
    # A teacher may not; another organization does not see the member.
    assert (
        _erase(client, w.tenant_a, w.student_a, login(client, w.teacher_a.email)).status_code == 403
    )
    assert (
        _erase(client, w.tenant_b, w.student_a, login(client, w.owner_b.email)).status_code == 404
    )

    r = _erase(client, w.tenant_a, w.student_a, owner)
    assert r.status_code == 201, r.text
    req = r.json()
    assert req["status"] == "scheduled" and req["display_name"] == w.student_a.display_name
    run_after = datetime.fromisoformat(req["run_after"])
    assert timedelta(days=6, hours=23) < run_after - datetime.now(UTC) <= timedelta(days=7)
    assert _erase(client, w.tenant_a, w.student_a, owner).status_code == 409
    # Not due yet: the worker leaves it.
    jobs.run_pending(get_sessionmaker())
    assert _count(db, DataErasureRequest, status="scheduled") == 1
    r = client.post(f"{T}/{w.tenant_a.id}/privacy/erasures/{req['id']}/cancel", headers=auth(owner))
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert (
        client.post(
            f"{T}/{w.tenant_a.id}/privacy/erasures/{req['id']}/cancel", headers=auth(owner)
        ).status_code
        == 409
    )
    # Even when its time comes, a cancelled erasure does nothing.
    db.execute(update(BackgroundJob).values(run_after=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    jobs.run_pending(get_sessionmaker())
    db.expire_all()
    student = db.get(User, w.student_a.id)
    assert student is not None and student.is_active and student.email == "student@a.example.com"
    listed = client.get(f"{T}/{w.tenant_a.id}/privacy/erasures", headers=auth(owner)).json()
    assert [x["status"] for x in listed] == ["cancelled"]
    actions = {
        e.action
        for e in db.scalars(select(AuditEvent).where(AuditEvent.tenant_id == w.tenant_a.id))
    }
    assert {"privacy.erasure_requested", "privacy.erasure_cancelled"} <= actions


def test_erasure_removes_personal_data_keeps_records_and_anonymises_the_account(
    client: TestClient, db: Session, world: World, no_grace: None
) -> None:
    w = world
    _seed(db, w.tenant_a, w.student_a)
    student_token = login(client, w.student_a.email)
    owner = login(client, w.owner_a.email)
    r = _erase(client, w.tenant_a, w.student_a, owner)
    assert r.status_code == 201, r.text
    jobs.run_pending(get_sessionmaker())
    db.expire_all()
    row = db.scalar(select(DataErasureRequest))
    assert row is not None and row.status == "completed", row and row.error_code
    report = row.report or {}
    for key in ("student_profiles", "notifications", "ai_conversations", "ai_messages"):
        assert report.get(key) == 1, report
    assert report["account_anonymised"] == 1 and report["memberships_suspended"] == 1
    assert "grades" in report["kept"]
    # Personal data is gone; the ledger row (no text in it) and the audit trail stay.
    assert _count(db, StudentProfile, user_id=w.student_a.id) == 0
    assert _count(db, Notification, user_id=w.student_a.id) == 0
    assert _count(db, AIConversation, user_id=w.student_a.id) == 0
    assert _count(db, AIRequest, user_id=w.student_a.id) == 1
    # The account points to nobody and cannot sign in.
    user = db.get(User, w.student_a.id)
    assert user is not None
    assert (user.display_name, user.is_active, user.phone) == ("حساب حذف‌شده", False, None)
    assert user.email == f"erased-{user.id.hex}@erased.example.com"
    assert _count(db, AuthSession, user_id=user.id) == 0
    assert client.get("/api/v1/auth/me", headers=auth(student_token)).status_code == 401
    r = client.post(
        "/api/v1/auth/login", json={"email": "student@a.example.com", "password": PASSWORD}
    )
    assert r.status_code == 401
    m = db.scalar(select(Membership).where(Membership.user_id == user.id))
    assert m is not None and m.status == "suspended"
    listed = client.get(f"{T}/{w.tenant_a.id}/privacy/erasures", headers=auth(owner)).json()
    assert listed[0]["display_name"] == "حساب حذف‌شده" and listed[0]["status"] == "completed"
    # The member list still works with the anonymised account in it.
    assert client.get(f"{T}/{w.tenant_a.id}/members", headers=auth(owner)).status_code == 200


def test_a_member_of_another_organization_keeps_the_account(
    client: TestClient, db: Session, world: World, no_grace: None
) -> None:
    w = world
    grant(db, w.student_a, w.tenant_b, "student")
    db.commit()
    _seed(db, w.tenant_a, w.student_a)
    _seed(db, w.tenant_b, w.student_a)
    assert (
        _erase(client, w.tenant_a, w.student_a, login(client, w.owner_a.email)).status_code == 201
    )
    jobs.run_pending(get_sessionmaker())
    db.expire_all()
    row = db.scalar(select(DataErasureRequest))
    assert row is not None and row.status == "completed"
    assert (
        row.report
        and row.report.get("account_kept") == 1
        and "account_anonymised" not in row.report
    )
    user = db.get(User, w.student_a.id)
    assert user is not None and user.is_active and user.email == "student@a.example.com"
    # Organization B's data and role are untouched.
    assert _count(db, Notification, user_id=user.id, tenant_id=w.tenant_b.id) == 1
    assert _count(db, Notification, user_id=user.id, tenant_id=w.tenant_a.id) == 0
    roles = {
        (m.tenant_id, m.status)
        for m in db.scalars(select(Membership).where(Membership.user_id == user.id))
    }
    assert roles == {(w.tenant_a.id, "suspended"), (w.tenant_b.id, "active")}
    login(client, user.email)


def test_retention_deletes_only_what_is_past_its_time(
    client: TestClient, db: Session, world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    w = world
    _seed(db, w.tenant_a, w.student_a, old=True)
    _seed(db, w.tenant_a, w.teacher_a)  # recent
    login(client, w.owner_a.email)
    long_ago = datetime.now(UTC) - timedelta(days=60)
    db.execute(update(AuthSession).values(revoked_at=long_ago, revoked_reason="logout"))
    db.add(
        PasswordResetToken(
            user_id=w.owner_a.id, token_hash="a" * 64, expires_at=long_ago, used_at=long_ago
        )
    )
    db.commit()
    counts = privacy.purge_all(get_sessionmaker())
    assert counts is not None
    assert counts["ai_conversations"] == 1 and counts["ai_messages"] == 1
    assert counts["notifications"] == 1 and counts["auth_sessions"] >= 1
    assert counts["password_reset_tokens"] == 1
    assert _count(db, AIConversation, user_id=w.student_a.id) == 0
    assert _count(db, AIConversation, user_id=w.teacher_a.id) == 1
    assert _count(db, Notification, user_id=w.teacher_a.id) == 1
    assert _count(db, StudentProfile, user_id=w.student_a.id) == 1  # not a retention item
    e = db.scalar(select(AuditEvent).where(AuditEvent.action == "privacy.retention_purged"))
    assert e is not None and e.details == {
        "ai_messages": 1,
        "ai_conversations": 1,
        "notifications": 1,
    }
    # A second pass finds nothing; the command line says so.
    assert cli.main(["purge-retention"]) == 0
    assert "Nothing was past its retention period." in capsys.readouterr().out


def test_the_policy_is_shown_to_organization_admins_only(client: TestClient, world: World) -> None:
    w = world
    r = client.get(
        f"{T}/{w.tenant_a.id}/privacy/policy", headers=auth(login(client, w.owner_a.email))
    )
    assert r.status_code == 200
    body = r.json()
    assert body["erasure_grace_days"] == 7
    assert {x["data"]: x["days"] for x in body["retention"]} == {
        "ai_conversations": 365,
        "notifications": 180,
        "ended_sessions": 30,
        "password_reset_links": 7,
    }
    assert "safeguarding_records" in body["kept"]
    teacher = auth(login(client, w.teacher_a.email))
    assert client.get(f"{T}/{w.tenant_a.id}/privacy/policy", headers=teacher).status_code == 403
    assert client.get(f"{T}/{w.tenant_a.id}/privacy/erasures", headers=teacher).status_code == 403
