from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from school_api.core.config import get_settings
from school_api.core.security import issue_access_token
from school_api.modules.audit.models import AuditEvent
from school_api.modules.identity.models import AuthSession
from tests.conftest import PASSWORD, World, auth, login, make_user, random_uuid

COOKIE = "sap_refresh"
CSRF = {"X-Requested-With": "fetch"}


def use_cookie(client: TestClient, value: str | None) -> None:
    """Replace the client's refresh cookie, as an attacker replaying a token would."""
    client.cookies.clear()
    assert value is not None
    client.cookies.set(COOKIE, value, path="/api/v1/auth")


def test_login_success_returns_token_cookie_and_profile(client: TestClient, world: World) -> None:
    r = client.post(
        "/api/v1/auth/login", json={"email": "OWNER@a.example.com", "password": PASSWORD}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "owner@a.example.com"
    assert [m["role"] for m in body["user"]["memberships"]] == ["organization_owner"]
    assert "password_hash" not in r.text
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/api/v1/auth" in cookie


def test_login_wrong_password_is_generic_and_audited(
    client: TestClient, world: World, db: Session
) -> None:
    r1 = client.post(
        "/api/v1/auth/login", json={"email": "owner@a.example.com", "password": "nope"}
    )
    r2 = client.post(
        "/api/v1/auth/login", json={"email": "ghost@a.example.com", "password": "nope"}
    )
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["error"]["message"] == r2.json()["error"]["message"]
    events = db.scalars(select(AuditEvent).where(AuditEvent.action == "auth.login")).all()
    assert [e.outcome for e in events] == ["failure", "failure"]
    assert "nope" not in str([e.details for e in events])


def test_inactive_user_cannot_login(client: TestClient, db: Session) -> None:
    make_user(db, "off@a.example.com", active=False)
    db.commit()
    r = client.post("/api/v1/auth/login", json={"email": "off@a.example.com", "password": PASSWORD})
    assert r.status_code == 401


def test_validation_error_does_not_echo_password(client: TestClient) -> None:
    r = client.post(
        "/api/v1/auth/login", json={"email": "not-an-email", "password": "s3cret-value", "extra": 1}
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert "s3cret-value" not in r.text


def test_brute_force_lockout(client: TestClient, world: World) -> None:
    for _ in range(get_settings().login_max_failures_per_account):
        client.post("/api/v1/auth/login", json={"email": "owner@a.example.com", "password": "x"})
    r = client.post(
        "/api/v1/auth/login", json={"email": "owner@a.example.com", "password": PASSWORD}
    )
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0


def test_lockout_is_audited_once(client: TestClient, world: World, db: Session) -> None:
    limit = get_settings().login_max_failures_per_account
    for _ in range(limit + 3):  # three attempts beyond the limit are blocked
        client.post("/api/v1/auth/login", json={"email": "owner@a.example.com", "password": "x"})
    blocked = db.scalars(
        select(AuditEvent).where(AuditEvent.action == "auth.login", AuditEvent.outcome == "denied")
    ).all()
    assert len(blocked) == 1
    assert blocked[0].actor_user_id == world.owner_a.id
    assert blocked[0].details == {"reason": "rate_limited", "scope": "account"}


def test_me_requires_valid_token(client: TestClient, world: World) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth("garbage")).status_code == 401
    token = login(client, "teacher@a.example.com")
    r = client.get("/api/v1/auth/me", headers=auth(token))
    assert r.status_code == 200
    assert r.json()["memberships"][0]["tenant_slug"] == "school-a"


def test_forged_token_with_wrong_secret_is_rejected(client: TestClient, world: World) -> None:
    import jwt

    token = jwt.encode(
        {"sub": str(world.owner_a.id), "sid": random_uuid(), "typ": "access"},
        "attacker-secret-attacker-secret-0000",
        algorithm="HS256",
    )
    assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 401


def test_token_for_unknown_session_is_rejected(client: TestClient, world: World) -> None:
    import uuid

    token = issue_access_token(get_settings(), world.owner_a.id, uuid.uuid4())
    assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 401


def test_refresh_rotates_and_reuse_revokes_session(
    client: TestClient, world: World, db: Session
) -> None:
    login(client, "owner@a.example.com")
    first = client.cookies.get(COOKIE)
    r = client.post("/api/v1/auth/refresh", headers=CSRF)
    assert r.status_code == 200
    second = client.cookies.get(COOKIE)
    assert second and second != first
    new_access = r.json()["access_token"]
    assert client.get("/api/v1/auth/me", headers=auth(new_access)).status_code == 200

    # An attacker replays the stolen first token after the race window: the whole session
    # is revoked.
    db.execute(
        text("UPDATE auth_sessions SET rotated_at = :t"),
        {"t": datetime.now(UTC) - timedelta(seconds=get_settings().refresh_race_grace_seconds + 1)},
    )
    db.commit()
    use_cookie(client, first)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401
    use_cookie(client, second)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth(new_access)).status_code == 401
    session = db.scalars(select(AuthSession)).one()
    assert session.revoked_reason == "refresh_reuse_detected"


