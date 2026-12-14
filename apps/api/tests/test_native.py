"""Phase 11: what the mobile and desktop apps need from the API (ADR-0023).

- Native sessions: the refresh token comes back in the body for the OS keystore, rotates at
  /auth/native/refresh with the same reuse detection as the web cookie, and the two paths
  never accept each other's tokens.
- Native push: phones register an FCM token; a notification reaches them through FCM HTTP v1.
  FCM and Google's token endpoint are stood in for by local receivers that check what the
  real ones check: the signed service-account assertion (RFC 7523) and the bearer token. The
  live FCM send needs the owner's Firebase project and is BLOCKED in EXECUTION_STATUS.md.
"""

import base64
import json
import urllib.parse
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from school_api.core.config import get_settings
from school_api.db.context import set_tenant
from school_api.db.session import get_sessionmaker
from school_api.modules.audit.models import AuditEvent
from school_api.modules.identity.models import AuthSession
from school_api.modules.notifications import channels as ch
from school_api.modules.notifications.models import PushDevice
from tests.channels import LocalServer, Received
from tests.conftest import PASSWORD, World, auth
from tests.test_assignments import Hw
from tests.test_assignments import hw as _hw  # noqa: F401 - the 6a fixture
from tests.test_notifications import deliveries, mark, run_jobs

NATIVE = "/api/v1/auth/native/refresh"
CSRF = {"X-Requested-With": "fetch"}


@pytest.fixture
def hw(_hw: Hw) -> Hw:  # noqa: F811
    return _hw


def native_login(client: TestClient, email: str) -> dict[str, Any]:
    client.cookies.clear()
    r = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD, "client": "native"},
        headers={"User-Agent": "SchoolApp/1.0 (Android 15)"},
    )
    assert r.status_code == 200, r.text
    return dict(r.json())


# --- Native sessions -----------------------------------------------------------------------


def test_native_login_returns_the_refresh_token_in_the_body_not_a_cookie(
    client: TestClient, world: World, db: Session
) -> None:
    client.cookies.clear()
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@a.example.com", "password": PASSWORD, "client": "native"},
    )
    assert r.status_code == 200
    body = r.json()
    assert "set-cookie" not in r.headers
    assert r.headers["cache-control"] == "no-store"
    assert body["refresh_token"] and body["refresh_expires_in"] == (
        get_settings().refresh_token_ttl_seconds
    )
    session = db.scalars(select(AuthSession)).one()
    assert session.client == "native"
    # Only the hash is stored.
    assert body["refresh_token"].split(".", 1)[1] not in session.refresh_token_hash
    event = db.scalars(select(AuditEvent).where(AuditEvent.action == "auth.login")).one()
    assert event.details == {"client": "native"}

    # The web login is unchanged: cookie, no token in the body.
    client.cookies.clear()
    r = client.post(
        "/api/v1/auth/login", json={"email": "owner@a.example.com", "password": PASSWORD}
    )
    assert r.json()["refresh_token"] is None and "set-cookie" in r.headers


