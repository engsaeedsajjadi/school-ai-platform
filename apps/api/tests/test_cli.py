from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from school_api import cli
from tests.conftest import World, login


def test_bootstrap_admin_creates_once(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cli.PASSWORD_ENV, "bootstrap-password-long")
    assert (
        cli.main(["bootstrap-admin", "--email", "Root@Ops.example.com", "--display-name", "Root"])
        == 0
    )
    token = login(client, "root@ops.example.com", "bootstrap-password-long")
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["platform_role"] == "platform_super_admin"
    assert "platform.tenants.create" in me["permissions"]
    # A second super admin cannot be created through the bootstrap path.
    assert (
        cli.main(["bootstrap-admin", "--email", "two@ops.example.com", "--display-name", "Two"])
        == 1
    )


def test_bootstrap_admin_rejects_short_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cli.PASSWORD_ENV, "short")
    with pytest.raises(SystemExit):
        cli.main(["bootstrap-admin", "--email", "a@ops.example.com", "--display-name", "A"])


def test_committed_openapi_contract_is_current() -> None:
    from pathlib import Path

    committed = Path(__file__).resolve().parents[3] / "docs" / "api" / "openapi.json"
    assert committed.read_text(encoding="utf-8") == cli.openapi_document(), (
        "API changed: run `uv run school-api openapi > ../../docs/api/openapi.json`"
    )


SEED_PW = "seed-password-long-enough"