def test_refresh_racing_a_rotation_is_told_to_retry(
    client: TestClient, world: World, db: Session
) -> None:
    """Two tabs share one cookie: the one that loses the race sends the just-superseded
    token. It gets 409 and no token, and the session (with the new cookie) keeps working."""
    login(client, "owner@a.example.com")
    first = client.cookies.get(COOKIE)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 200
    second = client.cookies.get(COOKIE)

    use_cookie(client, first)
    r = client.post("/api/v1/auth/refresh", headers=CSRF)
    assert r.status_code == 409 and r.json()["error"]["code"] == "refresh_superseded"
    assert "access_token" not in r.text
    assert "set-cookie" not in r.headers  # the browser keeps the rotated cookie

    use_cookie(client, second)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 200
    assert db.scalars(select(AuthSession)).one().revoked_at is None


def test_refresh_whose_new_cookie_never_arrived_recovers_once(
    client: TestClient, world: World, db: Session
) -> None:
    """The page was reloaded while a refresh was in flight: the server rotated, but the
    response with the new cookie was dropped, so the browser still holds the old token. Its
    retry meets "superseded"; asking to recover rotates that token once, within the grace."""
    login(client, "owner@a.example.com")
    first = client.cookies.get(COOKIE)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 200
    never_delivered = client.cookies.get(COOKIE)

    use_cookie(client, first)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 409
    r = client.post("/api/v1/auth/refresh", headers={**CSRF, "X-Refresh-Recover": "1"})
    assert r.status_code == 200
    recovered = r.cookies.get(COOKIE)
    assert recovered and recovered not in (first, never_delivered)
    assert client.get("/api/v1/auth/me", headers=auth(r.json()["access_token"])).status_code == 200
    event = db.scalars(
        select(AuditEvent).where(
            AuditEvent.action == "auth.refresh", AuditEvent.outcome == "success"
        )
    ).one()
    assert event.details == {"reason": "recovered_superseded"}

    # The old token is now spent: presenting it again is reuse and ends the session.
    use_cookie(client, first)
    r = client.post("/api/v1/auth/refresh", headers={**CSRF, "X-Refresh-Recover": "1"})
    assert r.status_code == 401
    session = db.scalars(select(AuthSession)).one()
    db.refresh(session)
    assert session.revoked_reason == "refresh_reuse_detected"


def test_recover_does_not_revive_a_token_past_the_grace(
    client: TestClient, world: World, db: Session
) -> None:
    login(client, "owner@a.example.com")
    first = client.cookies.get(COOKIE)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 200
    session = db.scalars(select(AuthSession)).one()
    session.rotated_at = datetime.now(UTC) - timedelta(minutes=5)
    db.commit()

    use_cookie(client, first)
    r = client.post("/api/v1/auth/refresh", headers={**CSRF, "X-Refresh-Recover": "1"})
    assert r.status_code == 401
    db.refresh(session)
    assert session.revoked_reason == "refresh_reuse_detected"


def test_two_holders_cannot_keep_a_session_alive_by_trading_recoveries(
    client: TestClient, world: World, db: Session
) -> None:
    """A thief recovers with a stolen just-superseded token; when the real user's client then
    tries to recover too, that is the second recovery in a row and ends the session."""
    login(client, "owner@a.example.com")
    stolen = client.cookies.get(COOKIE)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 200
    users_token = client.cookies.get(COOKIE)

    use_cookie(client, stolen)
    r = client.post("/api/v1/auth/refresh", headers={**CSRF, "X-Refresh-Recover": "1"})
    assert r.status_code == 200

    use_cookie(client, users_token)
    r = client.post("/api/v1/auth/refresh", headers={**CSRF, "X-Refresh-Recover": "1"})
    assert r.status_code == 401
    session = db.scalars(select(AuthSession)).one()
    db.refresh(session)
    assert session.revoked_reason == "refresh_reuse_detected"


