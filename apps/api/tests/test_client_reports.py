"""Phase 11: crash reports from the native apps become one redacted log line each."""

import logging
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from school_api.core.config import get_settings
from school_api.core.redis import get_redis
from school_api.modules.clientreports.router import redact
from tests.conftest import World, auth, login

URL = "/api/v1/client-reports"


def body(**extra: object) -> dict[str, object]:
    return {
        "app": "mobile",
        "platform": "android",
        "app_version": "1.0.0",
        "kind": "js_error",
        "message": "TypeError: undefined is not an object",
        "stack": "at ExamScreen (app/exam.tsx:10)",
        "screen": "exam",
        "occurred_at": datetime.now(UTC).isoformat(),
        **extra,
    }


@pytest.fixture(autouse=True)
def _fresh_limit() -> None:
    for key in get_redis().scan_iter("rl:client-report:*"):
        get_redis().delete(key)


def _lines(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.getMessage() == "client_error"]


def test_a_report_is_logged_without_personal_data(
    client: TestClient, world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, "school_api.client_reports")
    leaky = (
        "Failed for sara.ahmadi@school.example.com at 09121234567 with "
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl and "
        "3f2b8c1e-1111-4222-8333-944455556666.abcdefghijklmnopqrstuvwx "
        "GET https://school.example.com/api/v1/x?token=abc&q=1"
    )
    r = client.post(URL, json=body(message=leaky, stack=leaky, fatal=True))
    assert r.status_code == 202 and r.json() == {"accepted": True}
    (rec,) = _lines(caplog)
    for field in ("error_message", "error_stack"):
        text = getattr(rec, field)
        for secret in ("sara.ahmadi", "09121234567", "eyJhbG", "abcdefghijklmnop", "token=abc"):
            assert secret not in text, (field, secret)
        assert "[email]" in text and "[phone]" in text and "[token]" in text and "[query]" in text
    assert rec.__dict__["user_id"] is None and rec.__dict__["fatal"] is True
    assert rec.__dict__["client_platform"] == "android"

    # Signed in, the user id comes along.
    h = auth(login(client, "student@a.example.com"))
    assert client.post(URL, json=body(), headers=h).status_code == 202
    assert _lines(caplog)[-1].__dict__["user_id"] == str(world.student_a.id)
    # A bad token is not an error for a crash report; it is just anonymous.
    r = client.post(URL, json=body(), headers={"Authorization": "Bearer nonsense"})
    assert r.status_code == 202 and _lines(caplog)[-1].__dict__["user_id"] is None


def test_reports_are_validated_and_limited(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert client.post(URL, json=body(extra="x")).status_code == 422
    assert client.post(URL, json=body(message="x" * 1001)).status_code == 422
    assert client.post(URL, json=body(app_version="1.0; rm -rf")).status_code == 422
    assert client.post(URL, json=body(platform="symbian")).status_code == 422
    monkeypatch.setenv("SCHOOL_CLIENT_REPORT_MAX_PER_HOUR", "3")
    get_settings.cache_clear()
    try:
        codes = [client.post(URL, json=body()).status_code for _ in range(4)]
        assert codes == [202, 202, 202, 429]
        r = client.post(URL, json=body())
        assert r.json()["error"]["code"] == "too_many_reports" and int(r.headers["retry-after"]) > 0
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_redaction_keeps_the_useful_part() -> None:
    assert redact("at render (app/(tabs)/exam.tsx:42:7)") == "at render (app/(tabs)/exam.tsx:42:7)"
    assert redact("phone +98 912 123 4567 ok") == "phone [phone] ok"