def test_native_refresh_rotates_and_a_replayed_token_ends_the_session(
    client: TestClient, world: World, db: Session
) -> None:
    first = native_login(client, "owner@a.example.com")
    r = client.post(NATIVE, json={"refresh_token": first["refresh_token"]})
    assert r.status_code == 200, r.text
    second = r.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert client.get("/api/v1/auth/me", headers=auth(second["access_token"])).status_code == 200
    # No cookie and no CSRF header are involved.
    assert "set-cookie" not in r.headers

    # Inside the race window a second refresh with the old token is told to retry.
    r = client.post(NATIVE, json={"refresh_token": first["refresh_token"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "refresh_superseded"

    # After it, the replay is theft: the whole session goes.
    db.execute(
        text("UPDATE auth_sessions SET rotated_at = :t"),
        {"t": datetime.now(UTC) - timedelta(seconds=get_settings().refresh_race_grace_seconds + 1)},
    )
    db.commit()
    assert client.post(NATIVE, json={"refresh_token": first["refresh_token"]}).status_code == 401
    assert client.post(NATIVE, json={"refresh_token": second["refresh_token"]}).status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth(second["access_token"])).status_code == 401
    db.expire_all()
    assert db.scalars(select(AuthSession)).one().revoked_reason == "refresh_reuse_detected"


def test_web_and_native_tokens_only_work_on_their_own_path(
    client: TestClient, world: World, db: Session
) -> None:
    # A web cookie's token sent to the native path is refused and audited.
    client.cookies.clear()
    client.post("/api/v1/auth/login", json={"email": "owner@a.example.com", "password": PASSWORD})
    web_token = client.cookies.get("sap_refresh")
    assert web_token
    r = client.post(NATIVE, json={"refresh_token": web_token})
    assert r.status_code == 401
    denied = db.scalars(
        select(AuditEvent).where(
            AuditEvent.action == "auth.refresh", AuditEvent.outcome == "denied"
        )
    ).one()
    assert denied.details == {"reason": "wrong_client", "client": "native"}

    # A native token put into the web cookie is refused too.
    native = native_login(client, "owner@a.example.com")
    client.cookies.set("sap_refresh", native["refresh_token"], path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401
    # Neither refusal ended the session it does not belong to: the native app keeps working.
    r = client.post(NATIVE, json={"refresh_token": native["refresh_token"]})
    assert r.status_code == 200


def test_native_refresh_rejects_garbage_and_logout_ends_the_native_session(
    client: TestClient, world: World
) -> None:
    for bad in ("x", "not-a-uuid.secret", f"{uuid.uuid4()}.secret", ""):
        r = client.post(NATIVE, json={"refresh_token": bad})
        assert r.status_code in (401, 422)
    assert client.post(NATIVE, json={"refresh_token": "a", "extra": 1}).status_code == 422
    s = native_login(client, "owner@a.example.com")
    assert client.post("/api/v1/auth/logout", headers=auth(s["access_token"])).status_code == 204
    assert client.post(NATIVE, json={"refresh_token": s["refresh_token"]}).status_code == 401


# --- Native push through FCM ---------------------------------------------------------------


@dataclass
class Fcm:
    server: LocalServer
    key: rsa.RSAPrivateKey
    email: str
    project: str

    def token_requests(self) -> list[dict[str, str]]:
        return [
            {k: v[0] for k, v in urllib.parse.parse_qs(r.body.decode()).items()}
            for r in self.server.got
            if r.path == "/token"
        ]

    def messages(self) -> list[Received]:
        return [r for r in self.server.got if r.path.endswith("/messages:send")]


def _fcm_reply(rec: Received, code: int) -> bytes:
    if rec.path == "/token":
        return json.dumps({"access_token": "ya29.test-token", "expires_in": 3600}).encode()
    if code == 200:
        return json.dumps({"name": "projects/school-test/messages/0:1700000000"}).encode()
    if code == 404:
        return json.dumps({"error": {"status": "NOT_FOUND", "details": [
            {"errorCode": "UNREGISTERED"}]}}).encode()  # fmt: skip
    return b"{}"


@pytest.fixture
def fcm(monkeypatch: pytest.MonkeyPatch) -> Iterator[Fcm]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    server = LocalServer(body_for=_fcm_reply).start()
    email = "push@school-test.iam.gserviceaccount.com"
    account = {
        "type": "service_account",
        "client_email": email,
        "private_key": key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode(),
        "token_uri": f"{server.base}/token",
    }
    for k, v in {
        "SCHOOL_FCM_PROJECT_ID": "school-test",
        "SCHOOL_FCM_SERVICE_ACCOUNT_JSON": json.dumps(account),
        "SCHOOL_FCM_ENDPOINT": server.base,
        "SCHOOL_FCM_ALLOW_INSECURE_ENDPOINTS": "true",
    }.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    ch._fcm_tokens.clear()
    yield Fcm(server, key, email, "school-test")
    server.stop()
    monkeypatch.undo()
    get_settings.cache_clear()
    ch._fcm_tokens.clear()


PHONE = "dGVzdC1waG9uZS10b2tlbjpBUEE5MWJHX2V4YW1wbGUtcmVnaXN0cmF0aW9u"


def register(client: TestClient, hw: Hw, headers: dict[str, str], token: str = PHONE) -> Any:
    return client.post(
        hw.t("/push/devices"),
        json={"platform": "android", "token": token, "label": "Pixel 9", "app_version": "1.0.0"},
        headers=headers,
    )


def test_devices_need_fcm_configured(client: TestClient, hw: Hw) -> None:
    r = register(client, hw, hw.student)
    assert r.status_code == 503 and r.json()["error"]["code"] == "not_configured"
    assert client.get(hw.t("/push/config"), headers=hw.student).json()["native_enabled"] is False


def test_a_notification_reaches_the_phone_through_fcm(
    client: TestClient, hw: Hw, db: Session, fcm: Fcm
) -> None:
    assert client.get(hw.t("/push/config"), headers=hw.student).json()["native_enabled"] is True
    r = register(client, hw, hw.student)
    assert r.status_code == 201, r.text
    out = r.json()
    assert "token" not in out and out["platform"] == "android" and out["label"] == "Pixel 9"
    # Stored encrypted; only a hash is indexed.
    raw = db.execute(text("SELECT token_encrypted, token_hash FROM push_devices")).one()
    assert PHONE not in raw.token_encrypted and PHONE not in raw.token_hash

    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    run_jobs()
    sent = deliveries(db, hw.student_id)
    assert sent["push"].status == "sent" and sent["push"].provider == "fcm"
    assert sent["push"].provider_message_id == "projects/school-test/messages/0:1700000000"

    # Google's token endpoint got a signed assertion it can check with the account's key.
    (req,) = fcm.token_requests()
    assert req["grant_type"] == "urn:ietf:params:oauth:grant-type:jwt-bearer"
    claims = jwt.decode(
        req["assertion"],
        fcm.key.public_key(),
        algorithms=["RS256"],
        audience=f"{fcm.server.base}/token",
    )
    assert claims["iss"] == fcm.email
    assert claims["scope"] == "https://www.googleapis.com/auth/firebase.messaging"
    assert claims["exp"] - claims["iat"] == 3600

    # FCM got the message for that phone with the access token.
    (msg,) = fcm.messages()
    assert msg.path == "/v1/projects/school-test/messages:send"
    assert msg.headers["authorization"] == "Bearer ya29.test-token"
    body = json.loads(msg.body)["message"]
    assert body["token"] == PHONE
    assert body["android"]["priority"] == "HIGH"  # an absence is urgent
    assert body["apns"]["headers"]["apns-priority"] == "10"
    assert body["data"]["id"] and body["data"]["link"].startswith("/")
    assert body["notification"]["title"]

    # A second message reuses the cached access token.
    assert mark(client, hw, hw.student_id, "late", late_minutes=10).status_code == 200
    run_jobs()
    assert len(fcm.messages()) == 2 and len(fcm.token_requests()) == 1


def test_an_unregistered_phone_is_dropped_and_a_busy_fcm_is_retried(
    client: TestClient, hw: Hw, db: Session, fcm: Fcm
) -> None:
    assert register(client, hw, hw.student).status_code == 201
    fcm.server.replies = [200, 503]  # the token request succeeds, FCM is busy once
    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    run_jobs()
    sent = deliveries(db, hw.student_id)
    assert (sent["push"].status, sent["push"].error_code) == ("queued", "fcm_503")
    db.execute(text("UPDATE background_jobs SET run_after = now() WHERE status = 'queued'"))
    db.commit()
    fcm.server.replies = [404]  # the app was uninstalled
    run_jobs()
    sent = deliveries(db, hw.student_id)
    assert sent["push"].status == "skipped" and sent["push"].error_code == "no_subscription"
    assert client.get(hw.t("/push/devices"), headers=hw.student).json() == []
    db.expire_all()
    assert db.scalars(select(PushDevice)).one().revoked_at is not None


def test_a_phone_belongs_to_one_user_and_devices_stay_in_their_tenant(
    client: TestClient, hw: Hw, db: Session, fcm: Fcm, world: World
) -> None:
    # The same phone signs in as another student: the first registration is replaced.
    first = register(client, hw, hw.student).json()
    second = register(client, hw, hw.student2).json()
    assert client.get(hw.t("/push/devices"), headers=hw.student).json() == []
    assert [d["id"] for d in client.get(hw.t("/push/devices"), headers=hw.student2).json()] == [
        second["id"]
    ]
    # Nobody removes someone else's device.
    r = client.delete(hw.t(f"/push/devices/{second['id']}"), headers=hw.student)
    assert r.status_code == 404
    assert client.delete(hw.t(f"/push/devices/{first['id']}"), headers=hw.student).status_code == (
        204
    )
    # Bad tokens are refused before anything is stored.
    assert register(client, hw, hw.student, token="short").status_code == 422
    assert register(client, hw, hw.student, token="x" * 30 + "<script>").status_code == 422
    # RLS, as the application's role: another tenant sees no device, this one sees its own.
    with get_sessionmaker()() as s:
        set_tenant(s, world.tenant_b.id)
        assert s.scalar(select(func.count()).select_from(PushDevice)) == 0
        set_tenant(s, hw.tid)
        assert s.scalar(select(func.count()).select_from(PushDevice)) == 2


def test_production_refuses_local_fcm_endpoints() -> None:
    from school_api.core.config import Settings

    with pytest.raises(ValueError, match="FCM_ALLOW_INSECURE"):
        Settings(
            environment="production",
            cookie_secure=True,
            mfa_required_for_admins=True,
            smtp_host=None,
            jwt_secret="x" * 64,
            data_encryption_key=base64.b64encode(b"k" * 32).decode(),  # any 32-byte key
            redis_url="redis://:test-only-password@localhost:6379/15",  # gitleaks:allow
            fcm_allow_insecure_endpoints=True,
        )
    with pytest.raises(ValueError, match="FCM_PROJECT_ID"):
        Settings(fcm_project_id="school-test")