def test_a_normal_rotation_after_a_recovery_allows_a_later_recovery(
    client: TestClient, world: World, db: Session
) -> None:
    def refresh(token: str | None, recover: bool = False) -> str | None:
        use_cookie(client, token)
        headers = {**CSRF, "X-Refresh-Recover": "1"} if recover else CSRF
        r = client.post("/api/v1/auth/refresh", headers=headers)
        assert r.status_code == 200, r.text
        return r.cookies.get(COOKIE)

    login(client, "owner@a.example.com")
    first = client.cookies.get(COOKIE)
    refresh(first)
    recovered = refresh(first, recover=True)
    # The page that recovered keeps working: an ordinary rotation clears the mark, so a later
    # reload during a refresh can recover again.
    held = refresh(recovered)
    refresh(held)
    assert refresh(held, recover=True)
    assert db.scalars(select(AuthSession)).one().revoked_at is None


def test_refresh_requires_csrf_header(client: TestClient, world: World) -> None:
    login(client, "owner@a.example.com")
    r = client.post("/api/v1/auth/refresh")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "csrf_check_failed"


def test_refresh_rejects_expired_session(client: TestClient, world: World, db: Session) -> None:
    login(client, "owner@a.example.com")
    db.execute(
        text("UPDATE auth_sessions SET expires_at = :t"),
        {"t": datetime.now(UTC) - timedelta(seconds=1)},
    )
    db.commit()
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401


def test_refresh_rejects_malformed_cookie(client: TestClient) -> None:
    use_cookie(client, "not-a-token")
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401


def test_logout_revokes_access_and_refresh(client: TestClient, world: World) -> None:
    token = login(client, "owner@a.example.com")
    refresh_cookie = client.cookies.get(COOKIE)
    assert client.post("/api/v1/auth/logout", headers=auth(token)).status_code == 204
    assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 401
    use_cookie(client, refresh_cookie)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401


def test_deactivated_user_loses_access_immediately(
    client: TestClient, world: World, db: Session
) -> None:
    token = login(client, "owner@a.example.com")
    db.execute(text("UPDATE users SET is_active = false WHERE email = 'owner@a.example.com'"))
    db.commit()
    assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 401
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401


def test_concurrent_login_burst_cannot_exceed_limit(world: World) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from school_api.main import create_app

    limit = get_settings().login_max_failures_per_account

    def attempt(_: int) -> int:
        with TestClient(create_app()) as c:
            body = {"email": "owner@a.example.com", "password": "wrong"}
            return c.post("/api/v1/auth/login", json=body).status_code

    with ThreadPoolExecutor(max_workers=12) as pool:
        codes = list(pool.map(attempt, range(limit * 3)))
    assert codes.count(401) == limit  # exactly `limit` passwords were checked
    assert codes.count(429) == limit * 2


def test_successful_login_clears_account_failures(client: TestClient, world: World) -> None:
    limit = get_settings().login_max_failures_per_account
    for _ in range(limit - 1):
        client.post("/api/v1/auth/login", json={"email": "owner@a.example.com", "password": "x"})
    login(client, "owner@a.example.com")
    for _ in range(limit - 1):
        client.post("/api/v1/auth/login", json={"email": "owner@a.example.com", "password": "x"})
    login(client, "owner@a.example.com")  # would be 429 if earlier failures still counted


def test_commit_failure_is_not_reported_as_success(
    client: TestClient, world: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The request transaction commits before the response is sent, so a failed commit
    becomes an error response instead of a token for a session that was rolled back."""
    from sqlalchemy.orm import Session as OrmSession

    def failing_commit(self: OrmSession) -> None:
        raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(OrmSession, "commit", failing_commit)
    raw = TestClient(client.app, raise_server_exceptions=False)
    r = raw.post("/api/v1/auth/login", json={"email": "owner@a.example.com", "password": PASSWORD})
    assert r.status_code == 500
    assert "access_token" not in r.text