def test_seed_dev_creates_a_usable_demo_tenant(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from school_api.dev_seed import SEED_PASSWORD_ENV

    monkeypatch.setenv(SEED_PASSWORD_ENV, SEED_PW)
    assert cli.main(["seed-dev"]) == 0
    # Running it again changes nothing.
    assert cli.main(["seed-dev"]) == 1

    owner = login(client, "owner@demo.example.com", SEED_PW)
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {owner}"}).json()
    tenant_id = me["memberships"][0]["tenant_id"]
    members = client.get(
        f"/api/v1/tenants/{tenant_id}/members", headers={"Authorization": f"Bearer {owner}"}
    ).json()
    assert members["total"] == 12

    parent = login(client, "parent1@demo.example.com", SEED_PW)
    kids = client.get(
        f"/api/v1/tenants/{tenant_id}/my-children", headers={"Authorization": f"Bearer {parent}"}
    ).json()
    assert sorted(k["display_name"] for k in kids) == ["دانش‌آموز دو", "دانش‌آموز یک"]

    # A teacher in one school cannot list members of the tenant's other school.
    teacher = login(client, "teacher3@demo.example.com", SEED_PW)
    seen = client.get(
        f"/api/v1/tenants/{tenant_id}/members", headers={"Authorization": f"Bearer {teacher}"}
    )
    assert seen.status_code == 403

    # Phase 3 demo data: a teacher sees their class, the regional admin only the region's school.
    teacher1 = login(client, "teacher1@demo.example.com", SEED_PW)
    classes = client.get(
        f"/api/v1/tenants/{tenant_id}/my-classes", headers={"Authorization": f"Bearer {teacher1}"}
    ).json()
    assert [(c["classroom_name"], c["subject_name"]) for c in classes] == [("دهم ۱", "ریاضی ۱")]
    regional = login(client, "regional@demo.example.com", SEED_PW)
    schools = client.get(
        f"/api/v1/tenants/{tenant_id}/schools", headers={"Authorization": f"Bearer {regional}"}
    ).json()
    assert [s["code"] for s in schools] == ["alborz"]


def test_seed_dev_refuses_outside_development(monkeypatch: pytest.MonkeyPatch) -> None:
    from school_api.core.config import get_settings
    from school_api.dev_seed import SEED_PASSWORD_ENV

    monkeypatch.setenv(SEED_PASSWORD_ENV, SEED_PW)
    monkeypatch.setenv("SCHOOL_ENVIRONMENT", "staging")
    monkeypatch.setenv("SCHOOL_COOKIE_SECURE", "true")
    get_settings.cache_clear()
    try:
        assert cli.main(["seed-dev"]) == 1
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_grant_app_role_refuses_unsafe_roles(monkeypatch: pytest.MonkeyPatch) -> None:
    from school_api.core.config import get_settings
    from school_api.db.session import get_engine, get_sessionmaker
    from tests.conftest import ADMIN_URL, APP_ROLE

    assert cli.main(["grant-app-role", "--role", "bad;name"]) == 1
    assert cli.main(["grant-app-role", "--role", "no_such_role_xyz"]) == 1
    # Run as the schema owner, like the migrate container does.
    monkeypatch.setenv("SCHOOL_DATABASE_URL", ADMIN_URL)
    for cached in (get_settings, get_engine, get_sessionmaker):
        cached.cache_clear()
    try:
        assert cli.main(["grant-app-role", "--role", APP_ROLE]) == 0
        # The superuser that owns the test database is refused: RLS would not apply to it.
        owner = ADMIN_URL.split("://", 1)[1].split(":", 1)[0]
        assert cli.main(["grant-app-role", "--role", owner]) == 1
    finally:
        get_engine().dispose()
        monkeypatch.undo()
        for cached in (get_settings, get_engine, get_sessionmaker):
            cached.cache_clear()


def test_bootstrap_admin_stores_the_address_login_will_look_up(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An internationalised domain typed in Punycode: login normalises it to Unicode before
    # the lookup, so the stored address must be the normalised one too.
    monkeypatch.setenv(cli.PASSWORD_ENV, "bootstrap-password-long")
    email = "Ops@XN--MGBH0FB.example.com"
    assert cli.main(["bootstrap-admin", "--email", email, "--display-name", "Ops"]) == 0
    login(client, email, "bootstrap-password-long")


def test_bootstrap_admin_rejects_malformed_email(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cli.PASSWORD_ENV, "bootstrap-password-long")
    assert cli.main(["bootstrap-admin", "--email", "admin", "--display-name", "A"]) == 1
    # The refusal leaves the bootstrap path open for a valid address.
    assert (
        cli.main(["bootstrap-admin", "--email", "admin@ops.example.com", "--display-name", "A"])
        == 0
    )


def test_concurrent_bootstraps_create_one_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    """The admin check and insert run under a transaction-scoped advisory lock: a bootstrap
    that starts while another holds it waits, then sees the first admin and refuses."""
    import threading

    from sqlalchemy import func, select, text

    from school_api.db.session import get_sessionmaker
    from school_api.modules.identity.models import User

    monkeypatch.setenv(cli.PASSWORD_ENV, "bootstrap-password-long")
    results: list[int] = []
    with get_sessionmaker()() as holder:
        holder.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": cli._BOOTSTRAP_LOCK_KEY})
        waiting = threading.Thread(
            target=lambda: results.append(
                cli.main(["bootstrap-admin", "--email", "b@ops.example.com", "--display-name", "B"])
            )
        )
        waiting.start()
        waiting.join(timeout=1.0)
        assert waiting.is_alive(), "second bootstrap did not wait for the lock"
        # The lock holder creates the admin, as a racing first bootstrap would.
        holder.add(
            User(
                email="a@ops.example.com",
                display_name="A",
                password_hash="x",
                platform_role="platform_super_admin",
            )
        )
        holder.commit()
    waiting.join(timeout=10)
    assert results == [1]
    with get_sessionmaker()() as db:
        count = db.scalar(select(func.count()).where(User.platform_role == "platform_super_admin"))
    assert count == 1


def test_vapid_keygen_prints_a_fresh_p256_key_the_api_accepts(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from school_api.core.config import get_settings
    from school_api.modules.notifications.channels import vapid_public_key

    assert cli.main(["vapid-keygen"]) == 0
    first = capsys.readouterr().out
    assert cli.main(["vapid-keygen"]) == 0
    assert capsys.readouterr().out != first
    key = serialization.load_pem_private_key(first.encode(), password=None)
    assert isinstance(key, ec.EllipticCurvePrivateKey)
    assert isinstance(key.curve, ec.SECP256R1)
    monkeypatch.setenv("SCHOOL_WEBPUSH_VAPID_PRIVATE_KEY", first)
    get_settings.cache_clear()
    try:
        assert len(vapid_public_key(get_settings())) == 87  # 65 bytes, base64url, no padding
    finally:
        monkeypatch.delenv("SCHOOL_WEBPUSH_VAPID_PRIVATE_KEY")
        get_settings.cache_clear()


def test_worker_heartbeat_and_health_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import os
    import threading

    from school_api.core.config import get_settings
    from school_api.db.session import get_sessionmaker
    from school_api.modules.jobs import service as jobs

    beat = tmp_path / "worker-heartbeat"
    monkeypatch.setenv("SCHOOL_WORKER_HEARTBEAT_FILE", str(beat))
    get_settings.cache_clear()
    try:
        assert cli.main(["worker-health"]) == 1  # no heartbeat yet
        stop = threading.Event()
        loop = threading.Thread(
            target=jobs.run_forever,
            args=(get_sessionmaker(), stop),
            kwargs={"poll_seconds": 0.05, "heartbeat": beat},
        )
        loop.start()
        for _ in range(100):
            if beat.exists():
                break
            stop.wait(0.05)
        stop.set()
        loop.join(timeout=5)
        assert cli.main(["worker-health"]) == 0
        old = beat.stat().st_mtime - 600
        os.utime(beat, (old, old))
        assert cli.main(["worker-health", "--max-age", "300"]) == 1
        assert "last heartbeat" in capsys.readouterr().err
    finally:
        get_settings.cache_clear()


def test_reset_credentials_recovers_a_locked_out_user(
    client: TestClient, world: World, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime

    from sqlalchemy import select

    from school_api.modules.audit.models import AuditEvent
    from school_api.modules.identity.models import User
    from tests.conftest import PASSWORD, auth

    email = world.owner_a.email
    old_token = login(client, email)
    # The user has MFA on and has lost the authenticator: sign-in stops at the second step.
    user = db.get(User, world.owner_a.id)
    assert user is not None
    user.mfa_totp_secret_enc = "lost-device-secret"
    user.mfa_enabled_at = datetime.now(UTC)
    db.commit()
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200 and r.json().get("access_token") is None

    monkeypatch.setenv(cli.RESET_PASSWORD_ENV, "one-time-password-long")
    assert cli.main(["reset-credentials", "--email", email.upper(), "--clear-mfa"]) == 0

    # Every earlier session is signed out.
    assert client.get("/api/v1/auth/me", headers=auth(old_token)).status_code == 401
    # The one-time password works without MFA, and must be changed before anything else.
    r = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "one-time-password-long"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["user"]["must_change_password"] is True
    assert r.json()["user"]["mfa_enabled"] is False
    db.expire_all()
    event = db.scalar(select(AuditEvent).where(AuditEvent.action == "platform.credentials_reset"))
    assert event is not None and event.target_id == str(world.owner_a.id)
    assert "one-time-password-long" not in str(event.details)


def test_reset_credentials_refuses_unknown_users_and_short_passwords(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(cli.RESET_PASSWORD_ENV, "one-time-password-long")
    assert cli.main(["reset-credentials", "--email", "nobody@ops.example.com"]) == 1
    assert cli.main(["reset-credentials", "--email", "not-an-email"]) == 1
    monkeypatch.setenv(cli.RESET_PASSWORD_ENV, "short")
    with pytest.raises(SystemExit):
        cli.main(["reset-credentials", "--email", "root@ops.example.com"])
