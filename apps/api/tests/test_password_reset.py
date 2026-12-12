"""REM-014: password reset by an e-mailed one-time link (D-108).

Real e-mail through Mailpit (as tests/test_notifications.py does). The link's token is read
from the delivered message, as a person would.
"""

import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.config import get_settings
from school_api.modules.audit.models import AuditEvent
from school_api.modules.identity.models import AuthSession, PasswordResetToken, User
from school_api.modules.identity.reset import token_hash
from tests.channels import MAILPIT_URL, SMTP_HOST, SMTP_PORT, mailpit, mails_to
from tests.conftest import PASSWORD, auth, login, make_user

P = "/api/v1/auth"
NEW = "a-brand-new-password-42"


@pytest.fixture
def mail(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    try:
        mailpit("/messages", method="DELETE")
    except OSError as exc:  # pragma: no cover - the dev stack is missing Mailpit
        pytest.fail(f"Mailpit is not running at {MAILPIT_URL}: {exc}")
    for k, v in {
        "SCHOOL_PUBLIC_WEB_URL": "http://school.localhost:3000",
        "SCHOOL_SMTP_HOST": SMTP_HOST,
        "SCHOOL_SMTP_PORT": SMTP_PORT,
        "SCHOOL_SMTP_SECURITY": "none",
        "SCHOOL_SMTP_FROM": "School <no-reply@school.example>",
    }.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def _link(address: str) -> str:
    (msg,) = mails_to(address)
    found = re.search(
        r"http://school\.localhost:3000/reset-password#token=([A-Za-z0-9_-]+)", msg["Text"]
    )
    assert found, msg["Text"]
    return found.group(1)


def _ask(client: TestClient, email: str) -> Any:
    return client.post(f"{P}/password-reset", json={"email": email})


def test_a_link_sets_a_new_password_once_and_signs_out_everywhere(
    client: TestClient, db: Session, mail: None
) -> None:
    user = make_user(db, "reset-me@example.com")
    db.commit()
    old_token = login(client, "reset-me@example.com")
    r = _ask(client, "Reset-Me@Example.com")  # any letter case
    assert r.status_code == 202, r.text
    assert r.json() == {"status": "sent_if_registered", "expires_in_minutes": 30}
    token = _link("reset-me@example.com")
    (msg,) = mails_to("reset-me@example.com")
    assert msg["Subject"] == "بازیابی رمز عبور" and "30 دقیقه" in msg["Text"]
    db.expire_all()
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    assert row is not None and row.token_hash == token_hash(token) and token not in row.token_hash

    r2 = client.post(f"{P}/password-reset/confirm", json={"token": token, "new_password": NEW})
    assert r2.status_code == 200, r2.text
    assert r2.json() == {"status": "password_set", "mfa_required": False}
    assert client.get(f"{P}/me", headers=auth(old_token)).status_code == 401  # signed out
    db.expire_all()
    assert all(
        s.revoked_reason == "password_reset"
        for s in db.scalars(select(AuthSession).where(AuthSession.user_id == user.id))
    )
    assert (
        client.post(f"{P}/login", json={"email": user.email, "password": PASSWORD}).status_code
        == 401
    )
    login(client, user.email, NEW)
    # The same link a second time does nothing.
    again = client.post(
        f"{P}/password-reset/confirm", json={"token": token, "new_password": NEW + "x"}
    )
    assert again.status_code == 400 and again.json()["error"]["code"] == "reset_link_invalid"
    actions = [
        (e.action, e.outcome)
        for e in db.scalars(select(AuditEvent).where(AuditEvent.actor_user_id == user.id))
    ]
    assert ("auth.password_reset_requested", "success") in actions
    assert ("auth.password_reset", "success") in actions
    assert ("auth.password_reset", "failure") in actions


def test_unknown_and_inactive_addresses_get_the_same_answer_and_no_mail(
    client: TestClient, db: Session, mail: None
) -> None:
    make_user(db, "gone@example.com", active=False)
    db.commit()
    known = make_user(db, "here@example.com")
    db.commit()
    answers = [_ask(client, e) for e in ("nobody@example.com", "gone@example.com", known.email)]
    assert {r.status_code for r in answers} == {202}
    assert len({r.text for r in answers}) == 1
    assert mails_to("nobody@example.com") == [] and mails_to("gone@example.com") == []
    assert len(mails_to(known.email)) == 1


def test_a_newer_link_replaces_the_older_and_links_expire(
    client: TestClient, db: Session, mail: None
) -> None:
    user = make_user(db, "twice@example.com")
    db.commit()
    _ask(client, user.email)
    first = _link(user.email)
    mailpit("/messages", method="DELETE")
    _ask(client, user.email)
    second = _link(user.email)
    r = client.post(f"{P}/password-reset/confirm", json={"token": first, "new_password": NEW})
    assert r.status_code == 400 and r.json()["error"]["code"] == "reset_link_invalid"
    # An expired link is refused the same way.
    db.expire_all()
    row = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash(second))
    )
    assert row is not None
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    r = client.post(f"{P}/password-reset/confirm", json={"token": second, "new_password": NEW})
    assert r.status_code == 400
    # A forged token too.
    r = client.post(f"{P}/password-reset/confirm", json={"token": "x" * 43, "new_password": NEW})
    assert r.status_code == 400
    # Changing the password while signed in ends any open link.
    mailpit("/messages", method="DELETE")
    _ask(client, user.email)
    third = _link(user.email)
    r = client.post(
        f"{P}/password",
        json={"current_password": PASSWORD, "new_password": NEW},
        headers=auth(login(client, user.email)),
    )
    assert r.status_code == 200, r.text
    r = client.post(f"{P}/password-reset/confirm", json={"token": third, "new_password": NEW + "y"})
    assert r.status_code == 400


def test_requests_are_limited_and_the_rules_still_hold(
    client: TestClient, db: Session, mail: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = make_user(db, "limit@example.com")
    user.must_change_password = True
    user.mfa_enabled_at = datetime.now(UTC)
    db.commit()
    for _ in range(3):
        assert _ask(client, user.email).status_code == 202
    r = _ask(client, user.email)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert len(mails_to(user.email)) == 3
    token = _link_last(user.email)
    # The reused password, and a short one, are refused; the link stays usable.
    r = client.post(f"{P}/password-reset/confirm", json={"token": token, "new_password": PASSWORD})
    assert r.status_code == 422 and r.json()["error"]["code"] == "password_unchanged"
    r = client.post(f"{P}/password-reset/confirm", json={"token": token, "new_password": "short"})
    assert r.status_code == 422
    r = client.post(f"{P}/password-reset/confirm", json={"token": token, "new_password": NEW})
    assert r.status_code == 200 and r.json()["mfa_required"] is True  # TOTP is not removed
    db.expire_all()
    fresh = db.get(User, user.id)
    assert fresh is not None and fresh.must_change_password is False
    assert fresh.mfa_enabled_at is not None


def test_without_mail_the_feature_says_it_is_unavailable(client: TestClient, db: Session) -> None:
    make_user(db, "nomail@example.com")
    db.commit()
    r = _ask(client, "nomail@example.com")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "password_reset_unavailable"


def _link_last(address: str) -> str:
    msgs = mails_to(address)
    found = re.search(r"#token=([A-Za-z0-9_-]+)", msgs[-1]["Text"])
    assert found
    return found.group(1)
